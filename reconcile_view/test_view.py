import json
import subprocess
import threading
from copy import deepcopy
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import Request, urlopen

import numpy as np
import pytest

from reconcile import Journal, Reconciler
from reconcile.core import canonical
from reconcile.journal import decode_journal
from reconcile_plugins.declared_sites import GATES, DeclaredSiteGates
from reconcile_view.server import ASSETS, Inspection, Server

CONTEXT = {
    "session": "synthetic-source",
    "reference": "synthetic-reference",
    "generation": 0,
}
DECLARATION = {
    "entities": {
        "placement": {"options": ["site-a", "site-b"], "required_gates": GATES}
    },
    "unmatched_before_ask": 2,
    "max_prompts_per_context": 1,
}


def context():
    return {"id": "context", "kind": "context", "context": CONTEXT}


def claim(identifier="geometry", **gates):
    return {
        "id": identifier,
        "kind": "claim",
        "entity": "placement",
        "context": deepcopy(CONTEXT),
        "sources": ["original-1", "original-2"],
        "candidates": {
            "site-a": {
                "shape": "pass",
                "stillness": "pass",
                "assignment": "pass",
                "consistency": "unknown",
                **gates,
            },
            "site-b": {"assignment": "fail"},
        },
    }


def test_live_writer_read_only_history_and_context_change(tmp_path):
    path = tmp_path / "beliefs.jsonl"
    observer = Inspection(path)
    assert observer.read()["snapshot"] is None
    with Journal(path) as journal:
        core = Reconciler(DECLARATION, journal=journal)
        core.submit(context())
        core.submit(claim())
        before = path.read_bytes(), path.stat().st_mtime_ns
        first = observer.read()
        assert first["delivery"] == "available"
        e = first["snapshot"]["entities"]["placement"]
        assert e["status"] == "hypothesised" and e["waiting_for"] == ["consistency"]
        assert e["evidence"][0]["sources"] == ["original-1", "original-2"]
        assert not any(p["kind"] == "commit" for p in e["proposals"])
        assert observer.read() == first
        assert (path.read_bytes(), path.stat().st_mtime_ns) == before
        with pytest.raises(BlockingIOError):
            Journal(path)
        core.submit(
            {
                "id": "reference-change",
                "kind": "context",
                "context": {**CONTEXT, "generation": 1},
            }
        )
        second = observer.read()
        assert second["snapshot"]["entities"]["placement"]["status"] == "stale"
        assert second["snapshot"]["context"]["generation"] == 1
        assert (
            second["snapshot"]["entities"]["placement"]["evidence"][0]["context"]
            == CONTEXT
        )
    assert Inspection(path).read() == second


def test_partial_corrupt_replaced_or_shrunk_source_never_looks_current(tmp_path):
    path = tmp_path / "beliefs.jsonl"
    with Journal(path) as journal:
        core = Reconciler(DECLARATION, journal=journal)
        core.submit(context())
    observer = Inspection(path)
    good = observer.read()["snapshot"]
    original = path.read_bytes()
    # Simulate an in-progress external append; the observer never repairs it.
    with path.open("ab") as file:
        file.write(b'{"sequence":2')
    partial = path.read_bytes()
    failed = observer.read()
    assert failed["delivery"] == "unavailable" and failed["snapshot"] == good
    assert path.read_bytes() == partial
    with path.open("ab") as file:
        file.write(b',"event":' + canonical(claim()) + b"}\n")
    recovered = observer.read()
    assert recovered["delivery"] == "available"
    assert recovered["snapshot"]["journal_events"] == 2
    path.write_bytes(original)
    assert "prefix changed" in observer.read()["reason"]
    replacement = tmp_path / "replacement"
    replacement.write_bytes(original)
    replacement.replace(path)
    assert "replaced" in observer.read()["reason"]
    assert observer.read()["snapshot"] == recovered["snapshot"]
    # Explicitly opening another observer is distinct from silently rolling back.
    assert Inspection(path).read()["snapshot"] == good


@pytest.mark.parametrize(
    "bad",
    [
        b'{"format":"other","declaration":{}}\n',
        b'{"format":"reconcile-journal-v1","declaration":{}}\n{"sequence":true,"event":{}}\n',
        b'{"format":"reconcile-journal-v1","declaration":{}}\n{"sequence":2,"event":{}}\n',
    ],
)
def test_decode_refuses_unknown_header_or_sequence(bad):
    with pytest.raises(ValueError):
        decode_journal(bad)


def test_semantic_failure_and_explicit_detail_budgets(tmp_path, monkeypatch):
    import reconcile_view.server as module

    path = tmp_path / "beliefs.jsonl"
    with Journal(path) as journal:
        core = Reconciler(DECLARATION, journal=journal)
        core.submit(context())
        for n in range(18):
            core.submit(claim("claim-" + str(n)))
    observer = Inspection(path)
    first = observer.read()
    e = first["snapshot"]["entities"]["placement"]
    assert e["event_count"] == 18 and len(e["evidence"]) == 16
    assert e["proposal_count"] == 36 and len(e["proposals"]) == 16
    assert e["evidence"][0]["id"] == "claim-2"
    with path.open("ab") as file:
        event = claim("bad")
        event["context"]["generation"] = 3
        file.write(canonical({"sequence": 20, "event": event}) + b"\n")
    bad = observer.read()
    assert bad["delivery"] == "unavailable" and bad["snapshot"] == first["snapshot"]
    monkeypatch.setattr(module, "MAX_BYTES", 20)
    assert "byte budget" in Inspection(path).read()["reason"]
    assert len(path.read_bytes()) > 20


def numerical_report():
    """New synthetic coordinates and explicit test model, not a recorded-run replay."""
    names = [f"joint-{i}" for i in range(25)]
    points = np.array([[i % 5, i // 5, (i * i) % 7] for i in range(25)]) * 0.01
    config = {
        "wire": {
            "hand_fiducial": {"joints_local_m": dict(zip(names, points.tolist()))}
        },
        "sites": {"declared-site": [0, 0, 0]},
        "noise": {
            "joint_names": names,
            "center_m": points.mean(0).tolist(),
            "within_covariance_m2": [(0.0001 * np.eye(3)).tolist()] * 25,
            "shared_view_covariance": np.zeros((6, 6)).tolist(),
            "shared_shape_loading_m": np.zeros((75, 1)).tolist(),
        },
    }
    policy = {
        "id": "synthetic-view-141",
        "minimum_samples": 15,
        "minimum_span_ms": 1900,
        "window_ms": 2000,
        "maximum_gap_ms": 250,
        "shape_rms_m": 0.01,
        "joint_residual_m": 0.028,
        "spread90_m": 0.004,
        "latest_displacement_m": 0.004,
    }
    rows = []
    for k in range(21):
        observed = (
            points + [2, 1, -3] + np.sin(np.arange(75).reshape(25, 3) + k) * 0.00001
        )
        rows.append(
            {
                "format": "labspace-vantage-acquisition-v1",
                "kind": "hand",
                "mode": "hand_fiducial",
                "id": f"new-141-{k}",
                "session": "new-synthetic-141",
                "reference": {
                    "id": "new-frame-141",
                    "type": "local-floor",
                    "generation": 0,
                },
                "visibility": "visible",
                "tracking_interruption_count": 0,
                "source": {"handedness": "left", "runtime_id": 1},
                "clocks": {"time_origin_ms": 1000000, "performance_now_ms": 100 * k},
                "joints": [
                    {
                        "name": n,
                        "position_m": p.tolist(),
                        "quaternion_xyzw": [0, 0, 0, 1],
                        "radius_m": 0.01,
                        "emulated_position": False,
                    }
                    for n, p in zip(names, observed)
                ],
            }
        )
    report = DeclaredSiteGates(config, policy).evaluate(
        [{"id": "numerical-placement", "rows": rows}]
    )
    declaration = {
        "entities": {
            "numerical-placement": {
                "options": list(config["sites"]),
                "required_gates": GATES,
            }
        },
        "unmatched_before_ask": 2,
        "max_prompts_per_context": 1,
    }
    return report, declaration


def test_numeric_gate_to_persisted_view_has_no_scripted_consistency_pass(tmp_path):
    report, declaration = numerical_report()
    assert report["assignment"]["status"] == "assigned"
    path = tmp_path / "numeric.jsonl"
    with Journal(path) as journal:
        core = Reconciler(declaration, journal=journal)
        core.submit(report["context_event"])
        for event in report["events"]:
            core.submit(event)
        view = Inspection(path).read()
    e = view["snapshot"]["entities"]["numerical-placement"]
    assert e["status"] == "hypothesised" and e["waiting_for"] == ["consistency"]
    assert e["evidence"][0]["source_count"] == 21
    assert len(e["evidence"][0]["sources"]) == 16
    assert e["evidence"][0]["candidates"]["declared-site"]["consistency"] == "unknown"
    assert all(p["kind"] in {"hold", "observe"} for p in e["proposals"])
    response = tmp_path / "numerical-view.json"
    response.write_bytes(canonical(view))
    subprocess.run(
        [
            "node",
            "--experimental-vm-modules",
            "reconcile_view/client.test.mjs",
            str(response),
        ],
        cwd=Path(__file__).resolve().parents[1],
        check=True,
        capture_output=True,
        text=True,
    )


def test_loopback_routes_and_read_only_methods(tmp_path):
    path = tmp_path / "missing.jsonl"
    server = Server(0, Inspection(path))
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    base = f"http://127.0.0.1:{server.server_port}"
    try:
        with urlopen(base + "/state?check=1", timeout=2) as response:
            assert json.load(response)["snapshot"] is None
            assert response.headers["Cache-Control"] == "no-store"
        for route in ASSETS:
            with urlopen(base + route, timeout=2) as response:
                assert response.status == 200 and response.read()
        for route in ["/../reconcile/core.py", "/arbitrary", "/state/other"]:
            with pytest.raises(HTTPError) as error:
                urlopen(base + route, timeout=2)
            assert error.value.code == 404
        with pytest.raises(HTTPError) as error:
            urlopen(Request(base + "/state", data=b"{}", method="POST"), timeout=2)
        assert error.value.code == 405 and not path.exists()
    finally:
        server.shutdown()
        server.server_close()
        thread.join()
