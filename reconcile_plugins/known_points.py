"""Explicit known correspondences, independent of any estimator or finite belief.

This policy declares identities; it does not infer probabilities for alternatives.
Numerical pose estimation belongs to its separate application adapter.
"""

import json

from reconcile.core import canonical, identifier

FORMAT = "labspace-known-point-scene-v1"
SPATIAL_FORMAT = "labspace-known-spatial-scene-v1"
FORMATS = (FORMAT, SPATIAL_FORMAT)


class KnownPoints:
    def __init__(self, value):
        raw = canonical(value)
        if len(raw) > 2 * 1024 * 1024:
            raise ValueError("Known-point declaration exceeds 2 MiB")
        value = json.loads(raw)
        if set(value) != {"format", "id", "bindings"} or value["format"] not in FORMATS:
            raise ValueError("Complete known-point declaration required")
        identifier(value["id"])
        bindings = value["bindings"]
        if not isinstance(bindings, dict) or not 1 <= len(bindings) <= 128:
            raise ValueError("Declare 1..128 named groups")
        for group, slots in bindings.items():
            identifier(group)
            if not isinstance(slots, dict) or not 1 <= len(slots) <= 128:
                raise ValueError("Declare 1..128 slots per group")
            for slot, feature in slots.items():
                identifier(slot)
                identifier(feature)
        if len({f for s in bindings.values() for f in s.values()}) > 128:
            raise ValueError("At most 128 referenced point features")
        self.definition = value

    def interpretation(self, solution):
        return {
            "kind": "known-continuous",
            "bindings": json.loads(canonical(self.definition["bindings"])),
            "marginals": {},
            "condition_labels": {"declared": "Declared correspondences"},
            "meaning": "Declared identities; joint continuous poses, no alternative probabilities",
        }
