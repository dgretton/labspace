"""Focused local storage checks; no armloop imports or device connections."""
import hashlib
import importlib.util
import json
import tempfile
import threading
import unittest
import urllib.request
from pathlib import Path

spec = importlib.util.spec_from_file_location("arm_view_server", Path(__file__).with_name("server.py"))
server = importlib.util.module_from_spec(spec)
spec.loader.exec_module(server)


class StorageTests(unittest.TestCase):
    def test_receipts_docks_replay_and_deadline(self):
        with tempfile.TemporaryDirectory() as tmp:
            now = [0]
            s = server.Session(Path(tmp) / "run", clock=lambda: now[0])
            self.assertEqual((s.output / "hand_fiducial-policy.json").read_bytes(), (server.WEB / "hand_fiducial-policy.json").read_bytes())
            self.assertEqual(s.models["hand_fiducial_sha256"], hashlib.sha256((s.output / "hand_fiducial-policy.json").read_bytes()).hexdigest())
            s.start({"session": s.id, "owner": "browser"})
            dock = {"kind": "dock", "dock": "nest", "session": s.id, "reference": {"id": "r", "generation": 0}, "pickups": {k: [1, 2, 3] for k in ["lower", "upper", "standoff"]}, "door_dir": [0, 1, 0], "still": True, "spread90_m": .001}
            def packet(seq, row):
                return server.encoded({"session": s.id, "owner": "browser", "seq": seq, "records": [row]})
            raw = packet(0, dock)
            receipt = s.ingest(raw)
            self.assertEqual(receipt["sha256"], hashlib.sha256(raw).hexdigest())
            self.assertEqual((s.output / "packets/000000.json").read_bytes(), raw)
            target = json.loads((s.output / "dock-nest.json").read_bytes())
            self.assertEqual(target["receipt"], receipt)
            self.assertEqual(target["run"], str(s.output.resolve()))
            revised = {**dock, "pickups": {**dock["pickups"], "lower": [4, 5, 6]}}
            s.ingest(packet(1, revised))
            self.assertEqual(s.ingest(raw), receipt)
            self.assertEqual(json.loads((s.output / "dock-nest.json").read_bytes())["pickups"]["lower"], [4, 5, 6])
            with self.assertRaises(ValueError):
                s.ingest(packet(2, {**dock, "dock": "../escape"}))
            with self.assertRaises(ValueError):
                s.ingest(packet(2, {**dock, "still": False}))
            now[0] = 180
            with self.assertRaises(ValueError):
                s.ingest(packet(2, {"kind": "hand"}))
            self.assertEqual(s.info()["reason"], "Capture deadline")

    def test_previous_targets_and_moves_are_read_only(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "dock-nest.json").write_text('{"dock":"nest","session":"old","reference":{"id":"old"}}')
            moves = root / "moves.jsonl"
            raw = b'{"command":[1,2,3],"grip":[4,5,6]}\n{"partial"'
            moves.write_bytes(raw)
            s = server.Session(root / "new-run", moves=moves, docks_from=root)
            self.assertEqual(s.moves_bytes(), raw)
            self.assertEqual(s.previous_docks[0]["session"], "old")
            self.assertEqual(moves.read_bytes(), raw)


    def test_http_routes_and_exact_receipt(self):
        with tempfile.TemporaryDirectory() as tmp:
            state = server.Session(Path(tmp) / "run")
            http = server.ThreadingHTTPServer(("127.0.0.1", 0), server.Handler)
            http.state = state
            thread = threading.Thread(target=http.serve_forever)
            thread.start()
            root = f"http://127.0.0.1:{http.server_port}"
            try:
                for route in ["/", "/client.mjs", "/geometry.mjs", "/hand_fiducial.mjs", "/scene.mjs", "/stream.mjs", "/shared/point.mjs", "/shared/interaction.mjs", "/shared/view.mjs", "/models", "/session", "/docks", "/moves"]:
                    with urllib.request.urlopen(root + route, timeout=2) as r:
                        self.assertEqual(r.status, 200)
                def post(route, value):
                    raw = server.encoded(value)
                    with urllib.request.urlopen(urllib.request.Request(root + route, data=raw, headers={"Content-Type": "application/json"}), timeout=2) as r:
                        return raw, json.load(r)
                post("/start", {"session": state.id, "owner": "fixture"})
                raw, receipt = post("/ingest", {"session": state.id, "owner": "fixture", "seq": 0, "records": [{"kind": "hand", "test": "synthetic HTTP framing only"}]})
                self.assertEqual(receipt["sha256"], hashlib.sha256(raw).hexdigest())
                self.assertEqual((state.output / "packets/000000.json").read_bytes(), raw)
                post("/stop", {"session": state.id, "owner": "fixture", "reason": "Fixture complete"})
            finally:
                http.shutdown()
                http.server_close()
                thread.join(timeout=2)


if __name__ == "__main__":
    unittest.main()
