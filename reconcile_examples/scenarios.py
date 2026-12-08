"""A state-machine harness with recorded bindings and explicitly injected gate cases.

Does not refit archived measurements, start capture, fetch hardware or execute plans.
"""

import argparse
import hashlib
import json
from pathlib import Path
from time import perf_counter

from reconcile import Journal, Reconciler


def recorded_bindings(run):
    selected, seen, scanned = [], set(), 0
    for path in sorted((run / "packets").glob("[0-9]*.json")):
        if path.name.endswith(".receipt.json"):
            continue
        size = path.stat().st_size
        scanned += size
        if size > 2 * 1024 * 1024 or scanned > 64 * 1024 * 1024:
            raise ValueError("Recorded input exceeds existing packet/run bounds")
        raw = path.read_bytes()
        packet = json.loads(raw)
        for row in packet["records"]:
            if row.get("kind") != "hand" or row["view_id"] in seen:
                continue
            if row["mode"] != "hand_fiducial":
                raise ValueError("Unexpected current acquisition mode")
            seen.add(row["view_id"])
            ref = row["reference"]
            selected.append(
                {
                    "source": row["id"],
                    "view": row["view_id"],
                    "hint": row["site_id"],
                    "packet": str(path),
                    "sha256": hashlib.sha256(raw).hexdigest(),
                    "context": {
                        "session": packet["session"],
                        "reference": ref["id"],
                        "generation": ref["generation"],
                    },
                }
            )
            if len(selected) == 3:
                return selected
    if not selected:
        raise ValueError("No current-format recorded hand rows")
    return selected


def synthetic_binding(run):
    with (run / "observations.jsonl").open("rb") as stream:
        raw = stream.readline(64 * 1024 + 1)
    if len(raw) > 64 * 1024:
        raise ValueError("Synthetic scenario row exceeds 64 KiB")
    row = json.loads(raw)
    if row.get("synthetic") is not True:
        raise ValueError("Synthetic source must be labelled")
    ref = row["reference"]
    return {
        "source": row["id"],
        "sha256": hashlib.sha256(raw).hexdigest(),
        "path": str(run / "observations.jsonl"),
        "context": {
            "session": row["session"],
            "reference": ref["id"],
            "generation": ref["generation"],
        },
    }


def run_scenarios(recorded, synthetic, declared_sites, output):
    output.mkdir(parents=True, exist_ok=False)
    results = []

    def run(name, binding, cases, expected, options, *, resume=False):
        declaration = {
            "entities": {
                "object": {
                    "options": options,
                    "required_gates": ["shape", "settled", "consistency"],
                }
            },
            "unmatched_before_ask": 2,
            "max_prompts_per_context": 1,
        }
        started = perf_counter()
        with Journal(output / f"{name}.jsonl") as journal:
            reducer = Reconciler(declaration, journal=journal)
            reducer.submit(
                {"id": "context", "kind": "context", "context": binding["context"]}
            )
            confirmed_wrong = 0
            for i, (candidates, truth) in enumerate(cases):
                # Suffixes identify scripted scenarios, not additional physical observations.
                reducer.submit(
                    {
                        "id": f"claim-{i}",
                        "kind": "claim",
                        "entity": "object",
                        "context": binding["context"],
                        "sources": [binding["source"]],
                        "candidates": candidates,
                    }
                )
                state = reducer.snapshot()["entities"]["object"]
                confirmed_wrong += (
                    state["status"] == "confirmed" and state["option"] != truth
                )
            if name == "new-reference":
                reducer.submit(
                    {
                        "id": "synthetic-reset",
                        "kind": "context",
                        "context": {
                            **binding["context"],
                            "generation": binding["context"]["generation"] + 1,
                        },
                    }
                )
            if name == "explicit-absence":
                reducer.submit(
                    {
                        "id": "scripted-absence",
                        "kind": "absence",
                        "entity": "object",
                        "context": binding["context"],
                        "sources": ["scenario/inspection"],
                        "reason": "scripted explicit scoped absence, not tracking silence",
                    }
                )
            saved, plans = reducer.snapshot(), reducer.plans()
        if resume:
            with Journal(output / f"{name}.jsonl") as journal:
                resumed = Reconciler(declaration, journal=journal)
                assert resumed.snapshot() == saved and resumed.plans() == plans
        assert saved["entities"]["object"]["status"] == expected
        assert confirmed_wrong == 0
        results.append(
            {
                "name": name,
                "state": saved,
                "plans": plans,
                "scripted_claim_steps": len(cases),
                "elapsed_reducer_s": perf_counter() - started,
                "ask_proposals": sum(p["kind"] == "ask" for p in plans),
                "confirmed_wrong_in_scripted_cases": confirmed_wrong,
                "resume_checked": resume,
            }
        )

    options = sorted(declared_sites["sites"])
    if not options or any(r["hint"] not in options for r in recorded):
        raise ValueError("Recorded hint is outside the supplied declaration")
    row = recorded[0]
    pending = {
        o: {"shape": "unknown", "settled": "unknown", "consistency": "unknown"}
        for o in options
    }
    run(
        "recorded-awaits-gates",
        row,
        [(pending, None)],
        "hypothesised",
        options,
        resume=True,
    )
    run("new-reference", row, [(pending, None)], "stale", options)
    run("missing-is-unknown", row, [], "unknown", options)
    yes = {"shape": "pass", "settled": "pass", "consistency": "pass"}
    no = {**yes, "consistency": "fail"}
    run(
        "synthetic-supported",
        synthetic,
        [({"a": yes, "b": no}, "a")],
        "confirmed",
        ["a", "b"],
        resume=True,
    )
    run(
        "synthetic-off-target",
        synthetic,
        [({"a": no, "b": no}, None)],
        "conflicting",
        ["a", "b"],
    )
    run(
        "synthetic-ambiguous",
        synthetic,
        [({"a": yes, "b": yes}, None)],
        "conflicting",
        ["a", "b"],
    )
    run("explicit-absence", synthetic, [], "absent", ["a", "b"])
    result = {
        "complete": True,
        "sources": {
            "recorded": recorded,
            "synthetic": synthetic,
            "declaration": declared_sites,
        },
        "scenarios": results,
        "interpretation": "State-transition scaffolding only. Recorded context/source bindings are real; gate outcomes in synthetic cases are injected. No archived numerical replay, calibrated confidence, physical identity or autonomous-resolution performance is established. Ask proposals are not delivered prompts. Reducer time is not observation or resolution latency.",
    }
    (output / "summary.json").write_text(json.dumps(result, indent=2) + "\n")
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--recorded-run", type=Path, required=True)
    parser.add_argument("--synthetic-run", type=Path, required=True)
    parser.add_argument("--config", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    raw = args.config.read_bytes()
    config = json.loads(raw)
    declared_sites = {
        "sites": sorted(config["sites"]),
        "path": str(args.config),
        "sha256": hashlib.sha256(raw).hexdigest(),
    }
    result = run_scenarios(
        recorded_bindings(args.recorded_run),
        synthetic_binding(args.synthetic_run),
        declared_sites,
        args.output,
    )
    print(
        json.dumps(
            {"complete": result["complete"], "scenarios": len(result["scenarios"])}
        )
    )


if __name__ == "__main__":
    main()
