"""Interpret command-indexed hand observations into generic point pairs in Labspace."""

from __future__ import annotations

import hashlib
import json
from collections import defaultdict

import alignment
import generate
import numpy as np


def opaque(value):
    return hashlib.sha256(value.encode()).hexdigest()


def skew(p):
    x, y, z = p
    return np.array([[0, -z, y], [z, 0, -x], [-y, x, 0]])


def expected_pose(command, model):
    """Pure nominal arm-base <- angled-mount CAD pose; no motion/effect."""
    q = generate.inverse(command, model["firmware_ik"])
    return generate.forward(q, model["physical_fk"]) @ generate.transform(
        model["T_tool_hand"]
    )


def expectation(command, model, template):
    """The model outputs arm-frame points, never a VR alignment or grip target."""
    pose = expected_pose(command, model)
    return template["points"] @ pose[:3, :3].T + pose[:3, 3]


def make_pairs(rows, model, template, noise):
    """Mean samples within each view; keep its common pose error as shared noise.

    Noise settings are declared by the analysis, not read from ground truth.
    Independent frame jitter alone receives /N. A common shape error and common
    viewing-direction error persist across all commands. Linearized loadings use
    a descriptive fit's orientation, never that fit as another measurement.
    """
    if not rows or len(rows) > 250000:
        raise ValueError("Empty/oversized observations")
    contexts = {
        (
            r["session"],
            json.dumps(r["reference"], sort_keys=True),
            json.dumps(r["source"], sort_keys=True),
            r["clocks"]["basis"],
        )
        for r in rows
    }
    if len(contexts) != 1 or len({r["id"] for r in rows}) != len(rows):
        raise ValueError("Mixed context or duplicate observation")
    names = template["names"]
    groups, commands = defaultdict(list), {}
    for row in rows:
        command = row["command"]
        c = generate.array(command["xyz_m"], (3,)).tolist()
        if command["frame"] != "arm-command":
            raise ValueError("Unknown command coordinate frame")
        if command["id"] in commands and commands[command["id"]] != c:
            raise ValueError("Command identity changed coordinates")
        commands[command["id"]] = c
        groups[row["view"]["id"]].append(row)
    scale = np.diag(
        [noise["view_rotation_scale"]] * 3
        + [
            noise["view_translation_rms_m"]
            / np.sqrt(np.trace(template["view_cov"][3:, 3:]))
        ]
        * 3
    )
    view_cov = scale @ template["view_cov"] @ scale
    fraction = noise["shared_view_fraction"]
    if not 0 <= fraction <= 1:
        raise ValueError("Invalid shared view fraction")
    points = template["points"]
    center = points.mean(0)
    pairs, manifest = [], []
    for view, selected in groups.items():
        first = selected[0]
        if any(
            r["command"] != first["command"]
            or r["view"]["direction_group"] != first["view"]["direction_group"]
            for r in selected
        ):
            raise ValueError("Mixed view binding")
        samples = []
        times = []
        for row in selected:
            by_name = {j["name"]: j for j in row["joints"]}
            if len(row["joints"]) != 25 or set(by_name) != set(names):
                raise ValueError("Need 25 distinct named positions")
            samples.append(
                generate.array([by_name[n]["position_m"] for n in names], (25, 3))
            )
            times.append(row["clocks"]["sample_ms"])
        if not np.isfinite(times).all() or np.any(np.diff(times) <= 0):
            raise ValueError("Invalid within-view clocks")
        mean = np.mean(samples, axis=0)
        descriptive = alignment.rigid(points, mean)
        r = descriptive[:3, :3]
        expected = expectation(first["command"]["xyz_m"], model, template)
        for j, name in enumerate(names):
            shared = []
            loading = r @ np.column_stack([-skew(points[j] - center), np.eye(3)])
            for label, weight in [
                ("view/" + view, 1 - fraction),
                ("direction/" + first["view"]["direction_group"], fraction),
            ]:
                if weight and np.any(view_cov):
                    # Unit covariance avoids singular zero-scale component blocks.
                    root = generate.psd_root(view_cov)
                    shared.append(
                        {
                            "id": opaque(label),
                            "covariance": np.eye(6).tolist(),
                            "loading": (np.sqrt(weight) * loading @ root).tolist(),
                        }
                    )
            shape = r @ template["shape_loading"][j] * noise["shape_scale"]
            if np.any(shape):
                shared.append(
                    {
                        "id": opaque("shape/" + first["session"]),
                        "covariance": np.eye(shape.shape[1]).tolist(),
                        "loading": shape.tolist(),
                    }
                )
            cov = (
                r
                @ template["within"][j]
                @ r.T
                * noise["jitter_scale"] ** 2
                / len(selected)
            )
            if np.linalg.eigvalsh(cov).min() <= 0:
                raise ValueError(
                    "Positive declared independent jitter covariance required"
                )
            pairs.append(
                {
                    "id": opaque(view + "/" + name),
                    "session": first["session"],
                    "reference": first["reference"],
                    "expected_m": expected[j].tolist(),
                    "observed_m": mean[j].tolist(),
                    "covariance_m2": cov.tolist(),
                    "shared": shared,
                    "source_ids": [opaque(row["id"] + "/" + name) for row in selected],
                }
            )
        # Commands remain here in Labspace; nothing from this manifest enters Nestbox.
        manifest.append(
            {
                "view_id": view,
                "command": first["command"],
                "record_ids": [r["id"] for r in selected],
                "clock_basis": first["clocks"]["basis"],
                "reference": first["reference"],
            }
        )
    return pairs, manifest
