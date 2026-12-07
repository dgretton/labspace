"""Synthetic inputs for the December 7 integration; no supplied fit is rerun."""

import copy
import importlib.util
import json
import subprocess
import sys
import tempfile
import threading
import unittest
import urllib.request
from http.server import ThreadingHTTPServer
from pathlib import Path

import fit
from server import Handler, Session, encoded
from test_center import MeasuredCentreTests


class TipOverrideTests(unittest.TestCase):
    def setUp(self):
        self.fixture = MeasuredCentreTests()
        self.fixture.setUp()
        self.addCleanup(self.fixture.doCleanups)
        self.journal = self.fixture.journal(stylus=True)
        self.tip = self.journal.pop("tip")
        self.tip["status"] = "needs_review"
        self.tip["revision"] = "different-test-tip"
        self.path = self.fixture.path.parent / "selected-tip.json"
        self.path.write_text(json.dumps(self.tip))
        self.journal["events"] = [
            {"type": "tracking-interruption-begin", "index": 1, "monotonic_ms": 450},
            {
                "type": "tracking-interruption-end",
                "index": 1,
                "monotonic_ms": 550,
                "duration_ms": 100,
            },
        ]
        self.fixture.save(self.journal)

    def test_explicit_override_preserves_status_and_never_becomes_default(self):
        before = self.path.read_bytes()
        with self.assertRaises(ValueError):
            fit.measured_center(self.fixture.path, self.path)
        result = fit.measured_center(
            self.fixture.path, self.path, accept_needs_review_tip=True
        )
        self.assertEqual(result["tracking_interruptions"], self.journal["events"])
        decision = result["tip_override"]
        self.assertTrue(decision["accepted_needs_review_tip"])
        self.assertEqual(decision["original_status"], "needs_review")
        self.assertEqual(decision["calibration_revision"], "different-test-tip")
        self.assertEqual(decision["calibration_sha256"], fit.digest(self.path))
        self.assertFalse(result["accepted_for_motion"])
        self.assertIsNone(result["covariance"])
        self.assertEqual(before, self.path.read_bytes())
        with self.assertRaises(ValueError):
            fit.measured_center(self.fixture.path, self.path)
        embedded = copy.deepcopy(self.journal)
        embedded["tip"] = self.tip
        embedded["tipHash"] = fit.digest(self.path)
        self.fixture.save(embedded)
        result = fit.measured_center(self.fixture.path, accept_needs_review_tip=True)
        self.assertEqual(
            result["tip_override"]["calibration_sha256"], fit.digest(self.path)
        )

    def test_override_keeps_type_source_and_finite_value_checks(self):
        for field, value in [
            ("status", "unknown"),
            ("format", "OVR"),
            ("pose_source", "Unity"),
            ("handedness", "right"),
            ("profiles", ["other"]),
            ("tip_in_grip_m", [float("nan"), 0, 0]),
        ]:
            with self.subTest(field=field):
                invalid = {**self.tip, field: value}
                self.path.write_text(json.dumps(invalid))
                with self.assertRaises(ValueError):
                    fit.measured_center(
                        self.fixture.path, self.path, accept_needs_review_tip=True
                    )
        self.fixture.journal(stylus=False)
        with self.assertRaisesRegex(ValueError, "selected stylus"):
            fit.measured_center(
                self.fixture.path, self.path, accept_needs_review_tip=True
            )

    def test_cli_override_both_geometry_paths_create_only(self):
        geometry = self.path.parent / "geometry.json"
        geometry.write_text(
            json.dumps(
                {
                    "units": "m",
                    "frame": "fixture-datum",
                    "revision": "fixture",
                    "points": dict(zip(fit.DIVOTS, self.fixture.local.tolist())),
                }
            )
        )
        for i, extra in enumerate([[], [str(geometry)]]):
            out = self.path.parent / f"output-{i}.json"
            cmd = [
                sys.executable,
                str(Path(fit.__file__)),
                "nest",
                str(self.fixture.path),
                *extra,
                "--tip",
                str(self.path),
                "--output",
                str(out),
            ]
            denied = subprocess.run(cmd, capture_output=True, text=True, check=False)
            self.assertNotEqual(denied.returncode, 0)
            self.assertFalse(out.exists())
            accepted = subprocess.run(
                [*cmd, "--accept-needs-review-tip"],
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(accepted.returncode, 0, accepted.stderr)
            before = out.read_bytes()
            self.assertTrue(
                json.loads(before)["tip_override"]["accepted_needs_review_tip"]
            )
            repeat = subprocess.run(
                [*cmd, "--accept-needs-review-tip"],
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertNotEqual(repeat.returncode, 0)
            self.assertEqual(before, out.read_bytes())

    def test_interrupted_pivot_cannot_be_called_complete(self):
        with self.assertRaisesRegex(ValueError, "interrupted"):
            fit.pivot_samples(
                {
                    "stopReason": "Pivot complete",
                    "events": [
                        {"type": "pivot-complete"},
                        {"type": "pivot-interrupted"},
                    ],
                },
                [],
            )


class DurationTests(unittest.TestCase):
    def test_controller_module_route_and_arm_view_keeps_300_maximum(self):
        with tempfile.TemporaryDirectory() as d:
            session = Session(Path(d) / "run", 900)
            server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
            server.state = session
            thread = threading.Thread(target=server.serve_forever, daemon=True)
            thread.start()
            try:
                base = f"http://127.0.0.1:{server.server_port}"
                with urllib.request.urlopen(base + "/controllers.mjs") as reply:
                    self.assertIn(b"export class ControllerView", reply.read())
                    self.assertIn("javascript", reply.headers["Content-Type"])
                with urllib.request.urlopen(base + "/session") as reply:
                    self.assertEqual(json.load(reply)["duration_s"], 900)
                claim = {"session": session.id, "owner": "fixture"}
                request = urllib.request.Request(
                    base + "/start",
                    data=encoded(claim),
                    headers={"Content-Type": "application/json"},
                )
                with urllib.request.urlopen(request) as reply:
                    self.assertEqual(json.load(reply)["duration_s"], 900)
            finally:
                server.shutdown()
                server.server_close()
                thread.join()
            path = Path(__file__).parents[1] / "arm-view" / "server.py"
            spec = importlib.util.spec_from_file_location(
                "arm_view_duration_test", path
            )
            module = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(module)
            with self.assertRaises(ValueError):
                module.Session(Path(d) / "arm", 301)
            self.assertFalse((Path(d) / "arm").exists())

    def test_900_seconds_is_bounded_and_start_never_renews_it(self):
        with tempfile.TemporaryDirectory() as d:
            now = [0.0]
            session = Session(Path(d) / "run", 900, 900, lambda: now[0])
            now[0] = 899
            claim = {"session": session.id, "owner": "fixture"}
            first = session.start(claim)
            raw = encoded({**claim, "seq": 0, "records": [{"kind": "point"}]})
            receipt = session.ingest(raw)
            now[0] = 1798
            self.assertEqual(first, session.start(claim))
            self.assertEqual(session.deadline, 1799)
            now[0] = 1799
            with self.assertRaises(ValueError):
                session.ingest(
                    encoded({**claim, "seq": 1, "records": [{"kind": "point"}]})
                )
            self.assertEqual(receipt, session.ingest(raw))
            for duration in [9, 901]:
                with self.assertRaises(ValueError):
                    Session(Path(d) / str(duration), duration)


if __name__ == "__main__":
    unittest.main()
