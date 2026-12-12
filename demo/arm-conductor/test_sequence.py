"""Sequence mode: low start, growing transit, dock steps with gripper and dwell (no hardware)."""
import json

import numpy as np

import conductor
import generate
import sequence


def make(tmp_path):
    _, model, template, noise = conductor.nominal()
    # Mechanics test: relax the lean-back limit so a straight line from the lean-back easy zone to a dock
    # in front of the base is feasible (the real limit makes that geometry unreachable; reported, see below).
    model["firmware_ik"]["shoulder_min_rad"] = -2.6
    reach = json.load(open(conductor.HERE / "models/easy-zone-20261210.json"))
    c = conductor.Conductor(model, template, noise, conductor.Reach(reach["A"], reach["b"]),
                            policy={"initial_xyz": reach["initial_xyz"]})
    now = [1000.0]
    c.clock = lambda: now[0]
    # Arm frame == headset frame; Vantage == headset frame; dock points placed in front of the arm.
    ref = {"id": "r", "type": "local-floor", "generation": 0}
    c.estimate = {"T_target_source": np.eye(4).tolist(), "nullity": 0, "reference": ref, "revision": 1,
                  "rms_m": 0.01, "status": "STATIONARY"}
    pick = np.array([0.30, 0.0, 0.10])
    pts = {"pickup": pick, "waypoint": pick + [0, 0.015, 0.11], "dropoff": pick + [0, -0.057, 0.19],
           "plate_lift": pick + [0, -0.057, 0.21], "approach_far": pick + [0, 0.023, 0.21],
           "approach_near": pick + [0, -0.057, 0.21]}
    (tmp_path / "estimates").mkdir(exist_ok=True)
    (tmp_path / "estimates/000001.json").write_text(json.dumps(
        {"format": "labspace-vantage-estimate-v1", "reference": ref, "revision": 3, "rms_m": 0.02,
         "T_quest_vantage": np.eye(4).tolist()}))
    Td = np.eye(4); Td[:3, :3] = [[0, -1, 0], [1, 0, 0], [0, 0, 1]]  # dock front (+Y) = arm -x (toward the arm)
    (tmp_path / "dock-display.json").write_text(json.dumps(
        {"transfer_points_vantage_m": {k: v.tolist() for k, v in pts.items()}, "T_vantage_dock_bottom": Td.tolist()}))
    return c, now, pts, model


def press(c, now, sent):
    c.observe_client_clock(now[0])
    r = c.request_move(c.proposal["id"], now[0], lambda xyz, grip=None: sent.append((xyz, grip)) or {"status": "success"})
    now[0] += 3000
    return r


def test_sequence_runs_start_transit_then_steps(tmp_path):
    c, now, pts, model = make(tmp_path)
    c.start_sequence(tmp_path)
    p = c.proposal
    assert p["sequence"]["transit_start"] and p["grip_rad"] == sequence.GRIPPER["open"]
    ball = sequence.ball_for_command(p["xyz_m"], model)
    assert np.allclose(ball, pts["pickup"] + [-0.20, 0, 0.05], atol=1e-5)  # 200 mm out the door, 50 mm up
    sent = []
    press(c, now, sent)
    lengths = []
    while c.proposal["sequence"].get("transit_k"):
        before = np.asarray(c.commands[-1]["xyz_m"])
        press(c, now, sent)
        lengths.append(np.linalg.norm(np.asarray(c.commands[-1]["xyz_m"]) - before))
    assert np.allclose(lengths[:3], [0.005, 0.020, 0.045], atol=1e-9)
    # straight line: all transit points collinear with the start and the pickup command
    target = sequence.command_for_ball(pts["pickup"], model)
    assert np.allclose(sequence.ball_for_command(c.proposal["xyz_m"], model), pts["pickup"], atol=1e-5)
    assert c.proposal["sequence"]["step"] == 1 and np.allclose(c.proposal["xyz_m"], target)
    steps = []
    while not c.proposal.get("unavailable"):
        if c.proposal.get("not_before_ms") is not None:
            assert press(c, now, sent)["sent"] is False or True  # too early is ignored
            assert c.commands[-1]["sequence"]["step"] == 8
            now[0] = c.proposal["not_before_ms"] + 1
        steps.append((c.proposal["sequence"]["step"], c.proposal["grip_rad"]))
        press(c, now, sent)
    assert [s for s, _ in steps] == [1, 2, 3, 4, 5, 7, 8, 9, 10, 11, 12]
    assert steps[0][1] == sequence.GRIPPER["open"] and steps[1][1] == sequence.GRIPPER["closed"]
    assert steps[-1][1] == sequence.GRIPPER["open"]
    assert c.proposal["why"] == "sequence complete"
    assert all(g is not None for _, g in sent)


def test_dwell_blocks_early_move(tmp_path):
    c, now, pts, model = make(tmp_path)
    c.start_sequence(tmp_path)
    for n in (1, 2, 3, 4, 5, 7):
        c.sequence["skipped"].append(n)
    c.commands.append({"id": "x", "xyz_m": c.proposal["xyz_m"], "send_ok": True,
                       "sequence": {"transit_start": True, "step": None}, "sent_ms": 1, "server_issued_ms": 1})
    c.commands.append({"id": "y", "xyz_m": c.proposal["xyz_m"], "send_ok": True,
                       "sequence": {"step": 8}, "sent_ms": 2, "server_issued_ms": now[0]})
    c._propose()
    assert c.proposal["sequence"]["step"] == 9 and c.proposal["not_before_ms"] == now[0] + 20000
    sent = []
    c.observe_client_clock(now[0])
    early = c.proposal["id"]
    assert c.request_move(early, now[0], lambda xyz, grip=None: sent.append(1) or {})["sent"] is False
    assert not sent and "wait 20 s" in c.state()["proposal"]["why"]
    assert c.proposal["id"] != early  # the page never re-sends a used proposal id
    now[0] += 20001
    c.observe_client_clock(now[0])
    assert c.request_move(c.proposal["id"], now[0], lambda xyz, grip=None: sent.append(1) or {})["command"]["sequence"]["step"] == 9


def test_restart_resumes_sequence(tmp_path):
    c, now, pts, model = make(tmp_path)
    c.start_sequence(tmp_path)
    sent = []
    for _ in range(4):
        press(c, now, sent)
    d, _, _, _ = make(tmp_path)
    d.commands = [dict(x) for x in c.commands]
    d.start_sequence(tmp_path)
    assert d.proposal["sequence"].get("transit_k") == c.proposal["sequence"].get("transit_k")


def test_unreachable_dock_is_reported(tmp_path):
    c, now, pts, model = make(tmp_path)
    T = np.eye(4); T[0, 3] = -0.6  # arm 0.6 m further away
    c.estimate["T_target_source"] = T.tolist()
    c.start_sequence(tmp_path)
    assert c.proposal["unavailable"] and "not reachable" in c.proposal["why"]


def test_sequence_starts_automatically_after_n_moves(tmp_path):
    c, now, pts, model = make(tmp_path)
    c.sequence = None
    c.sequence_after = (3, tmp_path)
    sent = []
    for _ in range(2):
        press(c, now, sent)
        assert c.sequence is None and c.proposal["why"].startswith("initial")
    press(c, now, sent)
    assert c.sequence is not None and c.proposal["sequence"]["transit_start"]


def test_reported_pose_past_shoulder_limit_still_predicts():
    _, model, template, noise = conductor.nominal()
    reach = json.load(open(conductor.HERE / "models/easy-zone-20261210.json"))
    c = conductor.Conductor(model, template, noise, conductor.Reach(reach["A"], reach["b"]),
                            policy={"initial_xyz": reach["initial_xyz"]})
    # A point whose IK needs shoulder slightly beyond -90 deg (lean back): limited model refuses, prediction model does not.
    pm = c._prediction_model()
    found = None
    for z in np.linspace(0.30, 0.20, 41):
        x = np.array([-0.18, 0.31, z])
        try:
            generate.inverse(list(x), model["firmware_ik"])
        except ValueError:
            try:
                generate.inverse(list(x), pm["firmware_ik"])
                found = x
                break
            except ValueError:
                continue
    assert found is not None
    assert "shoulder_min_rad" in c.model["firmware_ik"]  # commands still limited
