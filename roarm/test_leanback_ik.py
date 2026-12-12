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
def test_supplied_hand_placed_xyz_roundtrips(point):
    # Supplied XYZ, not a claim that absent original encoder readings were checked.
    # Hand placement reached -93 deg; the default -90 deg limit (powered stop ~-90.7) refuses that one,
    # so check the geometry with the limit relaxed to what was placed by hand.
    q = ik.inverse(*point, {**ik.DEFAULTS, "shoulder_min_rad": math.radians(-94)})
    assert abs(q[0]) <= math.pi / 2 and q[1] >= math.radians(-94)
    # Commands use the firmware's IK (with its t3 elbow term); its report/FK omits t3.
    np.testing.assert_allclose(ik.forward(q[0], q[1], q[2] + T3), point, atol=1e-10)
    assert np.linalg.norm(np.subtract(ik.forward(*q), point)) < 2.0  # mm: the firmware's own report offset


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
