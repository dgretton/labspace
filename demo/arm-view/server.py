"""Read-only arm view and raw joint recorder; no robot or instrument connections."""
from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
import math
import re
import sys
from http.server import ThreadingHTTPServer
from pathlib import Path

WEB = Path(__file__).resolve().parent
TRANSFER = WEB.parent / "lab-transfer"
sys.path.insert(0, str(TRANSFER))
spec = importlib.util.spec_from_file_location("lab_point_server", TRANSFER / "server.py")
base = importlib.util.module_from_spec(spec)
spec.loader.exec_module(base)
encoded = base.encoded


def vector(p):
    return isinstance(p, list) and len(p) == 3 and all(type(v) in (float, int) and math.isfinite(v) for v in p)


class Session(base.Session):
    MAX_DURATION = 300  # Collector extension does not change this viewer budget.

    def __init__(self, *args, moves=None, docks_from=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.moves = Path(moves).resolve() if moves else None
        self.previous_docks = []
        if docks_from:
            for p in sorted(Path(docks_from).glob("dock-*.json"))[:32]:
                if p.stat().st_size > 65536:
                    raise ValueError("Saved dock exceeds 64 KiB")
                self.previous_docks.append(json.loads(p.read_bytes()))
        self.models = {}
        for role, name in [("arm", "nominal-arm-hand-20261205.json"), ("solo", "nominal-solo-rig-20261203.json")]:
            raw = (TRANSFER / name).read_bytes()
            self.models[role] = json.loads(raw)
            self.models[role + "_sha256"] = hashlib.sha256(raw).hexdigest()
            (self.output / name).write_bytes(raw)
        raw = (WEB / "hand_fiducial-policy.json").read_bytes()
        self.models["hand_fiducial"] = json.loads(raw)
        self.models["hand_fiducial_sha256"] = hashlib.sha256(raw).hexdigest()
        (self.output / "hand_fiducial-policy.json").write_bytes(raw)
        (self.output / "arm-view.json").write_bytes(encoded({"format": "labspace-arm-view-v1", "moves_file": str(self.moves) if self.moves else None}))

    def ingest(self, raw):
        with self.lock:
            if len(raw) > base.LIMIT:
                raise ValueError("Packet too large")
            value = json.loads(raw)
            if not isinstance(value, dict):
                raise ValueError("Expected packet object")
            rows = value.get("records", [])
            if not isinstance(rows, list) or not 1 <= len(rows) <= 100 or not all(isinstance(r, dict) for r in rows):
                raise ValueError("Expected 1–100 record objects")
            for row in rows:
                if row.get("kind") == "dock":
                    if not re.fullmatch(r"[a-z0-9][a-z0-9_-]{0,31}", row.get("dock", "")):
                        raise ValueError("Invalid dock name")
                    reference = row.get("reference")
                    if row.get("session") != self.id or not isinstance(reference, dict) or not isinstance(reference.get("id"), str) or type(reference.get("generation")) is not int or reference["generation"] < 0:
                        raise ValueError("Dock needs its original session/reference")
                    if not all(vector(row.get("pickups", {}).get(k)) for k in ["lower", "upper", "standoff"]) or not vector(row.get("door_dir")):
                        raise ValueError("Invalid dock coordinates")
                    if row.get("still") is not True or not 0 <= row.get("spread90_m", math.inf) <= .004:
                        raise ValueError("Dock must pass the stillness check")
            receipt = super().ingest(raw)
            for row in rows:
                if row.get("kind") == "dock":
                    # Append-only packet above retains every deliberate remeasurement.
                    # This materialized view is only the latest explicitly saved dock.
                    record = {**row, "run": str(self.output.resolve()), "receipt": receipt}
                    path = self.output / f"dock-{row['dock']}.json"
                    if path.exists() and json.loads(path.read_bytes())["receipt"]["seq"] > receipt["seq"]:
                        continue  # An exact replay cannot roll back a later measurement.
                    staging = path.with_suffix(".tmp")
                    staging.write_bytes(encoded(record))
                    staging.replace(path)
            return receipt

    def moves_bytes(self):
        if self.moves is None or not self.moves.exists():
            return b""
        with self.moves.open("rb") as f:
            raw = f.read(2 * 1024 * 1024 + 1)
        if len(raw) > 2 * 1024 * 1024:
            raise ValueError("Moves log exceeds 2 MiB; choose a bounded log")
        return raw  # An unfinished final line is withheld by the browser until complete.


class Handler(base.Handler):
    def do_GET(self):
        try:
            if self.path == "/models":
                return self.reply(200, encoded(self.server.state.models))
            if self.path == "/docks":
                return self.reply(200, encoded(self.server.state.previous_docks))
            if self.path == "/moves":
                return self.reply(200, self.server.state.moves_bytes(), "application/x-ndjson")
            name = self.path.removeprefix("/") or "index.html"
            if name in {"index.html", "client.mjs", "geometry.mjs", "scene.mjs", "stream.mjs", "hand_fiducial.mjs"}:
                return self.reply(200, (WEB / name).read_bytes(), "text/html" if name.endswith(".html") else "text/javascript")
            if self.path.startswith("/shared/") and name[7:] in {"point.mjs", "interaction.mjs", "view.mjs"}:
                return self.reply(200, (TRANSFER / name[7:]).read_bytes(), "text/javascript")
            return super().do_GET()
        except (ValueError, OSError) as exc:
            self.reply(409, encoded({"error": str(exc)}))


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--output", type=Path, required=True)
    p.add_argument("--port", type=int, default=18775)
    p.add_argument("--seconds", type=int, default=300)
    p.add_argument("--prepare-seconds", type=int, default=600)
    p.add_argument("--moves", type=Path, help="One local moves JSONL file; served read-only")
    p.add_argument("--docks-from", type=Path, help="Previous run's targets, displayed stale until remeasured")
    a = p.parse_args()
    state = Session(a.output, a.seconds, a.prepare_seconds, moves=a.moves, docks_from=a.docks_from)
    server = ThreadingHTTPServer(("127.0.0.1", a.port), Handler)
    server.state = state
    print(json.dumps({"url": f"http://localhost:{a.port}", **state.info()}), flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        state.stop("Local server stopped")
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
