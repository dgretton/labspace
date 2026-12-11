"""Expand explicit rigid-site alternatives into the existing joint point model.

No Nestbox dependency, measurement averaging, label evidence or sensor defaults.
Independent-family and explicit complete joint-prior profiles are supported.
"""

import hashlib
import itertools
import json
import math

import numpy as np

from reconcile.core import canonical, identifier

FORMAT = "labspace-rigid-site-scene-v1"
TEMPLATE_FORMAT = "labspace-rigid-template-scene-v1"
JOINT_FORMAT = "labspace-rigid-joint-scene-v1"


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
    if d.get("format") == JOINT_FORMAT:
        return _expand_joint(d)
    if d.get("format") == TEMPLATE_FORMAT:
        return _expand_templates(d)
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


def _expand_templates(d):
    """One shared finite template choice across every original placement.

    Reuse the single-template expansion and existing joint likelihood exactly.
    Template, frame and placement priors are explicitly independent; posterior
    assignments are joint. There is no per-observation template choice or average.
    """
    if set(d) != {
        "format",
        "id",
        "templates",
        "sites",
        "positions",
        "frame_hypotheses",
        "shared",
    }:
        raise ValueError("Exact template-alternative declaration required")
    templates, sites = d["templates"], d["sites"]
    if not (
        1 <= len(templates) <= 8
        and 1 <= len(sites) <= 8
        and 1 <= len(d["positions"]) <= 8
        and 1 <= len(d["frame_hypotheses"]) <= 32
        and len(templates)
        * len(sites) ** len(d["positions"])
        * len(d["frame_hypotheses"])
        <= 256
    ):
        raise ValueError("Complete template expansion exceeds point-scene bounds")
    slots = None
    for key, template in templates.items():
        identifier(key)
        if set(template) != {"label", "prior", "points", "features"}:
            raise ValueError(
                "Explicit template label, prior, points and features required"
            )
        _label(template["label"])
        if slots is None:
            slots = set(template["points"])
        if (
            not 1 <= len(slots) <= 128
            or set(template["points"]) != slots
            or set(template["features"]) != set(sites)
        ):
            raise ValueError("Every template requires identical slots and all sites")
    if len(slots) * len(sites) * len(templates) > 1024:
        raise ValueError("Complete template expansion exceeds feature bounds")
    for site in sites.values():
        if set(site) != {"label", "transform"}:
            raise ValueError(
                "Template-scene sites require label and explicit transform"
            )
    weights = _weights({k: t["prior"] for k, t in templates.items()})
    scene = {"id": d["id"], "features": {}, "shared": d["shared"], "conditions": {}}
    catalogue = {}
    for template_id, template in sorted(templates.items()):
        single, choices = expand(
            {
                "format": FORMAT,
                "id": d["id"],
                "template": template["points"],
                "sites": {
                    s: {**v, "features": template["features"][s]}
                    for s, v in sites.items()
                },
                "positions": d["positions"],
                "frame_hypotheses": d["frame_hypotheses"],
                "shared": d["shared"],
            }
        )
        if scene["features"].keys() & single["features"].keys():
            raise ValueError(
                "Distinct feature IDs for every template/site/slot required"
            )
        scene["features"].update(single["features"])
        for single_id, condition in single["conditions"].items():
            prior = weights[template_id] * condition["prior"]
            if weights[template_id] and condition["prior"] and prior == 0:
                raise ValueError(
                    "Joint template prior underflows; no silent mode removal"
                )
            key = (
                "templates/"
                + hashlib.sha256(canonical([template_id, single_id])).hexdigest()
            )
            scene["conditions"][key] = {**condition, "prior": prior}
            catalogue[key] = {**choices[single_id], "template": template_id}
    return json.loads(canonical(scene)), catalogue


def _expand_joint(d):
    """Complete caller-declared joint mass, without family independence.

    Unit weights below only reuse geometry/Cartesian validation. They never leave
    this function: EVERY resulting condition receives its explicit joint weight.
    """
    if set(d) != {
        "format",
        "id",
        "templates",
        "sites",
        "positions",
        "frame_hypotheses",
        "shared",
        "joint_prior",
    }:
        raise ValueError("Exact joint-prior declaration required")
    for template in d["templates"].values():
        if set(template) != {"label", "points", "features"}:
            raise ValueError("Joint templates have no independent prior")
    for position in d["positions"].values():
        if set(position) != {"label"}:
            raise ValueError("Joint positions have no independent site priors")
    for pose in d["frame_hypotheses"].values():
        if set(pose) != {"label", "frames"}:
            raise ValueError("Joint frame hypotheses have no independent prior")
    scene, catalogue = _expand_templates(
        {
            **{k: v for k, v in d.items() if k != "joint_prior"},
            "format": TEMPLATE_FORMAT,
            "templates": {k: {**v, "prior": 1} for k, v in d["templates"].items()},
            "positions": {
                k: {**v, "site_priors": dict.fromkeys(d["sites"], 1)}
                for k, v in d["positions"].items()
            },
            "frame_hypotheses": {
                k: {**v, "prior": 1} for k, v in d["frame_hypotheses"].items()
            },
        }
    )
    rows = d["joint_prior"]
    if not isinstance(rows, list) or len(rows) != len(catalogue):
        raise ValueError("Supply EVERY complete joint assignment, including zero mass")
    by_assignment = {canonical(choice): key for key, choice in catalogue.items()}
    weights = {}
    for row in rows:
        if not isinstance(row, dict) or set(row) != {
            "template",
            "frame_hypothesis",
            "sites",
            "weight",
        }:
            raise ValueError("Exact template/frame/sites/weight row required")
        choice = {k: v for k, v in row.items() if k != "weight"}
        key = by_assignment.get(canonical(choice))
        if key is None or key in weights:
            raise ValueError("Unknown or duplicate complete joint assignment")
        weights[key] = row["weight"]
    normalized = _weights(weights)
    for key, condition in scene["conditions"].items():
        condition["prior"] = normalized[key]
    return scene, catalogue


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
    templates = declaration.get("templates")
    template_marginals = {} if templates is None else dict.fromkeys(templates, 0.0)
    labels = {}
    for key, probability in posterior.probabilities:
        choice = catalogue[key]
        if templates is not None:
            template_marginals[choice["template"]] += probability
        for group, site in choice["sites"].items():
            marginals[group][site] += probability
        labels[key] = " · ".join(
            ([] if templates is None else [templates[choice["template"]]["label"]])
            + [poses[choice["frame_hypothesis"]]["label"]]
            + [
                positions[g]["label"] + " → " + sites[s]["label"]
                for g, s in choice["sites"].items()
            ]
        )
    result = {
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
    if templates is not None:
        result["template"] = {
            "choice": None
            if posterior.best is None
            else catalogue[posterior.best]["template"],
            "probabilities": template_marginals,
            "labels": {k: t["label"] for k, t in templates.items()},
        }
    if declaration["format"] == JOINT_FORMAT:
        result["prior_kind"] = "explicit-joint"
    return result
