import json, math

import conductor


def test_every_command_logged_with_model_and_pi_joints(tmp_path):
    _, model, template, noise = conductor.nominal()
    reach = json.load(open(conductor.HERE / "models/easy-zone-20261210.json"))
    c = conductor.Conductor(model, template, noise, conductor.Reach(reach["A"], reach["b"]),
                            policy={"initial_xyz": reach["initial_xyz"]})
    c.command_log = tmp_path / "logs" / "run-commands.jsonl"
    now = [1000.0]
    c.clock = lambda: now[0]
    c.observe_client_clock(now[0])
    pid = c.proposal["id"]
    c.request_move(pid, now[0], lambda xyz: {"status": "success", "joints_cmd_rad": [0.1, -1.0, 0.9, 3.14],
                                        "reported": {"x_m": xyz[0], "y_m": xyz[1], "z_m": xyz[2]}})
    c.observe_client_clock(now[0])
    c.request_move(c.proposal["id"], now[0], lambda xyz: {"status": "error", "outcome": "refused-before-dispatch"})
    lines = [json.loads(l) for l in c.command_log.read_text().splitlines()]
    assert [l["event"] for l in lines] == ["command", "command"]
    assert len(lines[0]["conductor_model_joints_rad"]) == 3 and all(math.isfinite(v) for v in lines[0]["conductor_model_joints_rad"])
    assert lines[0]["pi_joints_cmd_rad"] == [0.1, -1.0, 0.9, 3.14] and lines[0]["xyz_m"]
    assert lines[1]["send_ok"] is False


def test_log_failure_never_raises(tmp_path):
    _, model, template, noise = conductor.nominal()
    c = conductor.Conductor(model, template, noise, conductor.Reach.box([0.1, -0.2, 0.0], [0.3, 0.2, 0.3]))
    (tmp_path / "f").write_text("x")
    c.command_log = tmp_path / "f" / "cannot" / "be" / "here.jsonl"
    c.log_event({"event": "x"})


def test_restart_restores_commands_from_log(tmp_path):
    _, model, template, noise = conductor.nominal()
    reach = json.load(open(conductor.HERE / "models/easy-zone-20261210.json"))
    mk = lambda: conductor.Conductor(model, template, noise, conductor.Reach(reach["A"], reach["b"]),  # noqa: E731
                                     policy={"initial_xyz": reach["initial_xyz"]})
    c = mk()
    c.command_log = tmp_path / "run-commands.jsonl"
    now = [1000.0]
    c.clock = lambda: now[0]
    for _ in range(2):
        c.observe_client_clock(now[0])
        c.request_move(c.proposal["id"], now[0], lambda xyz: {"status": "success", "reported": {"x_m": xyz[0], "y_m": xyz[1], "z_m": xyz[2]}})
        now[0] += 5000
    with open(c.command_log, "a") as f:
        f.write('{"event": "command", "id": "torn')  # torn last line is ignored
    d = mk()
    assert d.restore_commands(c.command_log) == 2
    assert [x["id"] for x in d.commands] == [x["id"] for x in c.commands]
    assert d.commands[1]["xyz_reported_m"] == c.commands[1]["xyz_reported_m"]
    assert d.proposal["why"].startswith("initial spread pose 3/")
    assert d.restore_commands(c.command_log) == 0  # idempotent
