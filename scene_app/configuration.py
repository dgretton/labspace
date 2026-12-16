"""Explicit scene revisions in the existing owned application journal."""

import hashlib
import json

from nestbox.schema import model_pb2 as pb
from nestbox.schema.reference_frames import FIELDS, context, from_definition
from nestbox.solver.spatial import SpatialGraph

from reconcile.core import canonical, identifier

MAX_REVISIONS = 32
MAX_REVISION_BYTES = 6 * 1024 * 1024
JOURNAL_BYTES = 64 * 1024 * 1024


def digest(value):
    return hashlib.sha256(canonical(value)).hexdigest()


def request(value):
    raw = canonical(value)
    if len(raw) > MAX_REVISION_BYTES:
        raise ValueError("Scene revision exceeds 6 MiB")
    value = json.loads(raw)
    base = {"operation_id", "expected_scene_sha256", "scene", "geometry"}
    if set(value) not in (base, base | {"definition", "expected_definition_sha256"}):
        raise ValueError("Exact scene revision declaration required")
    identifier(value["operation_id"])
    expected = value["expected_scene_sha256"]
    if (
        not isinstance(expected, str)
        or len(expected) != 64
        or any(c not in "0123456789abcdef" for c in expected)
        or not isinstance(value["scene"], dict)
        or len(canonical(value["scene"])) > 2 * 1024 * 1024
    ):
        raise ValueError("Exact current hash and bounded explicit scene required")
    if "definition" in value:
        expected = value["expected_definition_sha256"]
        if (
            not isinstance(value["definition"], dict)
            or len(canonical(value["definition"])) > 2 * 1024 * 1024
            or not isinstance(expected, str)
            or len(expected) != 64
            or any(c not in "0123456789abcdef" for c in expected)
        ):
            raise ValueError(
                "Bounded complete definition and exact current hash required"
            )
    return value


def extend_definition(previous, value):
    """Append poses, contexts and spatial features; preserve all old assumptions."""
    if "definition" not in value:
        return previous
    if hashlib.sha256(previous).hexdigest() != value["expected_definition_sha256"]:
        raise ValueError("Numerical definition revision basis changed")
    current, proposed = json.loads(previous), value["definition"]
    raw = canonical(proposed)
    graph = SpatialGraph.from_definition(raw)
    graph.seal_private_history()
    excluded = {"format", "frames", "reference_frames", "landmarks", "fixed_landmarks"}
    if {k: v for k, v in current.items() if k not in excluded} != {
        k: v for k, v in proposed.items() if k not in excluded
    }:
        raise ValueError(
            "Definition extension must preserve all existing model assumptions"
        )
    allowed_formats = (current["format"], "nestbox.spatial-definition/v6")
    if current["format"] != "nestbox.spatial-definition/v6":
        allowed_formats += ("nestbox.spatial-definition/v5",)
    if proposed["format"] not in allowed_formats:
        raise ValueError("Definition extension cannot downgrade the format")

    def landmarks(document):
        return {
            pb.Landmark.FromString(bytes.fromhex(raw)).id: raw
            for raw in document["landmarks"]
        }

    old_features, new_features = landmarks(current), landmarks(proposed)
    old_fixed, new_fixed = (
        set(current.get("fixed_landmarks", [])),
        set(proposed.get("fixed_landmarks", [])),
    )
    if (
        (new_features.keys() - old_features.keys() and len(new_features) > 128)
        or any(new_features.get(k) != v for k, v in old_features.items())
        or new_fixed & old_features.keys() != old_fixed
        or any(
            pb.Landmark.FromString(bytes.fromhex(raw)).kind
            not in (pb.Landmark.POINT, pb.Landmark.UNIT_DIRECTION)
            for name, raw in new_features.items()
            if name not in old_features
        )
    ):
        raise ValueError(
            "Extension preserves old features/fixed choices and only adds points or unit directions (128 total)"
        )

    def frames(document):
        return {
            pb.Frame.FromString(bytes.fromhex(row["definition"])).id: row
            for row in document["frames"]
        }

    old, new = frames(current), frames(proposed)
    if len(new) > 128 or any(new.get(k) != v for k, v in old.items()):
        raise ValueError(
            "Extension requires unchanged old frames and at most 128 total frames"
        )

    def bindings(document):
        return {
            tuple(row[k] for k in FIELDS): row
            for row in document.get("reference_frames", [])
        }

    old_bindings, new_bindings = bindings(current), bindings(proposed)
    if any(new_bindings.get(k) != v for k, v in old_bindings.items()):
        raise ValueError("Recorded-context bindings cannot be removed or rebound")
    return raw


def reference_coverage(previous, proposed, originals):
    """A newly closed table must account for then-available old frame contexts.

    Check original identities, never posterior eligibility or fitted agreement.
    Later unregistered arrivals may still wait; this is not a past-time replay test.
    """
    mapping = from_definition(proposed)
    if mapping is None or previous == proposed:
        return
    frames = {
        pb.Frame.FromString(bytes.fromhex(row["definition"])).id
        for row in json.loads(previous)["frames"]
    }
    for raw in originals:
        original = pb.Observation.FromString(raw)
        if original.native_frame in frames and context(original) not in mapping:
            raise ValueError(
                "Extension omits a then-available original reference context"
            )


def initial(binding):
    return {
        "revision": 0,
        "scene_sha256": binding["scene_sha256"],
        "revision_sha256": digest(binding),
        "operation_id": None,
    }


def event(value, current):
    value = request(value)
    if value["expected_scene_sha256"] != current["scene_sha256"]:
        raise ValueError("Scene revision basis changed")
    if current["revision"] >= MAX_REVISIONS:
        raise ValueError("Scene revision history is full; preserve it")
    result = {
        "type": "scene-revision-v1",
        "request": value,
        "revision": current["revision"] + 1,
        "previous_revision_sha256": current["revision_sha256"],
        "scene_sha256": digest(value["scene"]),
    }
    if "definition" in value:
        result["definition_sha256"] = digest(value["definition"])
    elif "definition_sha256" in current:
        result["definition_sha256"] = current["definition_sha256"]
    result["revision_sha256"] = digest(result)
    return result


def receipt(record):
    return {
        "accepted": True,
        "operation_id": record["request"]["operation_id"],
        "revision": record["revision"],
        "scene_sha256": record["scene_sha256"],
        "revision_sha256": record["revision_sha256"],
        **(
            {"definition_sha256": record["definition_sha256"]}
            if "definition_sha256" in record
            else {}
        ),
    }
