"""Pure proposal regression: no bridge/server/device import or action."""

import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import conductor


def model():
    config, geometry, template, noise = conductor.nominal()
    lo, hi = np.asarray(config["command_bounds_m"])
    c = conductor.Conductor(geometry, template, noise, conductor.Reach.box(lo, hi))
    c.commands = [{"xyz_m": p.tolist()} for p in c.initial]
    c.estimate = {
        "T_target_source": np.eye(4).tolist(),
        "nullity": 0,
        "status": "STATIONARY",
        "conditional_covariance": (np.eye(6) * 1e-12).tolist(),
    }
    return c


def test_proposals_use_accumulated_view_geometry_not_solve_covariance_scale():
    c = model()
    first, _ = c._best_candidate()
    c.estimate["conditional_covariance"] = (np.eye(6) * 1000).tolist()
    second, _ = c._best_candidate()
    np.testing.assert_array_equal(first, second)
    proposed = []
    for _ in range(6):
        xyz, reason = c._best_candidate()
        assert c.reach.contains(xyz)
        assert np.linalg.norm(xyz - np.asarray(c.commands[-1]["xyz_m"])) > 0.001
        assert "model" in reason
        proposed.append(tuple(xyz))
        c.commands.append({"xyz_m": xyz.tolist()})
    assert len(set(proposed)) == 6


def test_one_centroid_is_one_view_and_rank_deficient_without_spread():
    c = model()
    info = c._info(c.initial[0], np.eye(4))
    assert np.linalg.matrix_rank(info) == 3
    summed = sum(c._info(x, np.eye(4)) for x in c.initial)
    assert np.linalg.matrix_rank(summed) == 6


def test_used_grid_prefers_new_locations_then_remains_available_at_exhaustion():
    c = model()
    c.candidates = np.asarray([[0.2, 0, 0.1], [0.3, 0, 0.15]])
    c.commands = [{"xyz_m": c.candidates[0].tolist()}]
    for estimate in [c.estimate, None]:
        c.estimate = estimate
        np.testing.assert_array_equal(c._best_candidate()[0], c.candidates[1])
    c.commands.append({"xyz_m": c.candidates[1].tolist()})
    assert c.reach.contains(c._best_candidate()[0])
