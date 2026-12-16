"""Join verified deck selections without changing their recorded coordinates."""

import json
from copy import deepcopy

import numpy as np


def canonical(value):
    return json.dumps(
        value,
        sort_keys=True,
        allow_nan=False,
        default=lambda x: x.tolist() if isinstance(x, np.ndarray) else x,
    )


def original(value):
    out = deepcopy(value)
    # Legacy selection archives projected only the derived identity. Verification
    # has already checked their raw receipts and ancestry; recover that identity.
    old = out.pop("frame_continuity", None)
    if old:
        out["session"] = old.get(
            "original_session", old.get("source_session", out["session"])
        )
        out["reference"] = deepcopy(
            old.get("original_reference", old["source_reference"])
        )
    return out


def probe_key(p):
    return json.dumps([p["session"], p["reference"], p["name"]], sort_keys=True)


def import_originals(groups, probes, source):
    groups, probes = deepcopy(groups), deepcopy(probes)
    for old in source["groups"].values():
        g = original(old)
        if g["id"] in groups and canonical(groups[g["id"]]) != canonical(g):
            raise ValueError("Imported/current view ID conflict")
        groups[g["id"]] = g
    for old in source["probes"].values():
        p = original(old)
        key = probe_key(p)
        if key in probes and canonical(probes[key]) != canonical(p):
            raise ValueError("Imported/current probe selection conflict")
        probes[key] = p
    contexts = {
        (g["session"], canonical(g["reference"]))
        for g in [*groups.values(), *probes.values()]
    }
    if len(groups) > 128 or len(probes) > 128 or len(contexts) > 16:
        raise ValueError(
            "Joint reference bounds: 16 contexts / 128 windows / 128 probes"
        )
    return groups, probes
