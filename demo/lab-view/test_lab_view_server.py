import hashlib
import importlib.util
import json
import threading
import urllib.request
from copy import deepcopy
from http.server import ThreadingHTTPServer
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location("combined_server", HERE / "server.py")
server = importlib.util.module_from_spec(spec)
spec.loader.exec_module(server)


def setup(tmp_path):
    now = [0.0]
    s = server.Session(
        tmp_path / "run",
        10,
        10,
        config=server.VANTAGE / "resources/vantage-20261207-conditional.json",
        worker=False,
        clock=lambda: now[0],
    )
    ref = {"id": "new-reference", "type": "local-floor", "generation": 0}
    s.start(
        {
            "session": s.id,
            "owner": "o",
            "configuration": {
                "reference": ref,
                "resource_sha256": s.config_hash,
                "hand_fiducial_policy_sha256": s.models["hand_fiducial_sha256"],
            },
        }
    )
    joints = [
        {
            "name": name,
            "position_m": p,
            "quaternion_xyzw": [0, 0, 0, 1],
            "radius_m": 0.01,
            "emulated_position": False,
        }
        for name, p in s.models["hand_fiducial"]["template"].items()
    ]
    row = {
        "format": "labspace-arm-joints-v1",
        "kind": "hand",
        "role": "arm",
        "id": "a",
        "session": s.id,
        "reference": ref,
        "visibility": "visible",
        "source": {"handedness": "left", "runtime_id": 1},
        "joints": joints,
        "monotonic_ms": 2000,
        "t_ms": 1002000,
        "clocks": {
            "wallclock_ms": 1002000,
            "time_origin_ms": 1000000,
            "callback_timestamp_ms": 2000,
            "performance_now_ms": 2000,
        },
        "admission": {
            "accepted": True,
            "ready_at_ms": 0,
            "policy_sha256": s.models["hand_fiducial_sha256"],
        },
    }
    return s, row, now


def packet(s, rows, seq=0):
    return json.dumps(
        {"session": s.id, "owner": "o", "seq": seq, "records": rows}
    ).encode()


def test_shared_archive_separate_estimation_and_deadline(tmp_path):
    s, arm, now = setup(tmp_path)
    try:
        deck = deepcopy(arm)
        for key in ["role", "admission"]:
            del deck[key]
        deck.update(
            id="d",
            format="labspace-vantage-acquisition-v1",
            mode="hand_fiducial",
            site_id=next(iter(s.config["sites"])),
            view_id="deck-view",
        )
        raw = packet(s, [deck, arm])
        ack = s.ingest(raw)
        assert ack["records"] == 2 and ack["sha256"] == hashlib.sha256(raw).hexdigest()
        assert (s.output / "packets/000000.json").read_bytes() == raw
        assert len(s.windows["deck-view"]) == 1
        assert len(s.windows) == 1 and not s.groups
        assert s.ingest(raw) == ack
        for mutate in [
            lambda r: r["reference"].update(id="old"),
            lambda r: r["admission"].update(accepted=False),
            lambda r: r["joints"][0].update(emulated_position=True),
            lambda r: r["clocks"].update(wallclock_ms=float("nan")),
            lambda r: r["joints"].pop(),
        ]:
            bad = deepcopy(arm)
            mutate(bad)
            with pytest.raises(ValueError):
                s.ingest(packet(s, [bad], 1))
        now[0] = 10
        with pytest.raises(ValueError, match="Closed"):
            s.ingest(packet(s, [arm], 1))
        assert s.ingest(raw) == ack
    finally:
        s.close()


def test_loopback_routes_only(tmp_path):
    s, _, _ = setup(tmp_path)
    http = ThreadingHTTPServer(("127.0.0.1", 0), server.Handler)
    http.state = s
    thread = threading.Thread(target=http.serve_forever)
    thread.start()
    try:
        for name in [
            "",
            "client.mjs",
            "display.mjs",
            "conductor-link.mjs",
            "hand_fiducial.mjs",
            "arm-window.mjs",
            "measurement-accept.mjs",
            "arm-view/geometry.mjs",
            "geometry.mjs",
            "resource-view.mjs",
            "stream.mjs",
            "shared/view.mjs",
            "shared/interaction.mjs",
            "shared/point.mjs",
            "shared/controllers.mjs",
            "resource",
            "models",
            "estimate",
            "session",
        ]:
            with urllib.request.urlopen(
                f"http://127.0.0.1:{http.server_port}/{name}?v=test"
            ) as r:
                assert r.status == 200 and r.read()
        with pytest.raises(urllib.error.HTTPError) as e:
            urllib.request.urlopen(f"http://127.0.0.1:{http.server_port}/../server.py")
        assert e.value.code == 404
    finally:
        http.shutdown()
        thread.join()
        http.server_close()
        s.close()


def continuation(s, owner="new-page", reference_id="new-frame"):
    return {
        "session": s.id,
        "owner": owner,
        "previous_owner": s.owner,
        "previous_context_revision": len(s.contexts),
        "configuration": {
            **s.contexts[-1]["configuration"],
            "reference": {"id": reference_id, "generation": 0, "type": "local-floor"},
        },
    }


def test_reload_and_reset_archive_old_binding_preserve_deadline(tmp_path):
    s, arm, now = setup(tmp_path)
    try:
        original_start = (s.output / "start.json").read_bytes()
        s.ingest(packet(s, [arm]))
        old_result = {
            "reference": deepcopy(s.reference),
            "input_revision": 1,
            "test": "historical",
        }
        s.result = old_result
        s.groups["old-view"] = {"id": "old-view"}
        now[0] = 3
        request = continuation(s)
        receipt = s.start(request)
        assert receipt["remaining_s"] == 7
        assert receipt["next_sequence"] == 1 and receipt["context_revision"] == 2
        assert s.deadline == 10 and not s.groups and s.result is None
        assert (s.output / "start.json").read_bytes() == original_start
        assert (
            json.loads((s.output / "contexts/000001.json").read_bytes())[
                "historical_alignment"
            ]
            == old_result
        )
        assert s.start(request) == receipt  # exact retry, no second takeover
        with pytest.raises(ValueError, match="continuation"):
            s.start(
                {
                    **request,
                    "owner": "stale-page",
                    "configuration": {
                        **request["configuration"],
                        "reference": {
                            "id": "other",
                            "type": "local-floor",
                            "generation": 0,
                        },
                    },
                }
            )
        with pytest.raises(ValueError):
            s.ingest(packet(s, [arm], 1))  # old owner/frame cannot append
        new_row = deepcopy(arm)
        new_row["reference"] = deepcopy(s.reference)
        new_row["id"] = "new-row"
        raw = json.dumps(
            {"session": s.id, "owner": s.owner, "seq": 1, "records": [new_row]}
        ).encode()
        assert s.ingest(raw)["seq"] == 1
        assert (
            json.loads((s.output / "packets/000000.json").read_bytes())["records"][0][
                "reference"
            ]
            == arm["reference"]
        )
        reset = s.start(continuation(s, owner=s.owner, reference_id="reset-frame"))
        assert reset["next_sequence"] == 2 and reset["context_revision"] == 3
        assert s.info()["phase"] == "active"
        with pytest.raises(ValueError, match="reused"):
            s.start(continuation(s, reference_id=arm["reference"]["id"]))
        now[0] = 10
        with pytest.raises(ValueError, match="active run"):
            s.start(continuation(s, reference_id="after-deadline"))
        assert s.info()["phase"] == "closed"
    finally:
        s.close()


def test_request_unknown_survives_takeover_and_cannot_clear_from_old_owner(tmp_path):
    s, _, _ = setup(tmp_path)
    try:
        request = {
            "kind": "event",
            "type": "conductor-request",
            "request_id": "request-a",
            "action": "move",
        }
        s.ingest(packet(s, [request]))
        assert s.info()["command_unresolved"] == "request-a"
        resumed = s.start(continuation(s))
        assert resumed["command_unresolved"] == "request-a"
        reply = {
            "kind": "event",
            "type": "conductor-reply",
            "request_id": "request-a",
            "reply": {"sent": True},
        }
        with pytest.raises(ValueError):
            s.ingest(packet(s, [reply], 1))
        assert s.info()["command_unresolved"] == "request-a"
    finally:
        s.close()


def test_context_archive_budget_refuses_without_takeover(tmp_path):
    s, _, _ = setup(tmp_path)
    try:
        s.context_bytes = 16 * 1024 * 1024
        with pytest.raises(ValueError, match="budget"):
            s.start(continuation(s))
        assert s.owner == "o" and len(s.contexts) == 1
    finally:
        s.close()


@pytest.mark.parametrize("fails", [False, True])
def test_solver_completion_after_reset_cannot_retag_or_clear_current(
    tmp_path, monkeypatch, fails
):
    # Only the asynchronous publication boundary is stubbed; no numerical result
    # or passing consistency is claimed by this concurrency test.
    s, _, _ = setup(tmp_path)
    entered, finish = threading.Event(), threading.Event()
    old_reference = deepcopy(s.reference)

    def blocked(*args, **kwargs):
        entered.set()
        assert finish.wait(5)
        if fails:
            raise ValueError("old-context failure")
        return {"status": "ambiguous", "test": "publication boundary"}

    monkeypatch.setattr(server.vantage, "score_assignments", blocked)
    s.assignment_mode = "infer"
    s.groups["old"] = {
        "id": "old",
        "placement_id": "placement-1",
        "clocks": [{"performance_now_ms": 1}],
    }
    s.thread = threading.Thread(target=s.work)
    s.thread.start()
    try:
        s.changed.set()
        assert entered.wait(5)
        s.start(continuation(s))
        current = {"reference": deepcopy(s.reference), "test": "new-context sentinel"}
        s.result = current
        finish.set()
        # Wait for the owned worker to complete its one publication attempt.
        for _ in range(100):
            if not s.busy:
                break
            threading.Event().wait(0.01)
        assert not s.busy and s.result == current and s.solve_error is None
        if not fails:
            saved = json.loads((s.output / "assignments/000001.json").read_bytes())
            assert saved["reference"] == old_reference and saved["requested_by"] == "o"
        assert s.assignment is None
    finally:
        finish.set()
        s.close()


def test_bridge_host_wiring_as_source_only():
    # Read the host wiring without importing the bridge, driver, or live wrapper.
    import ast

    tree = ast.parse((HERE.parent / "arm-conductor/server.py").read_text())
    bridge = [
        n
        for n in ast.walk(tree)
        if isinstance(n, ast.Call)
        and isinstance(n.func, ast.Name)
        and n.func.id == "RoArmBridge"
    ]
    assert len(bridge) == 1
    assert any(
        k.arg == "ssh_host"
        and isinstance(k.value, ast.Attribute)
        and k.value.attr == "ssh_host"
        for k in bridge[0].keywords
    )
    flag = [
        n
        for n in ast.walk(tree)
        if isinstance(n, ast.Call)
        and n.args
        and isinstance(n.args[0], ast.Constant)
        and n.args[0].value == "--roarm-ssh-host"
    ]
    assert len(flag) == 1
    assert any(
        k.arg == "default"
        and isinstance(k.value, ast.Constant)
        and k.value.value == "roarm"
        for k in flag[0].keywords
    )
