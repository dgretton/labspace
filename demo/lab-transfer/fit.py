"""Offline interpretation of new WebXR point journals; never sends commands."""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

import numpy as np


def digest(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def read_journal(path):
    value = json.loads(Path(path).read_text())
    if value.get("format") != "labspace-browser-journal-v1":
        raise ValueError("Expected browser journal, preserving all raw packets")
    rows = []
    for seq, packet in enumerate(value["packets"]):
        raw = packet["raw"]
        obj = json.loads(raw)
        if (
            obj["seq"] != seq
            or obj["session"] != value["session"]["session"]
            or obj["owner"] != value["owner"]
        ):
            raise ValueError("Journal packet identity conflict")
        ack = packet.get("ack")
        if ack and ack["sha256"] != hashlib.sha256(raw.encode()).hexdigest():
            raise ValueError("Receipt hash mismatch")
        rows.extend(obj["records"])
    rows.extend(value.get("pending", []))
    # Local journal evidence does not assert retrospective hub delivery.
    return value, rows


def rotation(q):
    q = np.asarray(q, dtype=float)
    if q.shape != (4,) or not np.isfinite(q).all() or abs(np.linalg.norm(q) - 1) > 0.01:
        raise ValueError("Invalid quaternion")
    x, y, z, w = q / np.linalg.norm(q)
    return np.array(
        [
            [1 - 2 * (y * y + z * z), 2 * (x * y - z * w), 2 * (x * z + y * w)],
            [2 * (x * y + z * w), 1 - 2 * (x * x + z * z), 2 * (y * z - x * w)],
            [2 * (x * z - y * w), 2 * (y * z + x * w), 1 - 2 * (x * x + y * y)],
        ]
    )


def xyz(v):
    a = np.asarray(v, dtype=float)
    if a.shape != (3,) or not np.isfinite(a).all():
        raise ValueError("Invalid position")
    return a


def pivot_samples(journal, rows):
    if journal.get("stopReason") != "Pivot complete" or not any(
        e["type"] == "pivot-complete" for e in journal["events"]
    ):
        raise ValueError("Pivot sweep must complete without interruption")
    rows = [r for r in rows if r["kind"] == "pivot"]
    if len(rows) < 100:
        raise ValueError("Insufficient pivot samples")
    contexts = {
        (
            r["session"],
            json.dumps(r["reference"], sort_keys=True),
            r["source"]["runtime_id"],
            r["source"]["handedness"],
            tuple(r["source"]["profiles"]),
        )
        for r in rows
    }
    if len(contexts) != 1 or rows[0]["source"]["handedness"] != "left":
        raise ValueError("Pivot requires one left-controller source and reference")
    times = np.array([r["clocks"]["callback_timestamp_ms"] for r in rows], dtype=float)
    if (
        not np.isfinite(times).all()
        or np.any(np.diff(times) <= 0)
        or times[-1] - times[0] < 40000
    ):
        raise ValueError("Invalid/short pivot sweep")
    for r in rows:
        if r["visibility"] != "visible" or r["raw"]["grip"].get("emulated_position"):
            raise ValueError("Unusable pivot pose")
    # At most 5 Hz in the fit; this does not establish statistical independence.
    keep = [0]
    for i in range(1, len(rows)):
        if times[i] - times[keep[-1]] >= 200:
            keep.append(i)
    rows = [rows[i] for i in keep]
    rotations = np.array([rotation(r["raw"]["grip"]["quaternion_xyzw"]) for r in rows])
    positions = np.array([xyz(r["raw"]["grip"]["position_m"]) for r in rows])
    return rotations, positions, rows[0]["source"]["profiles"]


def solve_pivot(rotations, positions):
    a = np.concatenate(
        [rotations, -np.broadcast_to(np.eye(3), rotations.shape)], axis=2
    ).reshape(-1, 6)
    result, _, rank, singular = np.linalg.lstsq(a, -positions.reshape(-1), rcond=None)
    if rank != 6 or singular[0] / singular[-1] > 50:
        raise ValueError("Pivot rotations do not constrain the offset adequately")
    tip, centre = result[:3], result[3:]
    residuals = rotations @ tip + positions - centre
    return tip, float(np.sqrt(np.mean(np.sum(residuals**2, axis=1))))


def pivot(first, second, max_rms_mm=2.0):
    if digest(first) == digest(second):
        raise ValueError("Use an independent reseated validation sweep")
    j1, r1 = read_journal(first)
    j2, r2 = read_journal(second)
    if j1["session"]["session"] == j2["session"]["session"]:
        raise ValueError("Validation needs a separate fresh session")
    a, b, profiles = pivot_samples(j1, r1)
    c, d, other = pivot_samples(j2, r2)
    if profiles != other:
        raise ValueError("Controller profile mismatch")
    tip, rms = solve_pivot(a, b)
    check, check_rms = solve_pivot(c, d)
    fixed = c @ tip + d
    validation_rms = float(
        np.sqrt(np.mean(np.sum((fixed - fixed.mean(axis=0)) ** 2, axis=1)))
    )
    half = len(a) // 2
    split = float(
        np.linalg.norm(
            solve_pivot(a[:half], b[:half])[0] - solve_pivot(a[half:], b[half:])[0]
        )
    )
    delta = float(np.linalg.norm(tip - check))
    passed = (
        max(rms, check_rms, validation_rms) * 1000 <= max_rms_mm
        and max(split, delta) * 1000 <= 2 * max_rms_mm
    )
    revision = hashlib.sha256(
        (digest(first) + digest(second) + str(max_rms_mm)).encode()
    ).hexdigest()
    return {
        "format": "labspace-webxr-tip-v1",
        "revision": revision,
        "status": "repeatability_checked" if passed else "needs_review",
        "pose_source": "webxr-grip",
        "handedness": "left",
        "profiles": profiles,
        "tip_in_grip_m": tip.tolist(),
        "source_sha256": [digest(first), digest(second)],
        "screening_rms_limit_mm": max_rms_mm,
        "fit_rms_mm": rms * 1000,
        "validation_rms_mm": validation_rms * 1000,
        "independent_fit_rms_mm": check_rms * 1000,
        "independent_offset_difference_mm": delta * 1000,
        "split_half_difference_mm": split * 1000,
        "uncertainty": "unavailable",
        "covariance": None,
        "note": "Same physical controller/mount must be declared by the operator. Profile matching does not establish identity. Repeatability screen, not absolute accuracy. Ball-centre calibration is not surface-contact compensation.",
    }


def rigid(local, observed):
    local, observed = np.asarray(local), np.asarray(observed)
    if (
        local.shape != observed.shape
        or local.ndim != 2
        or local.shape[1] != 3
        or len(local) < 3
        or not np.isfinite(local).all()
        or not np.isfinite(observed).all()
    ):
        raise ValueError("Need finite paired points")
    a, b = local - local.mean(axis=0), observed - observed.mean(axis=0)
    if min(np.linalg.matrix_rank(a), np.linalg.matrix_rank(b)) < 2:
        raise ValueError("Points are collinear/collapsed")
    u, _, vt = np.linalg.svd(a.T @ b)
    fix = np.eye(3)
    fix[2, 2] = np.linalg.det(vt.T @ u.T)
    r = vt.T @ fix @ u.T
    t = observed.mean(axis=0) - r @ local.mean(axis=0)
    result = np.eye(4)
    result[:3, :3] = r
    result[:3, 3] = t
    return result


def nest(journal_path, geometry_path, tip_path=None):
    journal, records = read_journal(journal_path)
    g = json.loads(Path(geometry_path).read_text())
    if g.get("units") != "m" or not g.get("frame") or not g.get("revision"):
        raise ValueError("Declare geometry frame, revision and metre units")
    names = ["front-left", "front-right", "back-right", "back-left"]
    local = np.array([xyz(g["points"][n]) for n in names])
    selected = [
        [r for r in records if r.get("kind") == "point" and r.get("feature") == n]
        for n in names
    ]
    if any(len(r) != 1 for r in selected):
        raise ValueError(
            "Exactly one explicitly named observation per divot required; choose repeats explicitly"
        )
    rows = [r[0] for r in selected]
    if (
        len({json.dumps(r["reference"], sort_keys=True) for r in rows}) != 1
        or len({r["source"]["runtime_id"] for r in rows}) != 1
        or len({r["mode"] for r in rows}) != 1
    ):
        raise ValueError("Do not join references, modes or source replacements")
    tip = json.loads(Path(tip_path).read_text()) if tip_path else journal.get("tip")
    observed = []
    mode = rows[0]["mode"]
    for row in rows:
        if row["visibility"] != "visible":
            raise ValueError("Hidden observation")
        if mode == "finger":
            joints = row["raw"]["joints"]
            matches = [j for j in joints if j["name"] == "index-finger-tip"]
            if len(matches) != 1:
                raise ValueError("Missing/ambiguous index tip")
            observed.append(xyz(matches[0]["position_m"]))
        elif mode == "stylus":
            if (
                not tip
                or tip.get("format") != "labspace-webxr-tip-v1"
                or tip.get("status") != "repeatability_checked"
                or tip.get("pose_source") != "webxr-grip"
                or tip.get("handedness") != row["source"]["handedness"]
                or tip.get("profiles") != row["source"]["profiles"]
            ):
                raise ValueError(
                    "Matching WebXR grip calibration required; no OVR/Unity offset reuse"
                )
            p = row["raw"]["grip"]
            if p.get("emulated_position"):
                raise ValueError("Emulated grip")
            observed.append(
                rotation(p["quaternion_xyzw"]) @ xyz(tip["tip_in_grip_m"])
                + xyz(p["position_m"])
            )
        else:
            raise ValueError("Unknown source mode")
    observed = np.array(observed)
    # Three declared points define the provisional pose; fourth is not used to fit it.
    transform = rigid(local[:3], observed[:3])
    predicted = local @ transform[:3, :3].T + transform[:3, 3]
    return {
        "format": "labspace-nest-interpretation-v1",
        "source": g["frame"],
        "target": rows[0]["reference"],
        "acquisition_interval_ms": [
            rows[0]["clocks"]["callback_timestamp_ms"],
            rows[-1]["clocks"]["callback_timestamp_ms"],
        ],
        "T_quest_datum": transform.tolist(),
        "fit_features": names[:3],
        "check_feature": names[3],
        "residuals_m": (predicted - observed).tolist(),
        "fourth_point_error_m": float(np.linalg.norm(predicted[3] - observed[3])),
        "geometry_sha256": digest(geometry_path),
        "journal_sha256": digest(journal_path),
        "tip_calibration_sha256": digest(tip_path)
        if tip_path
        else journal.get("tipHash"),
        "geometry_revision": g["revision"],
        "use": "coarse-visual-only" if mode == "finger" else "provisional-stylus",
        "accepted_for_motion": False,
        "uncertainty": "unavailable",
        "covariance": None,
        "note": "First three points fit, fourth withheld as a check. Shared tracking/calibration errors remain. Transform locates the declared datum frame; a nest relation exists only if supplied by geometry. Plane samples retained but not fitted here.",
    }


def main():
    p = argparse.ArgumentParser(description=__doc__)
    sub = p.add_subparsers(dest="action", required=True)
    q = sub.add_parser("pivot")
    q.add_argument("first")
    q.add_argument("second")
    q.add_argument("--max-rms-mm", type=float, default=2.0)
    q.add_argument("--output", required=True)
    q = sub.add_parser("nest")
    q.add_argument("journal")
    q.add_argument("geometry")
    q.add_argument("--tip")
    q.add_argument("--output", required=True)
    args = p.parse_args()
    if args.action == "pivot":
        if not np.isfinite(args.max_rms_mm) or args.max_rms_mm <= 0:
            raise ValueError("Positive screening threshold required")
        value = pivot(args.first, args.second, args.max_rms_mm)
    else:
        value = nest(args.journal, args.geometry, args.tip)
    with open(args.output, "x") as f:
        json.dump(value, f, indent=2, allow_nan=False)
        f.write("\n")
    print(
        json.dumps(
            {"output": args.output, "status": value.get("status", value.get("use"))}
        )
    )
    if value.get("status") == "needs_review":
        raise SystemExit(2)


if __name__ == "__main__":
    main()
