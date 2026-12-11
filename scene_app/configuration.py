"""Explicit scene revisions in the existing owned application journal."""

import hashlib
import json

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
    if set(value) != {"operation_id", "expected_scene_sha256", "scene", "geometry"}:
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
    return value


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
    result["revision_sha256"] = digest(result)
    return result


def receipt(record):
    return {
        "accepted": True,
        "operation_id": record["request"]["operation_id"],
        "revision": record["revision"],
        "scene_sha256": record["scene_sha256"],
        "revision_sha256": record["revision_sha256"],
    }
