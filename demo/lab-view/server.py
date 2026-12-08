"""Shared deck/arm XR page; exact raw archive and Vantage estimator, no motion path."""

from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
import math
import sys
from http.server import ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit

WEB = Path(__file__).resolve().parent
ROOT = WEB.parents[1]
VANTAGE = ROOT / "vantage"
ARM = WEB.parent / "arm-view"
sys.path.insert(0, str(VANTAGE))
spec = importlib.util.spec_from_file_location("vantage_server", VANTAGE / "server.py")
vantage = importlib.util.module_from_spec(spec)
spec.loader.exec_module(vantage)


class Session(vantage.Session):
    MAX_DURATION = 43200  # New combined page only; original viewers keep their limits.

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        raw = (ARM / "hand_fiducial-policy.json").read_bytes()
        self.models = {
            "hand_fiducial": json.loads(raw),
            "hand_fiducial_sha256": hashlib.sha256(raw).hexdigest(),
        }
        (self.output / "hand_fiducial-policy.json").write_bytes(raw)

    def start(self, value):
        c = value.get("configuration") or {}
        if c.get("hand_fiducial_policy_sha256") != self.models["hand_fiducial_sha256"]:
            raise ValueError("Start must bind hand fiducial admission policy")
        return super().start(value)

    def estimation_rows(self, rows):
        return [r for r in rows if r.get("role") != "arm"]

    def validate(self, rows):
        super().validate(self.estimation_rows(rows))
        for r in rows:
            if r.get("role") != "arm":
                continue
            if (
                r.get("kind") != "hand"
                or r.get("format") != "labspace-arm-joints-v1"
                or r.get("session") != self.id
                or r.get("reference") != self.reference
                or r.get("visibility") != "visible"
                or r.get("source", {}).get("handedness") != "left"
                or r.get("admission", {}).get("accepted") is not True
                or r.get("admission", {}).get("policy_sha256")
                != self.models["hand_fiducial_sha256"]
            ):
                raise ValueError("Invalid admitted arm context/policy")
            joints = r.get("joints", [])
            if len(joints) != 25 or {j.get("name") for j in joints} != set(
                vantage.JOINTS
            ):
                raise ValueError("Expected all 25 named arm joints")
            for j in joints:
                if j.get("emulated_position") is not False:
                    raise ValueError("Emulated arm pose is not admitted")
                for key, length in [("position_m", 3), ("quaternion_xyzw", 4)]:
                    v = j.get(key)
                    if (
                        not isinstance(v, list)
                        or len(v) != length
                        or not all(
                            type(x) in (int, float) and math.isfinite(x) for x in v
                        )
                    ):
                        raise ValueError("Malformed arm joint pose")
                if not isinstance(j.get("radius_m"), (int, float)) or not (
                    math.isfinite(j["radius_m"]) and j["radius_m"] > 0
                ):
                    raise ValueError("Invalid joint radius")
            for x in [
                r.get("monotonic_ms"),
                r.get("t_ms"),
                r["admission"].get("ready_at_ms"),
                *[
                    r.get("clocks", {}).get(k)
                    for k in (
                        "time_origin_ms",
                        "callback_timestamp_ms",
                        "performance_now_ms",
                        "wallclock_ms",
                    )
                ],
            ]:
                if type(x) not in (int, float) or not math.isfinite(x):
                    raise ValueError("Arm record needs finite original clocks")


class Handler(vantage.Handler):
    def do_GET(self):
        name = urlsplit(self.path).path.removeprefix("/") or "index.html"
        if name == "models":
            return self.reply(200, vantage.base.encoded(self.server.state.models))
        local = {"index.html", "client.mjs", "display.mjs", "conductor-link.mjs"}
        arm = {"geometry.mjs", "hand_fiducial.mjs"}
        if name in local | arm:
            return self.reply(
                200,
                ((WEB if name in local else ARM) / name).read_bytes(),
                "text/html" if name.endswith("html") else "text/javascript",
            )
        return super().do_GET()


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--config", type=Path, required=True)
    p.add_argument("--output", type=Path, required=True)
    p.add_argument("--seconds", type=int, default=43200)
    p.add_argument("--prepare-seconds", type=int, default=600)
    p.add_argument("--port", type=int, default=18778)
    a = p.parse_args()
    state = Session(a.output, a.seconds, a.prepare_seconds, config=a.config)
    server = ThreadingHTTPServer(("127.0.0.1", a.port), Handler)
    server.state = state
    print(
        json.dumps({"url": f"http://localhost:{server.server_port}", **state.info()}),
        flush=True,
    )
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        state.stop("Local server stopped")
    finally:
        state.close()
        server.server_close()


if __name__ == "__main__":
    main()
