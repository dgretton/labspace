"""Learn nonrigid template residuals from training hand views in Labspace."""

from __future__ import annotations

import copy
import json
from collections import defaultdict
from pathlib import Path

import alignment
import correction
import generate
import numpy as np
import study


def learn(rows, template):
    if not rows or len(rows) > 250000 or len({r["id"] for r in rows}) != len(rows):
        raise ValueError("Need bounded distinct training observations")
    contexts = {
        (
            r["session"],
            json.dumps(r["reference"], sort_keys=True),
            json.dumps(r["source"], sort_keys=True),
        )
        for r in rows
    }
    if len(contexts) != 1:
        raise ValueError("Mixed source/reference")
    views = defaultdict(list)
    for row in rows:
        views[row["view"]["id"]].append(row)
    per_command = defaultdict(list)
    groups = []
    for view, samples in views.items():
        first = samples[0]
        if any(
            r["command"] != first["command"]
            or r["view"]["direction_group"] != first["view"]["direction_group"]
            for r in samples
        ):
            raise ValueError("Mixed view binding")
        values = []
        for row in samples:
            joints = {j["name"]: j["position_m"] for j in row["joints"]}
            if len(row["joints"]) != 25 or set(joints) != set(template["names"]):
                raise ValueError("Need 25 named joints")
            values.append(
                generate.array([joints[n] for n in template["names"]], (25, 3))
            )
        mean = np.mean(values, axis=0)
        rigid = alignment.rigid(template["points"], mean)
        # Pull each view into the same nominal hand chart; no global frame fit needed.
        local = (mean - rigid[:3, 3]) @ rigid[:3, :3]
        per_command[first["command"]["id"]].append(local - template["points"])
        groups.append(
            {
                "view_id": view,
                "command": first["command"],
                "record_ids": [r["id"] for r in samples],
            }
        )
    offset = np.mean([np.mean(v, axis=0) for v in per_command.values()], axis=0)
    return {
        "format": "labspace-learned-hand-template-v1",
        "names": template["names"],
        "points_m": (template["points"] + offset).tolist(),
        "offsets_m": offset.tolist(),
        "source_groups": groups,
        "chart": "Nominal hand chart after proper rigid alignment of each view; rigid shape/mount gauge is not identified",
        "weighting": "Equal view within command, equal command; frames share a view and do not supply independent template precision",
        "uncertainty": "unavailable",
        "accepted_for_motion": False,
    }


def run(source, output):
    source, output = Path(source), Path(output)
    output.mkdir(parents=True, exist_ok=False)
    declared = json.loads((source / "declared-inputs.json").read_bytes())
    template = generate.prepare_template(
        generate.ROOT / "vantage/resources/vantage-20261207-conditional.json",
        generate.ROOT / "demo/lab-transfer/nominal-arm-hand-20261205.json",
    )
    model = declared["expected_model"]
    outcomes = []
    for seed in declared["seeds"]:
        key = f"seed-{seed}-baseline"
        data = source / (key + "-data")
        rows = [
            json.loads(line)
            for line in (data / "observations.jsonl").read_text().splitlines()
        ]
        selected = [r for r in rows if int(r["command"]["id"].split("-")[-1]) < 8]
        learned = learn(selected, template)
        study.write(output / (key + "-template.json"), learned)
        modified = copy.deepcopy(template)
        modified["points"] = np.array(learned["points_m"])
        estimate = json.loads((source / (key + "-estimate.json")).read_bytes())
        assert estimate["status"] == "STATIONARY"
        truth, _ = generate.read(data / "ground-truth.json")
        held = [c for c in truth["commands"] if int(c["id"].split("-")[-1]) >= 8]
        assert len(held) == 64
        observed = np.array([c["joint_positions_m"] for c in held])
        predictions = np.array(
            [
                correction.predict(
                    c["xyz_m"], model, modified, estimate["T_target_source"]
                )
                for c in held
            ]
        )
        outcome = {
            "seed": seed,
            "joint_points": study.metrics(predictions - observed),
            "centres": study.metrics(predictions.mean(1) - observed.mean(1)),
            "learned_offset_rms_m": float(
                np.sqrt(np.mean(np.sum(np.array(learned["offsets_m"]) ** 2, axis=1)))
            ),
            "held_out_commands": 64,
            "training_commands": 8,
        }
        study.write(output / (key + "-evaluation.json"), outcome)
        outcomes.append(outcome)
    summary = {
        "complete": True,
        "outcomes": outcomes,
        "protocol": "Predictive template correction with existing baseline alignment held fixed. Training views only, equal view and command weights, no raw frame precision claim. No extra Nestbox solve or covariance qualification. Chosen after ablation and forward-map inspection on these synthetic seeds; exploratory, not independent model validation. No inverse/grip/motion claim.",
    }
    study.write(output / "summary.json", summary)
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    run(args.source, args.output)
