"""New synthetic sources and injected sends only; stock limits, no hardware or old archive."""

import asyncio
import copy
import hashlib
import json
import sys
from pathlib import Path
from unittest.mock import Mock

import numpy as np
import pytest
from scipy.spatial.transform import Rotation

sys.path.insert(0, str(Path(__file__).resolve().parent))
import conductor
import sequence

from lab_geometry.dock import declared_dock


def save(path, value):
    path.write_text(json.dumps(value))


def make(tmp_path):
    _, model, template, noise = conductor.nominal()
    now, elapsed = [1000.0], [300.0]
    # Explicit synthetic forward easy zone, with REAL stock joint limits unchanged.
    c = conductor.Conductor(
        model,
        template,
        noise,
        conductor.Reach.box([0.12, -0.04, 0.10], [0.14, 0.04, 0.20]),
        clock=lambda: now[0],
        elapsed_ms=lambda: elapsed[0],
    )
    c.configure_sequence(start_command=[0.12, 0.0, 0.10])
    ref = {"id": "fresh-reference", "type": "local-floor", "generation": 0}
    sid = "new-sequence-acquisition"
    Tqa = np.eye(4)
    Tqa[:3, :3] = Rotation.from_rotvec([0.2, -0.1, 0.3]).as_matrix()
    Tqa[:3, 3] = [0.2, 1.1, -0.4]
    c.estimate = {
        "T_target_source": Tqa.tolist(),
        "nullity": 2,
        "reference": ref,
        "session": sid,
        "context": [sid, ref["id"], 0, "local-floor"],
        "revision": 1,
        "rms_m": 0.01,
        "status": "STOPPED",
        "constraint": "provisional",
    }
    config = (
        conductor.HERE.parents[1]
        / "vantage/resources/vantage-20261207-conditional.json"
    )
    (tmp_path / "resource-config.json").write_bytes(config.read_bytes())
    config_sha = hashlib.sha256(config.read_bytes()).hexdigest()
    dock = declared_dock(config=config)
    save(tmp_path / "dock-display.json", dock)
    save(tmp_path / "session.json", {"session": sid, "format": "labspace-points-v1"})
    for name in ("contexts", "context-actions", "estimates"):
        (tmp_path / name).mkdir()
    context = {
        "session": sid,
        "context_revision": 1,
        "owner": "synthetic-owner",
        "configuration": {"reference": ref, "resource_sha256": config_sha},
    }
    save(tmp_path / "contexts/000000.json", context)
    # Proper nonidentity arm<-Vantage map places pickup at this declared synthetic target.
    Tav = np.eye(4)
    Tav[:3, :3] = Rotation.from_rotvec([0.1, 0.15, -0.2]).as_matrix()
    Tav[:3, 3] = (
        np.array([0.32, 0.02, 0.14])
        - Tav[:3, :3] @ dock["transfer_points_vantage_m"]["pickup"]
    )
    deck = {
        "format": "labspace-vantage-estimate-v1",
        "session": sid,
        "reference": ref,
        "input_revision": 3,
        "revision": 1,
        "resource_sha256": config_sha,
        "context_revision": 1,
        "context_action_ids": [],
        "rms_m": 0.02,
        "T_quest_vantage": (Tqa @ Tav).tolist(),
    }
    save(tmp_path / "estimates/000003.json", deck)
    return c, now, elapsed, dock, deck


def press(c, now, send):
    c.observe_client_clock(now[0])
    return c.request_move(c.state()["proposal"]["id"], now[0], send)


def test_nonidentity_chain_and_transit_reaches_pickup_stops_at_gap(tmp_path):
    c, now, _, dock, deck = make(tmp_path)
    c.start_sequence(tmp_path)
    first = c.state()["proposal"]
    assert (
        first["sequence"]["transit_start"]
        and first["grip_rad"] == dock["transfer_sequence"]["gripper_rad"]["open"]
    )
    assert (
        first["sequence"]["arm_constraint"] == "provisional"
    )  # no nullity/certainty barrier
    assert c.state()["proposal"]["id"] == first["id"]
    send = Mock(return_value={"status": "success"})
    sizes, steps = [], []
    for _ in range(20):
        p = c.state()["proposal"]
        if p.get("unavailable"):
            break
        prev = np.array(c.commands[-1]["xyz_m"]) if c.commands else None
        if p["sequence"].get("transit_k"):
            sizes.append(np.linalg.norm(np.array(p["xyz_m"]) - prev))
        if p["sequence"].get("step"):
            steps.append(p["sequence"]["step"])
            if p["sequence"]["step"] == 1:
                ball_arm = sequence.ball_for_command(p["xyz_m"], c.model)
                Tqa = np.array(c.estimate["T_target_source"])
                Tqv = np.array(deck["T_quest_vantage"])
                np.testing.assert_allclose(
                    Tqa[:3, :3] @ ball_arm + Tqa[:3, 3],
                    Tqv[:3, :3] @ dock["transfer_points_vantage_m"]["pickup"]
                    + Tqv[:3, 3],
                    atol=1e-6,
                    rtol=0,
                )
        assert press(c, now, send)["command"]["send_ok"]
        now[0] += 100
    np.testing.assert_allclose(sizes[:3], [0.005, 0.020, 0.045], atol=1e-12, rtol=0)
    assert steps == [1, 2, 3, 4, 5]
    assert "excursion undefined" in c.proposal["why"]
    count = send.call_count
    c.skip(None)
    assert press(c, now, send)["sent"] is False and send.call_count == count
    assert all(call.kwargs["grip"] in (2.7838, 3.2114) for call in send.call_args_list)
    assert len(c.commands) == count


@pytest.mark.parametrize(
    "change",
    ["deck", "arm", "context", "action", "resource", "stop", "malformed", "model"],
)
def test_changed_sources_reject_displayed_press_without_dispatch(tmp_path, change):
    c, now, _, _, deck = make(tmp_path)
    c.start_sequence(tmp_path)
    old = c.proposal["id"]
    if change == "deck":
        deck["input_revision"] = 4
        deck["T_quest_vantage"][0][3] += 0.001
        save(tmp_path / "estimates/000004.json", deck)
    elif change == "arm":
        c.estimate["revision"] += 1
        c.estimate["T_target_source"][0][3] += 0.001
    elif change == "context":
        ctx = json.loads((tmp_path / "contexts/000000.json").read_text())
        ctx["context_revision"] = 2
        ctx["configuration"]["reference"]["id"] = "replacement"
        save(tmp_path / "contexts/000001.json", ctx)
    elif change == "action":
        save(
            tmp_path / "context-actions/000000.json",
            {"context_revision": 1, "operation_id": "edit", "type": "edit-deck"},
        )
    elif change == "resource":
        with (tmp_path / "resource-config.json").open("a") as f:
            f.write(" ")
    elif change == "stop":
        save(tmp_path / "stop.json", {"reason": "closed"})
    elif change == "malformed":
        (tmp_path / "estimates/000004.json").write_text("{")
    else:
        c.model["T_tool_hand"][0][3] += 0.001
    send = Mock()
    c.observe_client_clock(now[0])
    assert c.request_move(old, now[0], send)["sent"] is False
    send.assert_not_called()


@pytest.mark.parametrize(
    "fault", ["session", "reflection", "last-row", "dock", "missing", "stale-selection"]
)
def test_bad_chain_refuses_without_identity_fallback(tmp_path, fault):
    c, _, _, dock, deck = make(tmp_path)
    if fault == "session":
        deck["session"] = "other"
    elif fault == "reflection":
        deck["T_quest_vantage"][0][:3] = [-x for x in deck["T_quest_vantage"][0][:3]]
    elif fault == "last-row":
        deck["T_quest_vantage"][3][0] = 0.2
    elif fault == "dock":
        dock["transfer_points_vantage_m"]["pickup"][0] += 0.1
        save(tmp_path / "dock-display.json", dock)
    elif fault == "missing":
        deck.pop("context_action_ids")
    else:
        deck["context_action_ids"] = ["old-edit"]
    save(tmp_path / "estimates/000003.json", deck)
    with pytest.raises(ValueError):
        c.start_sequence(tmp_path)
    assert c.sequence is None and not c.commands


@pytest.mark.parametrize(
    "reply",
    [
        None,
        {},
        {"status": "error"},
        {"status": "success", "outcome": "unknown"},
        {"status": "error", "outcome": "refused-before-dispatch", "sent": True},
        {"status": "success", "outcome": "refused-before-dispatch"},
    ],
)
def test_unknown_reply_latches_across_skip_and_mode_changes(tmp_path, reply):
    c, now, _, _, _ = make(tmp_path)
    c.start_sequence(tmp_path)
    send = Mock(return_value=reply)
    result = press(c, now, send)
    assert result["sent"] and not result["command"]["send_ok"] and c.sequence_unknown
    c.skip(None)
    for op in (lambda: c.start_sequence(tmp_path), c.stop_sequence):
        with pytest.raises(ValueError):
            op()
    assert press(c, now, send)["sent"] is False and send.call_count == 1


def test_explicit_refusal_does_not_advance_and_inflight_modes_do_not_change(tmp_path):
    c, now, _, _, _ = make(tmp_path)
    c.start_sequence(tmp_path)
    old = c.proposal["id"]

    def refuse(xyz, grip):
        with pytest.raises(ValueError):
            c.stop_sequence()
        with pytest.raises(ValueError):
            c.start_sequence(tmp_path)
        assert c.skip(old)["id"] == old
        return {"status": "error", "outcome": "refused-before-dispatch"}

    result = press(c, now, refuse)
    assert result["sent"] is False and not c.sequence_unknown
    assert c.proposal["id"] != old and c.proposal["sequence"]["transit_start"]
    c.skip(c.proposal["id"])
    assert c.sequence is None and len(c.commands) == 1


def test_cancellation_records_unknown_and_never_retries(tmp_path):
    c, now, _, _, _ = make(tmp_path)
    c.start_sequence(tmp_path)
    send = Mock(side_effect=asyncio.CancelledError())
    with pytest.raises(asyncio.CancelledError):
        press(c, now, send)
    assert c.sequence_unknown and not c.in_flight and len(c.commands) == 1
    assert press(c, now, send)["sent"] is False and send.call_count == 1


def test_dwell_uses_monotonic_reply_time_and_sends_nothing(tmp_path):
    c, now, elapsed, _, _ = make(tmp_path)
    c.start_sequence(tmp_path)
    # Isolated return-segment state: production cannot traverse undefined step6.
    for n in range(1, 9):
        c.commands.append(
            {
                "id": str(n),
                "send_ok": True,
                "sequence": {"step": n},
                "xyz_m": [0.2, 0, 0.2],
            }
        )
    c.sequence["ack_times"]["8"] = elapsed[0]
    now[0] += 1000000  # Wall-clock jumps do not expire the dwell.
    assert c.state()["proposal"]["unavailable"]
    elapsed[0] += 19999
    assert c.state()["proposal"]["unavailable"]
    elapsed[0] += 1
    assert c.state()["proposal"]["sequence"]["action"] == "dwell"
    send = Mock()
    before = copy.deepcopy(c.commands)
    result = press(c, now, send)
    assert result["sent"] is False and result["sequence_action"]["step"] == 9
    send.assert_not_called()
    assert c.commands == before
    assert c.proposal["sequence"]["step"] == 10


def test_mount_correction_moves_hand_but_not_ball_or_default(tmp_path):
    c, _, _, _, _ = make(tmp_path)
    model = copy.deepcopy(c.model)
    p = tmp_path / "mount.json"
    save(
        p,
        {"mount_rotvec": [0.1, -0.2, 0.03], "mount_offset_m": [0.013, -0.009, -0.061]},
    )
    corrected = sequence.load_mount_correction(model, p)
    c.model = corrected
    expected = sequence.ball_for_command(c.proposal["xyz_m"], model)
    np.testing.assert_array_equal(
        expected, sequence.ball_for_command(c.proposal["xyz_m"], corrected)
    )
    state = c.state()
    T = np.array(c.estimate["T_target_source"])
    np.testing.assert_allclose(
        state["proposal"]["predicted_grip_quest_m"],
        T[:3, :3] @ expected + T[:3, 3],
        atol=1e-14,
        rtol=0,
    )
    assert (
        corrected["T_tool_hand"] != model["T_tool_hand"]
        and model == conductor.nominal()[1]
    )
    assert "hand-template" in corrected["mount_correction"]["composition"]
    save(p, {"mount_rotvec": [0, 0, 0], "mount_offset_m": [0, float("nan"), 0]})
    with pytest.raises(ValueError):
        sequence.load_mount_correction(model, p)


def test_latest_input_revision_not_solver_revision(tmp_path):
    c, _, _, _, deck = make(tmp_path)
    deck["input_revision"] = 4
    deck["revision"] = 0
    save(tmp_path / "estimates/000004.json", deck)
    c.start_sequence(tmp_path)
    assert c.proposal["sequence"]["deck_input_revision"] == 4


def test_real_leanback_limit_refuses_known_infeasible_transit(tmp_path):
    c, _, _, _, _ = make(tmp_path)
    zone = json.loads((conductor.HERE / "models/easy-zone-20261210.json").read_text())
    c.candidates = np.array([x for x in zone["initial_xyz"] if c._feasible(x)])
    c.configure_sequence(start_command=c.candidates[np.argmin(c.candidates[:, 2])])
    c.start_sequence(tmp_path)
    assert c.proposal["unavailable"] and "infeasible" in c.proposal["why"]


def test_reference_transition_cannot_inherit_completed_steps(tmp_path):
    c, now, _, _, deck = make(tmp_path)
    c.start_sequence(tmp_path)
    press(c, now, Mock(return_value={"status": "success"}))
    ctx = json.loads((tmp_path / "contexts/000000.json").read_text())
    ctx["context_revision"] = 2
    ctx["configuration"]["reference"]["id"] = "new-reference"
    save(tmp_path / "contexts/000001.json", ctx)
    c.estimate["reference"] = copy.deepcopy(ctx["configuration"]["reference"])
    c.estimate["context"][1] = "new-reference"
    deck.update(input_revision=4, context_revision=2, reference=c.estimate["reference"])
    save(tmp_path / "estimates/000004.json", deck)
    assert "stop and explicitly prepare" in c.state()["proposal"]["why"]
    c.stop_sequence()
    c.start_sequence(tmp_path)
    assert c.proposal["sequence"]["transit_start"]


def test_source_change_during_planning_and_slow_preparation_refuse(
    tmp_path, monkeypatch
):
    c, now, _, _, deck = make(tmp_path)
    c.start_sequence(tmp_path)
    old = c.proposal["id"]
    original = sequence.command_for_ball

    def changing(*args, **kwargs):
        result = original(*args, **kwargs)
        deck["input_revision"] = 4
        save(tmp_path / "estimates/000004.json", deck)
        return result

    monkeypatch.setattr(sequence, "command_for_ball", changing)
    c.observe_client_clock(now[0])
    send = Mock()
    assert not c.request_move(old, now[0], send)["sent"]
    send.assert_not_called()
    monkeypatch.setattr(sequence, "command_for_ball", original)
    c.state()
    old = c.proposal["id"]
    request_time = now[0]

    def slow(*args, **kwargs):
        result = original(*args, **kwargs)
        now[0] += 6000
        return result

    monkeypatch.setattr(sequence, "command_for_ball", slow)
    assert not c.request_move(old, request_time, send)["sent"]
    send.assert_not_called()


def test_http_sequence_controls_actual_state_and_no_automatic_send(tmp_path):
    import importlib.util
    import threading
    import urllib.error
    import urllib.request

    spec = importlib.util.spec_from_file_location(
        "sequence_http_test", conductor.HERE / "server.py"
    )
    service = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(service)
    c, now, _, _, _ = make(tmp_path)
    arm = Mock()
    arm.send.return_value = {"status": "success"}
    srv = service.make_server(c, arm, tmp_path)
    thread = threading.Thread(target=srv.serve_forever)
    thread.start()
    url = f"http://127.0.0.1:{srv.server_port}"

    def request(path, body=None):
        req = urllib.request.Request(
            url + path,
            data=None if body is None else json.dumps(body).encode(),
            headers={"Content-Type": "application/json"},
        )
        try:
            with urllib.request.urlopen(req, timeout=5) as r:
                return r.status, json.load(r)
        except urllib.error.HTTPError as e:
            return e.code, json.load(e)

    try:
        for body in (
            {"on": 1},
            {"on": "true"},
            {"on": True, "run_dir": "elsewhere"},
            [],
        ):
            assert request("/sequence", body)[0] == 400
        assert request("/sequence", {"on": True})[0] == 200
        state = request(f"/state?client_ms={now[0]}")[1]
        assert not state["live"] and state["sequence_active"]
        assert state["proposal"]["sequence"]["arm_constraint"] == "provisional"
        arm.send.assert_not_called()
        save(tmp_path / "http-sequence-state.json", state)
        p = state["proposal"]["id"]
        code, reply = request("/move", {"proposal_id": p, "requested_ms": now[0]})
        assert code == 200 and reply["command"]["send_ok"]
        save(tmp_path / "http-sequence-reply.json", reply)
        assert not request("/move", {"proposal_id": p, "requested_ms": now[0]})[1][
            "sent"
        ]
        assert arm.send.call_count == 1
        # A real handler consumes one explicit request with an unknown transport result.
        arm.send.return_value = None
        state = request(f"/state?client_ms={now[0]}")[1]
        reply = request(
            "/move", {"proposal_id": state["proposal"]["id"], "requested_ms": now[0]}
        )[1]
        assert reply["sent"] and not reply["command"]["send_ok"]
        save(tmp_path / "http-sequence-unknown-reply.json", reply)
        unknown = request("/state")[1]
        save(tmp_path / "http-sequence-unknown-state.json", unknown)
        assert unknown["sequence_unknown"] and unknown["proposal"]["id"] is None
        assert request("/sequence", {"on": False})[0] == 409
        request("/skip", {"proposal_id": p})
        assert arm.send.call_count == 2 and len(c.commands) == 2
    finally:
        srv.shutdown()
        srv.server_close()
        thread.join(5)
        assert not thread.is_alive()
    # Actual browser transport state machine consumes the fresh HTTP responses.
    import subprocess

    subprocess.run(
        ["node", str(conductor.HERE / "sequence-client.test.mjs"), str(tmp_path)],
        check=True,
    )


def test_mode_start_cannot_bypass_an_earlier_unknown_command(tmp_path):
    c, now, _, _, _ = make(tmp_path)
    press(c, now, Mock(return_value={"status": "error", "outcome": "unknown"}))
    assert not c.commands[-1]["send_ok"]
    with pytest.raises(ValueError, match="Earlier command outcome unknown"):
        c.start_sequence(tmp_path)


def test_sequence_reads_actual_combined_worker_and_selection_archive(tmp_path):
    import importlib.util
    import threading

    spec = importlib.util.spec_from_file_location(
        "sequence_storage_fixture",
        conductor.HERE.parent / "lab-view/test_lab_view_server.py",
    )
    storage = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(storage)
    root = tmp_path / "synthetic"
    root.mkdir()
    c, _, _, _, _ = make(root)
    s, row, _ = storage.setup(tmp_path / "actual-worker")
    try:
        for i, site in enumerate(s.config["sites"]):
            s.ingest(
                storage.current_packet(
                    s, storage.deck_rows(s, row, tag=f"seq-{i}", site=site)
                )
            )
        s.thread = threading.Thread(target=s.work)
        s.thread.start()
        result = storage.wait_result(s)
        c.estimate.update(
            session=s.id,
            reference=s.reference,
            context=[
                s.id,
                s.reference["id"],
                s.reference["generation"],
                s.reference["type"],
            ],
        )
        _, deck, binding = sequence.load_sources(s.output, c.estimate)
        assert deck["input_revision"] == result["input_revision"]
        assert deck["context_action_ids"] == [] and binding["context_revision"] == 1
        s.context_action(
            {
                **storage.context_action(
                    s, action="edit-deck", op="discard-sequence-source"
                ),
                "edit": "exclude",
                "position_ids": ["seq-0"],
                "position_basis": s.estimate()["position_basis"],
            }
        )
        with pytest.raises(ValueError, match="context/selection"):
            sequence.load_sources(s.output, c.estimate)
    finally:
        s.close()


def test_explicit_noise_override_validates_and_preserves_default(tmp_path):
    import importlib.util

    spec = importlib.util.spec_from_file_location(
        "noise_service_test", conductor.HERE / "server.py"
    )
    service = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(service)
    _, model, template, noise = conductor.nominal()
    before = copy.deepcopy(noise)
    selected, provenance = service.load_noise_override(
        noise, conductor.HERE / "models/view-error-off-20261211.json"
    )
    assert noise == before == conductor.nominal()[3]
    assert selected == {
        **before,
        "view_translation_rms_m": 1e-6,
        "view_rotation_scale": 1e-6,
    }
    assert provenance["sha256"] and "uncalibrated" in provenance["status"]
    model["noise_override"] = provenance
    c = conductor.Conductor(
        model,
        template,
        selected,
        conductor.Reach.box([0.12, -0.04, 0.1], [0.14, 0.04, 0.2]),
    )
    assert c.state()["noise"] == selected and c.state()["noise_override"] == provenance
    p = tmp_path / "bad-noise.json"
    for bad in (
        {},
        {"_note": "no settings"},
        {"typo": 1},
        {"shape_scale": -1},
        {"jitter_scale": 0},
        {"shared_view_fraction": 1.01},
        {"view_rotation_scale": True},
        {"jitter_scale": float("nan")},
        {"shape_scale": 1e300},
        {"jitter_scale": "1"},
        {"shape_scale": 1, "_note": False},
    ):
        save(p, bad)
        with pytest.raises((ValueError, TypeError)):
            service.load_noise_override(noise, p)
        assert noise == before
    save(p, {"view_translation_rms_m": 0, "view_rotation_scale": 0})
    assert service.load_noise_override(noise, p)[0]["view_rotation_scale"] == 0


def test_override_flows_through_new_originals_and_actual_fit():
    import importlib.util

    from test_integration import make as simulation
    from test_integration import move

    spec = importlib.util.spec_from_file_location(
        "noise_fit_test", conductor.HERE / "server.py"
    )
    service = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(service)
    c, sim = simulation()
    c.noise, c.model["noise_override"] = service.load_noise_override(
        c.noise, conductor.HERE / "models/view-error-off-20261211.json"
    )
    command = move(c, sim)
    originals = sim.drain()
    for row in originals:
        row["conductor_command"] = {"id": command["id"]}
    before = copy.deepcopy(originals)
    c.ingest(originals)
    result = c.refit_once()
    assert result is not None and result["commands"] == 1
    assert result["reference"] == sim.reference and result["constraint"]
    assert originals == before and list(c.rows.values()) == originals
    assert c.state()["noise"]["view_translation_rms_m"] == 1e-6


def test_explicit_arm_start_required_and_limits_preserved(tmp_path):
    c, now, _, _, _ = make(tmp_path)
    c.configure_sequence()
    with pytest.raises(ValueError, match="pre-approach"):
        c.start_sequence(tmp_path)
    send = Mock()
    assert not c.commands and c.sequence is None
    for point in ([float("nan"), 0, 0], [True, 0, 0], [3, 0, 0]):
        with pytest.raises(ValueError):
            c.configure_sequence(start_command=point)
    c.configure_sequence(start_command=[0.14, 0.0, 0.12])
    c.start_sequence(tmp_path)
    assert c.proposal["xyz_m"] == [0.14, 0.0, 0.12]
    assert c.state()["sequence_configuration"]["start_command_arm_m"] == [
        0.14,
        0.0,
        0.12,
    ]
    send.assert_not_called()
    press(c, now, Mock(return_value={"status": "success"}))
    with pytest.raises(ValueError, match="before commands"):
        c.configure_sequence(start_command=[0.13, 0.0, 0.12])


def test_auto_prepare_only_once_and_never_dispatches_itself(tmp_path):
    c, now, _, _, _ = make(tmp_path)
    c.configure_sequence(start_command=[0.12, 0.0, 0.10], after=2, run_dir=tmp_path)
    send = Mock(return_value={"status": "success"})
    press(c, now, send)
    assert c.sequence is None and send.call_count == 1
    press(c, now, send)
    assert c.sequence is not None and send.call_count == 2
    assert c.proposal["sequence"]["transit_start"]
    c.stop_sequence()
    press(c, now, send)
    assert c.sequence is None and send.call_count == 3


def test_failed_auto_prepare_requires_explicit_action_and_no_history_recovery(tmp_path):
    c, now, _, _, _ = make(tmp_path)
    for count in (0, -1, True, 2001):
        with pytest.raises(ValueError):
            c.configure_sequence(after=count, run_dir=tmp_path)
    c.configure_sequence(after=1, run_dir=tmp_path)  # no invented pre-approach
    send = Mock(return_value={"status": "success"})
    press(c, now, send)
    assert c.sequence is None and c.proposal["unavailable"]
    assert "pre-approach" in c.state()["sequence_configuration"]["preparation_error"]
    for _ in range(3):
        press(c, now, send)
    assert send.call_count == 1
    c.stop_sequence()
    assert not c.state()["sequence_configuration"]["preparation_error"]
    assert not hasattr(c, "restore_commands")


def test_reported_pose_prediction_does_not_relax_command_limit(tmp_path):
    c, _, _, _, _ = make(tmp_path)
    xyz = [-0.18, 0.31, 0.24]
    with pytest.raises(ValueError, match="shoulder"):
        conductor.generate.inverse(xyz, c.model["firmware_ik"])
    model_before = copy.deepcopy(c.model)
    predicted = conductor.pairing.expectation(xyz, c._prediction_model(), c.template)
    assert np.isfinite(predicted).all() and c.model == model_before
    c.commands = [
        {
            "id": "reported",
            "send_ok": True,
            "xyz_m": [0.12, 0, 0.1],
            "xyz_reported_m": xyz,
        }
    ]
    current = c.state()["current"]
    assert current["predicted_joints_quest_m"] is not None
    assert not c._feasible(xyz)


@pytest.mark.parametrize("stage", ["bridge", "connect", "move", "close"])
def test_connection_failure_known_only_before_move(monkeypatch, stage):
    import importlib.util
    import types

    spec = importlib.util.spec_from_file_location(
        "sequence_link_test", conductor.HERE / "server.py"
    )
    service = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(service)
    attempts = []
    closed = []

    class Bridge:
        def __init__(self, **kwargs):
            pass

        def open(self):
            if stage == "bridge":
                raise OSError("not opened")

        def close(self):
            closed.append("bridge")

    class API:
        def __init__(self, *args):
            self.writer = self

        async def connect(self):
            if stage == "connect":
                raise OSError("not connected")

        async def move_interp(self, *args, **kwargs):
            attempts.append(args)
            if stage == "move":
                raise OSError("ack lost")
            return {"status": "success"}

        def close(self):
            closed.append("api")

        async def wait_closed(self):
            if stage == "close":
                raise OSError("close failed")

    monkeypatch.setitem(
        sys.modules, "bridge", types.SimpleNamespace(RoArmBridge=Bridge)
    )
    monkeypatch.setitem(sys.modules, "roarm", types.SimpleNamespace(RoArmAPI=API))
    arm = service.Arm(True)
    if stage in ("bridge", "connect"):
        reply = arm.send([0.2, 0, 0.2])
        assert reply["outcome"] == "refused-before-dispatch" and reply["sent"] is False
        assert not attempts and arm.bridge is None and closed == ["bridge"]
    else:
        with pytest.raises(OSError):
            arm.send([0.2, 0, 0.2])
        assert len(attempts) == 1 and closed == ["api"]


def test_first_synthetic_report_beyond_command_limit_still_fits(tmp_path):
    c, _, _, _, _ = make(tmp_path)
    xyz = [-0.18, 0.31, 0.24]
    points = conductor.pairing.expectation(xyz, c._prediction_model(), c.template)
    T = np.array(c.estimate["T_target_source"])
    points = points @ T[:3, :3].T + T[:3, 3]
    ref = c.estimate["reference"]
    sid = c.estimate["session"]
    c.estimate = None
    c.commands = [
        {
            "id": "synthetic-only",
            "send_ok": True,
            "sent_ms": 0,
            "xyz_m": [0.12, 0, 0.1],
            "xyz_reported_m": xyz,
        }
    ]
    rows = [
        {
            "format": "labspace-arm-joints-v1",
            "kind": "hand",
            "role": "arm",
            "id": f"new-{i}",
            "session": sid,
            "reference": ref,
            "source": {"kind": "synthetic"},
            "clocks": {"wallclock_ms": 100 + i},
            "admission": {"accepted": True, "ready_at_ms": 1},
            "conductor_command": {"id": "synthetic-only"},
            "joints": [
                {"name": n, "position_m": p.tolist()}
                for n, p in zip(c.template["names"], points, strict=True)
            ],
        }
        for i in range(2)
    ]
    originals = copy.deepcopy(rows)
    assert c.ingest(rows) == 2
    result = c.refit_once()
    assert result is not None and result["views"] == 1 and result["pair_count"] == 25, (
        c.fit_error
    )
    assert set(result["source_ids"]) == {
        conductor.pairing.opaque(f"new-{i}/{n}")
        for i in range(2)
        for n in c.template["names"]
    }
    assert rows == originals and not c._feasible(xyz)
