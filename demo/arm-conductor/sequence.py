"""Explicit, conditional dock proposals; no device IO or physical clearance claim."""

from __future__ import annotations

import copy
import hashlib
import json
from pathlib import Path

import generate
import numpy as np
from scipy.spatial.transform import Rotation

from lab_geometry.dock import declared_dock

MAX_BYTES = 2 * 1024 * 1024
MAX_ARCHIVE_BYTES = 64 * 1024 * 1024
TARGETS = {
    "pickup",
    "waypoint",
    "dropoff",
    "plate_lift",
    "approach_far",
    "approach_near",
}
SCOPE_KEYS = (
    "session",
    "reference",
    "context_revision",
    "resource_sha256",
    "dock_sha256",
)
STEPS = [
    {"n": 1, "to": "pickup", "grip": "open", "label": "pickup, gripper open"},
    {"n": 2, "to": "pickup", "grip": "closed", "label": "close gripper at pickup"},
    {"n": 3, "to": "waypoint", "grip": "closed", "label": "waypoint"},
    {
        "n": 4,
        "to": "dropoff",
        "grip": "closed",
        "label": "dropoff, hold gripper closed",
    },
    {"n": 5, "to": "plate_lift", "grip": "closed", "label": "plate lift"},
    {"n": 6, "undefined": True, "label": "excursion is undefined; no connecting move"},
    {"n": 7, "to": "approach_far", "grip": "closed", "label": "approach start"},
    {"n": 8, "to": "approach_near", "grip": "closed", "label": "above dropoff"},
    {
        "n": 9,
        "to": "approach_near",
        "grip": "closed",
        "dwell": True,
        "label": "acknowledge elapsed dwell",
    },
    {"n": 10, "to": "dropoff", "grip": "closed", "label": "dropoff, do not release"},
    {"n": 11, "to": "waypoint", "grip": "closed", "label": "waypoint"},
    {"n": 12, "to": "waypoint", "grip": "open", "label": "release gripper at waypoint"},
]


def digest(value):
    return hashlib.sha256(
        json.dumps(
            value, sort_keys=True, separators=(",", ":"), allow_nan=False
        ).encode()
    ).hexdigest()


def read(path):
    with Path(path).open("rb") as source:
        raw = source.read(MAX_BYTES + 1)
    if len(raw) > MAX_BYTES:
        raise ValueError("Sequence source exceeds 2 MiB")
    value = json.loads(raw)
    if not isinstance(value, dict):
        raise TypeError("Sequence source must be an object")
    return value, hashlib.sha256(raw).hexdigest(), len(raw)


def archive(path, count):
    files = sorted(Path(path).glob("*.json"))
    if len(files) > count:
        raise ValueError("Sequence source archive count exceeded")
    rows, size = [], 0
    for file in files:
        value, sha, n = read(file)
        size += n
        if size > MAX_ARCHIVE_BYTES:
            raise ValueError("Sequence source archive exceeds 64 MiB")
        rows.append((file.name, value, sha))
    return rows


def vector(value):
    if not isinstance(value, (list, tuple, np.ndarray)) or any(
        isinstance(x, (bool, np.bool_)) for x in value
    ):
        raise ValueError("Finite three-vector required")
    a = np.asarray(value)
    if a.shape != (3,) or a.dtype.kind not in "fiu" or not np.isfinite(a).all():
        raise ValueError("Finite three-vector required")
    return a.astype(float)


def transform(value):
    return generate.transform(value)


def load_mount_correction(model, path):
    correction, sha, _ = read(path)
    if set(correction) != {"mount_rotvec", "mount_offset_m"}:
        raise ValueError("Complete mount_rotvec/mount_offset_m declaration required")
    R = Rotation.from_rotvec(vector(correction["mount_rotvec"])).as_matrix()
    offset = vector(correction["mount_offset_m"])
    M = np.eye(4)
    M[:3, :3], M[:3, 3] = R, offset
    result = copy.deepcopy(model)
    nominal = transform(model["T_tool_hand"])
    result["grip_point_tool_m"] = grip_point_tool(model).tolist()
    result["T_tool_hand_nominal"] = nominal.tolist()
    result["T_tool_hand"] = transform(nominal @ M).tolist()
    result["mount_correction"] = {
        "sha256": sha,
        "composition": "T_tool_hand_nominal @ M; M translation in hand-template coordinates",
        "status": "explicit provisional model assumption; not physical calibration",
    }
    return result


def load_sources(run_dir, arm):
    """Read current context and selection-bound archive; never choose by solver revision."""
    run_dir = Path(run_dir)
    if (run_dir / "stop.json").exists():
        raise ValueError("Acquisition run is closed")
    session, session_sha, _ = read(run_dir / "session.json")
    _, config_sha, _ = read(run_dir / "resource-config.json")
    dock, dock_sha, _ = read(run_dir / "dock-display.json")
    contexts = archive(run_dir / "contexts", 128)
    if not contexts:
        raise ValueError("No active acquisition context")
    for index, (name, entry, _) in enumerate(contexts):
        if (
            name != f"{index:06d}.json"
            or type(entry.get("context_revision")) is not int
            or entry["context_revision"] != index + 1
        ):
            raise ValueError("Incomplete context history")
    _, context, context_sha = contexts[-1]
    ref = context["configuration"]["reference"]
    sid = session["session"]
    if (
        not isinstance(sid, str)
        or not sid
        or not isinstance(ref.get("id"), str)
        or not ref["id"]
        or type(ref.get("generation")) is not int
        or ref["generation"] < 0
        or ref.get("type") != "local-floor"
    ):
        raise ValueError("Invalid acquisition reference")
    if (
        context.get("session") != sid
        or arm.get("session") != sid
        or arm.get("reference") != ref
        or arm.get("context") != [sid, ref["id"], ref["generation"], ref["type"]]
        or context["configuration"].get("resource_sha256") != config_sha
    ):
        raise ValueError("Arm/deck/session/reference/resource binding mismatch")
    expected = declared_dock(
        carrier_position=dock["carrier_position"],
        nest=dock["nest"],
        seat_offset_m=dock["seat_offset_vantage_m"],
        config=run_dir / "resource-config.json",
    )
    if dock != expected:
        raise ValueError("Dock declaration or transformed targets changed")
    if set(dock["transfer_points_vantage_m"]) != TARGETS:
        raise ValueError("Complete dock targets required")
    actions = archive(run_dir / "context-actions", 2048)
    seen = set()
    for index, (name, action, _) in enumerate(actions):
        op = action.get("operation_id")
        if (
            name != f"{index:06d}.json"
            or not isinstance(op, str)
            or not op
            or op in seen
            or action.get("session") != sid
            or type(action.get("context_revision")) is not int
            or not 1 <= action["context_revision"] <= context["context_revision"]
        ):
            raise ValueError("Invalid context action history")
        seen.add(op)
    current_actions = [
        a["operation_id"]
        for _, a, _ in actions
        if a["context_revision"] == context["context_revision"]
    ]
    candidates = []
    for name, deck, sha in archive(run_dir / "estimates", 1024):
        if deck.get("session") != sid or deck.get("reference") != ref:
            continue
        rev = deck.get("input_revision")
        if type(rev) is not int or rev < 0 or name != f"{rev:06d}.json":
            raise ValueError("Invalid deck input revision")
        candidates.append((rev, deck, sha))
    if not candidates:
        raise ValueError("No deck estimate in the exact active acquisition reference")
    _, deck, deck_sha = max(candidates, key=lambda x: x[0])
    if (
        deck.get("format") != "labspace-vantage-estimate-v1"
        or deck.get("resource_sha256") != config_sha
        or deck.get("context_revision") != context["context_revision"]
        or deck.get("context_action_ids") != current_actions
    ):
        raise ValueError("Deck estimate predates current context/selection or resource")
    transform(deck["T_quest_vantage"])
    transform(arm["T_target_source"])
    binding = {
        "session": sid,
        "reference": ref,
        "context_revision": context["context_revision"],
        "session_sha256": session_sha,
        "context_sha256": context_sha,
        "dock_sha256": dock_sha,
        "deck_sha256": deck_sha,
        "resource_sha256": config_sha,
        "context_actions_sha256": digest(actions),
        "arm_sha256": digest(arm),
    }
    return dock, deck, binding


def transit_step_m(k, first_m=0.005):
    if type(k) is not int or not 1 <= k <= 8:
        raise ValueError("Transit is limited to eight explicit waypoints")
    return first_m * k * k


def grip_point_tool(model):
    if "grip_point_tool_m" in model:
        return vector(model["grip_point_tool_m"])
    T = transform(model.get("T_tool_hand_nominal", model["T_tool_hand"]))
    return (T @ [*vector(model["grip_point_arm_mount_cad_m"]), 1.0])[:3]


def ball_for_command(cmd, model):
    q = generate.inverse(vector(cmd).tolist(), model["firmware_ik"])
    F = generate.forward(q, model["physical_fk"])
    return F[:3, :3] @ grip_point_tool(model) + F[:3, 3]


def command_for_ball(target, model, iterations=40, tol_m=1e-6):
    target = vector(target)
    cmd = target.copy()
    for _ in range(iterations):
        err = target - ball_for_command(cmd, model)
        if np.linalg.norm(err) < tol_m:
            return cmd
        cmd = cmd + err
    raise ValueError("No command reaches this ball target (did not converge)")


def targets_in_arm(points_vantage, T_quest_vantage, T_quest_arm):
    M = np.linalg.inv(transform(T_quest_arm)) @ transform(T_quest_vantage)
    return {k: (M @ [*vector(v), 1.0])[:3] for k, v in points_vantage.items()}


def next_step(commands, actions):
    done = {
        c["sequence"]["step"]
        for c in commands
        if c.get("send_ok") and (c.get("sequence") or {}).get("step") is not None
    }
    done |= {a["step"] for a in actions}
    return next((i for i, s in enumerate(STEPS) if s["n"] not in done), None)
