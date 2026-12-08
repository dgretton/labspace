"""Labspace-only bounded forward hand-pose correction; never an actuator/inverse."""

from __future__ import annotations

import json
from collections import defaultdict
from pathlib import Path

import alignment
import generate
import numpy as np
import pairing
from scipy.spatial.transform import Rotation


def features(command, bounds):
    command = generate.array(command, (3,))
    bounds = generate.array(bounds, (2, 3))
    if (
        np.any(bounds[1] <= bounds[0])
        or np.any(command < bounds[0])
        or np.any(command > bounds[1])
    ):
        raise ValueError("Correction is only defined inside declared command box")
    x, y, z = 2 * (command - bounds[0]) / (bounds[1] - bounds[0]) - 1
    return np.array([1, x, y, z, x * y, x * z, y * z, x * y * z])


def predict(command, model, template, fitted, correction=None, *, constant=False):
    points = pairing.expectation(command, model, template)
    t = generate.transform(fitted)
    points = points @ t[:3, :3].T + t[:3, 3]
    if correction is None:
        return points
    f = features(command, correction["bounds_m"])
    if constant:
        f[1:] = 0
    delta = f @ np.asarray(correction["coefficients"])
    centre = points.mean(0)
    return (
        (points - centre) @ Rotation.from_rotvec(delta[:3]).as_matrix().T
        + centre
        + delta[3:]
    )


def fit(rows, model, template, fitted, bounds):
    """Equal weight per view, then per command. No truth argument or frame weighting.

    Fits small proper rotations about each predicted hand centre plus translation.
    Constant terms absorb registration/common bias; coefficients are predictive,
    not separately identified mechanical parameters. Correlated view biases remain.
    """
    if not rows or len(rows) > 250000:
        raise ValueError("Empty/oversized observations")
    # Validate local source bindings; no pair is sent to a solver here.
    contexts = {
        (
            r["session"],
            json.dumps(r["reference"], sort_keys=True),
            json.dumps(r["source"], sort_keys=True),
        )
        for r in rows
    }
    if len(contexts) != 1 or len({r["id"] for r in rows}) != len(rows):
        raise ValueError("Mixed context or duplicate observation")
    groups = defaultdict(list)
    for row in rows:
        groups[row["view"]["id"]].append(row)
    commands, deltas, sources = {}, defaultdict(list), []
    for view, samples in groups.items():
        first = samples[0]
        if any(
            r["command"] != first["command"]
            or r["view"].get("direction_group") != first["view"].get("direction_group")
            for r in samples
        ):
            raise ValueError("Mixed view binding")
        times = np.array([r["clocks"]["sample_ms"] for r in samples])
        if not np.isfinite(times).all() or np.any(np.diff(times) <= 0):
            raise ValueError("Invalid within-view clocks")
        c = first["command"]
        if c["frame"] != "arm-command" or (
            c["id"] in commands and commands[c["id"]] != c["xyz_m"]
        ):
            raise ValueError("Command identity/frame mismatch")
        features(c["xyz_m"], bounds)
        commands[c["id"]] = c["xyz_m"]
        values = []
        for row in samples:
            joints = {j["name"]: j["position_m"] for j in row["joints"]}
            if len(row["joints"]) != 25 or set(joints) != set(template["names"]):
                raise ValueError("Need 25 distinct joints")
            values.append(
                generate.array([joints[n] for n in template["names"]], (25, 3))
            )
        predicted = predict(c["xyz_m"], model, template, fitted)
        mean = np.mean(values, axis=0)
        rigid = alignment.rigid(predicted, mean)
        rotation = Rotation.from_matrix(rigid[:3, :3]).as_rotvec()
        if np.linalg.norm(rotation) > 0.35:
            raise ValueError("Correction exceeds declared 0.35-radian local chart")
        deltas[c["id"]].append(np.r_[rotation, mean.mean(0) - predicted.mean(0)])
        sources.append(
            {"view_id": view, "command": c, "record_ids": [r["id"] for r in samples]}
        )
    order = sorted(commands)
    design = np.array([features(commands[c], bounds) for c in order])
    if len(order) < 8 or len(order) > 128 or np.linalg.matrix_rank(design) != 8:
        raise ValueError("Need 8..128 commands spanning the trilinear basis")
    values = np.array([np.mean(deltas[c], axis=0) for c in order])
    coefficients, _, _, _ = np.linalg.lstsq(design, values, rcond=None)
    return {
        "format": "labspace-hand-forward-correction-v1",
        "bounds_m": np.asarray(bounds).tolist(),
        "coefficients": coefficients.tolist(),
        "basis": ["1", "x", "y", "z", "xy", "xz", "yz", "xyz"],
        "chart": "VR rotation vector around predicted hand centre, then VR centre translation; normalized command coordinates",
        "training_commands": commands,
        "source_groups": sources,
        "T_vr_arm": np.asarray(fitted).tolist(),
        "uncertainty": "unavailable",
        "physical_parameter_identification": False,
        "inverse": False,
        "accepted_for_motion": False,
    }


def study(source, output):
    """Evaluate a fixed trilinear remedy on the ablation baseline's held-out commands."""
    import study as counts

    source, output = Path(source), Path(output)
    output.mkdir(parents=True, exist_ok=False)
    declaration = json.loads((source / "declared-inputs.json").read_bytes())
    config, _ = generate.read(generate.HERE / "example.json")
    template = generate.prepare_template(
        generate.ROOT / "vantage/resources/vantage-20261207-conditional.json",
        generate.ROOT / "demo/lab-transfer/nominal-arm-hand-20261205.json",
    )
    model = declaration["expected_model"]
    outcomes = []
    for seed in declaration["seeds"]:
        key = f"seed-{seed}-baseline"
        data = source / (key + "-data")
        rows = [
            json.loads(line)
            for line in (data / "observations.jsonl").read_text().splitlines()
        ]
        train = [r for r in rows if int(r["command"]["id"].split("-")[-1]) < 8]
        estimate = json.loads((source / (key + "-estimate.json")).read_bytes())
        if estimate["status"] != "STATIONARY":
            raise ValueError("Baseline must be stationary")
        fitted = estimate["T_target_source"]
        correction = fit(train, model, template, fitted, config["command_bounds_m"])
        counts.write(output / (key + "-correction.json"), correction)
        # Held-out truth is decoded only after the learned map is committed.
        truth, _ = generate.read(data / "ground-truth.json")
        selected = [c for c in truth["commands"] if int(c["id"].split("-")[-1]) >= 8]
        assert len(selected) == 64 and not {c["id"] for c in selected}.intersection(
            correction["training_commands"]
        )
        actual = np.array([c["joint_positions_m"] for c in selected])
        scores = {}
        for variant in ("baseline", "constant", "trilinear"):
            predicted = np.array(
                [
                    predict(
                        c["xyz_m"],
                        model,
                        template,
                        fitted,
                        None if variant == "baseline" else correction,
                        constant=variant == "constant",
                    )
                    for c in selected
                ]
            )
            scores[variant] = {
                "joint_points": counts.metrics(predicted - actual),
                "hand_centres": counts.metrics(predicted.mean(1) - actual.mean(1)),
            }
        outcome = {
            "seed": seed,
            "scores": scores,
            "training_commands": 8,
            "held_out_commands": 64,
            "views_per_command": 4,
            "samples_per_view": 3,
        }
        counts.write(output / (key + "-evaluation.json"), outcome)
        outcomes.append(outcome)
    result = {
        "complete": True,
        "outcomes": outcomes,
        "protocol": "Fixed trilinear forward pose map learned from training observations only. Equal view/command weight, no variance reduction claim for correlated views. Constant-only comparator exposes registration/bias absorption. This is predictive calibration within a synthetic command box, not physical parameter recovery, corrected Nestbox alignment, a grasp point, or an inverse/controller.",
    }
    counts.write(output / "summary.json", result)
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    study(args.source, args.output)
