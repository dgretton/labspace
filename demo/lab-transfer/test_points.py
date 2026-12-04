import json
import tempfile
import unittest
from pathlib import Path

import numpy as np

import fit
from server import Session, encoded


class ProtocolTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.now = 0
        self.s = Session(Path(self.tmp.name) / "run", 10, 20, lambda: self.now)
        self.claim = {"session": self.s.id, "owner": "browser"}

    def packet(self, seq=0, records=None):
        return encoded(
            {**self.claim, "seq": seq, "records": records or [{"kind": "point"}]}
        )

    def test_start_deadline_receipt(self):
        with self.assertRaises(ValueError):
            self.s.ingest(self.packet())
        self.now = 19
        a = self.s.start(self.claim)
        self.now = 20
        self.assertEqual(a, self.s.start(self.claim))
        self.assertEqual(self.s.deadline, 29)
        raw = self.packet()
        receipt = self.s.ingest(raw)
        self.now = 29
        with self.assertRaises(ValueError):
            self.s.ingest(self.packet(1))
        self.assertEqual(receipt, self.s.ingest(raw))
        with self.assertRaises(ValueError):
            self.s.ingest(self.packet(records=[{"changed": True}]))
        self.assertEqual((self.s.output / "packets/000000.json").read_bytes(), raw)

    def test_cancel_and_no_overwrite(self):
        self.s.stop("cancel")
        with self.assertRaises(ValueError):
            self.s.start(self.claim)
        with self.assertRaises(FileExistsError):
            Session(self.s.output)

    def test_no_rejoin_gap(self):
        self.s.start(self.claim)
        with self.assertRaises(ValueError):
            self.s.start({**self.claim, "owner": "reload"})
        with self.assertRaises(ValueError):
            self.s.ingest(self.packet(1))
        self.s.stop("cancel")
        with self.assertRaises(ValueError):
            self.s.ingest(self.packet())


def sweep(path, session, tip, pivot):
    rows = []
    for i in range(451):
        t = i / 450
        axis = np.array([np.sin(t * 17) + 0.5, np.cos(t * 13), np.sin(t * 11) - 0.3])
        axis /= np.linalg.norm(axis)
        angle = 0.9 * np.sin(t * 23)
        q = np.r_[axis * np.sin(angle / 2), np.cos(angle / 2)]
        p = pivot - fit.rotation(q) @ tip
        rows.append(
            {
                "kind": "pivot",
                "session": session,
                "reference": {"id": session, "generation": 0},
                "source": {
                    "runtime_id": 1,
                    "handedness": "left",
                    "profiles": ["fixture-controller"],
                },
                "clocks": {"callback_timestamp_ms": i * 100},
                "visibility": "visible",
                "raw": {
                    "grip": {
                        "position_m": p.tolist(),
                        "quaternion_xyzw": q.tolist(),
                        "emulated_position": False,
                    }
                },
            }
        )
    j = {
        "format": "labspace-browser-journal-v1",
        "session": {"session": session},
        "owner": "test",
        "packets": [],
        "pending": rows,
        "events": [{"type": "pivot-complete"}],
        "stopReason": "Pivot complete",
    }
    path.write_text(json.dumps(j))
    return j


class InterpretationTests(unittest.TestCase):
    def test_pivot_new_fixture_validation_and_shift(self):
        with tempfile.TemporaryDirectory() as d:
            a, b = Path(d) / "a.json", Path(d) / "b.json"
            tip = np.array([0.02, -0.15, 0.03])
            sweep(a, "a", tip, np.array([1.0, 2.0, 3.0]))
            sweep(b, "b", tip, np.array([-0.5, 0.4, 1.0]))
            r = fit.pivot(a, b)
            np.testing.assert_allclose(r["tip_in_grip_m"], tip, atol=1e-12)
            self.assertEqual(r["status"], "repeatability_checked")
            self.assertIsNone(r["covariance"])
            with self.assertRaises(ValueError):
                fit.pivot(a, a)
            sweep(b, "b", tip + np.array([0.01, 0, 0]), np.array([0.0, 1.0, 2.0]))
            self.assertEqual(fit.pivot(a, b)["status"], "needs_review")

    def test_rank_refusal(self):
        with self.assertRaises(ValueError):
            fit.solve_pivot(np.array([np.eye(3)] * 50), np.zeros((50, 3)))

    def test_fourth_withheld_and_reference_ovr_refusal(self):
        with tempfile.TemporaryDirectory() as d:
            a, g = Path(d) / "journal.json", Path(d) / "geometry.json"
            names = ["front-left", "front-right", "back-right", "back-left"]
            points = np.array([[0, 0, 0], [0.1, 0, 0], [0.1, 0.2, 0], [0, 0.2, 0.0]])
            r = fit.rotation([0, 0, np.sin(0.25), np.cos(0.25)])
            t = np.array([0.3, 1.0, -0.6])
            rows = []
            for i, (n, p) in enumerate(zip(names, points)):
                observed = r @ p + t + (np.array([0, 0, 0.01]) if i == 3 else 0)
                rows.append(
                    {
                        "kind": "point",
                        "mode": "finger",
                        "feature": n,
                        "reference": {"id": "ref", "generation": 0},
                        "source": {"runtime_id": 1},
                        "visibility": "visible",
                        "clocks": {"callback_timestamp_ms": i},
                        "raw": {
                            "joints": [
                                {
                                    "name": "index-finger-tip",
                                    "position_m": observed.tolist(),
                                }
                            ]
                        },
                    }
                )
            j = {
                "format": "labspace-browser-journal-v1",
                "session": {"session": "a"},
                "owner": "b",
                "packets": [],
                "pending": rows,
            }
            a.write_text(json.dumps(j))
            g.write_text(
                json.dumps(
                    {
                        "frame": "nest-datum",
                        "revision": "fixture",
                        "units": "m",
                        "points": dict(zip(names, points.tolist())),
                    }
                )
            )
            result = fit.nest(a, g)
            np.testing.assert_allclose(
                np.array(result["T_quest_datum"])[:3, 3], t, atol=1e-12
            )
            self.assertAlmostEqual(result["fourth_point_error_m"], 0.01)
            self.assertFalse(result["accepted_for_motion"])
            rows[0]["reference"]["generation"] = 1
            a.write_text(json.dumps(j))
            with self.assertRaises(ValueError):
                fit.nest(a, g)
            for row in rows:
                row["reference"]["generation"] = 0
                row["mode"] = "stylus"
                row["source"].update(handedness="left", profiles=["fixture-controller"])
            j["tip"] = {
                "schema": "nestbox.probe-pivot-fit.v1",
                "status": "needs_review",
            }
            a.write_text(json.dumps(j))
            with self.assertRaises(ValueError):
                fit.nest(a, g)


if __name__ == "__main__":
    unittest.main()
