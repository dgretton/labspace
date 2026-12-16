"""Read-only spatial projections of independent beliefs, with explicit frames."""

import hashlib
import json

import numpy as np

from reconcile.core import canonical, identifier
from reconcile_plugins.point_scene import vector

MAX_DISPLAY_POINTS = 256
MAX_OBJECTS = 128
MAX_SEGMENTS = 4096


def geometry_config(value, scene, definition):
    """Display-only geometry in the exact definition's gauge; never evidence."""
    if value is None:
        return None
    raw = canonical(value)
    if len(raw) > 2 * 1024 * 1024:
        raise ValueError("Geometry exceeds 2 MiB")
    value = json.loads(raw)
    if set(value) != {
        "format",
        "scene_sha256",
        "definition_sha256",
        "frame",
        "objects",
    }:
        raise ValueError("Exact display geometry declaration required")
    if (
        value["format"] != "labspace-scene-geometry-v1"
        or value["scene_sha256"] != hashlib.sha256(canonical(scene)).hexdigest()
        or value["definition_sha256"] != hashlib.sha256(definition).hexdigest()
        or value["frame"] != json.loads(definition)["gauge"]
        or not isinstance(value["objects"], list)
        or len(value["objects"]) > MAX_OBJECTS
    ):
        raise ValueError("Display geometry binding or bound differs")
    ids, count = set(), 0
    for obj in value["objects"]:
        if set(obj) != {"id", "label", "segments", "provenance"}:
            raise ValueError("Explicit object geometry and provenance required")
        key = identifier(obj["id"])
        if (
            key in ids
            or not isinstance(obj["label"], str)
            or not 0 < len(obj["label"]) <= 128
        ):
            raise ValueError("Distinct bounded display object required")
        ids.add(key)
        if (
            not isinstance(obj["provenance"], str)
            or not 0 < len(obj["provenance"]) <= 1024
        ):
            raise ValueError("Declared geometry provenance required")
        if not isinstance(obj["segments"], list):
            raise TypeError("Object segments required")
        count += len(obj["segments"])
        if count > MAX_SEGMENTS:
            raise ValueError("Display exceeds 4096 segments")
        for segment in obj["segments"]:
            if not isinstance(segment, list) or len(segment) != 2:
                raise ValueError("Two endpoints per segment required")
            for point in segment:
                vector(point)
    return value


def frame_key(frame, reference, generation):
    return hashlib.sha256(canonical([frame, reference, generation])).hexdigest()


def contexts(model, posterior):
    if model.definition.get("format") in (
        "labspace-known-point-scene-v1",
        "labspace-known-spatial-scene-v1",
    ):
        from scene_app.known_spatial import contexts as known_contexts

        return known_contexts(posterior)
    values = {}
    for raw in posterior.evidence:
        row = json.loads(raw)
        key = frame_key(row["frame"], row["reference"], row["generation"])
        item = values.setdefault(
            key,
            {
                "key": key,
                "frame": row["frame"],
                "reference": row["reference"],
                "generation": row["generation"],
                "count": 0,
            },
        )
        item["count"] += 1
    # Empty startup still exposes the declared scene under its explicit prior.
    for condition in model.definition["conditions"].values():
        for frame, pose in condition["frames"].items():
            key = frame_key(frame, pose["reference"], pose["generation"])
            values.setdefault(
                key,
                {
                    "key": key,
                    "frame": frame,
                    "reference": pose["reference"],
                    "generation": pose["generation"],
                    "count": 0,
                },
            )
    if len(values) > 128:
        raise ValueError("Spatial view supports at most 128 distinct original contexts")
    return [values[key] for key in sorted(values)]


def snapshot(
    model,
    posterior,
    *,
    context,
    condition,
    offset=0,
    geometry=None,
    target=None,
    target_offset=None,
):
    """Page original points, but condition on ALL supported evidence in the model."""
    if model.definition.get("format") in (
        "labspace-known-point-scene-v1",
        "labspace-known-spatial-scene-v1",
    ):
        from scene_app.known_spatial import snapshot as known_snapshot

        return known_snapshot(
            model,
            posterior,
            context=context,
            condition=condition,
            offset=offset,
            geometry=geometry,
            target=target,
            target_offset=target_offset,
        )
    if type(offset) is not int or offset < 0 or offset > 10000:
        raise ValueError("Bounded point page required")
    if target_offset is not None and (
        type(target_offset) is not int
        or not 0 <= target_offset <= 10000
        or target is None
        or target == context
    ):
        raise ValueError("Overlay requires a distinct target and bounded target page")
    frames = {item["key"]: item for item in contexts(model, posterior)}
    if context not in frames or condition not in model.definition["conditions"]:
        raise ValueError("Unknown original context or declared condition")
    frame = frames[context]
    originals = [json.loads(raw) for raw in posterior.evidence]
    rows = [
        row
        for row in originals
        if frame_key(row["frame"], row["reference"], row["generation"]) == context
    ]
    if offset and offset >= len(rows):
        raise ValueError("Point page no longer exists")
    used = set(posterior.used)
    waiting = dict(posterior.waiting)
    page = rows[offset : offset + MAX_DISPLAY_POINTS]
    definition = model.definition
    projection = None
    if target is not None:
        if target not in frames:
            raise ValueError("Unknown comparison target")
        destination = frames[target]
        declared = definition["conditions"][condition]["frames"]
        for item in (frame, destination):
            pose = declared.get(item["frame"])
            if pose is None or (pose["reference"], pose["generation"]) != (
                item["reference"],
                item["generation"],
            ):
                raise ValueError("Comparison requires both exact declared references")
        moments, projection = model.conditioned_pair(
            posterior, condition, frame["frame"], destination["frame"]
        )
        projection["target"] = destination
        projection["translation_axes"] = translation_axes(
            projection["translation_covariance"]
        )
    else:
        moments = model.conditioned_frames(posterior, condition)
    pose = moments.get(frame["frame"])
    bound = pose is not None and (pose["reference"], pose["generation"]) == (
        frame["reference"],
        frame["generation"],
    )
    feature_points, objects = {}, []
    if bound:
        # A finite template is an alternative shape, not another simultaneous
        # object. Keep every site of this condition's template visible; other
        # templates remain inspectable by selecting their complete condition.
        feature_ids = None
        profile = definition.get("site_profile")
        if profile is not None and "templates" in profile:
            from reconcile_plugins.site_scene import expand

            _, catalogue = expand(profile)
            template = profile["templates"][catalogue[condition]["template"]]
            feature_ids = {
                feature
                for site in template["features"].values()
                for feature in site.values()
            }
        pose["translation_axes"] = translation_axes(pose["translation_covariance"])
        rotation = np.asarray(pose["rotation"])
        translation = vector(pose["translation_mean"])
        transform = lambda point: (rotation @ vector(point) + translation).tolist()
        feature_points = {
            key: transform(feature["point"])
            for key, feature in definition["features"].items()
            if feature["motion"] is None and (feature_ids is None or key in feature_ids)
        }
        if geometry is not None:
            objects = [
                dict(
                    obj,
                    segments=[
                        [transform(p) for p in segment] for segment in obj["segments"]
                    ],
                )
                for obj in geometry["objects"]
            ]
    bindings = definition["conditions"][condition]["bindings"]
    points = _points(page, bindings, used, waiting, bound, feature_points)
    overlay = None
    if target_offset is not None:
        target_rows = [
            row
            for row in originals
            if frame_key(row["frame"], row["reference"], row["generation"]) == target
        ]
        if target_offset and target_offset >= len(target_rows):
            raise ValueError("Target point page no longer exists")
        target_page = target_rows[target_offset : target_offset + MAX_DISPLAY_POINTS]
        target_pose = moments[destination["frame"]]
        target_features = {
            key: (
                np.asarray(target_pose["rotation"])
                @ vector(definition["features"][key]["point"])
                + vector(target_pose["translation_mean"])
            ).tolist()
            for key in feature_points
        }
        overlay = {
            "context": destination,
            "points": _points(
                target_page, bindings, used, waiting, True, target_features
            ),
            "offset": target_offset,
            "total": len(target_rows),
            "next_offset": target_offset + len(target_page)
            if target_offset + len(target_page) < len(target_rows)
            else None,
        }
    return {
        "format": "labspace-spatial-scene-v1",
        "basis_sha256": posterior.basis_sha256,
        "model_sha256": posterior.model_sha256,
        "context": frame,
        "condition": condition,
        "probability": dict(posterior.probabilities).get(condition, 0),
        "best": posterior.best,
        "tied": list(posterior.tied),
        "frame_pose": pose if bound else None,
        "projection": projection,
        "overlay": overlay,
        "points": points,
        "features": feature_points,
        "objects": objects,
        "offset": offset,
        "total": len(rows),
        "next_offset": offset + len(page) if offset + len(page) < len(rows) else None,
        "geometry_sha256": None
        if geometry is None
        else hashlib.sha256(canonical(geometry)).hexdigest(),
        "meaning": "Original coordinates retained. Optional projection is a model-derived relationship under one finite condition, not measured physical registration. Its translation covariance includes frame cross covariance, not predictive point noise or physical confidence. An overlay shows a separately paged target recording, not simultaneous or paired measurements.",
    }


def _points(page, bindings, used, waiting, bound, feature_points):
    """Original source values plus separately labelled conditional correspondence."""
    points = []
    for row in page:
        feature = bindings.get(row["entity"], {}).get(row["slot"])
        active = row["id"] in used and bound
        points.append(
            {
                **{
                    k: row[k]
                    for k in (
                        "id",
                        "sources",
                        "entity",
                        "slot",
                        "point",
                        "clock",
                        "time_ns",
                        "acquisition",
                    )
                },
                "time_ns": str(row["time_ns"]),
                "used": active,
                "waiting": waiting.get(row["id"]),
                "feature": feature if active else None,
                "predicted": feature_points.get(feature) if active else None,
            }
        )
    return points


def translation_axes(covariance):
    values, axes = np.linalg.eigh(np.asarray(covariance))
    if values.min() < -1e-12:
        raise ValueError("Conditional translation covariance is indefinite")
    # Clamp only display roundoff; retain the original covariance unchanged.
    return (axes * np.sqrt(np.maximum(values, 0))).T.tolist()
