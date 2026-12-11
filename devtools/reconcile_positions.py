"""Run an explicit saved rigid-position fixture, without Nestbox or network IO."""

import argparse
import hashlib
import itertools
import json
import math
from copy import deepcopy
from pathlib import Path

from reconcile.core import canonical
from reconcile.posterior import PosteriorReconciler
from reconcile_plugins.rigid_positions import RigidPositionsModel


def definition_for(fixture):
    definition = deepcopy(fixture["definition"])
    prior = fixture["finite_prior"]
    angles = prior["yaw_degrees"]
    if (
        not isinstance(angles, list)
        or not 1 <= len(angles) <= 360
        or len(set(angles)) != len(angles)
        or any(
            type(a) not in (int, float) or not math.isfinite(a) or not 0 <= a < 360
            for a in angles
        )
        or prior["site_assignments"]
        != "All Cartesian products, including repeated sites"
    ):
        raise ValueError("Explicit bounded finite yaw and assignment prior required")
    slots, sites = definition["positions"], definition["sites"]
    if (
        not 1 <= len(slots) <= 3
        or not 1 <= len(sites) <= 3
        or len(angles) * len(sites) ** len(slots) > 4096
    ):
        raise ValueError("Bounded position/condition catalog required")
    conditions = {}
    for k, angle in enumerate(angles):
        a = math.radians(angle)
        c, s = math.cos(a), math.sin(a)
        for j, chosen in enumerate(itertools.product(sites, repeat=len(slots))):
            conditions[f"rotation-{k:03d}-sites-{j:02d}"] = {
                "prior": prior["weight_per_condition"],
                "rotation": [[c, 0, s], [0, 1, 0], [-s, 0, c]],
                "assignment": dict(zip(slots, chosen, strict=True)),
            }
    definition["conditions"] = conditions
    return definition


def run_fixture(fixture):
    definition = definition_for(fixture)
    model = RigidPositionsModel(definition)
    reconciler = PosteriorReconciler(model)
    claims, previous, prefixes = [], {}, []
    for record in fixture["records"]:
        raw_id = "declared-" + hashlib.sha256(canonical(record)).hexdigest()
        previous[record["id"]] = raw_id
        claims.append(
            {
                "id": raw_id,
                "kind": "original declared-label audit",
                "position": record["id"],
                "site": record["declared_label_audit"],
                "sources": record["sources"],
            }
        )
    for record in fixture["records"]:
        reconciler.submit(record)
        p = reconciler.infer()
        assignment = definition["conditions"][p.best]["assignment"]
        marginals = {
            rid: {
                site: math.fsum(
                    prob
                    for k, prob in p.probabilities
                    if definition["conditions"][k]["assignment"][rid] == site
                )
                for site in definition["sites"]
            }
            for rid in definition["positions"]
        }
        prefixes.append(
            {
                "basis_sha256": p.basis_sha256,
                "model_sha256": p.model_sha256,
                "used": p.used,
                "waiting": p.waiting,
                "joint_MAP": assignment,
                "marginals": marginals,
                "probabilities": p.probabilities,
            }
        )
        for rid in p.used:
            claim = {
                "kind": "provisional local interpretation",
                "position": rid,
                "site": assignment[rid],
                "basis_sha256": p.basis_sha256,
                "model_sha256": p.model_sha256,
                "supersedes": previous[rid],
                "marginals": marginals[rid],
            }
            claim["id"] = (
                "interpretation-" + hashlib.sha256(canonical(claim)).hexdigest()
            )
            claims.append(claim)
            previous[rid] = claim["id"]
    return {
        "meaning": "Conditional finite-model posterior and local interpretation history; no wire proposal, admission or physical-confidence claim",
        "source": fixture.get("source"),
        "prefixes": prefixes,
        "interpretations": claims,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--fixture", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    with args.fixture.open("rb") as source:
        raw = source.read(2 * 1024 * 1024 + 1)
    if len(raw) > 2 * 1024 * 1024:
        raise ValueError("Fixture exceeds 2 MiB")
    result = run_fixture(json.loads(raw))
    with args.output.open("x") as output:
        output.write(json.dumps(result, indent=2) + "\n")


if __name__ == "__main__":
    main()
