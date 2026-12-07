"""Local named-point collector. Serves WebXR; never connects to hardware itself."""

from __future__ import annotations

import argparse
import os
import hashlib
import json
import threading
import time
import uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from bridge_plan import validate_plan

WEB = Path(__file__).parent
LIMIT = 2 * 1024 * 1024
TOTAL = 64 * 1024 * 1024
EVENT_LIMIT = 256 * 1024
EVENT_TOTAL = 2 * 1024 * 1024
EVENT_GRACE_S = 10


def encoded(value):
    return json.dumps(value, separators=(",", ":"), allow_nan=False).encode()


class Session:
    def __init__(self, output, duration=180, prepare=600, clock=time.monotonic):
        if not 10 <= duration <= 900 or not 10 <= prepare <= 900:
            raise ValueError("duration 10–900; preparation 10–900 seconds")
        self.output = Path(output)
        self.output.mkdir(parents=True, exist_ok=False)
        self.id = str(uuid.uuid4())
        self.duration, self.clock = duration, clock
        self.prepare_deadline = clock() + prepare
        self.deadline = None
        self.owner = None
        self.reason = None
        self.receipts = []
        self.bytes = 0
        self.event_receipts = []
        self.event_bytes = 0
        self.closed_at = None
        self.lock = threading.RLock()
        (self.output / "packets").mkdir()
        (self.output / "events").mkdir()
        (self.output / "session.json").write_bytes(
            encoded(
                {
                    "session": self.id,
                    "duration_s": duration,
                    "prepare_s": prepare,
                    "format": "labspace-points-v1",
                }
            )
        )

    def expire(self):
        deadline = self.deadline if self.deadline is not None else self.prepare_deadline
        if self.reason is None and self.clock() >= deadline:
            self.stop(
                "Capture deadline"
                if self.deadline is not None
                else "Preparation deadline",
                closed_at=deadline,
            )

    def stop(self, reason, closed_at=None):
        if self.reason is None:
            self.reason = reason
            self.closed_at = self.clock() if closed_at is None else closed_at
            (self.output / "stop.json").write_bytes(
                encoded({"reason": reason, "wallclock_ns": time.time_ns()})
            )

    def info(self):
        with self.lock:
            self.expire()
            return {
                "session": self.id,
                "duration_s": self.duration,
                "phase": "closed"
                if self.reason
                else "active"
                if self.owner
                else "preparing",
                "reason": self.reason,
                "tip_calibration": getattr(self, "tip", None),
                "tip_sha256": getattr(self, "tip_hash", None),
                "bridge_plan": getattr(self, "bridge_plan", None),
                "bridge_plan_sha256": getattr(self, "bridge_plan_hash", None),
                "remaining_s": max(
                    0,
                    (
                        self.deadline
                        if self.deadline is not None
                        else self.prepare_deadline
                    )
                    - self.clock(),
                ),
            }

    def attach_bridge_plan(self, path):
        raw = Path(path).read_bytes()
        if len(raw) > 32768:
            raise ValueError("Bridge plan exceeds 32 KiB")
        self.bridge_plan = validate_plan(json.loads(raw))
        self.bridge_plan_hash = hashlib.sha256(raw).hexdigest()
        (self.output / "bridge-plan.json").write_bytes(raw)

    def start(self, value):
        with self.lock:
            self.expire()
            if value.get("session") != self.id or self.reason:
                raise ValueError("Session closed or replaced")
            owner = value.get("owner")
            if not isinstance(owner, str) or not 1 <= len(owner) <= 100:
                raise ValueError("Owner required")
            if self.owner:
                if owner != self.owner:
                    raise ValueError("Session already claimed; no rejoin")
                return json.loads((self.output / "start.json").read_bytes())
            self.owner = owner
            self.deadline = self.clock() + self.duration
            receipt = {
                "session": self.id,
                "owner": owner,
                "duration_s": self.duration,
                "wallclock_ns": time.time_ns(),
                "configuration": value.get("configuration"),
            }
            (self.output / "start.json").write_bytes(encoded(receipt))
            return receipt

    def ingest_event(self, raw):
        """Bounded diagnostics may finish after closure; acquisitions never can."""
        with self.lock:
            if len(raw) > EVENT_LIMIT:
                raise ValueError("Event body limit")
            value = json.loads(raw)
            if (
                not self.owner
                or value.get("session") != self.id
                or value.get("owner") != self.owner
            ):
                raise ValueError("Wrong event session/owner")
            seq = value.get("seq")
            if type(seq) is not int or seq < 0:
                raise ValueError("Bad event sequence")
            digest = hashlib.sha256(raw).hexdigest()
            if seq < len(self.event_receipts):
                if self.event_receipts[seq]["sha256"] != digest:
                    raise ValueError("Immutable event conflict")
                return self.event_receipts[seq]
            self.expire()
            if (
                seq != len(self.event_receipts)
                or self.event_bytes + len(raw) > EVENT_TOTAL
                or self.closed_at is not None
                and self.clock() >= self.closed_at + EVENT_GRACE_S
            ):
                raise ValueError(
                    "Event sequence, byte budget or closing grace exhausted"
                )
            event = value.get("event")
            if not isinstance(event, dict) or not isinstance(event.get("type"), str):
                raise TypeError("Expected browser diagnostic event")
            receipt = {
                "session": self.id,
                "owner": self.owner,
                "seq": seq,
                "sha256": digest,
            }
            (self.output / "events" / f"{seq:06d}.json").write_bytes(raw)
            (self.output / "events" / f"{seq:06d}.receipt.json").write_bytes(
                encoded(receipt)
            )
            self.event_receipts.append(receipt)
            self.event_bytes += len(raw)
            return receipt

    def ingest(self, raw):
        with self.lock:
            if len(raw) > LIMIT:
                raise ValueError("Packet too large")
            value = json.loads(raw)
            if (
                value.get("session") != self.id
                or value.get("owner") != self.owner
                or not self.owner
            ):
                raise ValueError("Wrong session/owner")
            seq = value.get("seq")
            if type(seq) is not int or seq < 0:
                raise ValueError("Bad sequence")
            digest = hashlib.sha256(raw).hexdigest()
            if seq < len(self.receipts):
                if self.receipts[seq]["sha256"] != digest:
                    raise ValueError("Immutable sequence conflict")
                return self.receipts[seq]
            self.expire()
            if (
                self.reason
                or seq != len(self.receipts)
                or self.bytes + len(raw) > TOTAL
            ):
                raise ValueError("Closed, out of sequence or byte budget exhausted")
            rows = value.get("records")
            if (
                not isinstance(rows, list)
                or not 1 <= len(rows) <= 100
                or not all(isinstance(r, dict) for r in rows)
            ):
                raise ValueError("Expected 1–100 record objects")
            # Raw acquisitions are preserved, not relabelled validated measurements.
            receipt = {
                "session": self.id,
                "owner": self.owner,
                "seq": seq,
                "sha256": digest,
                "records": len(rows),
            }
            (self.output / "packets" / f"{seq:06d}.json").write_bytes(raw)
            (self.output / "packets" / f"{seq:06d}.receipt.json").write_bytes(
                encoded(receipt)
            )
            self.receipts.append(receipt)
            self.bytes += len(raw)
            return receipt


class Handler(BaseHTTPRequestHandler):
    def reply(self, code, body, content_type="application/json"):
        self.send_response(code)
        self.send_header("Content-Type", content_type)
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        if self.path == "/session":
            return self.reply(200, encoded(self.server.state.info()))
        if self.path == "/guide.json":  # optional ordered display names (Claude 2026-12-07); display only
            g = os.environ.get("LAB_GUIDE")
            return self.reply(200, Path(g).read_bytes() if g else b"[]", "application/json")
        files = {
            "/": ("index.html", "text/html"),
            "/client.mjs": ("client.mjs", "text/javascript"),
            "/point.mjs": ("point.mjs", "text/javascript"),
            "/view.mjs": ("view.mjs", "text/javascript"),
            "/interaction.mjs": ("interaction.mjs", "text/javascript"),
            "/bridge.mjs": ("bridge.mjs", "text/javascript"),
            "/controllers.mjs": ("controllers.mjs", "text/javascript"),
        }
        if self.path not in files:
            return self.reply(404, b"{}")
        name, kind = files[self.path]
        self.reply(200, (WEB / name).read_bytes(), kind)

    def do_POST(self):
        try:
            if (
                self.headers.get("Transfer-Encoding")
                or self.headers.get("Content-Encoding", "identity") != "identity"
            ):
                raise ValueError("Only bounded identity bodies supported")
            size = int(self.headers.get("Content-Length", "-1"))
            if not 0 < size <= LIMIT:
                raise ValueError("Body limit")
            self.connection.settimeout(5)
            raw = self.rfile.read(size)
            if len(raw) != size:
                raise ValueError("Incomplete body")
            state = self.server.state
            if self.path == "/ingest":
                result = state.ingest(raw)
            elif self.path == "/events":
                result = state.ingest_event(raw)
            elif self.path == "/start":
                result = state.start(json.loads(raw))
            elif self.path == "/stop":
                value = json.loads(raw)
                with state.lock:
                    if value.get("session") != state.id or (
                        state.owner and value.get("owner") != state.owner
                    ):
                        raise ValueError("Wrong session/owner")
                    state.stop(str(value.get("reason", "Operator stop"))[:500])
                    result = state.info()
            else:
                return self.reply(404, b"{}")
            self.reply(200, encoded(result))
        except (ValueError, TypeError, OSError) as exc:
            self.reply(409, encoded({"error": str(exc)}))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--output",
        type=Path,
        required=True,
        help="New directory; never resume/overwrite",
    )
    parser.add_argument("--port", type=int, default=18773)
    parser.add_argument(
        "--tip", type=Path, help="Matching new WebXR tip calibration; copied into run"
    )
    parser.add_argument("--seconds", type=int, default=180)
    parser.add_argument(
        "--bridge-plan",
        type=Path,
        help="Explicit ordered placements; enables same-session sentinel clips",
    )
    parser.add_argument("--prepare-seconds", type=int, default=600)
    args = parser.parse_args()
    state = Session(args.output, args.seconds, args.prepare_seconds)
    if args.bridge_plan:
        state.attach_bridge_plan(args.bridge_plan)
    if args.tip:
        raw = args.tip.read_bytes()
        if len(raw) > LIMIT:
            raise ValueError("Tip file too large")
        state.tip = json.loads(raw)
        if (
            state.tip.get("format") != "labspace-webxr-tip-v1"
            or state.tip.get("pose_source") != "webxr-grip"
            or state.tip.get("status") != "repeatability_checked"
        ):
            raise ValueError("Expected repeatability-checked WebXR grip calibration")
        state.tip_hash = hashlib.sha256(raw).hexdigest()
        (state.output / "tip-calibration.json").write_bytes(raw)
    server = ThreadingHTTPServer(("127.0.0.1", args.port), Handler)
    server.state = state
    print(
        json.dumps({"url": f"http://localhost:{args.port}", **state.info()}), flush=True
    )
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        state.stop("Local server stopped")
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
