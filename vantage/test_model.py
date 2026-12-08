import numpy as np
import pytest
from model import JOINTS, SE3, SITES, apply, solve


def fixture():
    rng = np.random.default_rng(130)
    points = rng.normal(size=(25, 3)) * 0.08 + [0.45, 0.4, -0.2]
    wire = {"hand_fiducial": {"joints_local_m": dict(zip(JOINTS, points.tolist()))}}
    noise = {
        "center_m": points.mean(0).tolist(),
        "within_covariance_m2": [np.diag([1e-5, 2e-5, 4e-5]).tolist()] * 25,
        "shared_shape_loading_m": np.zeros((75, 1)).tolist(),
        "shared_view_covariance": np.diag([0.001] * 3 + [0.0001] * 3).tolist(),
        "probe_covariance_m2": np.diag([1e-5, 2e-5, 4e-5]).tolist(),
    }
    truth = SE3.from_rodrigues([0.2, -0.3, 0.1], [0.1, 0.5, -0.7]).matrix()
    group = {
        "id": "clip",
        "site": next(iter(SITES)),
        "session": "s",
        "reference": {"id": "r", "generation": 0, "type": "local-floor"},
        "mean": apply(truth, points),
        "record_ids": ["original-1", "original-2"],
    }
    return wire, noise, group, truth


def test_se3_axes_and_shared_covariance_survive_more_identical_views():
    wire, noise, g, truth = fixture()
    a = solve(wire, noise, [g])
    b = solve(wire, noise, [g, {**g, "id": "second", "record_ids": ["new-1", "new-2"]}])
    for result in [a, b]:
        np.testing.assert_allclose(result["T_quest_vantage"], truth, atol=1e-7)
        assert result["nullity"] == 0
        assert result["physical_accuracy_covariance"] is None
        assert np.linalg.eigvalsh(result["conditional_covariance"]).min() > 0
    np.testing.assert_allclose(
        a["conditional_covariance"], b["conditional_covariance"], atol=2e-7, rtol=2e-4
    )
    with pytest.raises(ValueError, match="session/reference"):
        solve(wire, noise, [g, {**g, "session": "other"}])


def test_probe_only_and_joint_route_are_real_spatial_factors():
    wire, noise, g, truth = fixture()
    points = np.array(list(wire["hand_fiducial"]["joints_local_m"].values()))
    probes = [
        {
            "id": f"probe-{i}",
            "name": str(i),
            "local": p,
            "observed": apply(truth, p),
            "session": "s",
            "reference": g["reference"],
        }
        for i, p in enumerate(points[:5])
    ]
    for groups in [[], [g]]:
        out = solve(wire, noise, groups, probes)
        np.testing.assert_allclose(out["T_quest_vantage"], truth, atol=1e-7)
        assert out["solver_status"] == "STATIONARY"
        assert len(out["residuals"]) == len(groups) * 25 + 5
