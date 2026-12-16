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
    if not isinstance(value, dict):
        raise TypeError("Complete explicit capture setup required")
    batch = value.get("format") == "labspace-capture-placements-setup-v1"
    descriptor_key = "descriptors" if batch else "descriptor"
    if set(value) != {
        "format",
        "operation_id",
        "expected_scene_sha256",
        descriptor_key,
        "declaration",
    } or value["format"] not in {
        "labspace-capture-scene-setup-v1",
        "labspace-capture-placements-setup-v1",
    }:
        raise ValueError("Complete explicit capture setup required")
    if value["expected_scene_sha256"] != current["scene_sha256"]:
        raise ValueError("Scene revision basis changed")
    descriptors = value["descriptors"] if batch else [value["descriptor"]]
    if not isinstance(descriptors, list) or not 1 <= len(descriptors) <= 8:
        raise ValueError("Supply one to eight complete capture descriptors")
    pairs = set()
    for descriptor in descriptors:
        if not isinstance(descriptor, dict) or set(descriptor) != {
            "frame",
            "reference",
            "generation",
            "group",
            "clock",
        }:
            raise ValueError("Exact collector reference descriptor required")
        for key in ("frame", "reference", "group", "clock"):
            identifier(descriptor[key])
        if (
            type(descriptor["generation"]) is not int
            or not 0 <= descriptor["generation"] < 2**32
        ):
            raise ValueError("Original reference generation required")
        pair = (descriptor["frame"], descriptor["group"])
        if pair in pairs or any(
            descriptor[key] != descriptors[0][key]
            for key in ("reference", "generation", "clock")
        ):
            raise ValueError(
                "Distinct frame/group pairs in the SAME foreground reference and clock required"
            )
        pairs.add(pair)
    supplied = value["declaration"]
    profile = scene.get("site_profile")
    if profile is None:
        raise ValueError("Capture setup requires an explicit rigid-site scene")
    profile = json.loads(canonical(profile))
    joint = profile["format"] == JOINT_FORMAT
    required = {"positions" if batch else "position", "frame_priors"} | (
        {"joint_prior"} if joint else set()
    )
    if not isinstance(supplied, dict) or set(supplied) != required:
        raise ValueError(
            "Explicit position, every frame-hypothesis prior and, for a joint scene, "
            "the COMPLETE joint prior table required"
        )
    old_joint_prior = profile.get("joint_prior")
    if joint:
        profile["joint_prior"] = supplied["joint_prior"]
    hypotheses = profile["frame_hypotheses"]
    positions = (
        supplied["positions"] if batch else {descriptor["group"]: supplied["position"]}
    )
    priors = (
        supplied["frame_priors"]
        if batch
        else {descriptor["frame"]: supplied["frame_priors"]}
    )
    if not isinstance(positions, dict) or set(positions) != {
        d["group"] for d in descriptors
    }:
        raise ValueError("Supply exactly EVERY requested placement declaration")
    if not isinstance(priors, dict) or set(priors) != {d["frame"] for d in descriptors}:
        raise ValueError("Supply exactly EVERY requested frame's explicit priors")
    previous = {}
    for frame, frame_priors in priors.items():
        if not isinstance(frame_priors, dict) or set(frame_priors) != set(hypotheses):
            raise ValueError(
                "Supply one explicit frame prior for EVERY joint hypothesis"
            )
        previous[frame] = {}
        for key, hypothesis in hypotheses.items():
            prior = frame_priors[key]
            if not isinstance(prior, dict) or set(prior) != {
                "rotation",
                "translation_mean",
                "translation_covariance",
            }:
                raise ValueError(
                    "Explicit rotation and translation mean/covariance required"
                )
            previous[frame][key] = hypothesis["frames"].get(frame)
            hypothesis["frames"][frame] = {
                **prior,
                "reference": descriptors[0]["reference"],
                "generation": descriptors[0]["generation"],
            }
    old_positions = {group: profile["positions"].get(group) for group in positions}
    profile["positions"].update(positions)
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
        descriptor_key: descriptors if batch else descriptor,
        "previous_frame_priors": previous if batch else previous[descriptor["frame"]],
        "previous_positions" if batch else "previous_position": old_positions
        if batch
        else old_positions[descriptor["group"]],
        "positions" if batch else "position": positions
        if batch
        else positions[descriptor["group"]],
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
