"""Shared deck/arm XR page; exact raw archive and Vantage estimator, no motion path."""

from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
import math
import sys
import time
from copy import deepcopy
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
        model = json.loads((ARM / "hand_fiducial-policy.json").read_bytes())
        model["arm_policy"] = json.loads((WEB / "arm-policy.json").read_bytes())
        raw = vantage.base.encoded(model)
        self.contexts = []
        self.context_bytes = 0
        self.command_unresolved = None
        self.historical_alignment = None
        (self.output / "contexts").mkdir()
        self.models = {
            "hand_fiducial": json.loads(raw),
            "hand_fiducial_sha256": hashlib.sha256(raw).hexdigest(),
        }
        (self.output / "hand_fiducial-policy.json").write_bytes(raw)

    def info(self):
        with self.lock:
            return {
                **super().info(),
                "owner": self.owner,
                "command_unresolved": self.command_unresolved,
                "context_revision": len(self.contexts),
                "next_sequence": len(self.receipts),
                "next_event_sequence": len(self.event_receipts),
            }

    def start(self, value):
        # Explicit page takeover / reference transition. Compare the last owner
        # and context revision under the same lock used by ingestion. No motion
        # requests are recovered, queued or replayed by this operation.
        with self.lock:
            self.expire()
            c = value.get("configuration") or {}
            r = c.get("reference")
            owner = value.get("owner")
            if (
                value.get("session") != self.id
                or self.reason
                or not isinstance(owner, str)
                or not 1 <= len(owner) <= 100
                or len(vantage.base.encoded(c)) > 65536
                or c.get("hand_fiducial_policy_sha256")
                != self.models["hand_fiducial_sha256"]
                or c.get("resource_sha256") != self.config_hash
                or not isinstance(r, dict)
                or r.get("type") != "local-floor"
                or not isinstance(r.get("id"), str)
                or not 1 <= len(r["id"]) <= 100
                or type(r.get("generation")) is not int
                or r["generation"] != 0
                or c.get("site_mode", "declared") not in ("declared", "infer")
            ):
                raise ValueError(
                    "Invalid active run/resource/policy/fresh reference binding"
                )
            if (
                self.contexts
                and owner == self.owner
                and c == self.contexts[-1]["configuration"]
            ):
                return deepcopy(self.contexts[-1])
            if self.owner and (
                value.get("previous_owner") != self.owner
                or type(value.get("previous_context_revision")) is not int
                or value["previous_context_revision"] != len(self.contexts)
            ):
                raise ValueError("Explicit current owner/context continuation required")
            if len(self.contexts) >= 128 or any(
                x["configuration"]["reference"]["id"] == r["id"] for x in self.contexts
            ):
                raise ValueError("Context budget or reused reference")
            receipt = {
                "session": self.id,
                "owner": owner,
                "configuration": deepcopy(c),
                "context_revision": len(self.contexts) + 1,
                "next_sequence": len(self.receipts),
                "next_event_sequence": len(self.event_receipts),
                "duration_s": self.duration,
                "remaining_s": max(0, self.deadline - self.clock())
                if self.deadline is not None
                else self.duration,
                "wallclock_ns": time.time_ns(),
                "previous_owner": self.owner,
                "previous_reference": deepcopy(self.reference),
                "command_unresolved": self.command_unresolved,
            }
            archived = {
                **receipt,
                "historical_alignment": self.result,
                "historical_assignment": self.assignment,
                "historical_view_ids": list(self.groups),
                "historical_probe_ids": [x["id"] for x in self.probes.values()],
            }
            raw = vantage.base.encoded(archived)
            if (
                len(raw) > 2 * 1024 * 1024
                or self.context_bytes + len(raw) > 16 * 1024 * 1024
            ):
                raise ValueError("Context archive byte budget exhausted")
            (self.output / "contexts" / f"{len(self.contexts):06d}.json").write_bytes(
                raw
            )
            if self.owner is None:
                super().start(value)
            self.owner = owner
            self.reference = deepcopy(r)
            self.assignment_mode = c.get("site_mode", "declared")
            self.contexts.append(receipt)
            self.context_bytes += len(raw)
            self.groups.clear()
            self.windows.clear()
            self.probes.clear()
            if self.result is not None:
                self.historical_alignment = {
                    key: deepcopy(self.result[key])
                    for key in ("reference", "solver_status", "rms_m", "input_revision")
                    if key in self.result
                }
            self.result = self.assignment = self.solve_error = None
            self.revision += 1  # Old in-flight solver results cannot publish here.
            return deepcopy(receipt)

    def estimate(self):
        with self.lock:
            return {
                **super().estimate(),
                "historical_alignment": deepcopy(self.historical_alignment),
                "context_count": len(self.contexts),
            }

    def ingest(self, raw):
        with self.lock:
            value = json.loads(raw)
            old_count = len(self.receipts)
            receipt = super().ingest(raw)
            if len(self.receipts) != old_count:
                for row in value["records"]:
                    if row.get("kind") != "event":
                        continue
                    if row.get("type") == "conductor-request":
                        self.command_unresolved = row.get("request_id") or "unknown"
                    elif (
                        row.get("type") == "conductor-reply"
                        and row.get("request_id") == self.command_unresolved
                        and isinstance(row.get("reply"), dict)
                        and not row["reply"].get("error")
                    ):
                        self.command_unresolved = None
            return receipt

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
        local = {
            "index.html",
            "client.mjs",
            "display.mjs",
            "conductor-link.mjs",
            "arm-window.mjs",
            "measurement-accept.mjs",
        }
        arm = {"geometry.mjs", "hand_fiducial.mjs", "arm-view/geometry.mjs"}
        if name in local | arm:
            return self.reply(
                200,
                (
                    (WEB if name in local else ARM) / (name.removeprefix("arm-view/"))
                ).read_bytes(),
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
