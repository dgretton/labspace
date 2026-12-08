"""New synthetic bridge fixtures only; no archived data is read."""

import copy
import hashlib
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

import bridge
import fit
import numpy as np
from bridge_plan import validate_plan
from server import Session, encoded


class BridgeTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.path = Path(self.tmp.name) / "journal.json"
        self.plan = {
            "format": "labspace-bridge-plan-v1",
            "placements": [
                {
                    "id": "seat",
                    "site_id": "front",
                    "label": "Front",
                    "track": 17,
                    "grid_index": None,
                    "occupancy": "synthetic",
                    "orientation": "unverified",
                }
            ],
        }
        self.plan_bytes = encoded(self.plan)
        self.plan_hash = hashlib.sha256(self.plan_bytes).hexdigest()
        self.ref = {"id": "r", "generation": 0, "type": "local-floor"}
        self.r = fit.rotation([0.8, 0, 0, 0.6])
        self.t = np.array([0.4, 1.1, -0.7])
        local = [
            [-0.08, -0.05, 0],
            [0.08, -0.05, 0],
            [0.08, 0.05, 0],
            [-0.08, 0.05, 0],
            [-0.2, -0.1, 0],
            [0.2, -0.1, 0],
            [0, 0.2, 0],
        ]
        self.rows = []
        for i, point in enumerate(local):
            p = self.r @ point + self.t
            self.rows.append(
                {
                    "kind": "point",
                    "id": f"p{i}",
                    "feature": (fit.DIVOTS + ["plane-1", "plane-2", "plane-3"])[i],
                    "session": "s",
                    "reference": self.ref,
                    "source": {
                        "runtime_id": 1,
                        "handedness": "right",
                        "profiles": ["fixture"],
                    },
                    "mode": "finger",
                    "visibility": "visible",
                    "clocks": {"callback_timestamp_ms": i},
                    "raw": {
                        "joints": [
                            {"name": "index-finger-tip", "position_m": p.tolist()}
                        ]
                    },
                }
            )
        self.events = [
            {
                "type": "bridge-begin",
                "monotonic_ms": 1000,
                "reference": self.ref,
                "bridge_plan_sha256": self.plan_hash,
                "datum_point_ids": [r["id"] for r in self.rows],
                "placement": self.plan["placements"][0],
            }
        ]
        for view in range(2):
            start = 2000 + view * 12000
            clip = {
                "id": f"c{view}",
                "placement": self.plan["placements"][0],
                "view_index": view + 1,
                "began_ms": start,
                "count": 0,
            }
            self.events.append(
                {
                    "type": "hand_fiducial-clip-begin",
                    "reference": self.ref,
                    "bridge_plan_sha256": self.plan_hash,
                    "clip": clip,
                }
            )
            for sample in range(3):
                joints = [
                    {
                        "name": bridge.JOINTS[j],
                        "position_m": (
                            self.r @ [j * 0.01, view * 0.1, 0.1 + sample * 0.001]
                            + self.t
                        ).tolist(),
                        "quaternion_xyzw": [0, 0, 0, 1],
                        "radius_m": 0.01,
                    }
                    for j in range(25)
                ]
                self.rows.append(
                    {
                        "kind": "hand_fiducial",
                        "id": f"s{view}-{sample}",
                        "session": "s",
                        "reference": self.ref,
                        "source": {
                            "runtime_id": 2,
                            "handedness": "left",
                            "has_hand": True,
                            "profiles": ["fixture"],
                        },
                        "clip_id": f"c{view}",
                        "placement_id": "seat",
                        "site_id": "front",
                        "view_index": view + 1,
                        "bridge_plan_sha256": self.plan_hash,
                        "visibility": "visible",
                        "clocks": {
                            "performance_now_ms": start + 1000 + sample * 100,
                            "callback_timestamp_ms": start + 1000 + sample * 100,
                        },
                        "raw": {"joints": joints},
                        "viewer": {
                            "position_m": [0, 1, 0],
                            "quaternion_xyzw": [0, 0, 0, 1],
                        },
                    }
                )
            self.events.append(
                {
                    "type": "hand_fiducial-clip-end",
                    "reference": self.ref,
                    "bridge_plan_sha256": self.plan_hash,
                    "clip": {
                        **clip,
                        "count": 3,
                        "ended_ms": start + 10000,
                        "reason": "Clip complete",
                    },
                }
            )

    def test_explicit_stylus_override_reaches_datum_without_changing_tip(self):
        tip = {
            "format": "labspace-webxr-tip-v1",
            "pose_source": "webxr-grip",
            "handedness": "left",
            "profiles": ["fixture"],
            "status": "needs_review",
            "revision": "synthetic",
            "tip_in_grip_m": [0, 0, 0],
        }
        tip_path = self.path.parent / "tip.json"
        tip_path.write_text(json.dumps(tip))
        for row in self.rows:
            if row["kind"] == "point":
                point = row["raw"]["joints"][0]["position_m"]
                row.update(
                    mode="stylus",
                    raw={
                        "grip": {"position_m": point, "quaternion_xyzw": [0, 0, 0, 1]}
                    },
                )
                row["source"]["handedness"] = "left"
        self.save()
        with self.assertRaises(ValueError):
            bridge.bridge(self.path, ["c0", "c1"], tip_path)
        result = bridge.bridge(
            self.path, ["c0", "c1"], tip_path, accept_needs_review_tip=True
        )
        self.assertTrue(result["datum"]["tip_override"]["accepted_needs_review_tip"])
        self.assertEqual(json.loads(tip_path.read_text()), tip)
        self.assertFalse(result["accepted_for_motion"])

    def save(self):
        event_packets = [
            {
                "raw": json.dumps({"session": "s", "owner": "b", "seq": i, "event": e}),
                "ack": None,
            }
            for i, e in enumerate(self.events)
        ]
        journal = {
            "format": "labspace-browser-journal-v1",
            "session": {"session": "s"},
            "owner": "b",
            "packets": [],
            "pending": self.rows,
            "events": self.events,
            "eventPackets": event_packets,
            "startReceipt": {
                "configuration": {
                    "bridge_plan": self.plan,
                    "bridge_plan_sha256": self.plan_hash,
                }
            },
        }
        self.path.write_text(json.dumps(journal))
        return journal

    def test_grouped_rotated_frame_keeps_view_disagreement_and_raw_bytes(self):
        self.save()
        before = self.path.read_bytes()
        result = bridge.bridge(self.path, ["c0", "c1"])
        self.assertEqual(before, self.path.read_bytes())
        self.assertEqual(len(result["groups"]), 2)
        for i, group in enumerate(result["groups"]):
            np.testing.assert_allclose(
                group["descriptive_mean_in_datum_m"][0], [0, i * 0.1, 0.101], atol=1e-12
            )
        self.assertNotIn("template", result)
        self.assertIsNone(result["covariance"])
        self.assertFalse(result["accepted_for_motion"])
        self.assertEqual(len(bridge.clip_list(self.path)), 2)

    def test_context_source_times_and_complete_selection_refused(self):
        original = copy.deepcopy(self.rows)
        for change in [
            {"reference": {"id": "other"}},
            {
                "source": {
                    "runtime_id": 3,
                    "handedness": "left",
                    "has_hand": True,
                    "profiles": ["fixture"],
                }
            },
            {"site_id": "other"},
            {"clocks": {"performance_now_ms": 2000}},
            {"viewer": None},
        ]:
            with self.subTest(change=change):
                self.rows = copy.deepcopy(original)
                self.rows[-1].update(change)
                self.save()
                with self.assertRaises((ValueError, TypeError)):
                    bridge.bridge(self.path, ["c0", "c1"])
        self.rows = original
        self.events[-1]["clip"]["reason"] = "Frame gap"
        self.save()
        with self.assertRaises(ValueError):
            bridge.bridge(self.path, ["c0", "c1"])
        with self.assertRaises(ValueError):
            bridge.bridge(self.path, ["c0", "c0"])

    def test_bad_joints_event_stream_and_changed_datum_refused(self):
        self.rows[-1]["raw"]["joints"][0]["radius_m"] = 0
        self.save()
        with self.assertRaises(ValueError):
            bridge.bridge(self.path, ["c0", "c1"])
        self.rows[-1]["raw"]["joints"][0]["radius_m"] = 0.01
        j = self.save()
        j["events"][-1]["clip"]["count"] = 4
        self.path.write_text(json.dumps(j))
        with self.assertRaises(ValueError):
            bridge.bridge(self.path, ["c0", "c1"])
        self.events[0]["datum_point_ids"] = ["wrong"]
        self.save()
        with self.assertRaises(ValueError):
            bridge.bridge(self.path, ["c0", "c1"])

    def test_server_receipts_manifest_and_configuration_roundtrip(self):
        j = self.save()
        run = Path(self.tmp.name) / "run"
        session = Session(run, duration=60, clock=lambda: 0)
        plan_path = Path(self.tmp.name) / "plan.json"
        plan_path.write_bytes(self.plan_bytes)
        session.attach_bridge_plan(plan_path)
        self.assertEqual((run / "bridge-plan.json").read_bytes(), self.plan_bytes)
        self.assertEqual(session.info()["bridge_plan_sha256"], self.plan_hash)
        claim = {"session": session.id, "owner": "b"}
        session.start({**claim, "configuration": j["startReceipt"]["configuration"]})
        for row in self.rows:
            row["session"] = session.id
        raw = encoded({**claim, "seq": 0, "records": self.rows})
        ack = session.ingest(raw)
        self.assertEqual(ack["sha256"], hashlib.sha256(raw).hexdigest())
        events = self.events + [
            {
                "type": "final-state",
                "failure": None,
                "pending_records": 0,
                "packets": 1,
                "acknowledged": 1,
                "stopReason": "Operator Done",
            }
        ]
        for i, event in enumerate(events):
            session.ingest_event(encoded({**claim, "seq": i, "event": event}))
        session.stop("Operator Done")
        result = bridge.bridge(run, ["c0", "c1"])
        self.assertEqual(result["session"], session.id)
        with (run / "packets/000000.json").open("ab") as f:
            f.write(b" ")
        with self.assertRaises(ValueError):
            bridge.bridge(run, ["c0", "c1"])

    def test_plan_constraints(self):
        self.assertEqual(validate_plan(self.plan), self.plan)
        for changes in [
            {"grid_index": True},
            {"grid_index": 5},
            {"track": 0},
            {"orientation": ""},
        ]:
            plan = copy.deepcopy(self.plan)
            plan["placements"][0].update(changes)
            with self.assertRaises(ValueError):
                validate_plan(plan)

    def test_cli_lists_selects_and_never_overwrites(self):
        self.save()
        command = [sys.executable, str(Path(bridge.__file__)), str(self.path)]
        listed = subprocess.run(command, capture_output=True, text=True, check=True)
        self.assertEqual(len(json.loads(listed.stdout)), 2)
        output = Path(self.tmp.name) / "result.json"
        command += ["--clip", "c0", "--clip", "c1", "--output", str(output)]
        subprocess.run(command, capture_output=True, text=True, check=True)
        before = output.read_bytes()
        again = subprocess.run(command, capture_output=True, text=True, check=False)
        self.assertNotEqual(again.returncode, 0)
        self.assertEqual(output.read_bytes(), before)


if __name__ == "__main__":
    unittest.main()
