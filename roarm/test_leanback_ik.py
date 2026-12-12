"""Pure kinematics and injected server boundaries: no port discovery or device IO."""

import asyncio
import importlib.util
import json
import math
import sys
from pathlib import Path
from types import ModuleType
from unittest.mock import AsyncMock, Mock, patch

import numpy as np
import pytest

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import leanback_ik as ik

spec = importlib.util.spec_from_file_location(
    "leanback_server_test", HERE / "roarm_server.py"
)
server = importlib.util.module_from_spec(spec)
serial_stub = ModuleType("serial")
serial_tools = ModuleType("serial.tools")
serial_ports = ModuleType("serial.tools.list_ports")
serial_stub.tools = serial_tools
serial_tools.list_ports = serial_ports
serial_stub.Serial = Mock(side_effect=AssertionError("No device open"))
serial_ports.comports = Mock(side_effect=AssertionError("No device discovery"))
with patch.dict(
    sys.modules,
    {
        "serial": serial_stub,
        "serial.tools": serial_tools,
        "serial.tools.list_ports": serial_ports,
    },
):
    spec.loader.exec_module(server)


T3 = math.atan2(ik.DEFAULTS["l3B_mm"], ik.DEFAULTS["l3A_mm"])


@pytest.mark.parametrize(
    "point", [(-261.7, 20.9, 405.6), (-295.5, 270.3, 245.9), (-168.4, -161.3, 325)]
)
def test_supplied_xyz_firmware_ik_and_distinct_report_conventions(point):
    # Supplied XYZ, not a claim that absent original encoder readings were checked.
    # Hand placement reached -93 deg; the default -90 deg limit (powered stop ~-90.7) refuses that one,
    # so check the geometry with the limit relaxed to what was placed by hand.
    q = ik.inverse(*point, {**ik.DEFAULTS, "shoulder_min_rad": math.radians(-94)})
    assert abs(q[0]) <= math.pi / 2 and q[1] >= math.radians(-94)
    # Commands use the firmware's IK (with its t3 elbow term); its report/FK omits t3.
    np.testing.assert_allclose(ik.forward(q[0], q[1], q[2] + T3), point, atol=1e-10)
    assert (
        np.linalg.norm(np.subtract(ik.forward(*q), point)) < 2.0
    )  # mm: the firmware's own report offset


@pytest.mark.parametrize(
    "point",
    [(0, 0, 250), (-40, 0, 0), (1000, 0, 0), (float("nan"), 1, 1), (True, 1, 1)],
)
def test_unreachable_and_invalid_refuse(point):
    with pytest.raises(ValueError):
        ik.inverse(*point)


def test_config_missing_nonfinite_and_excess_base_limit(tmp_path):
    with pytest.raises(FileNotFoundError):
        ik.load_config(tmp_path / "missing.json")
    for key, value in [
        ("base_limit_rad", math.pi),
        ("base_limit_rad", float("nan")),
        ("shoulder_min_rad", 1),
        ("l2A_mm", 0),
    ]:
        with pytest.raises(ValueError):
            ik.inverse(200, 0, 200, {**ik.DEFAULTS, key: value})
    with pytest.raises(ValueError):
        ik.inverse(0, 200, 200, {**ik.DEFAULTS, "base_limit_rad": 0.2})


def test_kinematics_match_nominal_projection_for_both_sides_and_limits():
    spec = importlib.util.spec_from_file_location(
        "leanback_generate_test", HERE.parent / "demo/arm-synthetic/generate.py"
    )
    gen = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(gen)
    cfg = json.loads(
        (
            HERE.parent
            / "demo/arm-conductor/models/dana-endpoint-stock-tip-20261210.json"
        ).read_text()
    )
    rng = np.random.default_rng(169)
    points = np.r_[
        rng.uniform([-0.4, -0.4, -0.2], [0.4, 0.4, 0.45], (500, 3)),
        [
            [-0.000001, 0.2, 0.2],
            [0.000001, 0.2, 0.2],
            [-0.2, -0.000001, 0.3],
            [-0.2, 0.000001, 0.3],
        ],
    ]
    for point in points:
        try:
            q = ik.inverse(*(point * 1000))
        except ValueError:
            with pytest.raises(ValueError):
                gen.inverse(point, cfg["firmware_ik"])
        else:
            a = gen.inverse(point, cfg["firmware_ik"])
            np.testing.assert_allclose(
                q,
                [
                    a[0],
                    math.pi / 2 - a[1] - cfg["firmware_ik"]["shoulder_link_offset_rad"],
                    a[2] + cfg["firmware_ik"]["shoulder_link_offset_rad"] - T3,
                ],
                atol=1e-12,
            )
            np.testing.assert_allclose(
                gen.forward(a, cfg["physical_fk"])[:3, 3], point, atol=1e-12
            )
            assert abs(q[0]) <= math.pi / 2


@pytest.fixture(autouse=True)
def owned_command_log(monkeypatch, tmp_path):
    monkeypatch.setattr(
        server.RoArmServer, "COMMAND_LOG_DIR", str(tmp_path / "pi-commands")
    )


def make_server(monkeypatch):
    # Fail if any implementation path attempts real serial enumeration/opening.
    monkeypatch.setattr(
        server.RoArmServer,
        "_ensure_serial",
        Mock(side_effect=AssertionError("No hardware")),
    )
    return server.RoArmServer("unused", 0, [], 115200)


def test_refusal_precedes_any_serial_feedback_or_send(monkeypatch):
    s = make_server(monkeypatch)
    s.feedback = Mock(side_effect=AssertionError("feedback before refusal"))
    s.send_serial = Mock(side_effect=AssertionError("send before refusal"))
    for command in [
        {
            "type": "move_xyzt_interp",
            "x": -0.04,
            "y": 0,
            "z": 0,
            "grip_angle": 1,
            "speed": 0.1,
        },
        {"type": "move_xyzt", "x": float("nan"), "y": 0, "z": 0.2, "grip_angle": 1},
        {
            "type": "move_xyzt_interp",
            "x": 0.2,
            "y": 0,
            "z": 0.2,
            "grip_angle": 1,
            "speed": -1,
        },
    ]:
        result = asyncio.run(s.process_command(command))
        assert result["outcome"] == "refused-before-dispatch"
    s.feedback.assert_not_called()
    s.send_serial.assert_not_called()


def test_one_joint_command_no_arrival_claim_and_no_retry(monkeypatch):
    s = make_server(monkeypatch)
    s.feedback = Mock(return_value=None)
    s.send_serial = Mock()
    monkeypatch.setattr(server.asyncio, "sleep", AsyncMock())
    result = asyncio.run(
        s.process_command(
            {
                "type": "move_xyzt_interp",
                "x": -0.2617,
                "y": 0.0209,
                "z": 0.4056,
                "grip_angle": 1,
                "speed": 0.2,
            }
        )
    )
    assert (
        result["status"] == "success"
        and result["arrival_verified"] is False
        and result["reported"] is None
    )
    s.send_serial.assert_called_once()
    command = json.loads(s.send_serial.call_args.args[0])
    assert command["T"] == 102 and abs(command["base"]) <= math.pi / 2
    s.send_serial = Mock(side_effect=OSError("lost acknowledgement"))
    with pytest.raises(OSError):
        asyncio.run(s.move_xyzt(0.2, 0, 0.2, 1))
    s.send_serial.assert_called_once()


def test_async_commands_serialized_through_wait(monkeypatch):
    s = make_server(monkeypatch)

    async def run():
        entered = []
        release = asyncio.Event()

        async def command(c):
            entered.append(c)
            if c == 1:
                await release.wait()
            return c

        s._process_command = command
        a = asyncio.create_task(s.process_command(1))
        await asyncio.sleep(0)
        b = asyncio.create_task(s.process_command(2))
        await asyncio.sleep(0)
        assert entered == [1]
        release.set()
        assert await a == 1 and await b == 2 and entered == [1, 2]

    asyncio.run(run())


def test_feedback_json_whitespace_and_malformed_records(monkeypatch):
    s = make_server(monkeypatch)
    s._ensure_serial = Mock()
    s.serial = Mock()
    d = {"T": 1051, "x": 200, "y": 0, "z": 250, "b": 0, "s": -0.2, "e": 1, "t": 1}
    s.serial.readline = Mock(
        side_effect=[b"not-json\n", b'{"T": 1051}\n', json.dumps(d).encode()]
    )
    reply = s.feedback()
    assert reply["x_m"] == 0.2 and reply["z_m"] == 0.25
    assert s.serial.write.call_count == 1


def test_default_limit_refuses_beyond_minus_90():
    with pytest.raises(ValueError):
        ik.inverse(-295.5, 270.3, 245.9)  # hand-placed at -93 deg shoulder


def test_elbow_bracket_components_match_effective_link_without_double_counting():
    # Independent component formula for the shoulder->elbow L bracket. No photo scale is inferred.
    spec = importlib.util.spec_from_file_location(
        "bracket_generate_test", HERE.parent / "demo/arm-synthetic/generate.py"
    )
    gen = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(gen)
    for a, b in [(236.82, 30.0), (240.0, 25.0)]:
        cfg = {**ik.DEFAULTS, "l2A_mm": a, "l2B_mm": b}
        upper, forearm, offset, _ = ik._links(cfg)
        physical = {
            "upper_m": upper / 1000,
            "forearm_m": forearm / 1000,
            "shoulder_height_m": 0,
        }
        for base, shoulder, elbow in [(0, 0, 0), (0.6, -0.9, 1.1), (-0.7, 0.3, 1.8)]:
            radial = (
                a * math.sin(shoulder)
                + b * math.cos(shoulder)
                + forearm * math.sin(shoulder + elbow)
            )
            height = (
                a * math.cos(shoulder)
                - b * math.sin(shoulder)
                + forearm * math.cos(shoulder + elbow)
            )
            expected = [radial * math.cos(base), radial * math.sin(base), height]
            np.testing.assert_allclose(
                ik.forward(base, shoulder, elbow, cfg), expected, atol=1e-12
            )
            geometric = [base, math.pi / 2 - shoulder - offset, elbow - offset]
            pose = gen.forward(geometric, physical)
            np.testing.assert_allclose(
                pose[:3, 3], np.array(expected) / 1000, atol=1e-15
            )
            phi = math.pi / 2 - shoulder - elbow
            np.testing.assert_allclose(
                pose[:3, 0],
                [
                    math.cos(base) * math.cos(phi),
                    math.sin(base) * math.cos(phi),
                    math.sin(phi),
                ],
                atol=1e-15,
            )
    assert ik.forward(0, 0, 0)[0] == pytest.approx(30)


def test_pi_diagnostic_pairs_attempt_feedback_and_unknown_without_retry(
    monkeypatch, tmp_path
):
    s = make_server(monkeypatch)
    before = {"base_rad": 0, "shoulder_rad": 0, "elbow_rad": 0}
    reported = {**before, "x_m": 0.19, "y_m": 0.01, "z_m": 0.21}
    s.feedback = Mock(side_effect=[before, reported, before])
    s.send_serial = Mock()
    monkeypatch.setattr(server.asyncio, "sleep", AsyncMock())
    # An unchanged host wall clock must not merge two dispatch identities.
    monkeypatch.setattr(server.time, "time", lambda: 1234.0)
    reply = asyncio.run(s.move_xyzt(0.2, 0, 0.2, 1))
    s.send_serial = Mock(side_effect=OSError("unknown serial outcome"))
    with pytest.raises(OSError, match="unknown serial"):
        asyncio.run(s.move_xyzt(0.2, 0, 0.2, 1))
    s.send_serial.assert_called_once()
    records = [
        json.loads(line)
        for p in (tmp_path / "pi-commands").glob("*.jsonl")
        for line in p.read_text().splitlines()
    ]
    assert [r["event"] for r in records] == ["dispatch", "after", "dispatch", "unknown"]
    assert records[0]["move_id"] == records[1]["move_id"] == reply["move_id"]
    assert records[2]["move_id"] == records[3]["move_id"] != reply["move_id"]
    assert records[0]["before"] == before and records[1]["reported"] == reported
    assert records[1]["arrival_verified"] is False
    serial = json.loads(records[0]["serial"])
    assert [serial[k] for k in ("base", "shoulder", "elbow", "hand")] == reply[
        "joints_cmd_rad"
    ]


def test_log_io_and_diagnostic_print_failure_preserve_command_outcome(
    monkeypatch, tmp_path
):
    s = make_server(monkeypatch)
    blocked = tmp_path / "file"
    blocked.write_text("occupied")
    s.COMMAND_LOG_DIR = str(blocked / "logs")
    monkeypatch.setattr("builtins.print", Mock(side_effect=OSError("closed output")))
    monkeypatch.setattr(server.asyncio, "sleep", AsyncMock())
    s.feedback = Mock(return_value=None)
    s.send_serial = Mock()
    reply = asyncio.run(s.move_xyzt(0.2, 0, 0.2, 1))
    assert reply["status"] == "success" and reply["arrival_verified"] is False
    s.send_serial.assert_called_once()
    s.send_serial.reset_mock()
    refused = asyncio.run(s.move_xyzt(-0.04, 0, 0, 1))
    assert refused["outcome"] == "refused-before-dispatch"
    s.send_serial.assert_not_called()


def test_forward_halfspace_matches_pinned_firmware_equations_and_report_offset():
    # Independently transcribed simpleLinkageIkRad at waveshareteam/roarm_m2
    # c6ccc5bda2eb92df2f0850d3e63cc42b81557f4f/RoArm-M2_example/RoArm-M2_module.h.
    # Test stock and a declared synthetic geometry; neither is physical validation.
    for cfg in [
        ik.DEFAULTS,
        {**ik.DEFAULTS, "l2A_mm": 240, "l2B_mm": 25, "l3A_mm": 275, "l3B_mm": 4},
    ]:
        LA = math.sqrt(cfg["l2A_mm"] ** 2 + cfg["l2B_mm"] ** 2)
        LB = math.sqrt(cfg["l3A_mm"] ** 2 + cfg["l3B_mm"] ** 2)
        t2 = math.atan(cfg["l2B_mm"] / cfg["l2A_mm"])
        t3 = math.atan(cfg["l3B_mm"] / cfg["l3A_mm"])
        for x, y in [(200, 0), (200, -140), (0, 200), (0, -200), (400, 30)]:
            for z in [0, 0.5e-6, -0.5e-6, 1e-6, -1e-6, 90, -100, 200]:
                radial = math.sqrt(x * x + y * y)
                zz = 0 if abs(z) < 1e-6 else z
                length = math.sqrt(radial * radial + zz * zz)
                psi = (
                    math.acos((LA * LA + length * length - LB * LB) / (2 * LA * length))
                    + t2
                )
                omega = math.acos(
                    (LB * LB + length * length - LA * LA) / (2 * length * LB)
                )
                expected = [
                    math.atan2(y, x),
                    math.pi / 2 - math.atan2(zz, radial) - psi,
                    psi + omega - t3,
                ]
                actual = ik.inverse(x, y, z, cfg)
                np.testing.assert_allclose(actual, expected, rtol=0, atol=1e-14)
                # Independent EEMode 0 reporting formula intentionally omits t3.
                b, s, e = actual
                r = LA * math.cos(math.pi / 2 - s - t2) + LB * math.cos(
                    math.pi / 2 - e - s
                )
                h = LA * math.sin(math.pi / 2 - s - t2) + LB * math.sin(
                    math.pi / 2 - e - s
                )
                report = [r * math.cos(b), r * math.sin(b), h]
                np.testing.assert_allclose(
                    ik.forward(*actual, cfg), report, rtol=0, atol=1e-12
                )
                assert np.linalg.norm(np.subtract(report, [x, y, zz])) == pytest.approx(
                    2 * LB * math.sin(t3 / 2), abs=1e-12
                )


@pytest.mark.parametrize(
    "angle", [None, True, float("nan"), float("inf"), -0.01, 3.30001]
)
def test_gripper_invalid_target_refuses_without_feedback_or_dispatch(
    monkeypatch, angle
):
    s = make_server(monkeypatch)
    s.feedback = Mock(side_effect=AssertionError("feedback before validation"))
    s.send_serial = Mock(side_effect=AssertionError("dispatch before validation"))
    result = asyncio.run(s.process_command({"type": "gripper", "angle": angle}))
    assert result["outcome"] == "refused-before-dispatch"
    s.feedback.assert_not_called()
    s.send_serial.assert_not_called()


@pytest.mark.parametrize(
    "before",
    [
        None,
        {},
        {"base_rad": 0, "shoulder_rad": 0, "elbow_rad": float("nan")},
        {"base_rad": 1.6, "shoulder_rad": 0, "elbow_rad": 1},
        {"base_rad": 0, "shoulder_rad": -1.6, "elbow_rad": 1},
    ],
)
def test_gripper_missing_or_out_of_bounds_feedback_refuses(monkeypatch, before):
    s = make_server(monkeypatch)
    s.feedback = Mock(return_value=before)
    s.send_serial = Mock()
    reply = asyncio.run(
        s.process_command({"type": "gripper", "angle": s.GRIPPER_CLOSED_RAD})
    )
    assert reply["outcome"] == "refused-before-dispatch"
    s.send_serial.assert_not_called()


def test_gripper_targets_exact_logged_joints_unique_ids_and_no_arrival_claim(
    monkeypatch, tmp_path
):
    s = make_server(monkeypatch)
    before = {"base_rad": 0.2, "shoulder_rad": -0.6, "elbow_rad": 1.1}
    s.feedback = Mock(side_effect=[before, None, before, None])
    s.send_serial = Mock()
    monkeypatch.setattr(server.asyncio, "sleep", AsyncMock())
    monkeypatch.setattr(server.time, "time", lambda: 1234)
    replies = [
        asyncio.run(s.process_command({"type": "gripper", "angle": a}))
        for a in [s.GRIPPER_CLOSED_RAD, s.GRIPPER_OPEN_RAD]
    ]
    assert len({r["move_id"] for r in replies}) == 2
    assert s.send_serial.call_count == 2
    for reply, call in zip(replies, s.send_serial.call_args_list, strict=True):
        cmd = json.loads(call.args[0])
        assert cmd == {
            "T": 102,
            "base": 0.2,
            "shoulder": -0.6,
            "elbow": 1.1,
            "hand": reply["gripper_cmd_rad"],
            "spd": 200,
            "acc": 10,
        }
        assert reply["joints_cmd_rad"] == [0.2, -0.6, 1.1, reply["gripper_cmd_rad"]]
        assert reply["status"] == "success" and reply["reported"] is None
        assert all(
            reply[k] is False
            for k in ["arrival_verified", "grasp_verified", "release_verified"]
        )
    records = [
        json.loads(line)
        for p in (tmp_path / "pi-commands").glob("*.jsonl")
        for line in p.read_text().splitlines()
    ]
    assert [r["event"] for r in records] == ["dispatch", "after", "dispatch", "after"]
    for i, reply in enumerate(replies):
        assert (
            records[2 * i]["move_id"]
            == records[2 * i + 1]["move_id"]
            == reply["move_id"]
        )
        assert records[2 * i]["serial"] == s.send_serial.call_args_list[i].args[0]


@pytest.mark.parametrize("phase", ["send", "wait", "after"])
def test_gripper_unknown_or_cancelled_attempt_never_retries(
    monkeypatch, tmp_path, phase
):
    s = make_server(monkeypatch)
    before = {"base_rad": 0, "shoulder_rad": 0, "elbow_rad": 1}
    s.feedback = Mock(
        side_effect=[before, OSError("after failed")] if phase == "after" else [before]
    )
    s.send_serial = Mock(
        side_effect=OSError("send failed") if phase == "send" else None
    )
    monkeypatch.setattr(
        server.asyncio,
        "sleep",
        AsyncMock(side_effect=asyncio.CancelledError() if phase == "wait" else None),
    )
    with pytest.raises(asyncio.CancelledError if phase == "wait" else OSError):
        asyncio.run(s.process_command({"type": "gripper", "angle": s.GRIPPER_OPEN_RAD}))
    s.send_serial.assert_called_once()
    records = [
        json.loads(line)
        for p in (tmp_path / "pi-commands").glob("*.jsonl")
        for line in p.read_text().splitlines()
    ]
    assert [r["event"] for r in records] == ["dispatch", "unknown"]
    assert records[0]["move_id"] == records[1]["move_id"]


def test_gripper_log_and_print_failure_do_not_change_result(monkeypatch, tmp_path):
    s = make_server(monkeypatch)
    blocked = tmp_path / "occupied"
    blocked.write_text("file")
    s.COMMAND_LOG_DIR = str(blocked / "logs")
    monkeypatch.setattr("builtins.print", Mock(side_effect=OSError("closed output")))
    monkeypatch.setattr(server.asyncio, "sleep", AsyncMock())
    s.feedback = Mock(return_value={"base_rad": 0, "shoulder_rad": 0, "elbow_rad": 1})
    s.send_serial = Mock()
    reply = asyncio.run(
        s.process_command({"type": "gripper", "angle": s.GRIPPER_CLOSED_RAD})
    )
    assert reply["status"] == "success" and reply["grasp_verified"] is False
    s.send_serial.assert_called_once()


def test_xyz_accepts_dana_hand_target_and_refuses_above_range(monkeypatch):
    s = make_server(monkeypatch)
    s.feedback = Mock(return_value=None)
    s.send_serial = Mock()
    monkeypatch.setattr(server.asyncio, "sleep", AsyncMock())
    reply = asyncio.run(s.move_xyzt(0.2, 0, 0.2, s.GRIPPER_CLOSED_RAD))
    assert reply["status"] == "success"
    assert json.loads(s.send_serial.call_args.args[0])["hand"] == 3.2114
    assert "firmware t3" in reply["ik"]
    s.send_serial.reset_mock()
    assert (
        asyncio.run(s.move_xyzt(0.2, 0, 0.2, 3.31))["outcome"]
        == "refused-before-dispatch"
    )
    s.send_serial.assert_not_called()
