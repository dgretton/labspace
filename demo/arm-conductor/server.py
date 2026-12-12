"""Arm conductor service on windflower (Claude, 2026-12-08).

  python3 demo/arm-conductor/server.py --arm-view-run /path/to/arm-view-run [--port 18777] [--live] [--reach reach.json]

- Watches the arm-view run directory for admitted arm-role rows (any order; repeats ignored).
- Refits implicitly whenever new rows arrive: GET /state always returns the latest fit.
- GET /state?client_ms=<headset Date.now()>: polls double as the headset clock-offset estimate.
- POST /move {"proposal_id", "requested_ms"}: the wearer's Move press (headset clock). Sent once, never queued or
  replayed; stale (> 5 s), mismatched or overlapping presses are dropped quietly.
- POST /skip {"proposal_id"}: discard the current proposal (e.g. it looks unsafe) and propose another.
- Without --live, moves go nowhere (dry run: the arm never moves). With --live, moves go through the
  RoArm bridge (ssh roarm tunnel to roarm_server.py). No arm motion without Dana present.
- It keeps running through anything: arm-view restarts, missing files, a dead arm link, solver errors.
  There is no session; restart it in any order relative to the other pieces.
"""

from __future__ import annotations

import argparse
import asyncio
import hashlib
import json
import logging
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import conductor

LOG = logging.getLogger(__name__)


def read_packets_once(run_dir: Path, c: conductor.Conductor, seen: dict):
    """Read complete exact packets with matching receipts; no listener or device.

    A receipt may be written after its packet, so missing/mismatched receipts are
    tried on the next pass. Fingerprints retain only the latest version per path.
    """
    count = 0
    for f in sorted((run_dir / "packets").glob("*.json")):
        if f.name.endswith(".receipt.json"):
            continue
        try:
            if f not in seen and len(seen) >= c.policy["max_packet_files"]:
                continue
            receipt = f.with_suffix(".receipt.json")
            st, rs = f.stat(), receipt.stat()
            key = (st.st_size, st.st_mtime_ns, rs.st_size, rs.st_mtime_ns)
            if seen.get(f) == key or st.st_size > 2 * 1024 * 1024 or rs.st_size > 4096:
                continue
            raw = f.read_bytes()
            data, ack = json.loads(raw), json.loads(receipt.read_bytes())
            rows = data["records"]
            if (
                not isinstance(rows, list)
                or any(ack[k] != data[k] for k in ("session", "owner", "seq"))
                or ack["records"] != len(rows)
                or ack["sha256"] != hashlib.sha256(raw).hexdigest()
                or any(
                    isinstance(r, dict)
                    and r.get("kind") == "hand"
                    and r.get("session") != data["session"]
                    for r in rows
                )
            ):
                continue
            count += c.ingest(rows)
            seen[f] = key
        except (OSError, ValueError, KeyError, TypeError):
            continue
    return count


def watch_rows(run_dir: Path, c: conductor.Conductor, stop: threading.Event):
    """Poll the shared archive; parsing errors never kill the worker."""
    seen = {}
    while not stop.is_set():
        try:
            read_packets_once(run_dir, c, seen)
        except Exception:  # unexpected watcher failures are logged and isolated
            LOG.exception("Arm packet watcher failed; waiting for next scan")
        stop.wait(0.5)


class Arm:
    """Sends one move per call. Dry run unless live."""

    def __init__(
        self,
        live: bool,
        speed: float = 0.1,
        grip_angle: float = 3.14,
        ssh_host: str = "roarm",
    ):
        self.live, self.speed, self.grip = live, speed, grip_angle
        self.bridge = None
        self.ssh_host = ssh_host

    def send(self, xyz, grip=None):
        """One move per Move press. Each call owns one event loop: connect, move, close.
        The ssh tunnel (RoArmBridge) persists across calls. Failures are not retried."""
        if not self.live:
            return {"dry_run": True, "xyz_m": xyz, "grip_rad": grip}
        sys.path.insert(0, str(HERE.parent.parent / "roarm"))
        from bridge import RoArmBridge

        from roarm import RoArmAPI

        def not_sent(error):
            return {
                "status": "error",
                "outcome": "refused-before-dispatch",
                "sent": False,
                "message": f"Move was not invoked: {error}",
            }

        def close_bridge(bridge):
            try:
                bridge.close()
            except Exception:
                LOG.exception("Bridge cleanup failed after connection failure")

        if self.bridge is None:
            bridge = RoArmBridge(ssh_host=self.ssh_host)
            try:
                bridge.open()
            except Exception as e:  # noqa: BLE001 - move has not been invoked
                close_bridge(bridge)
                return not_sent(e)
            self.bridge = bridge

        async def once():
            api = RoArmAPI("127.0.0.1", 8659)
            try:
                await api.connect()
            except Exception as e:  # noqa: BLE001 - connect sends no move request
                bridge, self.bridge = self.bridge, None
                close_bridge(bridge)
                return not_sent(e)
            try:
                return await api.move_interp(
                    *xyz,
                    grip_angle=self.grip if grip is None else grip,
                    speed=self.speed,
                )
            finally:
                api.writer.close()
                await api.writer.wait_closed()

        return asyncio.run(once())


def make_server(c, arm, run_dir, *, port=0, live=False):
    """Existing loopback routes, with explicit injected owner/transport for local tests."""

    class H(BaseHTTPRequestHandler):
        def _send(self, code, obj):
            body = json.dumps(obj).encode()
            self.send_response(code)
            self.send_header("Content-Type", "application/json")
            self.send_header("Access-Control-Allow-Origin", "*")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def do_OPTIONS(self):
            self.send_response(204)
            self.send_header("Access-Control-Allow-Origin", "*")
            self.send_header("Access-Control-Allow-Headers", "Content-Type")
            self.end_headers()

        def do_GET(self):
            path, _, query = self.path.partition("?")
            if path == "/state":
                q = dict(kv.split("=", 1) for kv in query.split("&") if "=" in kv)
                if (
                    "client_ms" in q
                ):  # the headset's Date.now(); used to estimate its clock offset
                    try:
                        c.observe_client_clock(float(q["client_ms"]))
                    except ValueError:
                        pass
                return self._send(
                    200,
                    {
                        **c.state(),
                        "live": live,
                        "server_ms": time.time() * 1000,
                        "client_offset_ms": c.client_offset_ms(),
                    },
                )
            self._send(404, {})

        def do_POST(self):
            try:
                size = int(self.headers.get("Content-Length", 0))
                if not 0 <= size <= 8192:
                    return self._send(413, {"error": "Request exceeds 8192 bytes"})
                body = json.loads(self.rfile.read(size) or b"{}")
                if not isinstance(body, dict):
                    raise TypeError("object required")
            except (ValueError, TypeError):
                return self._send(400, {"error": "bad json"})
            path = self.path.split("?")[0]
            if path == "/move":
                return self._send(
                    200,
                    c.request_move(
                        body.get("proposal_id"), body.get("requested_ms"), arm.send
                    ),
                )
            if path == "/sequence":
                if set(body) != {"on"} or type(body["on"]) is not bool:
                    return self._send(400, {"error": "Explicit boolean on required"})
                try:
                    if body["on"]:
                        return self._send(200, {"proposal": c.start_sequence(run_dir)})
                    return self._send(200, {"proposal": c.stop_sequence()})
                except (OSError, ValueError, TypeError, KeyError, IndexError) as e:
                    return self._send(409, {"error": str(e)})
            if path == "/skip":
                return self._send(200, {"proposal": c.skip(body.get("proposal_id"))})
            self._send(404, {})

        def log_message(self, *args):
            pass

    return ThreadingHTTPServer(("127.0.0.1", port), H)


def load_noise_override(noise, path):
    """Explicit scalar assumptions only; validate before any worker or listener."""
    from sequence import read

    value, sha, _ = read(path)
    keys = {
        "jitter_scale",
        "shape_scale",
        "view_translation_rms_m",
        "view_rotation_scale",
        "shared_view_fraction",
    }
    if set(value) - (keys | {"_note"}) or not set(value) & keys:
        raise ValueError("Unknown or empty noise override")
    if "_note" in value and not isinstance(value["_note"], str):
        raise TypeError("Noise note must be text")
    result = {**noise, **{k: v for k, v in value.items() if k in keys}}
    if set(result) != keys or any(
        not conductor.finite(v) or v < 0 for v in result.values()
    ):
        raise ValueError("Complete finite nonnegative noise settings required")
    if result["jitter_scale"] <= 0 or not 0 <= result["shared_view_fraction"] <= 1:
        raise ValueError("Positive jitter and shared fraction in [0,1] required")
    if not all(np.isfinite(v * v) for v in result.values()):
        raise ValueError("Noise scales overflow their covariance")
    return result, {
        "sha256": sha,
        "overrides": {k: value[k] for k in sorted(keys & set(value))},
        "status": "explicit uncalibrated noise assumptions; covariance is conditional, not physical confidence",
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--arm-view-run", required=True, type=Path)
    ap.add_argument("--port", type=int, default=18777)
    ap.add_argument("--live", action="store_true")
    ap.add_argument(
        "--sequence-after",
        type=int,
        default=None,
        help="prepare sequence proposals once after N successful current-process moves; never dispatch automatically",
    )
    ap.add_argument(
        "--sequence-start-command",
        type=float,
        nargs=3,
        metavar=("X", "Y", "Z"),
        help="explicit pre-approach command in arm coordinates (metres); no default or clearance assertion",
    )
    ap.add_argument(
        "--noise-override",
        type=Path,
        default=None,
        help="Explicit uncalibrated scalar noise assumptions; default model unchanged",
    )
    ap.add_argument(
        "--mount-correction",
        type=Path,
        default=None,
        help="Explicit provisional TH @ M correction; offset is in hand-template coordinates",
    )
    ap.add_argument(
        "--model-config",
        type=Path,
        default=None,
        help="Arm model config (firmware_ik, physical_fk, T_tool_hand, noise, bounds) for "
        "conductor.nominal(config=...); default is the declared, uncalibrated "
        "December 10 stock-tip profile",
    )
    ap.add_argument(
        "--roarm-ssh-host",
        default="roarm",
        help="Configured local SSH alias for the live bridge",
    )
    ap.add_argument(
        "--reach",
        type=Path,
        help="JSON with A, b (arm command frame, metres); default: model's box",
    )
    a = ap.parse_args()
    config, model, template, noise = conductor.nominal(config=a.model_config)
    if a.noise_override is not None:
        noise, model["noise_override"] = load_noise_override(noise, a.noise_override)
        LOG.info("Explicit noise override from %s: %s", a.noise_override, noise)
    if a.mount_correction is not None:
        from sequence import load_mount_correction

        model = load_mount_correction(model, a.mount_correction)
        LOG.info("Provisional mount correction from %s", a.mount_correction)
    policy = {}
    if a.reach:
        r = json.loads(a.reach.read_text())
        reach = conductor.Reach(r["A"], r["b"])
        if r.get("initial_xyz"):
            policy["initial_xyz"] = r["initial_xyz"]
    else:
        lo, hi = np.asarray(config["command_bounds_m"])
        reach = conductor.Reach.box(lo, hi)
    c = conductor.Conductor(model, template, noise, reach, policy=policy)
    c.configure_sequence(
        start_command=a.sequence_start_command,
        after=a.sequence_after,
        run_dir=a.arm_view_run,
    )
    # Temporary diagnostic (Dana 2026-12-11): every command, with model joints, beside the run (not inside it).
    c.command_log = (
        Path(a.arm_view_run).parent.parent
        / "conductor-logs"
        / (Path(a.arm_view_run).name + "-commands.jsonl")
    )
    c.log_event(
        {
            "event": "start",
            "instance": c.instance,
            "live": a.live,
            "arm_view_run": str(a.arm_view_run),
            "model": model,
            "noise": noise,
            "policy": c.policy,
            "reach": {"A": reach.A.tolist(), "b": reach.b.tolist()}
            if hasattr(reach, "A")
            else None,
            "argv": sys.argv,
        }
    )
    arm = Arm(a.live, ssh_host=a.roarm_ssh_host)
    stop = threading.Event()
    threading.Thread(
        target=watch_rows, args=(a.arm_view_run, c, stop), daemon=True
    ).start()
    threading.Thread(target=c.refit_loop, args=(stop,), daemon=True).start()

    srv = make_server(c, arm, a.arm_view_run, port=a.port, live=a.live)
    print(
        json.dumps(
            {
                "url": f"http://localhost:{a.port}",
                "live": a.live,
                "arm_view_run": str(a.arm_view_run),
            }
        ),
        flush=True,
    )
    try:
        srv.serve_forever()
    finally:
        stop.set()
        srv.server_close()


if __name__ == "__main__":
    main()
