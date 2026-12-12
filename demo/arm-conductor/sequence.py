"""Declared pickup/dropoff sequence as conductor proposals (Dana, 2026-12-11).

Targets are the dock's declared transfer points (lab_geometry transfer_sequence), placed in the
headset frame by the page's own deck estimate (T_quest_vantage) and the dock placement the page
saved (dock-display.json), then brought into the arm command frame by the conductor's current
arm-base estimate. Commands stay plain firmware XYZ: the model predicts the tool pose for a command,
the ball sits at the declared grip point 30 mm beyond the stock tip, and the command is solved so
the predicted ball lands on the target.

This module only computes proposals. Every move is still one operator Move press; nothing here
sends anything. A missing deck or arm estimate makes the proposal unavailable (with the reason).
"""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np

import generate

GRIPPER = {"open": 2.7838, "closed": 3.2114}  # overridden by the dock resource's transfer_sequence

# Steps after the transit; 'excursion' (TBD) is not executed.
STEPS = [
    {"n": 1, "to": "pickup", "grip": "open", "label": "go to pickup (gripper open)"},
    {"n": 2, "to": "pickup", "grip": "closed", "label": "grip the ball"},
    {"n": 3, "to": "waypoint", "grip": "closed", "label": "waypoint"},
    {"n": 4, "to": "dropoff", "grip": "closed", "label": "dropoff (top point)"},
    {"n": 5, "to": "plate_lift", "grip": "closed", "label": "pick up plate (20 mm up)"},
    {"n": 7, "to": "approach_far", "grip": "closed", "label": "approach: 80 mm front, 20 mm up"},
    {"n": 8, "to": "approach_near", "grip": "closed", "label": "20 mm above dropoff"},
    {"n": 9, "to": "approach_near", "grip": "closed", "dwell_s": 20.0, "label": "dwell 20 s (plate settles)"},
    {"n": 10, "to": "dropoff", "grip": "closed", "label": "dropoff (do not release)"},
    {"n": 11, "to": "waypoint", "grip": "closed", "label": "waypoint"},
    {"n": 12, "to": "waypoint", "grip": "open", "label": "release the ball"},
]


def transit_step_m(k, first_m=0.005):
    """k-th transit step length (k = 1, 2, ...): 5 mm, then growing quadratically (5 k^2 mm)."""
    return first_m * k * k


def latest_deck(run_dir: Path, reference):
    """Latest page deck estimate (T_quest_vantage) in the same headset reference, or None."""
    best = None
    for f in sorted((run_dir / "estimates").glob("*.json")):
        try:
            d = json.loads(f.read_text())
        except (OSError, ValueError):
            continue
        if d.get("format") != "labspace-vantage-estimate-v1" or d.get("reference") != reference:
            continue
        if best is None or d.get("revision", -1) >= best.get("revision", -1):
            best = d
    return best


def load_dock(run_dir: Path):
    d = json.loads((run_dir / "dock-display.json").read_text())
    pts = d.get("transfer_points_vantage_m")
    if not pts:
        raise ValueError("dock-display.json has no transfer points (page server predates them)")
    return d, {k: np.asarray(v, float) for k, v in pts.items()}


def grip_point_tool(model):
    """Ball/grip point in the TOOL frame, fixed to the gripper: the declared grip point through the
    NOMINAL hand mount. A fitted hand-mount correction moves the hand, never the gripper."""
    if "grip_point_tool_m" in model:
        return np.asarray(model["grip_point_tool_m"], float)
    T = generate.transform(model.get("T_tool_hand_nominal", model["T_tool_hand"]))
    return (T @ [*model["grip_point_arm_mount_cad_m"], 1.0])[:3]


def ball_for_command(cmd, model):
    q = generate.inverse(list(cmd), model["firmware_ik"])
    F = generate.forward(q, model["physical_fk"])
    return F[:3, :3] @ grip_point_tool(model) + F[:3, 3]


def command_for_ball(target, model, iterations=40, tol_m=1e-6):
    """Plain XYZ command whose predicted ball lands on target (arm frame). Raises if unreachable."""
    target = np.asarray(target, float)
    cmd = target.copy()
    for _ in range(iterations):
        err = target - ball_for_command(cmd, model)
        cmd = cmd + err
        if np.linalg.norm(err) < tol_m:
            return cmd
    raise ValueError("No command reaches this ball target (did not converge)")


def targets_in_arm(points_vantage, T_quest_vantage, T_quest_arm):
    M = np.linalg.inv(np.asarray(T_quest_arm, float)) @ np.asarray(T_quest_vantage, float)
    return {k: (M @ [*v, 1.0])[:3] for k, v in points_vantage.items()}


def next_step(commands, skipped):
    """Index into STEPS of the next dock step, given sequence commands sent and steps skipped."""
    done = {c["sequence"]["step"] for c in commands if (c.get("sequence") or {}).get("step") is not None}
    done |= set(skipped)
    for i, s in enumerate(STEPS):
        if s["n"] not in done:
            return i
    return None
