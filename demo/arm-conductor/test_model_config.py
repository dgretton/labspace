"""Declared endpoint profile and one new pure solve; no server/device execution."""

import ast
import json
import sys
from pathlib import Path

import numpy as np
import pytest

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import conductor
from sim import SimArmView


def test_default_stock_tip_geometry_and_explicit_override(tmp_path):
    config, model, template, noise = conductor.nominal()
    assert config["accepted_for_motion"] is False
    lengths = ("upper_m", "forearm_m", "shoulder_height_m")
    assert {k: model["physical_fk"][k] for k in lengths} == {
        k: model["firmware_ik"][k] for k in lengths
    }
    assert model["firmware_ik"]["base_limit_rad"] == pytest.approx(
        1.5707963267948966
    )  # Labspace lean-back IK
    assert config["cad_sha256"] == template["provenance"]["cad_sha256"]
    transform = np.asarray(model["T_tool_hand"])
    np.testing.assert_allclose(transform[:3, :3], [[0, -1, 0], [-1, 0, 0], [0, 0, -1]])
    np.testing.assert_allclose(transform @ [-0.001, 0, 0, 1], [0, 0, 0, 1], atol=1e-15)
    np.testing.assert_allclose(
        transform @ [-0.001, -0.030, 0, 1], [0.030, 0, 0, 1], atol=1e-15
    )
    # No extra 17.5/72.5-degree rotation: the tilt already belongs to the CAD.
    angle = np.radians(17.5)
    np.testing.assert_allclose(
        transform[:3, :3] @ [0, -np.cos(angle), np.sin(angle)],
        [np.cos(angle), 0, -np.sin(angle)],
    )
    old, _, _, _ = conductor.nominal(config=HERE.parent / "arm-synthetic/example.json")
    assert noise == old["noise"]
    assert old["physical_fk"]["forearm_m"] - old["firmware_ik"][
        "forearm_m"
    ] == pytest.approx(0.08)
    config["T_tool_hand"][0][3] = 0.007
    custom = tmp_path / "explicit-model.json"
    custom.write_text(json.dumps(config))
    _, override, _, _ = conductor.nominal(config=custom)
    assert override["T_tool_hand"][0][3] == 0.007
    assert conductor.nominal()[1]["T_tool_hand"][0][3] == 0


@pytest.mark.parametrize("fault", ["cad", "reflection", "missing"])
def test_bad_configuration_refuses_without_default_fallback(tmp_path, fault):
    config = json.loads(conductor.DEFAULT_CONFIG.read_bytes())
    if fault == "cad":
        config["cad_sha256"] = "0" * 64
    elif fault == "reflection":
        config["T_tool_hand"][2][2] = 1
    p = tmp_path / "invalid.json"
    if fault != "missing":
        p.write_text(json.dumps(config))
    with pytest.raises((ValueError, FileNotFoundError)):
        conductor.nominal(config=p)


def test_default_first_view_actual_fit_keeps_model_and_reference():
    config, model, template, noise = conductor.nominal()
    # Explicit new synthetic observation generator, not a physical correction.
    truth = np.eye(4)
    truth[:3, 3] = [0.12, -0.03, 0.08]
    synthetic = {
        **config,
        "T_vr_base": truth.tolist(),
        "distortion": {"translation_m": [0, 0, 0], "rotation_rad": [0, 0, 0]},
    }
    sim = SimArmView(
        synthetic, template, seed=168, samples=5, view_bias_m=0, jitter_m=0
    )
    lo, hi = np.asarray(config["command_bounds_m"])
    c = conductor.Conductor(
        model, template, noise, conductor.Reach.box(lo, hi), clock=sim.now
    )
    c.observe_client_clock(sim.now() - sim.headset_offset_ms)
    result = c.request_move(
        c.proposal["id"], sim.now() - sim.headset_offset_ms, sim.send
    )
    rows = sim.drain()
    for row in rows:
        row["conductor_command"] = {"id": result["command"]["id"]}
    assert c.ingest(rows) == 5
    estimate = c.refit_once()
    assert estimate is not None and estimate["commands"] == 1
    assert estimate["reference"] == sim.reference
    assert estimate["optimization_error_bound"] is None
    assert estimate["status"] == "STATIONARY" and estimate["nullity"] == 0
    np.testing.assert_allclose(estimate["T_target_source"], truth, atol=1e-8)
    proposal = c.state()["proposal"]
    pose = truth @ conductor.pairing.expected_pose(proposal["xyz_m"], model)
    grip = pose @ [*model["grip_point_arm_mount_cad_m"], 1]
    np.testing.assert_allclose(proposal["predicted_grip_quest_m"], grip[:3], atol=1e-8)


def test_server_config_is_loaded_before_workers_without_importing_server():
    tree = ast.parse((HERE / "server.py").read_text())
    main = next(
        n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == "main"
    )
    calls = [n for n in ast.walk(main) if isinstance(n, ast.Call)]
    arg = next(
        n
        for n in calls
        if n.args
        and isinstance(n.args[0], ast.Constant)
        and n.args[0].value == "--model-config"
    )
    assert any(
        k.arg == "default"
        and isinstance(k.value, ast.Constant)
        and k.value.value is None
        for k in arg.keywords
    )
    load = next(n for n in calls if ast.unparse(n.func) == "conductor.nominal")
    assert any(
        k.arg == "config" and ast.unparse(k.value) == "a.model_config"
        for k in load.keywords
    )
    workers = [
        n
        for n in calls
        if ast.unparse(n.func) in ("threading.Thread", "ThreadingHTTPServer", "Arm")
    ]
    assert workers and all(load.lineno < n.lineno for n in workers)


def test_easy_zone_initials_feasible_refusals_and_current_ghost():
    _config, model, template, noise = conductor.nominal()
    zone = json.loads((HERE / "models/easy-zone-20261210.json").read_text())
    c = conductor.Conductor(
        model,
        template,
        noise,
        conductor.Reach(zone["A"], zone["b"]),
        policy={"initial_xyz": zone["initial_xyz"]},
        clock=lambda: 10000,
    )
    assert len(c.initial) == 5
    np.testing.assert_allclose(c.proposal["xyz_m"], zone["initial_xyz"][0])
    c.observe_client_clock(10000)
    refused = c.request_move(
        c.proposal["id"],
        10000,
        lambda xyz: {"status": "error", "outcome": "refused-before-dispatch"},
    )
    assert refused["sent"] is False and refused["command"]["send_ok"] is False
    sent = c.request_move(
        c.proposal["id"],
        10000,
        lambda xyz: {
            "status": "success",
            "reported": dict(zip(("x_m", "y_m", "z_m"), zone["initial_xyz"][2])),
        },
    )
    assert sent["command"]["xyz_m"] == zone["initial_xyz"][1]
    assert sent["command"]["xyz_reported_m"] == zone["initial_xyz"][2]
    c.estimate = {"T_target_source": np.eye(4).tolist(), "revision": 4}
    state = c.state()
    current = state["current"]
    assert (
        current["command_id"] == sent["command"]["id"]
        and current["estimate_revision"] == 4
    )
    np.testing.assert_allclose(
        list(current["predicted_joints_quest_m"].values()),
        c._expected(zone["initial_xyz"][2]),
    )
    assert state["proposal"]["xyz_m"] != sent["command"]["xyz_m"]

    c.commands[-1]["xyz_reported_m"] = [0, 0, 0]
    assert c.state()["current"]["predicted_joints_quest_m"] is None
    c.commands[-1]["send_ok"] = False
    assert c.state()["current"] is None
