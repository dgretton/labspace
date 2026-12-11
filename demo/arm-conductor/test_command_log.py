import json
import math

import conductor


def test_every_command_logged_with_model_and_pi_joints(tmp_path):
    _, model, template, noise = conductor.nominal()
    reach = json.loads((conductor.HERE / "models/easy-zone-20261210.json").read_text())
    c = conductor.Conductor(
        model,
        template,
        noise,
        conductor.Reach(reach["A"], reach["b"]),
        policy={"initial_xyz": reach["initial_xyz"]},
    )
    c.command_log = tmp_path / "logs" / "run-commands.jsonl"
    now = [1000.0]
    c.clock = lambda: now[0]
    c.observe_client_clock(now[0])
    pid = c.proposal["id"]
    c.request_move(
        pid,
        now[0],
        lambda xyz: {
            "status": "success",
            "joints_cmd_rad": [0.1, -1.0, 0.9, 3.14],
            "reported": {"x_m": xyz[0], "y_m": xyz[1], "z_m": xyz[2]},
        },
    )
    c.observe_client_clock(now[0])
    c.request_move(
        c.proposal["id"],
        now[0],
        lambda xyz: {"status": "error", "outcome": "refused-before-dispatch"},
    )
    lines = [json.loads(l) for l in c.command_log.read_text().splitlines()]
    assert [l["event"] for l in lines] == ["command", "command"]
    assert len(lines[0]["conductor_model_joints_rad"]) == 3 and all(
        math.isfinite(v) for v in lines[0]["conductor_model_joints_rad"]
    )
    assert lines[0]["pi_joints_cmd_rad"] == [0.1, -1.0, 0.9, 3.14] and lines[0]["xyz_m"]
    assert lines[1]["send_ok"] is False


def test_log_failure_never_raises(tmp_path):
    _, model, template, noise = conductor.nominal()
    c = conductor.Conductor(
        model, template, noise, conductor.Reach.box([0.1, -0.2, 0.0], [0.3, 0.2, 0.3])
    )
    (tmp_path / "f").write_text("x")
    c.command_log = tmp_path / "f" / "cannot" / "be" / "here.jsonl"
    c.log_event({"event": "x"})


def test_unknown_reply_logged_once_and_logging_failure_preserves_state(tmp_path):
    from unittest.mock import Mock

    _, model, template, noise = conductor.nominal()
    reach = json.loads((conductor.HERE / "models/easy-zone-20261210.json").read_text())
    c = conductor.Conductor(
        model,
        template,
        noise,
        conductor.Reach(reach["A"], reach["b"]),
        policy={"initial_xyz": reach["initial_xyz"]},
    )
    c.command_log = tmp_path / "commands.jsonl"
    c.clock = lambda: 1000.0
    c.observe_client_clock(1000.0)
    send = Mock(side_effect=OSError("lost reply"))
    result = c.request_move(c.proposal["id"], 1000.0, send)
    send.assert_called_once()
    assert result["sent"] and result["command"]["reply"]["outcome"] == "unknown"
    record = json.loads(c.command_log.read_text())
    assert record["id"] == c.commands[0]["id"] and record["send_ok"] is False
    assert "geometric" in record["conductor_model_joint_convention"]
    assert "not Ready-time" in record["pi_joint_convention"]
    assert record["pi_joints_cmd_rad"] is None and not c.in_flight
    blocked = tmp_path / "blocked"
    blocked.write_text("occupied")
    c.command_log = blocked / "fail.jsonl"
    c.observe_client_clock(1000.0)
    send = Mock(return_value={"status": "error", "outcome": "refused-before-dispatch"})
    result = c.request_move(c.proposal["id"], 1000.0, send)
    assert not result["sent"] and not c.in_flight and len(c.commands) == 2
    send.assert_called_once()
