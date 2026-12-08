"""Export selected bridge clips in their same-session measured datum frame.

Keeps viewpoints/placements separate. No deck fit, calibrated template or motion.
"""

from __future__ import annotations

import argparse
import hashlib
import json
from itertools import pairwise
from pathlib import Path

import numpy as np
from bridge_plan import validate_plan
from fit import active_points, digest, measured_center, read_journal, rotation, xyz

JOINTS = (
    ["wrist"]
    + [
        f"thumb-{n}"
        for n in ["metacarpal", "phalanx-proximal", "phalanx-distal", "tip"]
    ]
    + [
        f"{f}-finger-{n}"
        for f in ["index", "middle", "ring", "pinky"]
        for n in [
            "metacarpal",
            "phalanx-proximal",
            "phalanx-intermediate",
            "phalanx-distal",
            "tip",
        ]
    ]
)


def events_for(journal):
    events = journal["events"]
    if "server_final_state" not in journal:
        packets = journal.get("eventPackets", [])
        if len(packets) != len(events):
            raise ValueError("Complete raw event stream required for bridge selection")
        for i, (packet, event) in enumerate(zip(packets, events)):
            raw = packet["raw"]
            obj = json.loads(raw)
            if (
                obj.get("seq") != i
                or obj.get("session") != journal["session"]["session"]
                or obj.get("owner") != journal["owner"]
                or obj.get("event") != event
            ):
                raise ValueError("Bridge event identity/content conflict")
            ack = packet.get("ack")
            if ack and (
                ack.get("sha256") != hashlib.sha256(raw.encode()).hexdigest()
                or any(ack.get(k) != obj[k] for k in ["session", "owner", "seq"])
            ):
                raise ValueError("Bridge event receipt conflict")
    return events


def clip_list(path):
    journal, _ = read_journal(path)
    return [
        e["clip"] for e in events_for(journal) if e["type"] == "hand_fiducial-clip-end"
    ]


def bridge(path, selected_clips, tip=None, *, accept_needs_review_tip=False):
    if len(selected_clips) < 2 or len(set(selected_clips)) != len(selected_clips):
        raise ValueError("Select at least two distinct complete viewpoint clips")
    journal, records = read_journal(path)
    events = events_for(journal)
    config = journal["startReceipt"]["configuration"]
    plan = validate_plan(config["bridge_plan"])
    plan_hash = config["bridge_plan_sha256"]
    if not isinstance(plan_hash, str) or not plan_hash:
        raise ValueError("Bridge plan provenance missing")
    if Path(path).is_dir():
        raw_plan = (Path(path) / "bridge-plan.json").read_bytes()
        if (
            hashlib.sha256(raw_plan).hexdigest() != plan_hash
            or json.loads(raw_plan) != plan
        ):
            raise ValueError("Server bridge plan provenance mismatch")
    begins = [e for e in events if e["type"] == "bridge-begin"]
    if len(begins) != 1:
        raise ValueError("One explicit bridge transition required")
    begin = begins[0]
    active_ids = [r["id"] for r in active_points(records)]
    if begin["datum_point_ids"] != active_ids:
        raise ValueError("Datum selection changed across bridge")
    datum = measured_center(
        path,
        tip_path=tip,
        use_plane=True,
        accept_needs_review_tip=accept_needs_review_tip,
    )
    reference = datum["target"]
    if (
        begin["reference"] != reference
        or begin["bridge_plan_sha256"] != plan_hash
        or begin["placement"] != plan["placements"][0]
    ):
        raise ValueError("Bridge datum/plan/reference mismatch")
    transform = np.asarray(datum["T_quest_datum"])
    r, t = transform[:3, :3], transform[:3, 3]
    placements = {p["id"]: p for p in plan["placements"]}
    groups = []
    for key in selected_clips:
        starts = [
            e
            for e in events
            if e["type"] == "hand_fiducial-clip-begin" and e["clip"]["id"] == key
        ]
        ends = [
            e
            for e in events
            if e["type"] == "hand_fiducial-clip-end" and e["clip"]["id"] == key
        ]
        if len(starts) != 1 or len(ends) != 1:
            raise ValueError("Exactly one clip begin/end required")
        a, b = starts[0], ends[0]
        c = a["clip"]
        if not np.isfinite(
            [
                c["began_ms"],
                b["clip"]["began_ms"],
                b["clip"]["ended_ms"],
                begin["monotonic_ms"],
            ]
        ).all():
            raise ValueError("Invalid clip boundary times")
        placement = placements.get(c["placement"]["id"])
        if (
            placement != c["placement"]
            or b["clip"]["placement"] != placement
            or b["clip"]["reason"] != "Clip complete"
            or b["clip"]["began_ms"] != c["began_ms"]
            or b["clip"]["view_index"] != c["view_index"]
            or b["clip"]["ended_ms"] < c["began_ms"] + 10000
            or c["began_ms"] < begin["monotonic_ms"]
            or any(
                e["reference"] != reference or e["bridge_plan_sha256"] != plan_hash
                for e in [a, b]
            )
        ):
            raise ValueError("Incomplete or incompatible clip declaration")
        rows = [
            row
            for row in records
            if row.get("kind") == "hand_fiducial" and row.get("clip_id") == key
        ]
        if len(rows) < 3 or len(rows) != b["clip"]["count"]:
            raise ValueError("Clip row count incomplete or insufficient")
        times = [row["clocks"]["performance_now_ms"] for row in rows]
        if not np.isfinite(times).all() or any(
            y - x < 100 - 1e-6 for x, y in pairwise(times)
        ):
            raise ValueError("Nonmonotonic or invalid clip sampling times")
        if times[0] < c["began_ms"] + 1000 or times[-1] >= c["began_ms"] + 10000:
            raise ValueError("Rows outside settled bounded clip")
        contexts = set()
        observations = []
        names = None
        identities = set()
        for row in rows:
            if (
                row["id"] in identities
                or row["session"] != journal["session"]["session"]
                or row["reference"] != reference
                or row["visibility"] != "visible"
                or row["source"]["handedness"] != "left"
                or not row["source"]["has_hand"]
                or row["placement_id"] != placement["id"]
                or row["site_id"] != placement["site_id"]
                or row["view_index"] != c["view_index"]
                or row["bridge_plan_sha256"] != plan_hash
            ):
                raise ValueError(
                    "Hand fiducial association/reference/identity mismatch"
                )
            identities.add(row["id"])
            contexts.add(
                (row["source"]["runtime_id"], tuple(row["source"]["profiles"]))
            )
            joints = row["raw"]["joints"]
            joint_names = [j["name"] for j in joints]
            if len(joint_names) != 25 or set(joint_names) != set(JOINTS):
                raise ValueError("Malformed named hand")
            if names is None:
                names = joint_names
            if set(names) != set(joint_names):
                raise ValueError("Joint set changed")
            by_name = {j["name"]: j for j in joints}
            points = []
            for name in names:
                joint = by_name[name]
                if (
                    joint.get("emulated_position")
                    or not np.isfinite(joint["radius_m"])
                    or joint["radius_m"] <= 0
                ):
                    raise ValueError("Unusable joint")
                rotation(joint["quaternion_xyzw"])
                points.append(xyz(joint["position_m"]))
            points = np.asarray(points)
            if np.all(points == points[0]):
                raise ValueError("Collapsed hand")
            viewer = row["viewer"]
            if not viewer or viewer.get("emulated_position"):
                raise ValueError("Viewer pose required for viewpoint evidence")
            observations.append(
                {
                    "record_id": row["id"],
                    "clocks": row["clocks"],
                    "positions_in_datum_m": ((points - t) @ r).tolist(),
                    "viewer_position_in_datum_m": (
                        (xyz(viewer["position_m"]) - t) @ r
                    ).tolist(),
                    "viewer_rotation_in_datum": (
                        r.T @ rotation(viewer["quaternion_xyzw"])
                    ).tolist(),
                }
            )
        if len(contexts) != 1:
            raise ValueError("Source replacement within clip")
        points = np.asarray([o["positions_in_datum_m"] for o in observations])
        mean = points.mean(axis=0)
        groups.append(
            {
                "clip_id": key,
                "placement": placement,
                "view_index": c["view_index"],
                "source_context": rows[0]["source"],
                "acquisition_interval_ms": [times[0], times[-1]],
                "joint_names": names,
                "observations": observations,
                "descriptive_mean_in_datum_m": mean.tolist(),
                "descriptive_min_in_datum_m": points.min(axis=0).tolist(),
                "descriptive_max_in_datum_m": points.max(axis=0).tolist(),
                "rms_about_own_mean_m": np.sqrt(
                    np.mean(np.sum((points - mean) ** 2, axis=2), axis=0)
                ).tolist(),
            }
        )
    if sum(g["placement"]["id"] == plan["placements"][0]["id"] for g in groups) < 2:
        raise ValueError(
            "Select two views at the independently measured first placement"
        )
    return {
        "format": "labspace-bridge-observations-v1",
        "session": journal["session"]["session"],
        "source": "selected-left-hand_fiducial-joints",
        "target": "measured-divot-centre",
        "reference": reference,
        "datum": datum,
        "groups": groups,
        "journal_sha256": digest(path),
        "bridge_plan_sha256": plan_hash,
        "implementation_sha256": digest(__file__),
        "use": "grouped-empirical-visual-evidence",
        "accepted_for_motion": False,
        "uncertainty": "unavailable",
        "covariance": None,
        "note": "View/placement means are descriptive, not calibrated templates or covariance. No views, orientations or ambiguous modes pooled. Datum/tip/SLAM and template errors remain shared. No nominal grid transform, synthetic leveling, CAD joint correspondence, physical identity or same-print transfer inferred. Raw joint orientations/radii remain in cited records. Review groups before selecting a template or fitting deck pose.",
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("journal", type=Path)
    parser.add_argument("--clip", action="append", default=[])
    parser.add_argument("--tip", type=Path)
    parser.add_argument("--accept-needs-review-tip", action="store_true")
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    if not args.clip:
        print(json.dumps(clip_list(args.journal), indent=2))
        return
    if not args.output:
        parser.error("--output NEW.json required for selected clips")
    result = bridge(
        args.journal,
        args.clip,
        args.tip,
        accept_needs_review_tip=args.accept_needs_review_tip,
    )
    with args.output.open("x") as f:
        json.dump(result, f, indent=2, allow_nan=False)
        f.write("\n")


if __name__ == "__main__":
    main()
