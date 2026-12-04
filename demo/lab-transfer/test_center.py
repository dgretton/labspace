"""New synthetic geometry only; no saved capture or pivot fit is executed."""

import copy
import hashlib
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

import numpy as np

import fit


class MeasuredCentreTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.path = Path(self.tmp.name) / "journal.json"
        # Normal deliberately points away from world +Y; labels must determine sign.
        self.r = fit.rotation([0.8, 0.0, 0.0, 0.6])
        self.t = np.array([0.4, 1.1, -0.7])
        self.local = np.array(
            [[-0.08, -0.05, 0], [0.08, -0.05, 0], [0.08, 0.05, 0], [-0.08, 0.05, 0]]
        )
        self.points = self.local @ self.r.T + self.t

    def journal(self, points=None, plane=None, stylus=False):
        points = self.points if points is None else points
        positions = list(points) + ([] if plane is None else list(plane))
        names = fit.DIVOTS + (
            [] if plane is None else [f"plane-{i + 1}" for i in range(len(plane))]
        )
        rows = []
        tip = np.array([0.02, -0.13, 0.03])
        for i, (name, p) in enumerate(zip(names, positions)):
            q = [0, 0, np.sin(i / 8), np.cos(i / 8)]
            raw = (
                {
                    "grip": {
                        "position_m": (p - fit.rotation(q) @ tip).tolist(),
                        "quaternion_xyzw": q,
                        "emulated_position": False,
                    }
                }
                if stylus
                else {
                    "joints": [
                        {
                            "name": "index-finger-tip",
                            "position_m": p.tolist(),
                            "emulated_position": False,
                        }
                    ]
                }
            )
            rows.append(
                {
                    "kind": "point",
                    "session": "fixture",
                    "mode": "stylus" if stylus else "finger",
                    "feature": name,
                    "reference": {"id": "ref", "generation": 0},
                    "source": {
                        "runtime_id": 1,
                        "handedness": "left" if stylus else "right",
                        "profiles": ["fixture"],
                        "buttons": [{"pressed": bool(i % 2)}],
                    },
                    "visibility": "visible",
                    "clocks": {"callback_timestamp_ms": 1000 - i * 100},
                    "raw": raw,
                }
            )
        j = {
            "format": "labspace-browser-journal-v1",
            "session": {"session": "fixture"},
            "owner": "fixture-browser",
            "packets": [],
            "pending": rows,
        }
        if stylus:
            j["tip"] = {
                "format": "labspace-webxr-tip-v1",
                "status": "repeatability_checked",
                "pose_source": "webxr-grip",
                "handedness": "left",
                "profiles": ["fixture"],
                "tip_in_grip_m": tip.tolist(),
                "revision": "synthetic-only",
            }
            j["tipHash"] = hashlib.sha256(json.dumps(j["tip"]).encode()).hexdigest()
        self.save(j)
        return j

    def save(self, j):
        self.path.write_text(json.dumps(j))

    def test_rotated_rectangle_no_geometry_and_all_four_centroid(self):
        self.journal()
        before = self.path.read_bytes()
        result = fit.measured_center(self.path)
        transform = np.array(result["T_quest_datum"])
        np.testing.assert_allclose(transform[:3, :3], self.r, atol=1e-12)
        np.testing.assert_allclose(transform[:3, 3], self.t, atol=1e-12)
        self.assertAlmostEqual(np.linalg.det(transform[:3, :3]), 1)
        self.assertEqual(result["acquisition_interval_ms"], [700, 1000])
        self.assertEqual(result["use"], "coarse-visual-only")
        self.assertFalse(result["accepted_for_motion"])
        self.assertIsNone(result["covariance"])
        self.assertEqual(before, self.path.read_bytes())
        np.testing.assert_allclose(
            list(result["checks"]["edge_lengths_m"].values()), [0.16, 0.1, 0.16, 0.1]
        )
        np.testing.assert_allclose(result["checks"]["corner_angles_deg"], [90] * 4)
        changed = self.points.copy()
        changed[3] += self.r[:, 2] * 0.004
        self.journal(changed)
        result = fit.measured_center(self.path)
        np.testing.assert_allclose(
            np.array(result["T_quest_datum"])[:3, 3], changed.mean(axis=0), atol=1e-12
        )
        self.assertGreater(result["checks"]["divot_best_plane_rms_m"], 0)
        self.assertNotIn("fourth_point_error_m", result)

    def test_explicit_plane_and_offsets_do_not_move_raw_centroid(self):
        points = self.points.copy()
        points[0] += self.r[:, 2] * 0.008
        plane = (
            np.array(
                [
                    [-0.2, -0.1, 0.02],
                    [0.2, -0.1, 0.02],
                    [0.2, 0.1, 0.02],
                    [-0.2, 0.1, 0.02],
                ]
            )
            @ self.r.T
            + self.t
        )
        self.journal(points, plane)
        result = fit.measured_center(
            self.path,
            use_plane=True,
            seating_height_m=0.003,
            nest_offset_m=[0.01, -0.02, 0.04],
        )
        raw, adjusted = (
            np.array(result["T_quest_datum"]),
            np.array(result["T_quest_nest_assumed"]),
        )
        np.testing.assert_allclose(raw[:3, :3], self.r, atol=1e-12)
        np.testing.assert_allclose(raw[:3, 3], points.mean(axis=0), atol=1e-12)
        np.testing.assert_allclose(
            adjusted[:3, 3], points.mean(axis=0) + self.r @ [0.01, -0.02, 0.037]
        )
        self.assertEqual(result["normal_source"], "explicit-plane-samples")
        self.assertGreater(result["checks"]["normal_vs_divot_normal_deg"], 0)
        self.assertLess(result["checks"]["normal_fit_rms_m"], 1e-12)
        default = fit.measured_center(self.path)
        self.assertEqual(len(default["features"]), 4)

    def test_stylus_rotation_and_calibration_selection(self):
        j = self.journal(stylus=True)
        result = fit.measured_center(self.path)
        np.testing.assert_allclose(
            np.array(result["T_quest_datum"])[:3, 3], self.t, atol=1e-12
        )
        self.assertEqual(result["tip_calibration_sha256"], j["tipHash"])
        self.assertEqual(result["use"], "provisional-stylus")
        tip_path = self.path.parent / "tip.json"
        tip_path.write_text(json.dumps(j.pop("tip")))
        self.save(j)
        external = fit.measured_center(self.path, tip_path)
        self.assertEqual(external["tip_calibration_sha256"], fit.digest(tip_path))
        with self.assertRaises(ValueError):
            fit.measured_center(self.path)
        tip_path.write_text(json.dumps({"format": "OVR-Unity"}))
        with self.assertRaises(ValueError):
            fit.measured_center(self.path, tip_path)

    def test_contexts_duplicates_hidden_and_nonfinite_refused(self):
        original = self.journal()
        mutations = [
            lambda r: r[0]["reference"].update(generation=1),
            lambda r: r[0].update(session="other"),
            lambda r: r[0]["source"].update(runtime_id=2),
            lambda r: r[0].update(mode="stylus"),
            lambda r: r[0].update(visibility="hidden"),
            lambda r: r[0]["clocks"].update(callback_timestamp_ms=float("nan")),
            lambda r: r[0]["raw"]["joints"][0].update(position_m=[float("inf"), 0, 0]),
            lambda r: r[0]["raw"]["joints"][0].update(emulated_position=True),
            lambda r: r.append(copy.deepcopy(r[0])),
            lambda r: r.pop(),
        ]
        for mutate in mutations:
            with self.subTest(mutation=mutate):
                j = copy.deepcopy(original)
                mutate(j["pending"])
                self.save(j)
                with self.assertRaises(ValueError):
                    fit.measured_center(self.path)

    def test_degenerate_and_crossed_labels_refused(self):
        for points in [
            np.zeros((4, 3)),
            np.array([[0, 0, 0], [1, 0, 0], [2, 0, 0], [3, 0, 0]]),
            self.points[[0, 2, 1, 3]],
            np.array([[1, 1, 1], [1, -1, -1], [-1, -1, 1], [-1, 1, -1]]),
        ]:
            with self.subTest(points=points):
                self.journal(points)
                with self.assertRaises(ValueError):
                    fit.measured_center(self.path)
        self.journal()
        with self.assertRaises(ValueError):
            fit.measured_center(self.path, use_plane=True)
        self.journal(plane=np.array([[0, 0, 0], [1, 0, 0], [2, 0, 0]]))
        with self.assertRaises(ValueError):
            fit.measured_center(self.path, use_plane=True)
        j = self.journal(plane=self.points[:3])
        j["pending"][-1]["reference"]["generation"] = 1
        self.save(j)
        with self.assertRaises(ValueError):
            fit.measured_center(self.path, use_plane=True)

    def test_irregular_shape_is_reported_without_invented_precision(self):
        local = self.local.copy()
        local[2] += [0.02, 0.01, 0]
        self.journal(local @ self.r.T + self.t)
        result = fit.measured_center(self.path)
        self.assertGreater(
            abs(result["checks"]["opposite_edge_length_difference_m"][0]), 0.01
        )
        self.assertGreater(
            abs(
                result["checks"]["diagonals_m"][0] - result["checks"]["diagonals_m"][1]
            ),
            0.01,
        )
        self.assertFalse(result["accepted_for_motion"])
        self.assertEqual(result["uncertainty"], "unavailable")

    def test_cli_without_dimensions_and_no_output_overwrite(self):
        self.journal()
        output = self.path.parent / "centre.json"
        command = [
            sys.executable,
            str(Path(fit.__file__)),
            "nest",
            str(self.path),
            "--output",
            str(output),
        ]
        first = subprocess.run(command, capture_output=True, text=True, check=False)
        self.assertEqual(first.returncode, 0, first.stderr)
        saved = output.read_bytes()
        self.assertEqual(json.loads(saved)["format"], "labspace-measured-centre-v1")
        repeat = subprocess.run(command, capture_output=True, text=True, check=False)
        self.assertNotEqual(repeat.returncode, 0)
        self.assertEqual(saved, output.read_bytes())
        bad_options = subprocess.run(
            command[:3]
            + [
                str(self.path),
                "missing-geometry.json",
                "--plane",
                "--output",
                str(output),
            ],
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertNotEqual(bad_options.returncode, 0)
        self.assertEqual(saved, output.read_bytes())


if __name__ == "__main__":
    unittest.main()
