"""Paired synthetic error-source ablation with fixed baseline fitting weights."""

from __future__ import annotations

import argparse
import copy
import itertools
import json
from pathlib import Path
from time import perf_counter

import alignment
import generate
import numpy as np
import pairing
import study

VARIANTS = (
    "baseline",
    "no_shape",
    "no_view",
    "no_direction",
    "no_smooth",
    "jitter_only",
)


def scenario(config, variant):
    result = copy.deepcopy(config)
    noise = result["noise"]
    if variant not in VARIANTS:
        raise ValueError("Unknown ablation")
    if variant in ("no_shape", "jitter_only"):
        noise["shape_scale"] = 0
    if variant in ("no_smooth", "jitter_only"):
        result["distortion"] = {"translation_m": [0, 0, 0], "rotation_rad": [0, 0, 0]}
    if variant in ("no_view", "no_direction"):
        # Retain the other's original covariance, rather than redistributing it.
        fraction = noise["shared_view_fraction"]
        weight = fraction if variant == "no_view" else 1 - fraction
        noise["view_translation_rms_m"] *= np.sqrt(weight)
        noise["view_rotation_scale"] *= np.sqrt(weight)
        noise["shared_view_fraction"] = 1 if variant == "no_view" else 0
    if variant == "jitter_only":
        noise["view_translation_rms_m"] = 0
        noise["view_rotation_scale"] = 0
    return result


def run(output, *, seeds=(1351, 1352, 1353), max_iterations=100):
    if not 1 <= max_iterations <= 200:
        raise ValueError("Iteration budget must be 1..200")
    output = Path(output)
    output.mkdir(parents=True, exist_ok=False)
    config, config_hash = generate.read(generate.HERE / "example.json")
    template = generate.prepare_template(
        generate.ROOT / "vantage/resources/vantage-20261207-conditional.json",
        generate.ROOT / "demo/lab-transfer/nominal-arm-hand-20261205.json",
    )
    model = {
        k: copy.deepcopy(config[k])
        for k in ("firmware_ik", "physical_fk", "T_tool_hand")
    }
    noise = copy.deepcopy(config["noise"])
    study.write(
        output / "declared-inputs.json",
        {
            "scenario_config_sha256": config_hash,
            "variants": VARIANTS,
            "seeds": seeds,
            "expected_model": model,
            "fitting_noise": noise,
            "template_provenance": template["provenance"],
            "training_commands": 8,
            "held_out_commands": 64,
            "views": 4,
            "samples": 3,
            "max_iterations": max_iterations,
            "protocol": "Paired generator interventions with identical commands and random draws per seed. Fitter retains baseline noise parameters and loading-construction rules in every variant; no truth or ablated model parameters enter fitting. Effects include cancellation/interactions and do not sum to a variance budget. Conditions are synthetic, not physical forecasts.",
        },
    )
    outcomes = []
    bounds = generate.validate(config)
    for seed in seeds:
        rng = np.random.default_rng(np.random.SeedSequence([seed, 99]))
        commands = np.vstack(
            [list(itertools.product(*zip(*bounds))), rng.uniform(*bounds, size=(64, 3))]
        )
        if len(np.unique(commands, axis=0)) != len(commands):
            raise ValueError("Overlapping training and held-out commands")
        held_out = {f"command-{i:04d}" for i in range(8, 72)}
        for variant in VARIANTS:
            identity = f"seed-{seed}-{variant}"
            data_dir = output / (identity + "-data")
            generate.generate(
                data_dir,
                scenario(config, variant),
                template,
                commands,
                seed=seed,
                views=4,
                samples=3,
            )
            rows = [
                json.loads(line)
                for line in (data_dir / "observations.jsonl").read_text().splitlines()
            ]
            selected = [r for r in rows if r["command"]["id"] not in held_out]
            pairs, manifest = pairing.make_pairs(selected, model, template, noise)
            held_out_sources = {
                pairing.opaque(r["id"] + "/" + j["name"])
                for r in rows
                if r["command"]["id"] in held_out
                for j in r["joints"]
            }
            assert not held_out_sources.intersection(
                s for p in pairs for s in p["source_ids"]
            )
            began = perf_counter()
            result = alignment.solve_pairs(pairs, max_iterations=max_iterations)
            elapsed = perf_counter() - began
            study.write(output / (identity + "-estimate.json"), result)
            study.write(
                output / (identity + "-selection.json"),
                {
                    "groups": manifest,
                    "pairs_sha256": generate.digest(generate.encoded(pairs)),
                },
            )
            truth, _ = generate.read(data_dir / "ground-truth.json")
            outcome = {
                "seed": seed,
                "variant": variant,
                "status": result["status"],
                "stop_reason": result["stop_reason"],
                "iterations": result["iterations"],
                "nullity": result["nullity"],
                "elapsed_s": elapsed,
                "evaluation": study.score(result, model, template, truth, held_out),
            }
            study.write(output / (identity + "-evaluation.json"), outcome)
            outcomes.append(outcome)
            print(
                json.dumps(
                    {
                        k: outcome[k]
                        for k in (
                            "seed",
                            "variant",
                            "status",
                            "iterations",
                            "nullity",
                            "elapsed_s",
                        )
                    }
                ),
                flush=True,
            )
            del truth
    summary = {
        "complete": True,
        "outcomes": outcomes,
        "physical_accuracy_claim": None,
        "grasp_point_evaluated": False,
    }
    study.write(output / "summary.json", summary)
    return summary


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    run(args.output)
