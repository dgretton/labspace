"""Observe one explicitly configured local journal through a loopback-only UI."""

import argparse
import hashlib
import json
import os
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit

from reconcile import Reconciler
from reconcile.core import canonical
from reconcile.journal import decode_journal

ROOT = Path(__file__).resolve().parent
MAX_BYTES = 8 * 1024 * 1024
MAX_RESPONSE = 2 * 1024 * 1024
MAX_EVENTS = 10000
MAX_ENTITIES = 128
DETAIL_LIMIT = 16
ASSETS = {
    "/": (ROOT / "index.html", "text/html; charset=utf-8"),
    "/index.html": (ROOT / "index.html", "text/html; charset=utf-8"),
    "/app.mjs": (ROOT / "app.mjs", "text/javascript"),
    "/model.mjs": (ROOT / "model.mjs", "text/javascript"),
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
                delivery, reason = "unavailable", str(error)[:512]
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

    def __init__(self, port, inspection):
        self.inspection = inspection
        super().__init__(("127.0.0.1", port), Handler)


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *_):
        pass

    def do_GET(self):
        path = urlsplit(self.path).path
        if path == "/state":
            body, mime = canonical(self.server.inspection.read()), "application/json"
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


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--journal", type=Path, required=True)
    parser.add_argument("--port", type=int, default=18779)
    args = parser.parse_args()
    if not 0 <= args.port <= 65535:
        parser.error("port must be 0..65535")
    server = Server(args.port, Inspection(args.journal))
    print(f"http://127.0.0.1:{server.server_port}", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
