"""Prepare an explicit current-reference site scene; never infer a registration."""

import json

from reconcile.core import canonical, identifier
from reconcile_plugins.site_scene import JOINT_FORMAT, compile_scene
from scene_app import configuration


def prepare(scene, geometry, current, value):
    """Return a complete ordinary revision and a description, without any IO.

    Only reference IDs come from the collector descriptor. Each joint hypothesis
    receives its own caller-supplied rotation and proper translation prior.
    Other frames, hypotheses, sites, shared errors and original groups survive.
    A joint-prior profile requires an explicit complete replacement table.
    """
    if len(canonical(value)) > 2 * 1024 * 1024:
        raise ValueError("Capture setup exceeds 2 MiB")
    value = json.loads(canonical(value))
    if (
        set(value)
        != {
            "format",
            "operation_id",
            "expected_scene_sha256",
            "descriptor",
            "declaration",
        }
        or value["format"] != "labspace-capture-scene-setup-v1"
    ):
        raise ValueError("Complete explicit capture setup required")
    if value["expected_scene_sha256"] != current["scene_sha256"]:
        raise ValueError("Scene revision basis changed")
    descriptor, supplied = value["descriptor"], value["declaration"]
    if set(descriptor) != {"frame", "reference", "generation", "group", "clock"}:
        raise ValueError("Exact collector reference descriptor required")
    for key in ("frame", "reference", "group", "clock"):
        identifier(descriptor[key])
    if (
        type(descriptor["generation"]) is not int
        or not 0 <= descriptor["generation"] < 2**32
    ):
        raise ValueError("Original reference generation required")
    profile = scene.get("site_profile")
    if profile is None:
        raise ValueError("Capture setup requires an explicit rigid-site scene")
    profile = json.loads(canonical(profile))
    joint = profile["format"] == JOINT_FORMAT
    required = {"position", "frame_priors"} | ({"joint_prior"} if joint else set())
    if set(supplied) != required:
        raise ValueError(
            "Explicit position, every frame-hypothesis prior and, for a joint scene, "
            "the COMPLETE joint prior table required"
        )
    old_joint_prior = profile.get("joint_prior")
    if joint:
        profile["joint_prior"] = supplied["joint_prior"]
    hypotheses = profile["frame_hypotheses"]
    if set(supplied["frame_priors"]) != set(hypotheses):
        raise ValueError("Supply one explicit frame prior for EVERY joint hypothesis")
    previous = {}
    for key, hypothesis in hypotheses.items():
        prior = supplied["frame_priors"][key]
        if set(prior) != {"rotation", "translation_mean", "translation_covariance"}:
            raise ValueError(
                "Explicit rotation and translation mean/covariance required"
            )
        old = hypothesis["frames"].get(descriptor["frame"])
        previous[key] = old
        hypothesis["frames"][descriptor["frame"]] = {
            **prior,
            "reference": descriptor["reference"],
            "generation": descriptor["generation"],
        }
    old_position = profile["positions"].get(descriptor["group"])
    profile["positions"][descriptor["group"]] = supplied["position"]
    scene = compile_scene(profile)  # Full expansion/priors/rotation/bounds validation.
    if geometry is not None:
        geometry = json.loads(canonical(geometry))
        geometry["scene_sha256"] = configuration.digest(scene)
    revision = configuration.request(
        {
            "operation_id": value["operation_id"],
            "expected_scene_sha256": value["expected_scene_sha256"],
            "scene": scene,
            "geometry": geometry,
        }
    )
    configuration.event(revision, current)  # Existing history bounds, no append.
    review = {
        "descriptor": descriptor,
        "previous_frame_priors": previous,
        "previous_position": old_position,
        "position": supplied["position"],
        "frame_priors": supplied["frame_priors"],
        "conditions": len(scene["conditions"]),
        "geometry_preserved": geometry is not None,
        "meaning": "Explicit model declaration, not measured registration. Replacing a frame reference makes its older originals wait unless supported elsewhere. Original evidence remains unchanged.",
    }
    if joint:
        review.update(
            previous_joint_prior=old_joint_prior,
            joint_prior=supplied["joint_prior"],
            prior_kind="explicit-joint",
        )
    return revision, review
