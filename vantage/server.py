"""Local Labspace resource view, exact raw receipts and bounded Nestbox worker."""

from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
import threading
import time
from collections import deque
from copy import deepcopy
from http.server import ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit

import numpy as np
from assignment import POLICY, check_sites, score_assignments
from model import (
    GUIDE,
    JOINTS,
    TRANSFER,
    comparison,
    context_key,
    fit,
    hand_points,
    probe_rows,
    solve,
)

spec = importlib.util.spec_from_file_location("point_server", TRANSFER / "server.py")
base = importlib.util.module_from_spec(spec)
spec.loader.exec_module(base)
WEB = Path(__file__).resolve().parent
ESTIMATE_LIMIT = 64 * 1024 * 1024


class Session(base.Session):
    def __init__(
        self,
        output,
        duration=300,
        prepare=600,
        *,
        config,
        clock=time.monotonic,
        worker=True,
    ):
        with Path(config).open("rb") as source:
            raw_config = source.read(2 * 1024 * 1024 + 1)
        if len(raw_config) > 2 * 1024 * 1024:
            raise ValueError("Configuration exceeds 2 MiB")
        self.config = json.loads(raw_config)
        self.config_hash = hashlib.sha256(raw_config).hexdigest()
        if (
            self.config.get("format") != "labspace-vantage-config-v1"
            or self.config.get("alignment_model") != "vantage-conditional-v3"
        ):
            raise ValueError("Unsupported Vantage configuration/site meaning")
        self.site_warnings = check_sites(self.config["sites"])
        super().__init__(output, duration, prepare, clock)
        (self.output / "resource-config.json").write_bytes(raw_config)
        (self.output / "estimates").mkdir()
        (self.output / "assignments").mkdir()
        self.groups = {}
        self.windows = {}
        self.probes = {}
        self.reference = None
        self.assignment_mode = "declared"
        self.assignment = None
        self.revision = 0
        self.result = None
        self.solve_error = None
        self.busy = False
        self.estimate_bytes = 0
        self.estimates_exhausted = False
        self.shutdown = threading.Event()
        self.changed = threading.Event()
        self.thread = (
            threading.Thread(target=self.work, name="vantage-estimator", daemon=False)
            if worker
            else None
        )
        if self.thread:
            self.thread.start()

    def start(self, value):
        c = value.get("configuration") or {}
        r = c.get("reference")
        if (
            c.get("resource_sha256") != self.config_hash
            or not isinstance(r, dict)
            or r.get("type") != "local-floor"
            or not isinstance(r.get("id"), str)
            or r.get("generation") != 0
            or c.get("site_mode", "declared") not in ("declared", "infer")
        ):
            raise ValueError("Start must bind resource and fresh local-floor reference")
        result = super().start(value)
        self.reference = deepcopy(result["configuration"]["reference"])
        self.assignment_mode = result["configuration"].get("site_mode", "declared")
        return result

    def validate(self, rows):
        for r in rows:
            if r.get("kind") == "event":
                continue
            if (
                r.get("session") != self.id
                or r.get("reference") != self.reference
                or r.get("visibility") != "visible"
            ):
                raise ValueError("Wrong acquisition session/reference/visibility")
            if r.get("kind") == "hand":
                if r.get("mode") != "hand_fiducial":
                    raise ValueError("Hand measurements require hand_fiducial mode")
                if (
                    r.get("site_id") not in self.config["sites"]
                    or not isinstance(r.get("view_id"), str)
                    or len(r["view_id"]) > 100
                ):
                    raise ValueError("Declared hand fiducial site/view required")
                if self.assignment_mode == "infer" and r.get("placement_id") not in [
                    f"placement-{i + 1}" for i in range(len(self.config["sites"]))
                ]:
                    raise ValueError("Explicit bounded placement required")
                if r["source"]["handedness"] != "left":
                    raise ValueError("Left hand fiducial required")
                hand_points(r)
                if not np.isfinite(list(r["clocks"].values())).all():
                    raise ValueError("Invalid clocks")
            elif r.get("kind") == "point":
                if r.get("tip_sha256") != self.config["tip_sha256"]:
                    raise ValueError(
                        "Probe tip binding differs from this configuration"
                    )
                if r.get("feature") not in GUIDE:
                    raise ValueError("Named enclosure point required")
                # This route uses actual feature names, unlike the historical guide adapter.
                old = deepcopy(r)
                i = GUIDE.index(r["feature"])
                old["feature"] = fit.DIVOTS[i] if i < 4 else f"plane-{i - 3}"
                probe_rows(
                    {},
                    [old],
                    self.config["tip"],
                    self.config["wire"],
                    accept_needs_review_tip=self.config["accept_needs_review_tip"],
                )
            else:
                raise ValueError("Unsupported acquisition kind")

    def ingest(self, raw):
        value = json.loads(raw)
        with self.lock:
            rows = value.get("records")
            if (
                not isinstance(rows, list)
                or len(raw) > base.LIMIT
                or not all(isinstance(r, dict) for r in rows)
            ):
                raise ValueError("Invalid packet")
            try:
                self.validate(rows)
            except (KeyError, TypeError, IndexError) as exc:
                raise ValueError("Malformed acquisition record") from exc
            old = value["seq"] < len(self.receipts)
            receipt = super().ingest(raw)
            if old:
                return receipt
            dirty = self.collect_observations(rows)
            if dirty:
                self.revision += 1
                self.changed.set()
            return receipt

    def collect_observations(self, rows):
        """Update the bounded derived deck selection; no storage or solver work."""
        dirty = False
        for r in self.estimation_rows(rows):
            if r["kind"] == "hand":
                key = r["view_id"]
                if key not in self.windows and len(
                    set(self.windows) | set(self.groups)
                ) >= getattr(self, "MAX_HAND_WINDOWS", 12):
                    self.solve_error = (
                        f"{getattr(self, 'MAX_HAND_WINDOWS', 12)} window budget reached; "
                        "raw data retained, start a fresh run"
                    )
                    continue
                window = self.windows.setdefault(key, deque(maxlen=21))
                if window and (
                    r["reference"] != window[-1]["reference"]
                    or r["site_id"] != window[-1]["site_id"]
                    or r.get("placement_id") != window[-1].get("placement_id")
                    or r.get("tracking_interruption_count")
                    != window[-1].get("tracking_interruption_count")
                    or r["source"] != window[-1]["source"]
                    or r["clocks"]["performance_now_ms"]
                    - window[-1]["clocks"]["performance_now_ms"]
                    > 250
                ):
                    window.clear()
                if (
                    window
                    and r["clocks"]["performance_now_ms"]
                    <= window[-1]["clocks"]["performance_now_ms"]
                ):
                    self.solve_error = (
                        "Nonmonotonic view; row retained but not admitted"
                    )
                    continue
                window.append(deepcopy(r))
                while (
                    window
                    and r["clocks"]["performance_now_ms"]
                    - window[0]["clocks"]["performance_now_ms"]
                    > 2100
                ):
                    window.popleft()
                if (
                    len(window) >= 15
                    and r["clocks"]["performance_now_ms"]
                    - window[0]["clocks"]["performance_now_ms"]
                    >= 1900
                ):
                    points = np.array([hand_points(x) for x in window])
                    self.groups[key] = {
                        "id": key,
                        "site": r["site_id"],
                        "session": self.id,
                        "reference": self.reference,
                        "mean": points.mean(0),
                        "record_ids": [x["id"] for x in window],
                        "clocks": [x["clocks"] for x in window],
                        "placement_id": r.get("placement_id"),
                    }
                    dirty = True
            elif r["kind"] == "point":
                old = deepcopy(r)
                i = GUIDE.index(r["feature"])
                old["feature"] = fit.DIVOTS[i] if i < 4 else f"plane-{i - 3}"
                p = probe_rows(
                    {},
                    [old],
                    self.config["tip"],
                    self.config["wire"],
                    accept_needs_review_tip=self.config["accept_needs_review_tip"],
                )[0]
                # Explicit new touch replaces this active selection; raw old rows remain.
                key = (
                    json.dumps(
                        [p["session"], p["reference"], p["name"]], sort_keys=True
                    )
                    if getattr(self, "reference_policy", None) == "joint-originals-v1"
                    else p["name"]
                )
                if key not in self.probes and len(self.probes) >= 128:
                    self.solve_error = (
                        "128 probe selection budget reached; raw retained"
                    )
                    continue
                self.probes[key] = p
                dirty = True
        return dirty

    def estimation_rows(self, rows):
        """Select rows for this resource; storage retains the complete exact packet."""
        return rows

    def estimate(self):
        with self.lock:
            self.expire()
            return {
                "session": self.id,
                "reference": self.reference,
                "phase": self.info()["phase"],
                "result": None
                if self.reason
                or (
                    self.assignment_mode == "infer"
                    and self.result
                    and self.result["input_revision"] != self.revision
                )
                else self.result,
                "assignment": self.assignment
                if self.assignment
                and self.assignment["input_revision"] == self.revision
                else (
                    {
                        "status": "pending",
                        "reason": "Waiting for current placement scoring",
                    }
                    if self.assignment_mode == "infer"
                    else None
                ),
                "busy": self.busy,
                "error": self.solve_error,
                "input_revision": self.revision,
                "views": len(self.groups),
                "probes": len(self.probes),
            }

    def work(self):
        done = 0
        while not self.shutdown.is_set():
            self.changed.wait(0.5)
            self.changed.clear()
            with self.lock:
                self.expire()
                if self.reason or self.revision == done or self.estimates_exhausted:
                    continue
                groups = deepcopy(list(self.groups.values()))
                probes = deepcopy(
                    [
                        p
                        for n, p in self.probes.items()
                        if p["name"] not in self.config["excluded_probe_features"]
                    ]
                )
                revision = self.revision
                reference = deepcopy(self.reference)
                owner = self.owner
                assignment_mode = self.assignment_mode
                predecessor = (
                    self.assignment["input_revision"] if self.assignment else None
                )
                context_metadata = deepcopy(self.result_context())
                if not groups and len(probes) < 3:
                    continue
                self.busy = True
            started = time.monotonic()
            try:
                assignment = None
                if assignment_mode == "infer" and groups:
                    # Native times are compared only inside their recorded context.
                    # The existing assignment model remains context-local; its scores
                    # are not a joint probability across unknown reset poses.
                    selections, per_reference = [], []
                    for context in sorted({context_key(g) for g in groups}):
                        latest = {}
                        context_groups = [
                            g for g in groups if context_key(g) == context
                        ]
                        for g in context_groups:
                            p = g["placement_id"]
                            if (
                                p not in latest
                                or g["clocks"][-1]["performance_now_ms"]
                                > latest[p]["clocks"][-1]["performance_now_ms"]
                            ):
                                latest[p] = g
                        selected = list(latest.values())
                        scored = score_assignments(
                            self.config["wire"],
                            self.config["noise"],
                            selected,
                            self.config["sites"],
                            JOINTS,
                            cancelled=lambda: (
                                self.shutdown.is_set() or self.reason is not None
                            ),
                        )
                        scored.update(
                            session=context[0], reference=json.loads(context[1])
                        )
                        per_reference.append(scored)
                        if context == context_key(
                            {"session": self.id, "reference": reference}
                        ):
                            assignment = scored
                        if scored["status"] == "assigned":
                            by_placement = {
                                g["placement_id"]: scored["selected"][g["id"]]
                                for g in selected
                            }
                            selections.extend(
                                {**g, "site": by_placement[g["placement_id"]]}
                                for g in (
                                    context_groups
                                    if getattr(self, "reference_policy", None)
                                    == "joint-originals-v1"
                                    else selected
                                )
                            )
                    assignment = assignment or {
                        "status": "pending",
                        "reason": "New reference needs observations",
                    }
                    assignment.update(
                        input_revision=revision,
                        session=self.id,
                        requested_by=owner,
                        reference=reference,
                        resource_sha256=self.config_hash,
                        supersedes=predecessor,
                        reference_assignments=deepcopy(per_reference),
                    )
                    groups = selections
                result = (
                    solve(
                        self.config["wire"],
                        self.config["noise"],
                        groups,
                        probes,
                        cancelled=lambda: (
                            self.shutdown.is_set() or self.reason is not None
                        ),
                        sites=self.config["sites"],
                        target={"session": self.id, "reference": reference},
                    )
                    if groups or len(probes) >= 3
                    else None
                )
                if result is not None and groups and len(probes) >= 3:
                    routes = {
                        "hand": solve(
                            self.config["wire"],
                            self.config["noise"],
                            groups,
                            cancelled=lambda: (
                                self.shutdown.is_set() or self.reason is not None
                            ),
                            sites=self.config["sites"],
                            target={"session": self.id, "reference": reference},
                        ),
                        "probe": solve(
                            self.config["wire"],
                            self.config["noise"],
                            [],
                            probes,
                            cancelled=lambda: (
                                self.shutdown.is_set() or self.reason is not None
                            ),
                            sites=self.config["sites"],
                            target={"session": self.id, "reference": reference},
                        ),
                    }
                    result["route_comparison"] = comparison(
                        routes["probe"], routes["hand"], self.config["wire"]
                    )
                    result["route_estimates"] = routes
                if result is not None:
                    result.update(
                        input_revision=revision,
                        assignment_revision=revision if assignment else None,
                        solve_seconds=time.monotonic() - started,
                        resource_sha256=self.config_hash,
                        source_groups=[
                            {
                                k: g[k]
                                for k in [
                                    "id",
                                    "site",
                                    "record_ids",
                                    "clocks",
                                    "session",
                                    "reference",
                                ]
                            }
                            for g in groups
                        ]
                        + [
                            {
                                "id": p["id"],
                                "session": p["session"],
                                "reference": p["reference"],
                                "site": "probe",
                                "record_ids": [p["id"]],
                                "clocks": [p["clocks"]],
                            }
                            for p in probes
                        ],
                        probe_record_ids=[p["id"] for p in probes],
                    )
                    result.update(
                        self.result_metadata(groups, probes, target_reference=reference)
                    )
                    result.update(context_metadata)
                with self.lock:
                    self.expire()
                    if not self.reason and not self.shutdown.is_set():
                        raw_result = base.encoded(result) if result is not None else b""
                        raw_assignment = base.encoded(assignment) if assignment else b""
                        if (
                            self.estimate_bytes + len(raw_result) + len(raw_assignment)
                            > ESTIMATE_LIMIT
                        ):
                            self.estimates_exhausted = True
                            raise ValueError(
                                "64 MiB estimate archive budget reached; raw observations retained, use a fresh run"
                            )
                        if assignment:
                            (
                                self.output / "assignments" / f"{revision:06d}.json"
                            ).write_bytes(raw_assignment)
                        if result is not None:
                            (
                                self.output / "estimates" / f"{revision:06d}.json"
                            ).write_bytes(raw_result)
                        self.estimate_bytes += len(raw_result) + len(raw_assignment)
                        if revision == self.revision:
                            self.assignment = assignment
                            self.result = result
                            self.solve_error = None
            except Exception as exc:  # noqa: BLE001 - worker boundary records failure and clears delivery
                with self.lock:
                    if revision == self.revision:
                        self.solve_error = f"{type(exc).__name__}: {exc}"
                        self.result = None
            finally:
                with self.lock:
                    self.busy = False
                done = revision
            # One active solve, latest bounded state only; no detached queue.
            self.shutdown.wait(0.5)

    def result_metadata(self, groups, probes, *, target_reference=None):
        """Application audit metadata, bound to the worker's frozen inputs."""
        return {}

    def result_context(self):
        """Application context captured under the input lock, before solving."""
        return {}

    def close(self):
        self.shutdown.set()
        self.changed.set()
        if self.thread:
            self.thread.join()


class Handler(base.Handler):
    def do_GET(self):
        # Query parameters do not change the explicitly allowed resource routes.
        self.path = urlsplit(self.path).path
        if self.path == "/resource":
            c = self.server.state.config
            return self.reply(
                200,
                base.encoded(
                    {
                        "wire": c["wire"],
                        "sites": c["sites"],
                        "site_warnings": self.server.state.site_warnings,
                        "assignment_policy": POLICY,
                        "guide": GUIDE,
                        "config_sha256": self.server.state.config_hash,
                        "wire_sha256": c["wire_sha256"],
                        "source_runs": c["source_runs"],
                        "circularity": c["circularity"],
                        "noise": c["noise"],
                        "tip": c["tip"],
                        "tip_sha256": c["tip_sha256"],
                        "tip_accepted": c["accept_needs_review_tip"],
                    }
                ),
            )
        if self.path == "/estimate":
            return self.reply(200, base.encoded(self.server.state.estimate()))
        name = self.path.removeprefix("/") or "index.html"
        if name in ["index.html", "client.mjs", "resource-view.mjs"]:
            return self.reply(
                200,
                (WEB / name).read_bytes(),
                "text/html" if name.endswith("html") else "text/javascript",
            )
        if name == "stream.mjs":
            return self.reply(
                200,
                (TRANSFER.parent / "arm-view/stream.mjs").read_bytes(),
                "text/javascript",
            )
        if name.startswith("shared/") and name[7:] in [
            "point.mjs",
            "view.mjs",
            "interaction.mjs",
            "controllers.mjs",
        ]:
            return self.reply(
                200, (TRANSFER / name[7:]).read_bytes(), "text/javascript"
            )
        return super().do_GET()


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--config", type=Path, required=True)
    p.add_argument("--output", type=Path, required=True)
    p.add_argument("--seconds", type=int, default=300)
    p.add_argument("--prepare-seconds", type=int, default=600)
    p.add_argument("--port", type=int, default=18776)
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
