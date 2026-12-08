"""Offline interpretation of new WebXR point journals; never sends commands."""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

import numpy as np


def digest(p):
    path = Path(p)
    if path.is_file():
        return hashlib.sha256(path.read_bytes()).hexdigest()
    files = [
        path / name
        for name in [
            "session.json",
            "start.json",
            "stop.json",
            "tip-calibration.json",
            "bridge-plan.json",
        ]
        if (path / name).is_file()
    ]
    files += list((path / "packets").glob("*.json")) + list(
        (path / "events").glob("*.json")
    )
    manifest = [
        [str(f.relative_to(path)), hashlib.sha256(f.read_bytes()).hexdigest()]
        for f in sorted(files)
    ]
    return hashlib.sha256(
        json.dumps(
            {"protocol_file_manifest_v1": manifest}, separators=(",", ":")
        ).encode()
    ).hexdigest()


def read_journal(path):
    path = Path(path)
    if path.is_dir():
        session = json.loads((path / "session.json").read_text())
        start = json.loads((path / "start.json").read_text())
        if session["session"] != start["session"]:
            raise ValueError("Server session/start conflict")
        streams = {}
        for name in ["packets", "events"]:
            items = []
            for f in sorted((path / name).glob("[0-9]*.json")):
                # Receipt names are excluded below by an exact numerical stem.
                if not f.stem.isdigit():
                    continue
                raw = f.read_bytes().decode("utf-8")
                obj = json.loads(raw)
                receipt = json.loads(f.with_name(f.stem + ".receipt.json").read_text())
                index = len(items)
                if (
                    int(f.stem) != index
                    or obj.get("seq") != index
                    or obj.get("session") != session["session"]
                    or obj.get("owner") != start["owner"]
                    or receipt.get("session") != session["session"]
                    or receipt.get("owner") != start["owner"]
                    or receipt.get("seq") != index
                    or receipt.get("sha256") != hashlib.sha256(raw.encode()).hexdigest()
                ):
                    raise ValueError("Server stream receipt or identity conflict")
                items.append({"raw": raw, "ack": receipt})
            streams[name] = items
        events = [json.loads(item["raw"])["event"] for item in streams["events"]]
        finals = [event for event in events if event["type"] == "final-state"]
        if (
            not finals
            or finals[-1].get("failure")
            or finals[-1].get("pending_records") != 0
            or finals[-1].get("packets") != len(streams["packets"])
            or finals[-1].get("acknowledged") != len(streams["packets"])
        ):
            raise ValueError(
                "Server directory lacks a complete final-state; use retained browser journal"
            )
        stop = (
            json.loads((path / "stop.json").read_text())
            if (path / "stop.json").exists()
            else {}
        )
        configuration = start.get("configuration") or {}
        value = {
            "format": "labspace-browser-journal-v1",
            "session": session,
            "owner": start["owner"],
            "packets": streams["packets"],
            "pending": [],
            "events": events,
            "tip": configuration.get("tip"),
            "tipHash": configuration.get("tip_sha256"),
            "stopReason": finals[-1]["stopReason"] if finals else stop.get("reason"),
            "server_final_state": finals[-1] if finals else None,
            "startReceipt": start,
        }
    else:
        value = json.loads(path.read_text())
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
    if any(
        r.get("kind")
        not in {"pivot", "point", "selection", "hand_fiducial", "hand", "dock", "event"}
        for r in rows
    ):
        raise ValueError("Unknown acquisition record kind")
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
    if any(e["type"] == "pivot-interrupted" for e in journal["events"]):
        raise ValueError("Pivot sweep was interrupted; use a fresh complete sweep")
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


DIVOTS = ["front-left", "front-right", "back-right", "back-left"]


def active_points(records):
    """Apply explicit append-only discard decisions; never rewrite acquired rows."""
    identified = {}
    active = []
    for row in records:
        if row.get("kind") == "point":
            key = row.get("id")
            if key:
                if key in identified:
                    raise ValueError("Duplicate point identity")
                identified[key] = row
            active.append(row)
        elif row.get("kind") == "selection":
            target = identified.get(row.get("target_id"))
            if (
                row.get("action") != "discard-point"
                or target is None
                or not any(r is target for r in active)
                or row.get("feature") != target.get("feature")
                or row.get("session") != target.get("session")
                or row.get("reference") != target.get("reference")
            ):
                raise ValueError("Invalid or incompatible point discard decision")
            active = [r for r in active if r is not target]
    return active


def point_observations(
    journal, records, tip_path=None, use_plane=False, *, accept_needs_review_tip=False
):
    records = active_points(records)
    selected = [
        [r for r in records if r.get("kind") == "point" and r.get("feature") == n]
        for n in DIVOTS
    ]
    if any(len(r) != 1 for r in selected):
        raise ValueError(
            "Exactly one explicitly named observation per divot required; choose repeats explicitly"
        )
    rows = [r[0] for r in selected]
    if use_plane:
        plane_rows = [
            r
            for r in records
            if r.get("kind") == "point" and r.get("feature", "").startswith("plane-")
        ]
        if len(plane_rows) < 3 or len({r["feature"] for r in plane_rows}) != len(
            plane_rows
        ):
            raise ValueError("Select at least three uniquely named plane samples")
        rows += plane_rows
    if (
        len({json.dumps(r["reference"], sort_keys=True) for r in rows}) != 1
        or len(
            {
                (
                    r["source"]["runtime_id"],
                    r["source"].get("handedness"),
                    tuple(r["source"].get("profiles", [])),
                )
                for r in rows
            }
        )
        != 1
        or len({r["mode"] for r in rows}) != 1
        or any(
            r.get("session", journal["session"]["session"])
            != journal["session"]["session"]
            for r in rows
        )
    ):
        raise ValueError("Do not join references, modes or source replacements")
    times = np.array([r["clocks"]["callback_timestamp_ms"] for r in rows], dtype=float)
    if not np.isfinite(times).all():
        raise ValueError("Invalid acquisition times")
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
            if matches[0].get("emulated_position"):
                raise ValueError("Emulated index tip")
            observed.append(xyz(matches[0]["position_m"]))
        elif mode == "stylus":
            if (
                not tip
                or tip.get("format") != "labspace-webxr-tip-v1"
                or tip.get("status")
                not in (
                    ("repeatability_checked", "needs_review")
                    if accept_needs_review_tip
                    else ("repeatability_checked",)
                )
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
    return rows, np.array(observed)


def tip_decision(journal, rows, tip_path, accepted):
    if not accepted:
        return None
    tip = json.loads(Path(tip_path).read_text()) if tip_path else journal.get("tip")
    if rows[0]["mode"] != "stylus" or not tip:
        raise ValueError("Tip override requires a selected stylus calibration")
    return {
        "requested": True,
        "accepted_needs_review_tip": tip["status"] == "needs_review",
        "original_status": tip["status"],
        "calibration_revision": tip.get("revision"),
        "calibration_sha256": digest(tip_path) if tip_path else journal.get("tipHash"),
        "source": str(tip_path) if tip_path else "journal Start calibration",
        "by": "explicit operator/caller override",
        "note": "Status and source remain unchanged; this is not a repeatability pass or motion acceptance.",
    }


def nest(journal_path, geometry_path, tip_path=None, *, accept_needs_review_tip=False):
    journal, records = read_journal(journal_path)
    g = json.loads(Path(geometry_path).read_text())
    if g.get("units") != "m" or not g.get("frame") or not g.get("revision"):
        raise ValueError("Declare geometry frame, revision and metre units")
    names = DIVOTS
    local = np.array([xyz(g["points"][n]) for n in names])
    rows, observed = point_observations(
        journal, records, tip_path, accept_needs_review_tip=accept_needs_review_tip
    )
    # Three declared points define the provisional pose; fourth is not used to fit it.
    transform = rigid(local[:3], observed[:3])
    predicted = local @ transform[:3, :3].T + transform[:3, 3]
    return {
        "format": "labspace-nest-interpretation-v1",
        "source": g["frame"],
        "target": rows[0]["reference"],
        "acquisition_interval_ms": [
            min(r["clocks"]["callback_timestamp_ms"] for r in rows),
            max(r["clocks"]["callback_timestamp_ms"] for r in rows),
        ],
        "T_quest_datum": transform.tolist(),
        "fit_features": names[:3],
        "check_feature": names[3],
        "residuals_m": (predicted - observed).tolist(),
        "fourth_point_error_m": float(np.linalg.norm(predicted[3] - observed[3])),
        "geometry_sha256": digest(geometry_path),
        "journal_sha256": digest(journal_path),
        "input_source": "server-protocol-manifest; received records only"
        if Path(journal_path).is_dir()
        else "browser-journal-bytes",
        "tracking_interruptions": [
            e
            for e in journal.get("events", [])
            if e.get("type")
            in ("tracking-interruption-begin", "tracking-interruption-end")
        ],
        "tip_override": tip_decision(journal, rows, tip_path, accept_needs_review_tip),
        "tip_calibration_sha256": digest(tip_path)
        if tip_path
        else journal.get("tipHash"),
        "geometry_revision": g["revision"],
        "selected_point_ids": [r.get("id") for r in rows],
        "selection_decision_ids": [
            r.get("id") for r in records if r.get("kind") == "selection"
        ],
        "use": "coarse-visual-only"
        if rows[0]["mode"] == "finger"
        else "provisional-stylus",
        "accepted_for_motion": False,
        "uncertainty": "unavailable",
        "covariance": None,
        "note": "First three points fit, fourth withheld as a check. Shared tracking/calibration errors remain. Transform locates the declared datum frame; a nest relation exists only if supplied by geometry. Plane samples retained but not fitted here.",
    }


def plane_normal(points):
    centred = points - points.mean(axis=0)
    _, singular, vt = np.linalg.svd(centred, full_matrices=False)
    # Relative numerical degeneracy only, not a measured-noise/accuracy threshold.
    if (
        singular[0] == 0
        or min(singular[1], singular[1] - singular[2]) <= singular[0] * 1e-10
    ):
        raise ValueError("Plane normal is degenerate or ambiguous")
    return vt[-1]


def measured_center(
    journal_path,
    tip_path=None,
    use_plane=False,
    seating_height_m=0.0,
    nest_offset_m=(0.0, 0.0, 0.0),
    *,
    accept_needs_review_tip=False,
):
    journal, records = read_journal(journal_path)
    rows, observed = point_observations(
        journal,
        records,
        tip_path,
        use_plane,
        accept_needs_review_tip=accept_needs_review_tip,
    )
    points = observed[:4]
    centre = points.mean(axis=0)
    right = ((points[1] - points[0]) + (points[2] - points[3])) / 2
    back = ((points[3] - points[0]) + (points[2] - points[1])) / 2
    cross = np.cross(right, back)
    scale = max(np.linalg.norm(right), np.linalg.norm(back))
    if scale == 0 or np.linalg.norm(cross) <= scale**2 * 1e-10:
        raise ValueError("Divot axes are collapsed or collinear")
    cross /= np.linalg.norm(cross)
    normal_points = observed[4:] if use_plane else points
    normal = plane_normal(normal_points)
    if abs(np.dot(normal, cross)) <= 1e-10:
        raise ValueError("Plane cannot orient the labelled divot axes")
    if np.dot(normal, cross) < 0:
        normal = -normal
    right = right - normal * np.dot(right, normal)
    if np.linalg.norm(right) <= scale * 1e-10:
        raise ValueError("Front edges do not define an in-plane axis")
    right /= np.linalg.norm(right)
    back_axis = np.cross(normal, right)
    # Reject crossed/nonconvex cycles; label direction, not headset world-up, sets the sign.
    edges = np.roll(points, -1, axis=0) - points
    turns = [np.dot(np.cross(edges[i], edges[(i + 1) % 4]), normal) for i in range(4)]
    directions = [right, back_axis, -right, -back_axis]
    if min(turns) <= scale**2 * 1e-10 or any(
        np.dot(e, d) <= scale * 1e-10 for e, d in zip(edges, directions)
    ):
        raise ValueError("Divot labels do not form a consistent convex rectangle cycle")
    r = np.column_stack([right, back_axis, normal])
    transform = np.eye(4)
    transform[:3, :3] = r
    transform[:3, 3] = centre
    if not np.isfinite(seating_height_m):
        raise ValueError("Finite seating height required")
    offset = xyz(nest_offset_m)
    adjusted = transform.copy()
    adjusted[:3, 3] += r @ (offset - np.array([0.0, 0.0, seating_height_m]))
    lengths = np.linalg.norm(edges, axis=1)
    distances = (points - centre) @ normal
    own_normal = plane_normal(points)
    own_distances = (points - centre) @ own_normal
    plane_distances = (normal_points - normal_points.mean(axis=0)) @ normal
    return {
        "format": "labspace-measured-centre-v1",
        "method": "four-point-centroid-and-labelled-axes",
        "source": "measured-divot-centre",
        "target": rows[0]["reference"],
        "session": journal["session"]["session"],
        "units": "m",
        "axes": {
            "x": "left to right, projected mean front/back edge",
            "y": "toward back, orthogonal to x",
            "z": "x cross y; signed by labels",
        },
        "acquisition_interval_ms": [
            min(row["clocks"]["callback_timestamp_ms"] for row in rows),
            max(row["clocks"]["callback_timestamp_ms"] for row in rows),
        ],
        "features": [row["feature"] for row in rows],
        "selected_point_ids": [r.get("id") for r in rows],
        "selection_decision_ids": [
            r.get("id") for r in records if r.get("kind") == "selection"
        ],
        "observed_divots_m": dict(zip(DIVOTS, points.tolist())),
        "T_quest_datum": transform.tolist(),
        "T_quest_nest_assumed": adjusted.tolist(),
        "declared_offsets": {
            "seating_height_m": float(seating_height_m),
            "nest_offset_in_datum_m": offset.tolist(),
            "status": "operator assumptions; default zero is not measured",
            "formula": "nest = centroid + R @ (nest_offset - [0,0,seating_height])",
        },
        "normal_source": "explicit-plane-samples" if use_plane else "four-divots",
        "checks": {
            "edge_lengths_m": dict(
                zip(["front", "right", "back", "left"], lengths.tolist())
            ),
            "diagonals_m": [
                float(np.linalg.norm(points[2] - points[0])),
                float(np.linalg.norm(points[3] - points[1])),
            ],
            "opposite_edge_length_difference_m": [
                float(lengths[0] - lengths[2]),
                float(lengths[1] - lengths[3]),
            ],
            "corner_angles_deg": [
                float(
                    np.degrees(
                        np.arccos(
                            np.clip(
                                np.dot(-edges[i - 1], edges[i])
                                / (lengths[i - 1] * lengths[i]),
                                -1,
                                1,
                            )
                        )
                    )
                )
                for i in range(4)
            ],
            "divot_best_plane_rms_m": float(np.sqrt(np.mean(own_distances**2))),
            "divot_distances_to_centroid_plane_m": distances.tolist(),
            "divot_max_distance_to_centroid_plane_m": float(np.max(np.abs(distances))),
            "normal_fit_rms_m": float(np.sqrt(np.mean(plane_distances**2))),
            "normal_vs_divot_normal_deg": float(
                np.degrees(np.arccos(np.clip(abs(np.dot(own_normal, normal)), 0, 1)))
            ),
        },
        "journal_sha256": digest(journal_path),
        "input_source": "server-protocol-manifest; received records only"
        if Path(journal_path).is_dir()
        else "browser-journal-bytes",
        "tracking_interruptions": [
            e
            for e in journal.get("events", [])
            if e.get("type")
            in ("tracking-interruption-begin", "tracking-interruption-end")
        ],
        "tip_override": tip_decision(journal, rows, tip_path, accept_needs_review_tip),
        "tip_calibration_sha256": digest(tip_path)
        if tip_path
        else journal.get("tipHash"),
        "implementation_sha256": digest(__file__),
        "use": "coarse-visual-only"
        if rows[0]["mode"] == "finger"
        else "provisional-stylus",
        "accepted_for_motion": False,
        "uncertainty": "unavailable",
        "covariance": None,
        "note": "All four points define the centre; no withheld independent check. Diagnostics describe measured shape, not accuracy. Plane samples change orientation only, not the centroid. Labelled x/y alignment and the nest offsets are assumptions. Shared finger/tip/tracking errors remain. Local journal use does not imply hub delivery.",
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
    q.add_argument(
        "geometry",
        nargs="?",
        help="Optional known-coordinate geometry; omit to use measured centroid/axes",
    )
    q.add_argument("--tip")
    q.add_argument(
        "--accept-needs-review-tip",
        action="store_true",
        help="Explicitly accept the selected needs_review WebXR tip; record the decision without changing its status",
    )
    q.add_argument(
        "--plane",
        action="store_true",
        help="Use same-journal plane samples for the normal (measured-centre mode only)",
    )
    q.add_argument("--seating-height-m", type=float, default=None)
    q.add_argument("--nest-offset-m", type=float, nargs=3, default=None)
    q.add_argument("--output", required=True)
    args = p.parse_args()
    if args.action == "pivot":
        if not np.isfinite(args.max_rms_mm) or args.max_rms_mm <= 0:
            raise ValueError("Positive screening threshold required")
        value = pivot(args.first, args.second, args.max_rms_mm)
    elif args.geometry:
        if (
            args.plane
            or args.seating_height_m is not None
            or args.nest_offset_m is not None
        ):
            p.error("Plane/offset options apply only when geometry is omitted")
        value = nest(
            args.journal,
            args.geometry,
            args.tip,
            accept_needs_review_tip=args.accept_needs_review_tip,
        )
    else:
        value = measured_center(
            args.journal,
            args.tip,
            args.plane,
            args.seating_height_m if args.seating_height_m is not None else 0.0,
            args.nest_offset_m if args.nest_offset_m is not None else (0.0, 0.0, 0.0),
            accept_needs_review_tip=args.accept_needs_review_tip,
        )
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
