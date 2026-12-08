"""Bounded paired-point alignment study; truth is used only after each solve."""

from __future__ import annotations

import argparse
import copy
import itertools
import json
from collections import defaultdict
from pathlib import Path
from time import perf_counter

import alignment
import generate
import numpy as np
import pairing
from scipy.spatial.transform import Rotation

# At most 128 views / 3,200 points per solve. This is a first bounded study,
# not a claim about configurations omitted from the budget.
CELLS = [(8, 1), (8, 2), (8, 4), (32, 1), (32, 2), (32, 4), (128, 1)]
VIEW_SELECTION = {1: [1], 2: [0, 3], 4: [0, 1, 2, 3]}


def metrics(error):
    lengths = np.linalg.norm(error, axis=-1)
    return {
        "rms_m": float(np.sqrt(np.mean(lengths**2))),
        "p95_m": float(np.percentile(lengths, 95)),
        "max_m": float(lengths.max()),
        "fraction_within_5mm": float(np.mean(lengths <= 0.005)),
    }


def score(result, model, template, truth, held_out):
    fitted = np.asarray(result["T_target_source"])
    exact = np.asarray(truth["config"]["T_vr_base"])
    selected = [c for c in truth["commands"] if c["id"] in held_out]
    expected = np.array(
        [pairing.expectation(c["xyz_m"], model, template) for c in selected]
    )
    measured_truth = np.array([c["joint_positions_m"] for c in selected])
    prediction = expected @ fitted[:3, :3].T + fitted[:3, 3]
    exact_registration = expected @ exact[:3, :3].T + exact[:3, 3]
    return {
        "held_out_commands": len(selected),
        "alignment_only_points": metrics(prediction - exact_registration),
        "end_to_end_joint_points": metrics(prediction - measured_truth),
        "end_to_end_centers": metrics(prediction.mean(1) - measured_truth.mean(1)),
        "rotation_error_deg": float(
            np.rad2deg(
                Rotation.from_matrix(fitted[:3, :3] @ exact[:3, :3].T).magnitude()
            )
        ),
        "meaning": "Held-out synthetic predictions; 5 mm refers to these hand points, not a grasp point or physical guarantee.",
    }


def write(path, data):
    with path.open("xb") as stream:
        stream.write(generate.encoded(data))


def run(output, seeds=(1341, 1342, 1343), *, max_iterations=20, source=None):
    if not isinstance(max_iterations, int) or not 1 <= max_iterations <= 200:
        raise ValueError("Iteration budget must be 1..200")
    source = None if source is None else Path(source).resolve()
    output = Path(output)
    output.mkdir(parents=True, exist_ok=False)
    config, config_hash = generate.read(generate.HERE / "example.json")
    template = generate.prepare_template(
        generate.ROOT / "vantage/resources/vantage-20261207-conditional.json",
        generate.ROOT / "demo/lab-transfer/nominal-arm-hand-20261205.json",
    )
    # These are declared study inputs, fixed before any observations or truth.
    # No frame alignment, distortion coefficients or latent realized biases enter.
    model = {
        k: copy.deepcopy(config[k])
        for k in ["firmware_ik", "physical_fk", "T_tool_hand"]
    }
    noise = copy.deepcopy(config["noise"])
    write(
        output / "declared-inputs.json",
        {
            "expected_model": model,
            "noise": noise,
            "template_provenance": template["provenance"],
            "scenario_config_sha256": config_hash,
            "cells": CELLS,
            "view_selection": VIEW_SELECTION,
            "seeds": seeds,
            "limits": f"128 views/3200 pairs, {max_iterations} iterations per solve, no parameter tuning against truth",
            "source_study": None if source is None else str(source),
            "conditions": "Expected physical geometry is specified as a simulation condition, not learned. Shape/view effects are modeled; smooth scenario discrepancy is omitted from alignment covariance.",
        },
    )
    outcomes = []
    for seed in seeds:
        rng = np.random.default_rng(np.random.SeedSequence([seed, 99]))
        bounds = generate.validate(config)
        corners = np.array(list(itertools.product(*zip(*bounds))))
        commands = np.vstack([corners, rng.uniform(*bounds, size=(120 + 64, 3))])
        if len(np.unique(commands, axis=0)) != len(commands):
            raise ValueError("Training/test command overlap")
        data_dir = (output if source is None else source) / f"data-{seed}"
        if source is None:
            generate.generate(
                data_dir, config, template, commands, seed=seed, views=4, samples=3
            )
        else:
            declared, _ = generate.read(source / "declared-inputs.json")
            if (
                declared["expected_model"] != model
                or declared["noise"] != noise
                or declared["template_provenance"] != template["provenance"]
                or declared["scenario_config_sha256"] != config_hash
            ):
                raise ValueError("Source study declarations differ")
            manifest, _ = generate.read(data_dir / "manifest.json")
            if not manifest["complete"]:
                raise ValueError("Incomplete source dataset")
            for name, item in manifest["files"].items():
                if Path(name).name != name:
                    raise ValueError("Unexpected source file name")
                raw = (data_dir / name).read_bytes()
                if generate.digest(raw) != item["sha256"] or len(raw) != item["bytes"]:
                    raise ValueError("Source dataset hash mismatch")
            write(
                output / f"source-{seed}.json",
                {"path": str(data_dir), "manifest": manifest},
            )
        rows = [
            json.loads(line)
            for line in (data_dir / "observations.jsonl").read_text().splitlines()
        ]
        held_out = {f"command-{i:04d}" for i in range(128, 192)}
        held_out_sources = {
            pairing.opaque(r["id"] + "/" + j["name"])
            for r in rows
            if r["command"]["id"] in held_out
            for j in r["joints"]
        }
        for count, views in CELLS:
            train_ids = {f"command-{i:04d}" for i in range(count)}
            directions = {f"view-direction-{i}" for i in VIEW_SELECTION[views]}
            selected = [
                r
                for r in rows
                if r["command"]["id"] in train_ids
                and r["view"]["direction_group"] in directions
            ]
            pairs, manifest = pairing.make_pairs(selected, model, template, noise)
            assert not held_out_sources.intersection(
                s for p in pairs for s in p["source_ids"]
            )
            identity = f"seed-{seed}-commands-{count}-views-{views}"
            timings = defaultdict(int)

            def timed(stage, duration, timings=timings):
                timings[stage] += duration

            began = perf_counter()
            result = alignment.solve_pairs(
                pairs, max_iterations=max_iterations, on_timing=timed
            )
            elapsed = perf_counter() - began
            # Commit the estimate before opening truth or computing evaluation.
            write(output / (identity + "-estimate.json"), result)
            write(
                output / (identity + "-selection.json"),
                {
                    "groups": manifest,
                    "pairs_sha256": generate.digest(generate.encoded(pairs)),
                },
            )
            truth, _ = generate.read(data_dir / "ground-truth.json")
            evaluation = score(result, model, template, truth, held_out)
            outcome = {
                "seed": seed,
                "commands": count,
                "views": views,
                "status": result["status"],
                "iterations": result["iterations"],
                "nullity": result["nullity"],
                "stop_reason": result["stop_reason"],
                "elapsed_s": elapsed,
                "timing_ns": dict(timings),
                "training_rms_m": result["rms_m"],
                "evaluation": evaluation,
            }
            outcomes.append(outcome)
            write(output / (identity + "-evaluation.json"), outcome)
            print(
                json.dumps(
                    {
                        "seed": seed,
                        "commands": count,
                        "views": views,
                        "status": result["status"],
                        "iterations": result["iterations"],
                        "nullity": result["nullity"],
                        "elapsed_s": elapsed,
                        "alignment_rms_mm": evaluation["alignment_only_points"]["rms_m"]
                        * 1000,
                        "hand_rms_mm": evaluation["end_to_end_joint_points"]["rms_m"]
                        * 1000,
                    }
                ),
                flush=True,
            )
            # Erase truth from this driver's state before the next independent fit.
            del truth
    summary = {
        "format": "labspace-arm-pair-study-v1",
        "outcomes": outcomes,
        "complete": True,
        "physical_accuracy_claim": None,
        "no_command_or_kinematic_input_to_nestbox": True,
        "limitations": "Three simulated sessions are not physical validation. Nested cells share data; no independence or significance is claimed. Unmodeled smooth discrepancy remains. No inverse command process or grasp-point evaluation is implemented.",
    }
    write(output / "summary.json", summary)
    return summary


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument(
        "--source",
        type=Path,
        help="Reuse a completed synthetic study dataset without overwriting it",
    )
    parser.add_argument("--max-iterations", type=int, default=20)
    args = parser.parse_args()
    run(args.output, max_iterations=args.max_iterations, source=args.source)
