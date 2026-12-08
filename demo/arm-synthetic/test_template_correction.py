import copy
import unittest

import numpy as np
import template_correction
from scipy.spatial.transform import Rotation


class TemplateCorrectionTests(unittest.TestCase):
    def test_shape_recovery_up_to_rigid_gauge(self):
        rng = np.random.default_rng(135)
        template = {
            "names": [f"joint-{i}" for i in range(25)],
            "points": rng.normal(0, 0.04, (25, 3)),
        }
        actual = template["points"] + rng.normal(0, 0.003, (25, 3))
        rows = []
        for view in range(6):
            rotation = Rotation.from_rotvec(rng.normal(size=3)).as_matrix()
            points = actual @ rotation.T + rng.normal(size=3) * 5
            for sample in range(3):
                rows.append(
                    {
                        "id": f"{view}-{sample}",
                        "session": "s",
                        "reference": {"id": "r"},
                        "source": {"id": "fixture"},
                        "view": {"id": str(view), "direction_group": str(view % 3)},
                        "command": {"id": str(view // 3)},
                        "joints": [
                            {"name": n, "position_m": p.tolist()}
                            for n, p in zip(template["names"], points)
                        ],
                    }
                )
        learned = template_correction.learn(rows, template)
        got = np.array(learned["points_m"])
        distance = lambda x: np.linalg.norm(x[:, None] - x[None, :], axis=2)
        np.testing.assert_allclose(distance(got), distance(actual), atol=1e-12)
        self.assertFalse(learned["accepted_for_motion"])
        duplicate = copy.deepcopy(rows)
        for r in duplicate:
            r["id"] += "copy"
        np.testing.assert_allclose(
            template_correction.learn(rows + duplicate, template)["points_m"],
            got,
            atol=1e-12,
        )
        with self.assertRaises(ValueError):
            template_correction.learn(rows + [rows[0]], template)
        bad = copy.deepcopy(rows)
        bad[0]["reference"]["id"] = "changed"
        with self.assertRaises(ValueError):
            template_correction.learn(bad, template)


if __name__ == "__main__":
    unittest.main()
