"""Existing spatial wire view for explicitly declared continuous point poses."""

import hashlib
import json
import time

import numpy as np
from nestbox.geometry import SE3
from nestbox.schema import model_pb2 as pb
from nestbox.schema.validation import matrix

from reconcile.core import canonical
from scene_app.spatial import _points, translation_axes


def key(row):
    return hashlib.sha256(
        canonical(
            [
                row[k]
                for k in ("origin", "frame", "acquisition", "reference", "generation")
            ]
        )
    ).hexdigest()


def contexts(solution):
    values = {}
    for registration in solution.registrations:
        row = {
            "origin": registration["origin"],
            "frame": registration["native_frame"],
            "acquisition": registration["session"],
            "reference": registration["reference"],
            "generation": registration["generation"],
        }
        values[key(row)] = dict(
            row, key=key(row), numerical_frame=registration["frame"], count=0
        )
    for raw in solution.evidence:
        row = json.loads(raw)
        identity = key(row)
        item = values.setdefault(
            identity,
            {
                k: row[k]
                for k in ("origin", "frame", "acquisition", "reference", "generation")
            }
            | {"key": identity, "numerical_frame": None, "count": 0},
        )
        if row.get("kind") == "unit-direction":
            item["direction_count"] = item.get("direction_count", 0) + 1
        else:
            item["count"] += 1
    if len(values) > 128:
        raise ValueError("At most 128 original contexts can be displayed")
    return [values[k] for k in sorted(values)]


def query(result, target, source):
    if target is None or source is None:
        return None, {"state": "unregistered", "nullity": None}
    snapshot = result.inspect(target, source)
    if not snapshot.HasField("transform"):
        return None, {"state": "unobserved", "nullity": None}
    detail = {
        "state": pb.EstimateSnapshot.Observability.Name(snapshot.observability).lower(),
        "nullity": snapshot.nullspace.cols if snapshot.HasField("nullspace") else None,
    }
    if not snapshot.HasField("constrained_covariance") or detail["nullity"] != 0:
        return None, detail
    pose = SE3.from_quaternion(
        snapshot.transform.quaternion_xyzw, snapshot.transform.translation
    ).matrix()
    covariance = matrix(snapshot.constrained_covariance)
    if target == source:
        pose, covariance = np.eye(4), np.zeros((6, 6))
    # The displayed contour concerns the transformed origin, not the left
    # translational tangent alone: rotation/translation cross terms matter.
    x, y, z = pose[:3, 3]
    skew = np.array([[0, -z, y], [z, 0, -x], [-y, x, 0]])
    jacobian = np.hstack((-skew, np.eye(3)))
    translation = jacobian @ covariance @ jacobian.T
    return {
        "rotation": pose[:3, :3].tolist(),
        "translation_mean": pose[:3, 3].tolist(),
        "translation_covariance": translation.tolist(),
        "translation_axes": translation_axes(translation),
        "pose_covariance_left": covariance.tolist(),
        "basis": "joint",
    }, detail


def snapshot(
    model,
    solution,
    *,
    context,
    condition,
    offset=0,
    geometry=None,
    target=None,
    target_offset=None,
):
    if condition != "declared" or type(offset) is not int or not 0 <= offset <= 10000:
        raise ValueError("Declared correspondence view and bounded page required")
    frames = {c["key"]: c for c in contexts(solution)}
    if context not in frames or target is not None and target not in frames:
        raise ValueError("Unknown source-qualified original context")
    if target_offset is not None and (
        type(target_offset) is not int
        or not 0 <= target_offset <= 10000
        or target is None
        or target == context
    ):
        raise ValueError("Overlay requires a distinct target and bounded page")
    result = solution.solve()
    declared = json.loads(solution.definition)
    gauge = declared["gauge"]
    source = frames[context]
    pose, detail = query(result, source["numerical_frame"], gauge)
    if pose is not None:
        pose |= {"reference": source["reference"], "generation": source["generation"]}
    # Fixed coordinates are declared; estimated coordinates come only from this
    # SAME solve. An unused free point's initialization is never drawn as a fit.
    observable_frames = {
        c["numerical_frame"]
        for c in frames.values()
        if c["numerical_frame"] is not None
        and query(result, c["numerical_frame"], gauge)[0] is not None
    }
    visible_estimated = {
        f.point_in_frame.landmark
        for raw in solution.factors
        for f in [pb.Factor.FromString(raw)]
        if f.point_in_frame.frame in observable_frames
    }
    points = {
        name: value for name, value in result.vectors if name in visible_estimated
    }
    for raw in declared["landmarks"]:
        landmark = pb.Landmark.FromString(bytes.fromhex(raw))
        if landmark.kind == pb.Landmark.POINT and landmark.id in declared.get(
            "fixed_landmarks", []
        ):
            points[landmark.id] = list(landmark.parameters)

    def features(at):
        if at is None:
            return {}
        return {
            k: (
                np.asarray(at["rotation"]) @ np.asarray(p) + at["translation_mean"]
            ).tolist()
            for k, p in points.items()
        }

    feature_points = features(pose)
    objects = []
    if pose is not None and geometry is not None:
        objects = [
            dict(
                obj,
                segments=[
                    [
                        (
                            np.asarray(pose["rotation"]) @ p + pose["translation_mean"]
                        ).tolist()
                        for p in segment
                    ]
                    for segment in obj["segments"]
                ],
            )
            for obj in geometry["objects"]
        ]
    originals = [json.loads(raw) for raw in solution.evidence]

    def direction_estimate(row, frame):
        feature = model.definition["bindings"].get(row["entity"], {}).get(row["slot"])
        estimate = result.inspect_direction(frame["numerical_frame"], feature)
        available = row["id"] in solution.used and estimate is not None
        nullity = (
            len(estimate.nullspace[0])
            if available and estimate.nullspace is not None
            else None
        )
        observable = available and nullity == 0
        return {
            "frame": frame["numerical_frame"],
            "feature": feature,
            "basis": "joint",
            "state": "observable"
            if observable
            else "underconstrained"
            if nullity is not None
            else "unavailable",
            "nullity": nullity,
            "mean": list(estimate.mean) if observable else None,
            "tangent_basis": estimate.tangent_basis if observable else None,
            "covariance_rad2": estimate.constrained_covariance if observable else None,
        }

    def page(frame, start, predicted):
        rows = [
            row
            for row in originals
            if key(row) == frame["key"] and row.get("kind") != "unit-direction"
        ]
        directions = [
            dict(
                row,
                time_ns=str(row["time_ns"]),
                used=row["id"] in solution.used,
                feature=model.definition["bindings"]
                .get(row["entity"], {})
                .get(row["slot"]),
                waiting=dict(solution.waiting).get(row["id"]),
                model_direction=direction_estimate(row, frame),
            )
            for row in originals
            if key(row) == frame["key"] and row.get("kind") == "unit-direction"
        ]
        if start and start >= len(rows):
            raise ValueError("Original page no longer exists")
        page_points = _points(
            rows[start : start + 256],
            model.definition["bindings"],
            set(solution.used),
            dict(solution.waiting),
            True,
            predicted,
        )
        for row in page_points:
            estimate = result.inspect_point(frame["numerical_frame"], row["feature"])
            available = row["used"] and estimate is not None
            nullity = (
                len(estimate.nullspace[0])
                if available and estimate.nullspace is not None
                else None
            )
            observable = available and nullity == 0
            row["model_point"] = {
                "frame": frame["numerical_frame"],
                "feature": row["feature"],
                "basis": "joint",
                "state": "observable"
                if observable
                else "underconstrained"
                if nullity is not None
                else "unavailable",
                "nullity": nullity,
                "mean": list(estimate.mean) if observable else None,
                "covariance_m2": estimate.constrained_covariance
                if observable
                else None,
                "axes_m": translation_axes(estimate.constrained_covariance)
                if observable
                else None,
            }
        return {
            "context": frame,
            **({"directions": directions} if directions else {}),
            "points": page_points,
            "offset": start,
            "total": len(rows),
            "next_offset": start + 256 if start + 256 < len(rows) else None,
        }

    value = page(source, offset, feature_points)
    projection, overlay = None, None
    if target is not None:
        destination = frames[target]
        if source["numerical_frame"] is None or destination["numerical_frame"] is None:
            raise ValueError("Comparison requires registered source-qualified contexts")
        projection, relative_detail = query(
            result, destination["numerical_frame"], source["numerical_frame"]
        )
        if projection is None:
            raise ValueError("Joint relative pose unavailable: " + str(relative_detail))
        projection |= {
            "target": destination,
            "source_basis": "joint",
            "target_basis": "joint",
        }
        if target_offset is not None:
            target_pose, _ = query(result, destination["numerical_frame"], gauge)
            overlay = page(destination, target_offset, features(target_pose))
    return value | {
        "format": "labspace-spatial-scene-v1",
        "policy": "known-continuous",
        "basis_sha256": solution.basis_sha256,
        "model_sha256": solution.model_sha256,
        "condition": "declared",
        "probability": None,
        "best": "declared",
        "tied": [],
        "frame_pose": pose,
        "pose_status": detail,
        "projection": projection,
        "overlay": overlay,
        "features": feature_points,
        "objects": objects,
        "solver": {
            "status": pb.EstimateSnapshot.Status.Name(result.status),
            "iteration": result.iteration,
            "nullity": result.nullity,
            "computed_age_seconds": max(
                0.0, (time.monotonic_ns() - result.created_ns) / 1e9
            ),
        },
        "geometry_sha256": None
        if geometry is None
        else hashlib.sha256(canonical(geometry)).hexdigest(),
        "meaning": "Declared correspondences; joint local nonlinear pose uncertainty from all supported originals, including shared errors and estimated geometry. Not alternative probabilities, physical accuracy or calibrated confidence. Contour is relative/frame-origin translation uncertainty, not point prediction noise. Native clocks remain exact; the static solve slot is algebraic, not mapped acquisition time.",
    }
