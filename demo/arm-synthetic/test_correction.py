"""Known forward residual field and held-out command checks; no solver or hardware."""

import copy
import itertools
import unittest

import correction
import generate
import numpy as np


class CorrectionTests(unittest.TestCase):
    def test_known_field_and_refusals(self):
        config, _ = generate.read(generate.HERE / "example.json")
        model = {k: config[k] for k in ("firmware_ik", "physical_fk", "T_tool_hand")}
        rng = np.random.default_rng(351)
        template = {
            "names": [f"joint-{i}" for i in range(25)],
            "points": rng.normal(0, 0.04, (25, 3)),
        }
        transform = np.eye(4)
        transform[:3, 3] = [12, -7, 3]
        bounds = config["command_bounds_m"]
        coefficients = rng.normal(0, 0.001, (8, 6))
        truth = {"bounds_m": bounds, "coefficients": coefficients}
        rows = []
        for i, command in enumerate(itertools.product(*zip(*bounds))):
            points = correction.predict(command, model, template, transform, truth)
            for v in range(2):
                for sample in range(3):
                    rows.append(
                        {
                            "id": f"{i}-{v}-{sample}",
                            "session": "fixture",
                            "reference": {"id": "r"},
                            "source": {"id": "print"},
                            "command": {
                                "id": str(i),
                                "frame": "arm-command",
                                "xyz_m": list(command),
                            },
                            "view": {
                                "id": f"{i}-{v}",
                                "direction_group": f"direction-{v}",
                                "sample": sample,
                            },
                            "joints": [
                                {"name": name, "position_m": p.tolist()}
                                for name, p in zip(template["names"], points)
                            ],
                            "clocks": {"basis": "synthetic", "sample_ms": sample},
                        }
                    )
        learned = correction.fit(rows, model, template, transform, bounds)
        np.testing.assert_allclose(learned["coefficients"], coefficients, atol=1e-12)
        for command in rng.uniform(*np.asarray(bounds), size=(20, 3)):
            np.testing.assert_allclose(
                correction.predict(command, model, template, transform, learned),
                correction.predict(command, model, template, transform, truth),
                atol=1e-12,
            )
        # The hand-centred correction is independent of a far-away coordinate origin.
        shifted = transform.copy()
        shifted[:3, 3] += [100, 20, -30]
        moved = copy.deepcopy(rows)
        for row in moved:
            for j in row["joints"]:
                j["position_m"] = (np.array(j["position_m"]) + [100, 20, -30]).tolist()
        np.testing.assert_allclose(
            correction.fit(moved, model, template, shifted, bounds)["coefficients"],
            learned["coefficients"],
            atol=1e-11,
        )
        with self.assertRaises(ValueError):
            correction.fit(rows + [rows[0]], model, template, transform, bounds)
        with self.assertRaises(ValueError):
            correction.fit(rows[:6], model, template, transform, bounds)
        with self.assertRaises(ValueError):
            correction.features([10, 10, 10], bounds)
        with self.assertRaises(ValueError):
            correction.features([float("nan"), 0, 0], bounds)
        # Same fit parameters, no free per-frame weighting when frames are duplicated with new IDs.
        duplicate = copy.deepcopy(rows)
        for row in duplicate:
            row["id"] += "-extra"
            row["clocks"]["sample_ms"] += 3
        doubled = sorted(
            rows + duplicate, key=lambda r: (r["view"]["id"], r["clocks"]["sample_ms"])
        )
        np.testing.assert_allclose(
            correction.fit(doubled, model, template, transform, bounds)["coefficients"],
            learned["coefficients"],
            atol=1e-12,
        )
        self.assertFalse(learned["inverse"])
        self.assertFalse(learned["accepted_for_motion"])


if __name__ == "__main__":
    unittest.main()
