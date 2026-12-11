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


def setup(tmp_path, *, window_limit=128):
    now = [0.0]
    s = server.Session(
        tmp_path / "run",
        10,
        10,
        config=server.VANTAGE / "resources/vantage-20261207-conditional.json",
        worker=False,
        clock=lambda: now[0],
    )
    s.MAX_HAND_WINDOWS = window_limit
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
            "bird.mjs",
            "deck-collection.mjs",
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
        with urllib.request.urlopen(f"http://127.0.0.1:{http.server_port}/models") as r:
            dock = json.load(r)["dock"]
        assert dock == json.loads((s.output / "dock-display.json").read_text())
        assert dock["transfer_sequence"]["accepted_for_motion"] is False
        assert dock["transfer_sequence"]["waypoint"]["forward_of_pickup_m"] == 0.015
        assert dock["transfer_sequence"]["dwell_s"]["settle_above_dropoff"] == 20
        assert dock["transfer_sequence"]["steps"][5]["action"] == "excursion"
        (tmp_path / "actual-dock-response.json").write_text(json.dumps(dock))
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


def deck_rows(s, arm, *, tag, site, shift=(0.0, 0.0, 0.0)):
    import numpy as np

    template = s.config["wire"]["hand_fiducial"]["joints_local_m"]
    rows = []
    for i in range(21):
        row = deepcopy(arm)
        for key in ("role", "admission"):
            row.pop(key)
        row.update(
            id=f"{tag}-{i}",
            reference=deepcopy(s.reference),
            format="labspace-vantage-acquisition-v1",
            mode="hand_fiducial",
            view_id=tag,
            site_id=site,
            placement_id=f"placement-{list(s.config['sites']).index(site) + 1}",
        )
        row["clocks"]["performance_now_ms"] = i * 100
        row["clocks"]["callback_timestamp_ms"] = i * 100
        for joint in row["joints"]:
            joint["position_m"] = (
                np.asarray(template[joint["name"]])
                + s.config["sites"][site]
                + np.asarray([0.25, 0.8, -0.7])
                + shift
                + np.sin(i) * 0.00002
            ).tolist()
        rows.append(row)
    return rows


def current_packet(s, rows):
    return json.dumps(
        {"session": s.id, "owner": s.owner, "seq": len(s.receipts), "records": rows}
    ).encode()


def context_action(s, action="restore-deck", op="restore-157"):
    return {
        "session": s.id,
        "owner": s.owner,
        "reference": deepcopy(s.reference),
        "context_revision": len(s.contexts),
        "context_action": action,
        "operation_id": op,
    }


def wait_result(s):
    import time

    deadline = time.monotonic() + 10
    while time.monotonic() < deadline:
        with s.lock:
            if s.result and s.result["input_revision"] == s.revision:
                return deepcopy(s.result)
            assert s.solve_error is None, s.solve_error
        threading.Event().wait(0.01)
    raise AssertionError("Owned numerical worker did not finish")


def test_actual_restoration_fresh_shift_supersession_and_unchanged_originals(tmp_path):
    import numpy as np

    s, arm, _ = setup(tmp_path)
    try:
        sites = list(s.config["sites"])[:3]
        original = current_packet(
            s,
            [
                r
                for i, site in enumerate(sites)
                for r in deck_rows(s, arm, tag=f"original-157-{i}", site=site)
            ],
        )
        s.ingest(original)
        s.thread = threading.Thread(target=s.work)
        s.thread.start()
        before = wait_result(s)
        assert before["solver_status"] == "STATIONARY"
        old_reference = deepcopy(s.reference)
        old_ids = {i for g in s.groups.values() for i in g["record_ids"]}
        notice = s.start(continuation(s))["reference_notice"]
        assert notice and s.estimate()["reference_notice"] == notice
        assert s.result is None and not s.groups  # No automatic restoration.
        request = context_action(s)
        restored = s.context_action(request)
        assert restored["scope"].startswith("deck only") and "source" not in restored
        assert s.context_action(request) == restored
        assert s.context_action(context_action(s, op="another-click")) == restored
        assert len(s.context_actions) == 1
        assert s.reference_notice is None
        after = wait_result(s)
        assert (
            after["frame_continuity"]["label"]
            == "restored from pre-reset frame (assumed same)"
        )
        np.testing.assert_allclose(
            after["T_quest_vantage"], before["T_quest_vantage"], atol=1e-9
        )
        assert after["reference"] == s.reference and after["reference"] != old_reference
        assert {i for g in s.groups.values() for i in g["record_ids"]} == old_ids
        assert all(
            g["frame_continuity"]["original_reference"] == old_reference
            for g in s.groups.values()
        )
        assert (s.output / "packets/000000.json").read_bytes() == original
        archived = json.loads((s.output / "context-actions/000000.json").read_text())
        assert (
            archived["actor"]["page_owner"] == s.owner
            and archived["actor"]["authenticated_person"] is False
        )
        assert archived["source"]["reference"] == old_reference
        baseline = deepcopy(s.restore_baseline)
        # One fresh 40 mm-shifted view reports that displacement BEFORE its refit.
        s.ingest(
            current_packet(
                s,
                deck_rows(s, arm, tag="fresh-157-a", site=sites[0], shift=(0.04, 0, 0)),
            )
        )
        report = s.estimate()["fresh_comparisons"][0]
        assert abs(report["rms_m"] - 0.04) < 0.0001
        assert report["restored_T_quest_vantage"] == before["T_quest_vantage"]
        assert report["baseline_reference"] == old_reference
        assert "original-157-0" not in s.groups and len(s.groups) == 3
        assert s.restore_baseline == baseline
        mixed = wait_result(s)
        assert len(mixed["frame_continuity"]["sources"]) == 2
        # Further complete current views supersede the remaining restored units.
        for i, site in enumerate(sites[1:], 1):
            s.ingest(
                current_packet(
                    s,
                    deck_rows(
                        s, arm, tag=f"fresh-157-{i}", site=site, shift=(0.04, 0, 0)
                    ),
                )
            )
        fresh = wait_result(s)
        assert "frame_continuity" not in fresh
        assert len(s.fresh_comparisons) == 3
        np.testing.assert_allclose(
            np.asarray(fresh["T_quest_vantage"])[:3, 3],
            np.asarray(before["T_quest_vantage"])[:3, 3] + [0.04, 0, 0],
            atol=0.0001,
        )
        assert len(list((s.output / "context-actions").glob("*.json"))) == 4
        assert (s.output / "packets/000000.json").read_bytes() == original
    finally:
        s.close()


def test_restore_only_explicit_current_context_and_unresolved_blocks(tmp_path):
    s, arm, _ = setup(tmp_path)
    try:
        s.ingest(
            current_packet(
                s,
                deck_rows(s, arm, tag="157-scope", site=next(iter(s.config["sites"]))),
            )
        )
        s.ingest(current_packet(s, [arm]))
        s.start(continuation(s))
        request = context_action(s)
        for field, bad in [
            ("session", "wrong"),
            ("owner", "old"),
            ("context_revision", 1),
            ("reference", arm["reference"]),
        ]:
            with pytest.raises(ValueError, match="current owner/context"):
                s.context_action({**request, field: bad})
        s.command_unresolved = "unresolved-move"
        with pytest.raises(ValueError, match="unresolved"):
            s.context_action(request)
        assert not s.groups and not s.context_actions and s.reference_notice
        # Acknowledge the warning without restoring, even with an unresolved move.
        s.context_action(context_action(s, "acknowledge-reset", "ack-157"))
        assert s.reference_notice is None and not s.groups
        s.command_unresolved = None  # Test setup, never a production recovery action.
        s.context_action(request)
        assert all("role" not in g for g in s.groups.values())
        with pytest.raises(ValueError, match="Changed context action"):
            s.context_action({**request, "context_action": "acknowledge-reset"})
        s.start(continuation(s, reference_id="third-frame"))
        with pytest.raises(ValueError, match="current owner/context"):
            s.context_action(
                request
            )  # An identical historical action is not current authority.
    finally:
        s.close()


def test_repeated_reset_preserves_source_and_original_lineage(tmp_path):
    s, arm, _ = setup(tmp_path)
    try:
        s.ingest(
            current_packet(
                s,
                deck_rows(s, arm, tag="157-chain", site=next(iter(s.config["sites"]))),
            )
        )
        original = deepcopy(s.reference)
        s.start(continuation(s))
        s.start(continuation(s, reference_id="third-empty-frame"))
        s.context_action(context_action(s))
        assert (
            next(iter(s.groups.values()))["frame_continuity"]["original_reference"]
            == original
        )
        s.start(continuation(s, reference_id="fourth-frame"))
        s.context_action(context_action(s, op="second-restore"))
        ancestry = next(iter(s.groups.values()))["frame_continuity"]
        assert ancestry["original_reference"] == original
        assert ancestry["prior_operation_id"] == "restore-157"
        assert len(s.groups) == 1
    finally:
        s.close()


def test_fresh_current_window_wins_and_archive_failure_leaves_selection(
    tmp_path, monkeypatch
):
    s, arm, _ = setup(tmp_path)
    try:
        site = next(iter(s.config["sites"]))
        s.ingest(current_packet(s, deck_rows(s, arm, tag="157-old", site=site)))
        s.start(continuation(s))
        s.ingest(current_packet(s, deck_rows(s, arm, tag="157-current", site=site)))
        revision = s.revision
        s.action_bytes = 16 * 1024 * 1024
        with pytest.raises(ValueError, match="budget"):
            s.context_action(context_action(s))
        assert (
            list(s.groups) == ["157-current"]
            and s.revision == revision
            and s.reference_notice
        )
        s.action_bytes = 0
        s.context_action(context_action(s))
        assert (
            list(s.groups) == ["157-current"]
            and "frame_continuity" not in s.groups["157-current"]
        )
    finally:
        s.close()


def test_restore_context_action_http_and_readable_audit(tmp_path):
    s, arm, _ = setup(tmp_path)
    http = ThreadingHTTPServer(("127.0.0.1", 0), server.Handler)
    http.state = s
    thread = threading.Thread(target=http.serve_forever)
    thread.start()
    try:
        s.ingest(
            current_packet(
                s, deck_rows(s, arm, tag="157-http", site=next(iter(s.config["sites"])))
            )
        )
        s.start(continuation(s))
        body = json.dumps(context_action(s)).encode()
        url = f"http://127.0.0.1:{http.server_port}/context-action"
        with urllib.request.urlopen(
            urllib.request.Request(
                url, data=body, headers={"Content-Type": "application/json"}
            )
        ) as reply:
            receipt = json.load(reply)
        assert receipt["type"] == "restore-deck" and receipt["context_revision"] == 2
        assert not receipt.get("source") and len(s.groups) == 1
        with urllib.request.urlopen(urllib.request.Request(url, data=body)) as reply:
            assert json.load(reply) == receipt
        assert len(list((s.output / "context-actions").glob("*.json"))) == 1
        with pytest.raises(urllib.error.HTTPError):
            urllib.request.urlopen(urllib.request.Request(url, data=b"x" * 16385))
    finally:
        http.shutdown()
        thread.join()
        http.server_close()
        s.close()


def test_probe_restore_then_new_touch_supersedes_without_copying_raw(tmp_path):
    s, arm, _ = setup(tmp_path)
    try:
        row = {
            k: deepcopy(arm[k])
            for k in ("id", "session", "reference", "visibility", "clocks")
        }
        row.update(
            kind="point",
            mode="stylus",
            feature=server.vantage.GUIDE[0],
            source={"handedness": "left", "profiles": s.config["tip"]["profiles"]},
            tip_sha256=s.config["tip_sha256"],
            raw={
                "grip": {
                    "position_m": [0.1, 0.2, 0.3],
                    "quaternion_xyzw": [0, 0, 0, 1],
                    "emulated_position": False,
                }
            },
        )
        original = current_packet(s, [row])
        s.ingest(original)
        s.start(continuation(s))
        s.context_action(context_action(s))
        probe = next(iter(s.probes.values()))
        assert probe["frame_continuity"]["original_reference"] == row["reference"]
        row.update(id="fresh-probe-157", reference=deepcopy(s.reference))
        s.ingest(current_packet(s, [row]))
        assert len(s.probes) == 1
        assert next(iter(s.probes.values()))["id"] == "fresh-probe-157"
        assert "frame_continuity" not in next(iter(s.probes.values()))
        assert (s.output / "packets/000000.json").read_bytes() == original
    finally:
        s.close()


@pytest.mark.parametrize("value", [None, [], {}, {"context_revision": True}])
def test_context_action_malformed_refuses_without_effect(tmp_path, value):
    s, _, _ = setup(tmp_path)
    try:
        with pytest.raises(ValueError):
            s.context_action(value)
        assert not s.context_actions and not s.groups
    finally:
        s.close()


def test_inferred_restore_comparison_uses_previous_assignment_not_nearest_site(
    tmp_path,
):
    s, arm, _ = setup(tmp_path)
    try:
        s.assignment_mode = "infer"
        s.contexts[-1]["configuration"]["site_mode"] = "infer"
        sites = list(s.config["sites"])[:3]
        rows = []
        for i, site in enumerate(sites):
            batch = deck_rows(s, arm, tag=f"157-infer-{i}", site=site)
            for row in batch:
                row["site_id"] = sites[0]  # Deliberately wrong operator hint.
            rows.extend(batch)
        s.ingest(current_packet(s, rows))
        s.thread = threading.Thread(target=s.work)
        s.thread.start()
        before = wait_result(s)
        assert {g["id"]: g["site"] for g in before["source_groups"]} == {
            f"157-infer-{i}": site for i, site in enumerate(sites)
        }
        s.start(continuation(s))
        s.context_action(context_action(s))
        wait_result(s)
        batch = deck_rows(
            s, arm, tag="157-infer-fresh", site=sites[2], shift=(0.04, 0, 0)
        )
        for row in batch:
            row["site_id"] = sites[0]
        s.ingest(current_packet(s, batch))
        comparison = s.estimate()["fresh_comparisons"][0]
        assert comparison["site"] == sites[2]
        assert abs(comparison["rms_m"] - 0.04) < 0.0001
        assert "157-infer-2" not in s.groups
    finally:
        s.close()


def test_restore_preserves_all_windows_then_fresh_replaces_whole_site(tmp_path):
    s, arm, _ = setup(tmp_path)
    try:
        site = next(iter(s.config["sites"]))
        s.ingest(
            current_packet(
                s,
                deck_rows(s, arm, tag="157-window-one", site=site)
                + deck_rows(s, arm, tag="157-window-two", site=site),
            )
        )
        s.start(continuation(s))
        s.context_action(context_action(s))
        assert set(s.groups) == {"157-window-one", "157-window-two"}
        s.ingest(current_packet(s, deck_rows(s, arm, tag="157-fresh-one", site=site)))
        assert list(s.groups) == ["157-fresh-one"]
    finally:
        s.close()


def test_comparison_archive_failure_closes_run_after_raw_commit(tmp_path):
    s, arm, _ = setup(tmp_path)
    try:
        site = next(iter(s.config["sites"]))
        s.ingest(
            current_packet(s, deck_rows(s, arm, tag="157-audit-original", site=site))
        )
        s.thread = threading.Thread(target=s.work)
        s.thread.start()
        wait_result(s)
        s.start(continuation(s))
        s.context_action(context_action(s))
        s.action_bytes = 16 * 1024 * 1024
        raw = current_packet(s, deck_rows(s, arm, tag="157-audit-fresh", site=site))
        with pytest.raises(ValueError, match="budget"):
            s.ingest(raw)
        assert s.reason and s.estimate()["result"] is None
        assert (s.output / "packets/000001.json").read_bytes() == raw
        assert list(s.groups) == ["157-audit-fresh"]
    finally:
        s.close()


def test_display_windows_bind_actual_solve_snapshot_and_restoration(tmp_path):
    import numpy as np

    s, arm, _ = setup(tmp_path)
    try:
        sites = list(s.config["sites"])
        rows = [
            row
            for tag, site, shift in [
                ("163-a", sites[0], (0, 0, 0)),
                ("163-b", sites[0], (0.04, 0, 0)),
                ("163-c", sites[1], (0, 0, 0)),
            ]
            for row in deck_rows(s, arm, tag=tag, site=site, shift=shift)
        ]
        original = current_packet(s, rows)
        s.ingest(original)
        s.thread = threading.Thread(target=s.work)
        s.thread.start()
        solved = wait_result(s)
        shown = {g["id"]: g for g in solved["hand_windows"]}
        assert set(shown) == {g["id"] for g in solved["source_groups"]}
        for key, group in s.groups.items():
            np.testing.assert_array_equal(shown[key]["points_m"], group["mean"])
            assert shown[key]["record_count"] == len(group["record_ids"])
            assert shown[key]["restored"] is False
        np.testing.assert_allclose(
            np.asarray(shown["163-b"]["points_m"])
            - np.asarray(shown["163-a"]["points_m"]),
            np.tile([0.04, 0, 0], (25, 1)),
            atol=1e-12,
        )
        # No fitted transform or interpolation moves the observed crosses.
        frozen = deepcopy(solved["hand_windows"])
        s.start(continuation(s))
        assert s.estimate()["result"] is None
        s.context_action(context_action(s, op="163-restore"))
        restored = wait_result(s)
        assert all(w["restored"] for w in restored["hand_windows"])
        assert [w["points_m"] for w in restored["hand_windows"]] == [
            w["points_m"] for w in frozen
        ]
        s.ingest(current_packet(s, deck_rows(s, arm, tag="163-fresh", site=sites[0])))
        fresh = wait_result(s)
        assert {w["id"] for w in fresh["hand_windows"]} == {"163-fresh", "163-c"}
        assert solved["hand_windows"] == frozen
        assert (s.output / "packets/000000.json").read_bytes() == original
        assert len(server.vantage.base.encoded(fresh["hand_windows"])) < 16384
    finally:
        s.close()


def test_mixed_arm_gate_events_and_rows_survive_real_http(tmp_path):
    """Entering Arm emits a role=arm event before its first admitted row."""
    s, arm, _ = setup(tmp_path)
    http = ThreadingHTTPServer(("127.0.0.1", 0), server.Handler)
    http.state = s
    thread = threading.Thread(target=http.serve_forever)
    thread.start()
    try:
        gate = {
            "kind": "event",
            "type": "hand_fiducial-gate",
            "role": "arm",
            "reason": "Ready after move/seating required",
            "accepted": False,
            "reference": deepcopy(s.reference),
            "monotonic_ms": 3100,
        }
        ready = {**gate, "type": "arm-ready", "role": "arm"}
        raw = packet(s, [gate, ready, arm])
        request = urllib.request.Request(
            f"http://127.0.0.1:{http.server_port}/ingest",
            data=raw,
            headers={"Content-Type": "application/json"},
        )
        with urllib.request.urlopen(request) as reply:
            receipt = json.load(reply)
        assert receipt["records"] == 3
        assert receipt["sha256"] == hashlib.sha256(raw).hexdigest()
        assert (s.output / "packets/000000.json").read_bytes() == raw
        assert s.info()["phase"] == "active" and not s.windows and not s.groups
        # Events remain harmless, but a non-event cannot bypass row validation.
        for kind in ["hand", "point", None]:
            with pytest.raises(ValueError):
                s.validate([{**gate, "kind": kind}])
    finally:
        http.shutdown()
        thread.join()
        http.server_close()
        s.close()


def test_rolling_deck_exceeds_old_budget_and_restores_exact_sources(tmp_path):
    from restore_source import load_source

    s, arm, _ = setup(tmp_path)
    try:
        sites = list(s.config["sites"])
        for i in range(13):
            rows = deck_rows(s, arm, tag=f"rolling-{i}", site=sites[i % len(sites)])
            for row in rows:
                for key in ("performance_now_ms", "callback_timestamp_ms"):
                    row["clocks"][key] += i * 2200
            raw = current_packet(s, rows)
            s.ingest(raw)
        assert len(s.groups) == 13 and s.solve_error is None
        source = load_source(
            s.output,
            server.VANTAGE / "resources/vantage-20261207-conditional.json",
            server.Session,
            server.vantage,
        )
        assert {g["id"] for g in source["groups"].values()} == set(s.groups)
        assert all(len(g["record_ids"]) == 21 for g in s.groups.values())
        # The configured bound is on new windows per reference context; exhaustion
        # preserves the raw packet and existing derived history, never truncates.
        s.MAX_HAND_WINDOWS = 13
        extra = current_packet(s, deck_rows(s, arm, tag="over", site=sites[0]))
        ack = s.ingest(extra)
        assert ack["sha256"] == hashlib.sha256(extra).hexdigest()
        assert len(s.groups) == 13
        assert "13 window budget" in s.solve_error
    finally:
        s.close()


def test_actual_browser_gate_windows_feed_receipts_and_solver(tmp_path):
    import subprocess

    import numpy as np

    s, arm, _ = setup(tmp_path)
    try:
        originals = []
        for site_index, site in enumerate(s.config["sites"]):
            template_rows = deck_rows(s, arm, tag=f"node-{site_index}", site=site)
            for i in range(40):
                row = deepcopy(template_rows[i % 21])
                row["id"] = f"node-{site_index}-{i}"
                row["monotonic_ms"] = (site_index * 40 + i) * 100
                row["clocks"]["performance_now_ms"] = row["monotonic_ms"]
                row["clocks"]["callback_timestamp_ms"] = row["monotonic_ms"]
                originals.append(row)
        module = json.dumps((HERE / "deck-collection.mjs").as_uri())
        program = (
            f"import {{DeckCollection,DECK_POLICY}} from {module};"
            "let text='';for await(const part of process.stdin)text+=part;"
            "const data=JSON.parse(text),gate=new DeckCollection(data.model),out=[];"
            "let site=null,n=0;for(const row of data.rows){"
            "if(site!==row.site_id){site=row.site_id;gate.arm(row.monotonic_ms);}"
            "row.view_id='window-'+n;const admission=gate.step(row);"
            "const window=gate.takeWindow();if(window){n++;out.push(window.map(r=>"
            "({...r,admission:{...admission,shape:r.shape_status,"
            "policy_sha256:data.hash,deck_policy:DECK_POLICY}})));}}"
            "process.stdout.write(JSON.stringify(out));"
        )
        completed = subprocess.run(
            ["node", "--input-type=module", "-e", program],
            input=json.dumps(
                {
                    "model": s.models["hand_fiducial"],
                    "hash": s.models["hand_fiducial_sha256"],
                    "rows": originals,
                }
            ),
            text=True,
            capture_output=True,
            check=True,
            timeout=15,
        )
        windows = json.loads(completed.stdout)
        assert len(windows) == 6
        assert all(len(w) == 20 for w in windows)
        for window in windows:
            s.ingest(current_packet(s, window))
        assert len(s.groups) == 6
        admitted_ids = [
            rid for group in s.groups.values() for rid in group["record_ids"]
        ]
        assert len(admitted_ids) == len(set(admitted_ids)) == 120
        source_by_id = {row["id"]: row for row in originals}
        for window in windows:
            for row in window:
                assert row["joints"] == source_by_id[row["id"]]["joints"]
                assert row["clocks"] == source_by_id[row["id"]]["clocks"]
                assert row["admission"]["orientation"]["pass"]
        s.thread = threading.Thread(target=s.work)
        s.thread.start()
        result = wait_result(s)
        assert len(result["hand_windows"]) == 6
        assert result["nullity"] == 0
        np.testing.assert_allclose(
            np.asarray(result["T_quest_vantage"])[:3, 3],
            [0.25, 0.8, -0.7],
            atol=0.00002,
        )
    finally:
        s.close()


def test_old_context_budget_is_not_expanded_during_restore(tmp_path):
    from restore_source import load_source

    s, arm, _ = setup(tmp_path, window_limit=12)
    try:
        # New synthetic source in the old admission profile, with its historical
        # context layout (no explicit limit field). Never an old study archive.
        path = s.output / "contexts/000000.json"
        context = json.loads(path.read_bytes())
        del context["hand_window_limit"]
        path.write_bytes(server.vantage.base.encoded(context))
        for i in range(13):
            s.ingest(
                current_packet(
                    s,
                    deck_rows(
                        s, arm, tag=f"old-{i}", site=next(iter(s.config["sites"]))
                    ),
                )
            )
        assert len(s.groups) == 12
        assert "12 window budget" in s.solve_error
        with pytest.raises(ValueError, match="12 window budget"):
            load_source(
                s.output,
                server.VANTAGE / "resources/vantage-20261207-conditional.json",
                server.Session,
                server.vantage,
            )
    finally:
        s.close()


def test_combined_prepare_window_is_bounded_without_extending_active_deadline(tmp_path):
    now = [0.0]
    s = server.Session(
        tmp_path / "long-preparation",
        10,
        43200,
        config=server.VANTAGE / "resources/vantage-20261207-conditional.json",
        worker=False,
        clock=lambda: now[0],
    )
    try:
        now[0] = 43199
        assert s.info()["phase"] == "preparing"
        s.start(
            {
                "session": s.id,
                "owner": "o",
                "configuration": {
                    "reference": {"id": "late", "type": "local-floor", "generation": 0},
                    "resource_sha256": s.config_hash,
                    "hand_fiducial_policy_sha256": s.models["hand_fiducial_sha256"],
                },
            }
        )
        now[0] += 10
        assert s.info()["phase"] == "closed"
    finally:
        s.close()
    with pytest.raises(ValueError):
        server.vantage.base.Session(tmp_path / "old-limit", 10, 901)
