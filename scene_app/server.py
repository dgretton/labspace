"""Continuous loopback scene app. Trusted setup provides the existing application client."""

import argparse
import hashlib
import importlib
import json
import secrets
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

from nestbox.correspondence import CorrespondenceClient

from reconcile.core import canonical
from reconcile_view.server import ASSETS as VIEW_ASSETS
from scene_app.collector import MAX_REQUEST, unpack
from scene_app.configuration import MAX_REVISION_BYTES
from scene_app.runtime import SceneRuntime

ROOT = Path(__file__).resolve().parent
MAX_BYTES = 2 * 1024 * 1024
ASSETS = {
    key: value for key, value in VIEW_ASSETS.items() if key.startswith("/shared/")
}
ASSETS.update(
    {
        "/": (ROOT / "index.html", "text/html; charset=utf-8"),
        "/app.mjs": (ROOT / "app.mjs", "text/javascript"),
        "/state.mjs": (ROOT / "state.mjs", "text/javascript"),
        "/spatial.mjs": (ROOT / "spatial.mjs", "text/javascript"),
        "/direction_view.mjs": (ROOT / "direction_view.mjs", "text/javascript"),
        "/point_view.mjs": (ROOT / "point_view.mjs", "text/javascript"),
        "/measurement.mjs": (ROOT / "measurement.mjs", "text/javascript"),
        "/capture.mjs": (ROOT / "capture.mjs", "text/javascript"),
        "/reference_axis.mjs": (ROOT / "reference_axis.mjs", "text/javascript"),
        "/capture_setup.mjs": (ROOT / "capture_setup.mjs", "text/javascript"),
        "/interaction.mjs": (ROOT / "interaction.mjs", "text/javascript"),
        "/demo/lab-view/bird.mjs": (
            ROOT.parent / "demo/lab-view/bird.mjs",
            "text/javascript",
        ),
        "/style.css": (ROOT / "style.css", "text/css"),
    }
)


class Server(HTTPServer):
    """Single owner services HTTP and runtime steps, even without connected viewers.

    Browser disconnect/reload never ends the application or replays actions.
    Blocking calls can delay all service; no thread/latency guarantee is implied.
    """

    def __init__(self, runtime, port=0):
        self.runtime = runtime
        self.token = secrets.token_urlsafe(32)
        super().__init__(("127.0.0.1", port), Handler)
        self.timeout = 0.2
        self.address = f"http://127.0.0.1:{self.server_port}"

    def get_request(self):
        connection, address = super().get_request()
        connection.settimeout(3.0)
        return connection, address

    def cycle(self):
        self.runtime.step()
        self.handle_request()

    def run(self):
        while True:
            self.cycle()


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *_):
        pass

    def _send(self, value, code=200):
        raw = canonical(value)
        if len(raw) > MAX_BYTES:
            raw, code = canonical({"error": "Response budget exceeded"}), 503
        self._bytes(raw, "application/json", code)

    def _bytes(self, raw, mime, code=200):
        self.send_response(code)
        self.send_header("Content-Type", mime)
        self.send_header("Content-Length", str(len(raw)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.end_headers()
        self.wfile.write(raw)

    def _host(self):
        return self.headers.get("Host") == self.server.address.removeprefix("http://")

    def do_GET(self):
        if not self._host():
            self.send_error(403)
            return
        path = urlsplit(self.path).path
        if path == "/state":
            self._send(self.server.runtime.status())
        elif path == "/spatial":
            try:
                query = parse_qs(
                    urlsplit(self.path).query,
                    strict_parsing=True,
                    keep_blank_values=True,
                )
                if set(query) - {"inspect"} not in (
                    {"basis", "context", "condition", "offset"},
                    {"basis", "context", "condition", "offset", "target"},
                    {
                        "basis",
                        "context",
                        "condition",
                        "offset",
                        "target",
                        "target_offset",
                    },
                ) or any(len(v) != 1 for v in query.values()):
                    raise ValueError("Exact spatial query required")
                self._send(
                    self.server.runtime.spatial(
                        basis=query["basis"][0],
                        context=query["context"][0],
                        condition=query["condition"][0],
                        offset=int(query["offset"][0]),
                        target=query.get("target", [None])[0],
                        target_offset=int(query["target_offset"][0])
                        if "target_offset" in query
                        else None,
                        inspect=query.get("inspect", [None])[0],
                    )
                )
            except (ValueError, KeyError) as error:
                self._send({"error": str(error)}, 409)
        elif path == "/session":
            self._send({"token": self.server.token})
        elif path in ASSETS:
            file, mime = ASSETS[path]
            self._bytes(file.read_bytes(), mime)
        else:
            self.send_error(404)

    def do_POST(self):
        path = urlsplit(self.path).path
        if (
            not self._host()
            or self.headers.get("Origin") not in (None, self.server.address)
            or not secrets.compare_digest(
                self.headers.get("X-Labspace-Token", ""), self.server.token
            )
        ):
            self.send_error(403)
            return
        if path not in (
            "/observations",
            "/packets",
            "/resume",
            "/configuration",
            "/capture-scene",
            "/xr-observations",
        ):
            self.send_error(404)
            return
        try:
            if self.headers.get("Transfer-Encoding"):
                raise ValueError("Chunked ingress is unsupported")
            length = int(self.headers.get("Content-Length", "-1"))
            maximum = (
                MAX_REVISION_BYTES
                if path == "/configuration"
                else MAX_REQUEST
                if path == "/packets"
                else MAX_BYTES
            )
            if not 0 <= length <= maximum or (
                path
                in (
                    "/observations",
                    "/packets",
                    "/configuration",
                    "/xr-observations",
                    "/capture-scene",
                )
                and length == 0
            ):
                raise ValueError("Bounded explicit body required")
            if (
                path == "/observations"
                and self.headers.get("Content-Type") != "application/octet-stream"
            ):
                raise ValueError("Canonical serialized Observation bytes required")
            if path == "/resume" and length != 0:
                raise ValueError("Resume has no body")
            if (
                path
                in ("/packets", "/configuration", "/xr-observations", "/capture-scene")
                and self.headers.get("Content-Type") != "application/json"
            ):
                raise ValueError("Explicit JSON envelope required")
            raw = self.rfile.read(length)
            if len(raw) != length:
                raise ValueError("Incomplete request")
            if path == "/resume":
                self.server.runtime.resume()
                self._send({"resumed": True})
            elif path == "/configuration":
                self._send(self.server.runtime.revise_scene(json.loads(raw)))
            elif path == "/capture-scene":
                self._send(self.server.runtime.prepare_capture_scene(json.loads(raw)))
            elif path == "/xr-observations":
                self._send(self.server.runtime.ingest_webxr(raw))
            elif path == "/packets":
                packet, receipt, options = unpack(raw)
                added = self.server.runtime.ingest_packet_bytes(
                    packet, receipt, **options
                )
                self._send(
                    {
                        "accepted": True,
                        "added": added,
                        "selected": len(options["uncertainties"]),
                        "sha256": hashlib.sha256(packet).hexdigest(),
                    }
                )
            else:
                added = self.server.runtime.ingest(raw)
                self._send(
                    {
                        "accepted": True,
                        "added": added,
                        "sha256": hashlib.sha256(raw).hexdigest(),
                    }
                )
        except Exception as error:  # noqa: BLE001 - visible ingress error; no partial acknowledgements
            self._send({"error": f"{type(error).__name__}: {error}"[:512]}, 400)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--setup",
        required=True,
        help="trusted module:factory returning client, capabilities, standing",
    )
    parser.add_argument("--scene", required=True, type=Path)
    parser.add_argument("--definition", required=True, type=Path)
    parser.add_argument(
        "--geometry", type=Path, help="optional exactly bound display geometry"
    )
    parser.add_argument(
        "--directory",
        required=True,
        type=Path,
        help="explicitly owned application state directory; reuse to resume",
    )
    parser.add_argument("--port", type=int, default=18780)
    parser.add_argument("--observation-limit", type=int, default=16)
    parser.add_argument("--proposal-limit", type=int, default=16)
    parser.add_argument("--iterations", type=int, default=100)
    args = parser.parse_args()
    if not 0 <= args.port <= 65535:
        parser.error("port must be 0..65535")

    def read(path):
        with path.open("rb") as file:
            raw = file.read(MAX_BYTES + 1)
        if not 0 < len(raw) <= MAX_BYTES:
            raise ValueError("Explicit input file must be 1 byte..2 MiB")
        return raw

    scene, definition = json.loads(read(args.scene)), read(args.definition)
    geometry = json.loads(read(args.geometry)) if args.geometry else None
    module, factory = args.setup.split(":", 1)
    setup = getattr(importlib.import_module(module), factory)()
    if set(setup) != {"client", "capabilities", "standing"} or not isinstance(
        setup["client"], CorrespondenceClient
    ):
        raise ValueError(
            "Setup must provide the existing client, capabilities and standing"
        )
    with (
        SceneRuntime(
            **setup,
            directory=args.directory,
            scene=scene,
            geometry=geometry,
            definition=definition,
            observation_limit=args.observation_limit,
            proposal_limit=args.proposal_limit,
            max_iterations=args.iterations,
        ) as runtime,
        Server(runtime, args.port) as server,
    ):
        print(server.address, flush=True)
        try:
            server.run()
        except KeyboardInterrupt:
            pass


if __name__ == "__main__":
    main()
