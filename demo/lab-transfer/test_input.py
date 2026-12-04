import copy
import json
import tempfile
import unittest
from pathlib import Path

import numpy as np

import fit
from server import EVENT_GRACE_S, Session, encoded


class EventStreamTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.now = 0.0
        self.session = Session(Path(self.tmp.name) / "run", 10, 20, lambda: self.now)
        self.claim = {"session": self.session.id, "owner": "browser"}

    def event(self, seq=0, kind="stop"):
        return encoded({**self.claim, "seq": seq, "event": {"type": kind}})

    def test_event_receipts_closing_grace_and_no_capture_extension(self):
        with self.assertRaises(ValueError):
            self.session.ingest_event(self.event())
        self.session.start(self.claim)
        receipt = self.session.ingest_event(self.event())
        self.now = 10
        final = self.session.ingest_event(self.event(1, "final-state"))
        self.assertEqual(final["seq"], 1)
        with self.assertRaises(ValueError):
            self.session.ingest(
                encoded({**self.claim, "seq": 0, "records": [{"kind": "point"}]})
            )
        self.now = 10 + EVENT_GRACE_S
        with self.assertRaises(ValueError):
            self.session.ingest_event(self.event(2))
        self.assertEqual(receipt, self.session.ingest_event(self.event()))
        with self.assertRaises(ValueError):
            self.session.ingest_event(self.event(0, "changed"))
        self.assertEqual(
            (self.session.output / "events/000000.json").read_bytes(), self.event()
        )

    def test_late_first_request_cannot_restart_diagnostic_grace(self):
        self.session.start(self.claim)
        self.now = 100
        with self.assertRaises(ValueError):
            self.session.ingest_event(self.event())
        self.assertEqual(self.session.closed_at, 10)

    def test_identity_sequence_and_budgets(self):
        self.session.start(self.claim)
        for raw in [
            self.event(1),
            encoded(
                {**self.claim, "owner": "other", "seq": 0, "event": {"type": "stop"}}
            ),
            self.event() + b" " * (256 * 1024),
        ]:
            with self.assertRaises(ValueError):
                self.session.ingest_event(raw)
        self.session.event_bytes = 2 * 1024 * 1024
        with self.assertRaises(ValueError):
            self.session.ingest_event(self.event())


class SelectionTests(unittest.TestCase):
    def test_discard_then_replacement_preserves_raw_and_defines_selection(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "journal.json"
            points = [[0, 0, 0], [0.2, 0, 0], [0.2, 0.1, 0], [0, 0.1, 0]]
            rows = [
                {
                    "kind": "point",
                    "id": f"point-{i}",
                    "feature": name,
                    "session": "s",
                    "reference": {"id": "r"},
                    "source": {"runtime_id": 1},
                    "mode": "finger",
                    "visibility": "visible",
                    "clocks": {"callback_timestamp_ms": i},
                    "raw": {"joints": [{"name": "index-finger-tip", "position_m": p}]},
                }
                for i, (name, p) in enumerate(zip(fit.DIVOTS, points))
            ]
            original = copy.deepcopy(rows[3])
            rows[3]["raw"]["joints"][0]["position_m"] = [1, 2, 3]
            decision = {
                "kind": "selection",
                "id": "choice",
                "action": "discard-point",
                "target_id": "point-3",
                "feature": "back-left",
                "session": "s",
                "reference": {"id": "r"},
            }
            original["id"] = "point-4"
            rows += [decision, original]
            journal = {
                "format": "labspace-browser-journal-v1",
                "session": {"session": "s"},
                "owner": "b",
                "packets": [],
                "pending": rows,
            }
            path.write_text(json.dumps(journal))
            before = path.read_bytes()
            result = fit.measured_center(path)
            np.testing.assert_allclose(
                np.array(result["T_quest_datum"])[:3, 3], [0.1, 0.05, 0]
            )
            self.assertEqual(result["selection_decision_ids"], ["choice"])
            self.assertEqual(result["selected_point_ids"][-1], "point-4")
            self.assertEqual(before, path.read_bytes())
            for changes in [
                {"target_id": "absent"},
                {"reference": {"id": "other"}},
                {"feature": "front-left"},
            ]:
                invalid = copy.deepcopy(rows)
                invalid[4].update(changes)
                with self.assertRaises(ValueError):
                    fit.active_points(invalid)
            with self.assertRaises(ValueError):
                fit.active_points(rows + [decision])


if __name__ == "__main__":
    unittest.main()
