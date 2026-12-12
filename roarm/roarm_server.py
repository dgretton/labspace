import asyncio
import json
import math
import os
import threading
import time
import uuid

import leanback_ik
import serial
import serial.tools
import serial.tools.list_ports


class RoArmServer:
    CMD_XYZT_DIRECT_CTRL = 1041
    CMD_XYZT_GOAL_CTRL = 104
    CMD_JOINTS_RAD_CTRL = 102
    CMD_FEEDBACK = 105

    def __init__(self, host, port, usb_ports, baud_rate, print_read=False):
        self.host = host
        self.port = port
        self.usb_ports = usb_ports
        self.baud_rate = baud_rate
        self.serial = None
        self.active_serial_port = None
        self.serial_lock = threading.RLock()
        self._prev_xyz = None
        self.command_lock = asyncio.Lock()
        # Our own IK (|base| <= 90 deg, lean back behind the base); XYZ interface unchanged.
        config_path = os.path.join(
            os.path.dirname(os.path.abspath(__file__)), "leanback_ik.json"
        )
        self.ik_cfg = leanback_ik.load_config(
            config_path if os.path.exists(config_path) else None
        )

        if print_read:
            # Start the serial reading thread
            self.serial_thread = threading.Thread(target=self.read_serial)
            self.serial_thread.daemon = True
            self.serial_thread.start()

    def _ensure_serial(self):
        system_usbs = [usb.device for usb in serial.tools.list_ports.comports()]
        system_usbs.extend(
            ["/dev/" + d for d in os.listdir("/dev") if "usb" in d.lower()]
        )
        if self.active_serial_port not in system_usbs:
            print(
                f"Active serial port {self.active_serial_port} is not in system USBs. Closing serial port."
            )
            try:
                self.serial is not None and self.serial.close()
            except OSError as exc:
                print(f"Serial close failed: {exc}")
            self.serial = None
        while self.serial is None:
            for usb_port in self.usb_ports:
                print(f"Attempting to open serial port {usb_port}.")
                try:
                    self.serial = serial.Serial(
                        usb_port, baudrate=self.baud_rate, dsrdtr=None, timeout=0.1
                    )
                    self.serial.setRTS(False)
                    self.serial.setDTR(False)
                    self.active_serial_port = usb_port
                    print(f"Opened serial port {usb_port}.")
                    return
                except serial.SerialException:
                    print(f"Failed to open serial port {usb_port}.")
            print("Retrying in 1 second.")
            time.sleep(1)

    def send_serial(self, command):
        self._ensure_serial()
        with self.serial_lock:
            self.serial.write(command.encode() + b"\n")

    def read_serial(self):
        self._ensure_serial()
        while True:
            with self.serial_lock:
                data = self.serial.readline().decode("utf-8")
                if data:
                    print(f"Received from arm: {data}", end="")
            time.sleep(0.1)

    async def handle_client(self, reader, writer):
        while True:
            data = await reader.read(4096)
            if not data:
                break

            message = json.loads(data.decode())
            print(f"Received from client: {message}")

            response = await self.process_command(message)

            writer.write(json.dumps(response).encode())
            await writer.drain()

        writer.close()

    async def process_command(self, command):
        # A threading.RLock cannot serialize coroutines sharing one event-loop thread.
        async with self.command_lock:
            return await self._process_command(command)

    async def _process_command(self, command):
        if not isinstance(command, dict):
            return {
                "status": "error",
                "outcome": "refused-before-dispatch",
                "message": "Command must be an object",
            }
        if command.get("type") in ("move_xyzt_interp", "move_xyzt"):
            required = ("x", "y", "z", "grip_angle") + (
                ("speed",) if command["type"] == "move_xyzt_interp" else ()
            )
            if any(
                isinstance(command.get(k), bool)
                or not isinstance(command.get(k), (int, float))
                or not math.isfinite(command[k])
                for k in required
            ):
                return {
                    "status": "error",
                    "outcome": "refused-before-dispatch",
                    "message": "Finite XYZ, grip and speed required",
                }
        if command.get("type") == "move_xyzt_interp":
            return await self.move_joints_to_xyz(
                command["x"],
                command["y"],
                command["z"],
                command["grip_angle"],
                command["speed"],
            )
        elif command.get("type") == "move_xyzt":
            return await self.move_joints_to_xyz(
                command["x"], command["y"], command["z"], command["grip_angle"], 0.25
            )
        elif command.get("type") == "gripper":
            return await self.set_gripper(command.get("angle"))
        elif command.get("type") == "feedback":
            fb = self.feedback()
            return {
                "status": "success" if fb else "error",
                "reported": fb,
                "message": "arm feedback (T:105)" if fb else "no feedback reply",
            }
        return {"status": "error", "message": "Unknown command"}

    def feedback(self, timeout=1.5):
        """Read-only position query (T:105). Returns metres/radians as reported by the firmware, or None."""
        self._ensure_serial()
        with self.serial_lock:
            self.serial.reset_input_buffer()
            self.serial.write(json.dumps({"T": self.CMD_FEEDBACK}).encode() + b"\n")
            t0 = time.monotonic()
            while time.monotonic() - t0 < timeout:
                line = self.serial.readline().decode("utf-8", errors="replace").strip()
                try:
                    d = json.loads(line)
                except ValueError:
                    continue
                if not isinstance(d, dict) or d.get("T") != 1051:
                    continue
                if not all(
                    isinstance(d.get(k), (int, float))
                    and not isinstance(d[k], bool)
                    and math.isfinite(d[k])
                    for k in ("x", "y", "z", "b", "s", "e", "t")
                ):
                    continue
                return {
                    "x_m": d["x"] / 1000,
                    "y_m": d["y"] / 1000,
                    "z_m": d["z"] / 1000,
                    "base_rad": d["b"],
                    "shoulder_rad": d["s"],
                    "elbow_rad": d["e"],
                    "hand_rad": d["t"],
                    "load": {k: d.get(k) for k in ("torB", "torS", "torE", "torH")},
                }
        return None

    COMMAND_LOG_DIR = os.path.expanduser("~/roarm-command-log")

    def log_command(self, record):
        """Best-effort diagnostic of evaluated moves; not a command journal or arrival proof.
        IO can delay the caller, but a write failure must not change the outcome."""
        try:
            os.makedirs(self.COMMAND_LOG_DIR, exist_ok=True)
            record = {"wall_time_s": time.time(), **record}
            path = os.path.join(
                self.COMMAND_LOG_DIR, time.strftime("%Y%m%d") + ".jsonl"
            )
            with open(path, "a") as f:
                f.write(json.dumps(record, default=str) + "\n")
                f.flush()
                os.fsync(f.fileno())
        except Exception as e:  # noqa: BLE001
            try:
                print(f"command log write failed: {e}")
            except Exception:  # noqa: BLE001 -- even a broken output stream is diagnostic only
                return

    # Dana 2026-12-11, set on the arm: closed = 184.0 deg commanded (holds the ball, load ~-24 settled;
    # 184.5 shut the empty jaws), open = 159.5 deg commanded (reports ~159.9-160.2 deg).
    GRIPPER_CLOSED_RAD = 3.2114
    GRIPPER_OPEN_RAD = 2.7838
    GRIPPER_MAX_RAD = 3.30  # Dana 2026-12-11: 3.14 is ~4 deg short of truly closed; allow a little past pi

    async def set_gripper(self, angle):
        """One T:102 with reported arm joints and a new hand target.

        Reissuing feedback can move arm joints; this is not a stationary-arm guarantee.
        """

        def refused(reason):
            self.log_command(
                {
                    "event": "refused",
                    "kind": "gripper",
                    "gripper_rad": angle,
                    "reason": reason,
                }
            )
            return {
                "status": "error",
                "outcome": "refused-before-dispatch",
                "message": reason,
            }

        if (
            isinstance(angle, bool)
            or not isinstance(angle, (int, float))
            or not math.isfinite(angle)
            or not 0 <= angle <= self.GRIPPER_MAX_RAD
        ):
            return refused(f"Gripper angle must be in [0, {self.GRIPPER_MAX_RAD}] rad")
        before = self.feedback()
        keys = ("base_rad", "shoulder_rad", "elbow_rad")
        if not isinstance(before, dict) or any(
            type(before.get(k)) not in (int, float) or not math.isfinite(before[k])
            for k in keys
        ):
            return refused(
                "No complete finite joint feedback; gripper command not sent"
            )
        leanback_ik.validate_config(self.ik_cfg)
        if (
            abs(before["base_rad"]) > self.ik_cfg["base_limit_rad"]
            or before["shoulder_rad"] < self.ik_cfg["shoulder_min_rad"]
        ):
            return refused(
                "Reported arm joints exceed configured base/shoulder command bounds"
            )
        joints = [before[k] for k in keys] + [angle]
        arm_command = json.dumps(
            {
                "T": self.CMD_JOINTS_RAD_CTRL,
                "base": joints[0],
                "shoulder": joints[1],
                "elbow": joints[2],
                "hand": angle,
                "spd": 200,
                "acc": 10,
            }
        )
        move_id = str(uuid.uuid4())
        self.log_command(
            {
                "event": "dispatch",
                "kind": "gripper",
                "move_id": move_id,
                "gripper_rad": angle,
                "joints_cmd_rad": joints,
                "serial": arm_command,
                "before": before,
                "meaning": "dispatch attempt; reported arm joints reissued; not acceptance, stationary arm, grasp or release proof",
            }
        )
        try:
            self.send_serial(arm_command)
            await asyncio.sleep(1.5)
            after = self.feedback()
        except (Exception, asyncio.CancelledError) as e:
            self.log_command(
                {
                    "event": "unknown",
                    "kind": "gripper",
                    "move_id": move_id,
                    "reason": str(e),
                }
            )
            raise
        self.log_command(
            {
                "event": "after",
                "kind": "gripper",
                "move_id": move_id,
                "reported": after,
                "arrival_verified": False,
                "grasp_verified": False,
                "release_verified": False,
            }
        )
        return {
            "status": "success",
            "move_id": move_id,
            "gripper_cmd_rad": angle,
            "joints_cmd_rad": joints,
            "before": before,
            "reported": after,
            "arrival_verified": False,
            "grasp_verified": False,
            "release_verified": False,
            "message": "T:102 sent with reported arm joints and new hand target; arm motion, grasp and release unverified",
        }

    async def move_joints_to_xyz(self, x, y, z, t, speed):
        """XYZ in (metres, arm frame), joints out: our IK, then one T:102 joint command at a speed-derived rate."""
        try:
            if (
                any(
                    isinstance(v, bool)
                    or not isinstance(v, (int, float))
                    or not math.isfinite(v)
                    for v in (x, y, z, t, speed)
                )
                or speed <= 0
                or not 0 <= t <= self.GRIPPER_MAX_RAD
            ):
                raise ValueError(
                    f"Finite XYZ, hand in [0, {self.GRIPPER_MAX_RAD}], and positive speed required"
                )
            base, shoulder, elbow = leanback_ik.inverse(
                x * 1000, y * 1000, z * 1000, self.ik_cfg
            )
        except ValueError as e:
            self.log_command(
                {
                    "event": "refused",
                    "xyz_m": [x, y, z],
                    "hand_rad": t,
                    "speed": speed,
                    "ik_cfg": self.ik_cfg,
                    "reason": str(e),
                }
            )
            return {
                "status": "error",
                "outcome": "refused-before-dispatch",
                "message": f"Refused x:{x}m, y:{y}m, z:{z}m: {e}",
            }
        before = self.feedback()
        if before:
            dq = max(
                abs(base - before["base_rad"]),
                abs(shoulder - before["shoulder_rad"]),
                abs(elbow - before["elbow_rad"]),
            )
        else:
            dq = math.pi
        omega = min(
            1.5, max(0.05, speed if speed else 0.25) / 0.3
        )  # rad/s for the largest joint move
        duration = dq / omega
        spd = max(20, int(omega * 4096 / (2 * math.pi)))  # servo steps/s
        arm_command = json.dumps(
            {
                "T": self.CMD_JOINTS_RAD_CTRL,
                "base": base,
                "shoulder": shoulder,
                "elbow": elbow,
                "hand": t,
                "spd": spd,
                "acc": 10,
            }
        )
        move_id = str(uuid.uuid4())
        self.log_command(
            {
                "event": "dispatch",
                "move_id": move_id,
                "xyz_m": [x, y, z],
                "hand_rad": t,
                "speed": speed,
                "ik": "leanback |base|<=90deg; firmware t3 elbow convention",
                "ik_cfg": self.ik_cfg,
                "joints_cmd_rad": [base, shoulder, elbow, t],
                "spd": spd,
                "duration_s": duration,
                "serial": arm_command,
                "before": before,
                "meaning": "dispatch attempt; not proof of serial acceptance or arrival",
            }
        )
        # Once dispatched, an exception leaves the outcome unknown; do not retry.
        try:
            self.send_serial(arm_command)
            await asyncio.sleep(duration + 1.0)
            after = self.feedback()
        except (Exception, asyncio.CancelledError) as e:
            self.log_command({"event": "unknown", "move_id": move_id, "reason": str(e)})
            raise
        self.log_command(
            {
                "event": "after",
                "move_id": move_id,
                "reported": after,
                "arrival_verified": False,
            }
        )
        self.remember_position(x, y, z)
        return {
            "status": "success",
            "message": f"Joint command sent for x:{x}m, y:{y}m, z:{z}m, t:{t}rad; arrival unverified",
            "arrival_verified": False,
            "ik": "leanback |base|<=90deg; firmware t3 elbow convention",
            "move_id": move_id,  # key into the Pi's ~/roarm-command-log (dispatch + after records)
            "joints_cmd_rad": [base, shoulder, elbow, t],
            "spd": spd,
            "duration_s": duration,
            "before": before,
            "reported": after,
        }

    async def move_xyzt_interp(self, x, y, z, t, speed):
        return await self.process_command(
            {
                "type": "move_xyzt_interp",
                "x": x,
                "y": y,
                "z": z,
                "grip_angle": t,
                "speed": speed,
            }
        )

    async def move_xyzt(self, x, y, z, t):
        return await self.process_command(
            {"type": "move_xyzt", "x": x, "y": y, "z": z, "grip_angle": t}
        )

    def estimate_time(self, x, y, z, speed=None):
        if speed is None or speed > 0.25:
            speed = 0.25
        speed = max(speed, 0.001)
        if self._prev_xyz is None:
            return 10
        prev_x, prev_y, prev_z = self._prev_xyz
        estimated_time = 1
        estimated_time += (
            (x - prev_x) ** 2 + (y - prev_y) ** 2 + (z - prev_z) ** 2
        ) ** 0.5 / speed
        # add extra time if the arm has a negative x coordinate (reaching behind its base) and the y coordinate has changed sign
        if x < 0 and prev_x >= 0 and y * prev_y < 0:
            estimated_time += 8
        estimated_time = min(estimated_time, 60)
        return estimated_time

    def remember_position(self, x, y, z):
        self._prev_xyz = (x, y, z)

    async def run(self):
        server = await asyncio.start_server(self.handle_client, self.host, self.port)

        addr = server.sockets[0].getsockname()
        print(f"Serving on {addr}")

        async with server:
            await server.serve_forever()


if __name__ == "__main__":
    import sys

    host = (
        "0.0.0.0"
        if "--host" not in sys.argv
        else sys.argv[sys.argv.index("--host") + 1]
    )
    # Re-plugging the arm renumbers ttyUSB0 -> ttyUSB1 etc.; try every USB serial device by default.
    usb_ports = (
        [f"/dev/ttyUSB{i}" for i in range(8)] + ["/dev/tty.usbserial-10"]
        if "--usb" not in sys.argv
        else sys.argv[sys.argv.index("--usb") + 1].split(",")
    )
    roarm_server = RoArmServer(host, 8659, usb_ports, 115200)
    asyncio.run(roarm_server.run())

# {"T":1041,"x":235,"y":0,"z":234,"t":3.14} <-- this command works to move the arm to a specific position (in mm) and the gripper to a specific angle (in radians)

# ============================== below is the official serial demo from roarm ==============================

# import serial
# import argparse
# import threading

# def read_serial():
#     while True:
#         data = ser.readline().decode('utf-8')
#         if data:
#             print(f"Received: {data}", end='')

# def main():
#     global ser
#     parser = argparse.ArgumentParser(description='Serial JSON Communication')
#     parser.add_argument('port', type=str, help='Serial port name (e.g., COM1 or /dev/ttyUSB0)')

#     args = parser.parse_args()

#     ser = serial.Serial(args.port, baudrate=115200, dsrdtr=None)
#     ser.setRTS(False)
#     ser.setDTR(False)

#     serial_recv_thread = threading.Thread(target=read_serial)
#     serial_recv_thread.daemon = True
#     serial_recv_thread.start()

#     try:
#         while True:
#             command = input("")
#             ser.write(command.encode() + b'\n')
#     except KeyboardInterrupt:
#         pass
#     finally:
#         ser.close()


# if __name__ == "__main__":
#     main()
