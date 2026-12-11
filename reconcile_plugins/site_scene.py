"""Expand explicit rigid-site alternatives into the existing joint point model.

No Nestbox dependency, measurement averaging, label evidence or sensor defaults.
Placement priors and frame-hypothesis priors are explicitly independent here.
"""

import hashlib
import itertools
import json
import math

import numpy as np

from reconcile.core import canonical, identifier

FORMAT = "labspace-rigid-site-scene-v1"


def _label(value):
    if not isinstance(value, str) or not 0 < len(value) <= 128:
        raise ValueError("Explicit bounded display label required")


def _weights(values):
    if not values or any(
        type(x) not in (int, float) or not math.isfinite(x) or x < 0
        for x in values.values()
    ):
        raise ValueError("Explicit finite nonnegative prior weights required")
    scale = max(values.values())
    if scale == 0:
        raise ValueError("Positive prior mass required")
    scaled = {k: x / scale for k, x in values.items()}
    total = math.fsum(scaled.values())
    result = {k: x / total for k, x in scaled.items()}
    if any(values[k] > 0 and result[k] == 0 for k in values):
        raise ValueError("Prior dynamic range underflows; no silent mode removal")
    return result


def expand(declaration):
    """Return the complete point scene and its joint-assignment catalogue."""
    raw = canonical(declaration)
    if len(raw) > 2 * 1024 * 1024:
        raise ValueError("Site declaration exceeds 2 MiB")
    d = json.loads(raw)
    if (
        set(d)
        != {
            "format",
            "id",
            "template",
            "sites",
            "positions",
            "frame_hypotheses",
            "shared",
        }
        or d["format"] != FORMAT
    ):
        raise ValueError("Exact rigid-site scene declaration required")
    identifier(d["id"])
    template, sites, positions, poses = (
        d["template"],
        d["sites"],
        d["positions"],
        d["frame_hypotheses"],
    )
    if not (
        1 <= len(template) <= 128
        and 1 <= len(sites) <= 8
        and 1 <= len(positions) <= 8
        and 1 <= len(poses) <= 32
        and len(sites) ** len(positions) * len(poses) <= 256
        and len(template) * len(sites) <= 1024
    ):
        raise ValueError("Complete site expansion exceeds point-scene bounds")
    points = {}
    for slot, point in template.items():
        identifier(slot)
        p = np.asarray(point, dtype=float)
        if p.shape != (3,) or not np.isfinite(p).all():
            raise ValueError("Finite template point required")
        points[slot] = p
    features = {}
    for key, site in sorted(sites.items()):
        identifier(key)
        if set(site) != {"label", "transform", "features"}:
            raise ValueError("Site label, explicit transform and feature IDs required")
        _label(site["label"])
        t = np.asarray(site["transform"], dtype=float)
        if (
            t.shape != (4, 4)
            or not np.isfinite(t).all()
            or not np.allclose(t[3], [0, 0, 0, 1], atol=1e-10, rtol=0)
            or not np.allclose(t[:3, :3].T @ t[:3, :3], np.eye(3), atol=1e-10, rtol=0)
            or abs(np.linalg.det(t[:3, :3]) - 1) > 1e-10
            or set(site["features"]) != set(template)
        ):
            raise ValueError(
                "Proper T_gauge_template and complete slot bindings required"
            )
        for slot, feature in site["features"].items():
            identifier(feature)
            if feature in features:
                raise ValueError("Distinct feature IDs for every site/slot required")
            features[feature] = {
                "point": (t[:3, :3] @ points[slot] + t[:3, 3]).tolist(),
                "motion": None,
            }
    priors = {}
    for key, position in sorted(positions.items()):
        identifier(key)
        if set(position) != {"label", "site_priors"} or set(
            position["site_priors"]
        ) != set(sites):
            raise ValueError("Every original group needs all site prior weights")
        _label(position["label"])
        priors[key] = _weights(position["site_priors"])
    for key, pose in poses.items():
        identifier(key)
        if set(pose) != {"label", "prior", "frames"} or not pose["frames"]:
            raise ValueError("Explicit joint frame hypothesis required")
        _label(pose["label"])
    pose_priors = _weights({key: pose["prior"] for key, pose in poses.items()})
    conditions, catalogue = {}, {}
    groups = sorted(positions)
    for choices in itertools.product(sorted(sites), repeat=len(groups)):
        assignment = dict(zip(groups, choices, strict=True))
        for pose_id in sorted(poses):
            factors = [
                pose_priors[pose_id],
                *[priors[g][s] for g, s in assignment.items()],
            ]
            prior = math.prod(factors)
            if all(factors) and prior == 0:
                raise ValueError("Joint prior underflows; no silent mode removal")
            key = (
                "sites/" + hashlib.sha256(canonical([pose_id, assignment])).hexdigest()
            )
            conditions[key] = {
                "prior": prior,
                "bindings": {g: sites[s]["features"] for g, s in assignment.items()},
                "frames": poses[pose_id]["frames"],
            }
            catalogue[key] = {"sites": assignment, "frame_hypothesis": pose_id}
    scene = {
        "id": d["id"],
        "features": features,
        "shared": d["shared"],
        "conditions": conditions,
    }
    return json.loads(canonical(scene)), catalogue


def compile_scene(declaration):
    """Portable scene accepted directly by the existing runtime/revision form."""
    from reconcile_plugins.point_scene import PointSceneModel

    scene, _ = expand(declaration)
    scene["site_profile"] = json.loads(canonical(declaration))
    return PointSceneModel(scene).definition


def interpretation(declaration, posterior):
    _, catalogue = expand(declaration)
    positions, sites, poses = (
        declaration["positions"],
        declaration["sites"],
        declaration["frame_hypotheses"],
    )
    marginals = {g: dict.fromkeys(sites, 0.0) for g in positions}
    labels = {}
    for key, probability in posterior.probabilities:
        choice = catalogue[key]
        for group, site in choice["sites"].items():
            marginals[group][site] += probability
        labels[key] = " · ".join(
            [poses[choice["frame_hypothesis"]]["label"]]
            + [
                positions[g]["label"] + " → " + sites[s]["label"]
                for g, s in choice["sites"].items()
            ]
        )
    return {
        "condition_labels": labels,
        "positions": {
            g: {
                "label": p["label"],
                "site": None
                if posterior.best is None
                else catalogue[posterior.best]["sites"][g],
                "probabilities": marginals[g],
                "site_labels": {s: v["label"] for s, v in sites.items()},
            }
            for g, p in positions.items()
        },
    }
