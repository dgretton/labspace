"""Observe one explicitly configured local journal through a loopback-only UI."""

import argparse
import hashlib
import importlib
import json
import os
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit

from nestbox.correspondence import CorrespondenceClient
from nestbox.net.substrate import NoServer, NotGranted, Revoked, Timeout, Unreachable

from reconcile import Reconciler
from reconcile.core import canonical
from reconcile.journal import decode_journal
from reconcile_plugins.inputs import InputReader
from reconcile_view.estimates import EstimateInspection

ROOT = Path(__file__).resolve().parent
MAX_BYTES = 8 * 1024 * 1024
MAX_RESPONSE = 2 * 1024 * 1024
MAX_EVENTS = 10000
MAX_ENTITIES = 128
DETAIL_LIMIT = 16
INPUT_FORMAT = "labspace-input-view-v1"
ASSETS = {
    "/": (ROOT / "index.html", "text/html; charset=utf-8"),
    "/index.html": (ROOT / "index.html", "text/html; charset=utf-8"),
    "/app.mjs": (ROOT / "app.mjs", "text/javascript"),
    "/model.mjs": (ROOT / "model.mjs", "text/javascript"),
    "/inputs.mjs": (ROOT / "inputs.mjs", "text/javascript"),
    "/style.css": (ROOT / "style.css", "text/css"),
    **{
        f"/shared/{name}.mjs": (
            ROOT.parent / f"demo/lab-transfer/{name}.mjs",
            "text/javascript",
        )
        for name in ("view", "interaction", "point")
    },
}


def project(header, events, raw):
    """Bound presentation detail explicitly; leave the original journal untouched."""
    declaration = header["declaration"]
    if len(declaration["entities"]) > MAX_ENTITIES:
        raise ValueError("Belief view entity budget exceeded")
    core = Reconciler.from_events(
        declaration, events, max_bytes=MAX_BYTES, max_events=MAX_EVENTS
    )
    snapshot = core.snapshot()
    by_id = {event["id"]: event for event in events}
    plans = core.plans()
    for name, state in snapshot["entities"].items():
        ids = state.pop("evidence")
        state["event_count"] = len(ids)
        state["evidence"] = []
        for event_id in ids[-DETAIL_LIMIT:]:
            event = by_id[event_id]
            sources = event.get("sources", [])
            state["evidence"].append(
                {
                    "id": event_id,
                    "kind": event["kind"],
                    "context": event["context"],
                    "source_count": len(sources),
                    "sources": sources[:DETAIL_LIMIT],
                    "candidates": event.get("candidates"),
                    "reason": event.get("reason"),
                }
            )
        matching = [p for p in plans if p["entity"] == name]
        state["proposal_count"] = len(matching)
        state["proposals"] = matching[-DETAIL_LIMIT:]
        state["declared"] = declaration["entities"][name]
    return {
        "format": "labspace-belief-view-v1",
        "journal_sha256": hashlib.sha256(raw).hexdigest(),
        "journal_events": len(events),
        "detail_limit": DETAIL_LIMIT,
        **snapshot,
    }


class Inspection:
    """One append-only local source. A refusal retains a labelled last-good view."""

    def __init__(self, path):
        self.path = Path(path)
        self._identity = None
        self._raw = b""
        self._last = None
        self._lock = threading.Lock()

    def read(self):
        with self._lock:
            try:
                with self.path.open("rb") as file:
                    # fstat binds both checks to the opened descriptor, not a path race.
                    first = os.fstat(file.fileno())
                    raw = file.read(MAX_BYTES + 1)
                    final = os.fstat(file.fileno())
                identity = (first.st_dev, first.st_ino)
                current = self.path.stat()
                if (current.st_dev, current.st_ino) != identity:
                    raise ValueError("Journal replaced while reading")
                if self._identity is not None and identity != self._identity:
                    raise ValueError("Journal replaced; explicitly reopen its view")
                if (first.st_size, first.st_mtime_ns) != (
                    final.st_size,
                    final.st_mtime_ns,
                ):
                    raise ValueError(
                        "Journal changed while reading; awaiting a complete snapshot"
                    )
                if not raw.startswith(self._raw):
                    raise ValueError(
                        "Journal prefix changed or shrank; preserve and inspect it"
                    )
                header, events = decode_journal(
                    raw, max_bytes=MAX_BYTES, max_events=MAX_EVENTS
                )
                if header is None:
                    raise ValueError("Waiting for a journal declaration")
                if raw != self._raw:
                    candidate = project(header, events, raw)
                    if len(canonical(candidate)) > MAX_RESPONSE - 4096:
                        raise ValueError("Belief view response budget exceeded")
                    self._last, self._raw, self._identity = candidate, raw, identity
                delivery, reason = (
                    "available",
                    "Local journal read; observation recency is not inferred",
                )
            except (OSError, ValueError, TypeError, KeyError, AttributeError) as error:
                delivery = "unavailable"
                reason = (
                    "Waiting for the configured belief journal"
                    if isinstance(error, FileNotFoundError)
                    else str(error)[:512]
                )
            return json.loads(
                canonical(
                    {
                        "delivery": delivery,
                        "reason": reason,
                        "source": self.path.name,
                        "snapshot": self._last,
                    }
                )
            )


class Server(ThreadingHTTPServer):
    daemon_threads = True

    def __init__(self, port, inspection, *, inputs=None):
        self.inspection = inspection
        self.inputs = inputs
        super().__init__(("127.0.0.1", port), Handler)

    def input_state(self):
        if self.inputs is None:
            return {"format": INPUT_FORMAT, "configured": False}
        value = {
            "format": INPUT_FORMAT,
            "configured": True,
            **self.inputs.poll(),
        }
        if len(canonical(value)) > MAX_RESPONSE:
            value.update(
                delivery="refused",
                reason="Input display response budget exceeded",
                snapshot=None,
                snapshot_current=False,
                estimate={
                    **value["estimate"],
                    "delivery": "refused",
                    "reason": "Display response budget exceeded",
                    "snapshot": None,
                }
                if value["estimate"]["configured"]
                else {"configured": False},
            )
        return value


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *_):
        pass

    def do_GET(self):
        path = urlsplit(self.path).path
        if path == "/state":
            body, mime = canonical(self.server.inspection.read()), "application/json"
        elif path == "/inputs":
            body, mime = canonical(self.server.input_state()), "application/json"
        elif path in ASSETS:
            file, mime = ASSETS[path]
            body = file.read_bytes()
        else:
            self.send_error(404)
            return
        self.send_response(200)
        self.send_header("Content-Type", mime)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.end_headers()
        self.wfile.write(body)

    def do_POST(self):
        self.send_error(405, "Read-only observer")


class InputConnection:
    """Defer read-only setup so the view may start before its authority."""

    def __init__(
        self, factory, *, definition=None, max_iterations=100, clock=time.monotonic
    ):
        self._factory, self._clock = factory, clock
        self._reader = self._client = None
        self._estimate = (
            None
            if definition is None
            else EstimateInspection(
                definition, max_iterations=max_iterations, clock=clock
            )
        )
        self._next, self._delay, self._blocked = 0.0, 1.0, False
        self._lock = threading.Lock()
        self._state, self._reason = "waiting", "Waiting for authorized Nestbox setup"

    def _unavailable(self):
        return {
            "scope": None if self._client is None else self._client.scope,
            "reader_origin": None if self._client is None else self._client.origin,
            "delivery": self._state,
            "reason": self._reason,
            "read_age_seconds": None,
            "maximum_age_seconds": 5.0,
            "retry_after_seconds": max(0.0, self._next - self._clock()),
            "snapshot": None,
            "snapshot_current": False,
            "observation_recency": "unknown",
            "estimate_consistency": "unknown",
            "estimate": {"configured": False}
            if self._estimate is None
            else self._estimate.unavailable(self._state, self._reason),
        }

    def poll(self):
        with self._lock:
            if self._blocked or self._clock() < self._next:
                return self._unavailable()
            try:
                if self._reader is None:
                    client = self._factory()
                    if not isinstance(client, CorrespondenceClient):
                        raise TypeError(
                            "Nestbox setup must return a CorrespondenceClient"
                        )
                    self._client = client
                    self._reader = InputReader(client, clock=self._clock)
                self._reader.poll()
                estimate = (
                    {"configured": False}
                    if self._estimate is None
                    else (self._estimate.poll(self._client, self._reader))
                )
                # Calculation time contributes to input read age in this reply.
                read = self._reader.status()
                if not read["snapshot_current"] and self._estimate is not None:
                    self._estimate.discard_calculation()
                    estimate = self._estimate.unavailable(
                        "waiting-inputs", "Input read aged during projection"
                    )
                return {**read, "estimate": estimate}
            except (NoServer, Unreachable, Timeout) as error:
                self._state, self._reason = "disconnected", str(error)[:512]
                self._next = self._clock() + self._delay
                self._delay = min(30.0, self._delay * 2)
            except (NotGranted, Revoked) as error:
                self._state, self._reason = "not-permitted", str(error)[:512]
                self._next = self._clock() + 30.0
            except Exception as error:  # noqa: BLE001 - refusal stays visible
                self._state, self._reason = "refused", str(error)[:512]
                self._blocked = True
            # A permission/schema failure during estimation clears input copies too.
            if self._reader is not None:
                self._reader.reopen()
            if self._estimate is not None:
                self._estimate.clear()
            return self._unavailable()


def load_inputs(setup, *, definition=None, max_iterations=100):
    """Explicit trusted local setup supplies the existing Nestbox application client."""

    module, separator, factory = setup.partition(":")
    if not separator or not module or not factory or ":" in factory:
        raise ValueError("inputs setup must be module:factory")
    return InputConnection(
        lambda: getattr(importlib.import_module(module), factory)(),
        definition=definition,
        max_iterations=max_iterations,
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--journal", type=Path, required=True)
    parser.add_argument("--port", type=int, default=18779)
    parser.add_argument(
        "--inputs-setup",
        help="trusted local module:factory returning a configured Nestbox application client",
    )
    parser.add_argument(
        "--estimate-definition",
        type=Path,
        help="explicit frame definition for read-only estimation",
    )
    parser.add_argument("--estimate-iterations", type=int, default=100)
    args = parser.parse_args()
    if not 0 <= args.port <= 65535:
        parser.error("port must be 0..65535")
    if args.estimate_definition and not args.inputs_setup:
        parser.error("estimate definition requires inputs setup")
    if not 0 <= args.estimate_iterations <= 1000:
        parser.error("estimate iterations must be 0..1000")
    definition = None
    if args.estimate_definition:
        with args.estimate_definition.open("rb") as file:
            definition = file.read(2 * 1024 * 1024 + 1)
    inputs = (
        load_inputs(
            args.inputs_setup,
            definition=definition,
            max_iterations=args.estimate_iterations,
        )
        if args.inputs_setup
        else None
    )
    server = Server(args.port, Inspection(args.journal), inputs=inputs)
    print(f"http://127.0.0.1:{server.server_port}", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
