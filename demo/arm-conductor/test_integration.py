"""Shared viewer archive -> pure conductor -> real solve -> browser display.

No HTTP listener, robot import, device or historical simulation run is used.
"""

import hashlib
import importlib.util
import json
import subprocess
import sys
import threading
from copy import deepcopy
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import conductor
from sim import SimArmView


def module(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    result = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(result)
    return result


storage = module(
    "lab_view_storage_test", HERE.parent / "lab-view/test_lab_view_server.py"
)
service = module("conductor_service_test", HERE / "server.py")


def make():
    # This fixture intentionally retains its original synthetic truth/model.
    config, model, template, noise = conductor.nominal(
        config=HERE.parent / "arm-synthetic/example.json"
    )
    lo, hi = np.asarray(config["command_bounds_m"])
    sim = SimArmView(config, template, seed=139, samples=5, view_bias_m=0.002)
    c = conductor.Conductor(
        model, template, noise, conductor.Reach.box(lo, hi), clock=sim.now
    )
    return c, sim


def move(c, sim):
    t = sim.now() - sim.headset_offset_ms
    c.observe_client_clock(t)
    return c.request_move(c.proposal["id"], t, sim.send)["command"]


def test_first_view_reports_and_grip_is_current_proposal_display_only():
    c, sim = make()
    cmd = move(c, sim)  # Pure SimArmView, never a device command.
    rows = sim.drain()
    for row in rows:
        row["conductor_command"] = {"id": cmd["id"]}
    c.ingest(rows)
    estimate = c.refit_once()
    assert estimate is not None and estimate["commands"] == 1
    assert estimate["reference"] == sim.reference
    assert "poorly constrained" in estimate["constraint"]
    assert estimate["optimization_error_bound"] is None
    assert estimate["stop_reason"]
    proposal, commands, original_rows = (
        deepcopy(c.proposal),
        deepcopy(c.commands),
        deepcopy(c.rows),
    )
    state = c.state()
    xyz = proposal["xyz_m"]
    q = conductor.generate.inverse(xyz, c.model["firmware_ik"])
    pose = (
        np.array(estimate["T_target_source"])
        @ conductor.generate.forward(q, c.model["physical_fk"])
        @ np.array(c.model["T_tool_hand"])
    )
    expected = pose @ [*c.model["grip_point_arm_mount_cad_m"], 1]
    np.testing.assert_allclose(
        state["proposal"]["predicted_grip_quest_m"], expected[:3]
    )
    assert (
        state["proposal"]["grip_prediction"]["estimate_revision"]
        == estimate["revision"]
    )
    assert state["proposal"]["grip_prediction"]["uncertainty_status"] == "unavailable"
    assert (c.proposal, c.commands, c.rows) == (proposal, commands, original_rows)
    # The marker is optional for callers that have no declared grip geometry.
    del c.model["grip_point_arm_mount_cad_m"]
    assert "predicted_grip_quest_m" not in c.state()["proposal"]


def test_custom_cad_without_grip_keeps_hand_model(tmp_path):
    cad = json.loads(
        (HERE.parent / "lab-transfer/nominal-arm-hand-20261205.json").read_bytes()
    )
    del cad["grip_point_arm_mount_cad_m"]
    path = tmp_path / "cad-without-grip.json"
    path.write_text(json.dumps(cad))
    config = json.loads(conductor.DEFAULT_CONFIG.read_bytes())
    config["cad_sha256"] = hashlib.sha256(path.read_bytes()).hexdigest()
    config_path = tmp_path / "matching-config.json"
    config_path.write_text(json.dumps(config))
    _, model, template, _ = conductor.nominal(cad=path, config=config_path)
    assert "grip_point_arm_mount_cad_m" not in model
    assert len(template["points"]) == 25


def test_restart_and_exhausted_proposal():
    a, sa = make()
    b, sb = make()
    ca, cb = move(a, sa), move(b, sb)
    assert ca["id"] != cb["id"], "restart must not reuse command identities"
    rows = sa.drain()
    for r in rows:
        r["conductor_command"] = {"id": ca["id"]}
    b.ingest(rows)
    assert b._paired_rows()[0] == [], "old command cannot bind to a new process"
    b.estimate = {"T_target_source": np.eye(4).tolist()}
    b.initial, b.candidates = [], np.empty((0, 3))
    b._propose()
    assert b.state()["proposal"]["unavailable"]


def test_real_packet_to_drawable_estimate(tmp_path):
    c, sim = make()
    s, base, _ = storage.setup(tmp_path)
    seen = {}
    sim.session, sim.reference = s.id, base["reference"]
    try:
        selected = []
        for seq in range(4):
            cmd = move(c, sim)
            rows = []
            for r in sim.drain():
                row = deepcopy(base)
                row.update(id=r["id"], source={"handedness": "left", "runtime_id": 1})
                row["clocks"]["wallclock_ms"] = r["clocks"]["wallclock_ms"]
                row["admission"]["ready_at_ms"] = seq * 10000
                row["conductor_command"] = {
                    "id": cmd["id"],
                    "proposal_id": cmd["proposal"],
                    "requested_ms": cmd["sent_ms"],
                }
                positions = {j["name"]: j["position_m"] for j in r["joints"]}
                for joint in row["joints"]:
                    joint["position_m"] = positions[joint["name"]]
                rows.append(row)
            selected.extend(rows)
            raw = storage.packet(s, rows, seq)
            s.ingest(raw)  # real lab-view validation and exact packet/receipt archive
            assert service.read_packets_once(s.output, c, seen) == len(rows)
        assert service.read_packets_once(s.output, c, seen) == 0
        assert len(c.rows) == 20 and not s.windows  # arm rows never enter deck solve
        # Explicit unbound rows remain unpaired, even with a matching wallclock.
        unbound = deepcopy(selected[-1])
        unbound.update(id="unbound", conductor_command=None)
        c.ingest([unbound])
        assert len(c._paired_rows()[0]) == 20
        estimate = c.refit_once()  # one NEW bounded synthetic fit, generic Nestbox
        assert estimate is not None, c.fit_error
        assert estimate["nullity"] == 0 and estimate["views"] == 4
        assert len(estimate["source_ids"]) == 20 * 25
        print(
            f"NEW integration fit: {estimate['status']}, {estimate['iterations']} iterations, nullity {estimate['nullity']}"
        )
        script = """
import fs from 'node:fs';
import assert from 'node:assert/strict';
import {boundEstimate,armGeometry} from './demo/lab-view/display.mjs';
const {state,session,reference}=JSON.parse(fs.readFileSync(0,'utf8'));
assert.ok(boundEstimate(state.estimate,session,reference));
assert.ok(!boundEstimate(state.estimate,session,{...reference,generation:1}));
const drawn=armGeometry(state.estimate.T_target_source,state.reach,state.proposal.predicted_joints_quest_m,state.proposal.why);
assert.ok(drawn.poly.vertices.length>=4 && drawn.geometry.length>=5);
assert.ok(drawn.geometry.every(g=>g.vertices.every(Number.isFinite)));
console.log('Real estimate accepted by boundEstimate; arm base, axes, reach and ghost geometry produced');
"""
        result = subprocess.run(
            ["node", "--input-type=module", "-e", script],
            input=json.dumps(
                {"state": c.state(), "session": s.id, "reference": base["reference"]}
            ),
            text=True,
            cwd=HERE.parents[1],
            capture_output=True,
            check=True,
        )
        print(result.stdout.strip())
        # Complete but corrupt receipt is never handed to the interpreter.
        receipt = s.output / "packets/000003.receipt.json"
        original = receipt.read_bytes()
        corrupt = json.loads(original)
        corrupt["sha256"] = "bad"
        receipt.write_text(json.dumps(corrupt))
        other, _ = make()
        other_seen = {}
        assert service.read_packets_once(s.output, other, other_seen) == 15
        receipt.unlink()
        assert service.read_packets_once(s.output, other, other_seen) == 0
        receipt.write_bytes(original)
        assert service.read_packets_once(s.output, other, other_seen) == 5
    finally:
        s.close()


def test_stale_solve_cannot_replace_current_context(monkeypatch):
    c, sim = make()
    for _ in range(3):
        cmd = move(c, sim)
        rows = sim.drain()
        for r in rows:
            r["conductor_command"] = {"id": cmd["id"]}
        c.ingest(rows)
    began, release = threading.Event(), threading.Event()

    def solve(*args, **kwargs):
        began.set()
        assert release.wait(10)
        return {}  # a stale result must be rejected before reading estimate fields

    monkeypatch.setattr(conductor.alignment, "solve_pairs", solve)
    worker = threading.Thread(target=c.refit_once)
    worker.start()
    assert began.wait(10)
    sim.reference = {**sim.reference, "id": "different-reference"}
    cmd = move(c, sim)
    rows = sim.drain()
    for r in rows:
        r["conductor_command"] = {"id": cmd["id"]}
    c.ingest(rows)
    release.set()
    worker.join(10)
    assert not worker.is_alive() and c.estimate is None


def test_malformed_rows_clock_unknown_send_and_skip():
    c, sim = make()
    for bad in [None, "bad", float("nan"), float("inf"), True]:
        c.observe_client_clock(bad)
    assert c.offsets == []
    cmd = move(c, sim)
    row = sim.drain()[0]
    row["conductor_command"] = {"id": cmd["id"]}
    variants = []
    for edit in [
        lambda r: r["reference"].update(generation=float("inf")),
        lambda r: r["joints"][0].update(name=r["joints"][1]["name"]),
        lambda r: r["clocks"].update(wallclock_ms="100"),
        lambda r: r.update(id=[]),
    ]:
        r = deepcopy(row)
        edit(r)
        variants.append(r)
    assert c.ingest(variants + [None, "bad"]) == 0
    c.in_flight = True
    proposal = deepcopy(c.proposal)
    assert c.skip(proposal["id"]) == proposal
    assert not c.request_move(proposal["id"], sim.now(), lambda _: None)["sent"]
    c.in_flight = False
    c.commands[0]["send_ok"] = False
    assert c.ingest([row]) == 1
    assert c._paired_rows()[0] == []
    C = np.eye(6).tolist()
    for bad in [
        {"nullity": 1, "status": "STATIONARY", "conditional_covariance": C},
        {"nullity": 0, "status": "FAILED", "conditional_covariance": C},
        {
            "nullity": 0,
            "status": "STATIONARY",
            "conditional_covariance": (-np.eye(6)).tolist(),
        },
    ]:
        assert c._usable_covariance(bad) is None
