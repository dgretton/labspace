import ast
import copy
from pathlib import Path

import pytest

from reconcile import Journal, Reconciler

CONTEXT = {"session": "session-1", "reference": "reference-1", "generation": 0}
DECLARATION = {
    "entities": {
        "object": {"options": ["a", "b"], "required_gates": ["geometry", "consistency"]}
    },
    "unmatched_before_ask": 2,
    "max_prompts_per_context": 1,
}


def opened(**kwargs):
    reducer = Reconciler(DECLARATION, **kwargs)
    reducer.submit({"id": "context-1", "kind": "context", "context": CONTEXT})
    return reducer


def claim(name="claim-1", *, source="sample-1", chosen="a", ctx=CONTEXT):
    return {
        "id": name,
        "kind": "claim",
        "entity": "object",
        "context": ctx,
        "sources": [source],
        "candidates": {
            option: {
                "geometry": "pass" if option == chosen else "fail",
                "consistency": "pass",
            }
            for option in ("a", "b")
        },
    }


def test_confirm_conflict_withdraw_revise_and_context_change():
    r = opened()
    r.submit(claim())
    assert r.snapshot()["entities"]["object"]["status"] == "confirmed"
    r.submit(claim("contradiction", source="sample-2", chosen="b"))
    assert r.snapshot()["entities"]["object"]["status"] == "conflicting"
    assert r.plans()[-2]["kind"] == "hold"
    r.submit(
        {
            "id": "withdraw",
            "kind": "withdraw",
            "entity": "object",
            "context": CONTEXT,
            "sources": ["sample-2"],
            "reason": "explicit revised interpretation",
        }
    )
    assert any(p["kind"] == "retract" for p in r.plans())
    r.submit(claim("revised", source="sample-2", chosen="b"))
    assert r.snapshot()["entities"]["object"]["option"] == "b"
    ctx2 = {**CONTEXT, "generation": 1}
    r.submit({"id": "context-2", "kind": "context", "context": ctx2})
    assert r.snapshot()["entities"]["object"]["status"] == "stale"
    with pytest.raises(ValueError, match="reference context"):
        r.submit(claim("late", source="late-sample"))
    with pytest.raises(ValueError, match="relabelled"):
        r.submit(claim("relabel", ctx=ctx2))


def test_unknown_ambiguous_and_repeated_sources_do_not_make_confidence_or_prompt_spam():
    r = opened()
    unknown = claim()
    unknown["candidates"]["a"]["consistency"] = "unknown"
    r.submit(unknown)
    assert r.snapshot()["entities"]["object"]["status"] == "hypothesised"
    missing = claim("omitted-alternative", source="sample-2")
    del missing["candidates"]["b"]
    r.submit(missing)
    assert any(
        "evaluate remaining" in reason
        for reason in r.snapshot()["entities"]["object"]["waiting_for"]
    )
    ambiguous = claim("ambiguous", source="sample-3")
    ambiguous["candidates"]["b"]["geometry"] = "pass"
    r.submit(ambiguous)
    assert r.snapshot()["entities"]["object"]["status"] == "conflicting"
    for i, source in enumerate(["repeated", "repeated", "another", "more"]):
        r.submit(claim(f"unmatched-{i}", source=source, chosen=None))
        assert sum(p["kind"] == "ask" for p in r.plans()) == (0 if i < 2 else 1)
    assert all(p["kind"] in {"hold", "observe", "ask"} for p in r.plans())


def test_explicit_absence_is_distinct_from_unknown_measurement():
    r = opened()
    r.submit(
        {
            "id": "absent",
            "kind": "absence",
            "entity": "object",
            "context": CONTEXT,
            "sources": ["inspection"],
            "reason": "explicit scoped absence observation",
        }
    )
    assert r.snapshot()["entities"]["object"]["status"] == "absent"
    assert not any(p["kind"] == "commit" for p in r.plans())


def test_resume_is_idempotent_and_single_writer_and_incomplete_tail_refuses(tmp_path):
    path = tmp_path / "evidence.jsonl"
    with Journal(path) as journal:
        r = opened(journal=journal)
        r.submit(claim())
        before = path.read_bytes()
        assert not r.submit(claim()) and path.read_bytes() == before
        saved, plans = r.snapshot(), r.plans()
        with pytest.raises(BlockingIOError):
            Journal(path)
        bad = claim()
        bad["sources"] = ["other"]
        with pytest.raises(ValueError, match="collision"):
            r.submit(bad)
        assert r.snapshot() == saved and path.read_bytes() == before
    with Journal(path) as journal:
        resumed = Reconciler(DECLARATION, journal=journal)
        assert resumed.snapshot() == saved and resumed.plans() == plans
        changed = copy.deepcopy(DECLARATION)
        changed["entities"]["object"]["options"].append("c")
        with pytest.raises(ValueError, match="declaration differs"):
            Reconciler(changed, journal=journal)
    with path.open("ab") as f:
        f.write(b'{"incomplete":')
    preserved = path.read_bytes()
    with pytest.raises(ValueError, match="Incomplete"):
        Journal(path)
    assert path.read_bytes() == preserved


def test_bad_input_and_budget_refusal_leave_state_and_journal_unchanged(tmp_path):
    with Journal(tmp_path / "journal", max_events=1) as journal:
        r = opened(journal=journal)
        before = r.snapshot(), r.plans(), journal.path.read_bytes()
        with pytest.raises(ValueError, match="budget"):
            r.submit(claim())
        assert (r.snapshot(), r.plans(), journal.path.read_bytes()) == before
    r = opened(max_events=1)
    with pytest.raises(ValueError, match="budget"):
        r.submit(claim())
    r = opened()
    bad = claim()
    bad["candidates"]["invented-option"] = {}
    with pytest.raises(ValueError, match="not declared"):
        r.submit(bad)
    assert r.snapshot()["entities"]["object"]["status"] == "unknown"


def test_core_has_no_domain_imports_or_dynamic_import_escape():
    allowed = {
        "copy",
        "hashlib",
        "json",
        "fcntl",
        "os",
        "pathlib",
        "math",
        "dataclasses",
    }
    for path in Path(__file__).parent.glob("*.py"):
        if path.name.startswith("test_"):
            continue
        for node in ast.walk(ast.parse(path.read_text())):
            if isinstance(node, ast.Import):
                assert all(n.name.split(".")[0] in allowed for n in node.names), path
            if isinstance(node, ast.ImportFrom):
                assert (
                    node.level == 1 and node.module in {"core", "journal", "posterior"}
                ) or (node.level == 0 and node.module.split(".")[0] in allowed), path
            if isinstance(node, ast.Call) and isinstance(node.func, ast.Name):
                assert node.func.id not in {"eval", "exec", "__import__"}, path
