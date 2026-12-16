"""Synthetic reset contexts; no recorded device inputs or fitted prior reuse."""

from copy import deepcopy

import numpy as np
import pytest
from model import JOINTS, SE3, apply, solve
from test_model import fixture


def context(group, name, pose, wire, sites, site="near"):
    g = deepcopy(group)
    g.update(
        id=name,
        session="recording-" + name,
        reference={"id": name, "generation": 0, "type": "local-floor"},
        site=site,
        record_ids=["original-" + name],
    )
    points = np.array([wire["hand_fiducial"]["joints_local_m"][j] for j in JOINTS])
    g["mean"] = apply(pose, points + sites[site])
    return g


def test_arbitrary_resets_joint_relative_covariance_order_and_unobserved():
    wire, noise, g, a = fixture()
    sites = {"near": [0, 0, 0], "far": [0.5, 0.1, -0.2]}
    b = SE3.from_rodrigues([1.1, -0.7, 0.9], [-0.8, 0.3, 1.2]).matrix()
    c = SE3.from_rodrigues([-0.6, 1.2, -0.4], [0.6, -0.8, 0.1]).matrix()
    groups = [
        context(g, n, T, wire, sites) for n, T in zip("abc", [a, b, c], strict=True)
    ]
    before = deepcopy(groups)
    early = solve(wire, noise, groups[:2], sites=sites, target=groups[1])
    assert early["nullity"] == 0 and len(early["references"]) == 2
    np.testing.assert_allclose(early["T_quest_vantage"], b, atol=1e-7)
    full = solve(wire, noise, groups, sites=sites, target=groups[-1])
    reverse = solve(wire, noise, groups[::-1], sites=sites, target=groups[-1])
    assert {k: v for k, v in full.items() if k != "generation"} == {
        k: v for k, v in reverse.items() if k != "generation"
    }
    for original, saved in zip(groups, before, strict=True):
        np.testing.assert_array_equal(original["mean"], saved["mean"])
        assert {k: v for k, v in original.items() if k != "mean"} == {
            k: v for k, v in saved.items() if k != "mean"
        }
    for relationship, T in zip(full["references"], [a, b, c], strict=True):
        np.testing.assert_allclose(
            relationship["T_target_reference"], c @ np.linalg.inv(T), atol=1e-7
        )
        covariance = np.asarray(relationship["relative_conditional_covariance"])
        assert np.linalg.eigvalsh(covariance).min() > -1e-12
    np.testing.assert_array_equal(
        full["references"][-1]["relative_conditional_covariance"], np.zeros((6, 6))
    )
    assert (
        solve(
            wire,
            noise,
            [
                before[0]
                | {
                    "mean": apply(
                        a,
                        np.array(
                            list(wire["hand_fiducial"]["joints_local_m"].values())
                        ),
                    )
                }
            ],
            sites=sites,
            target={"session": "absent", "reference": g["reference"]},
        )
        is None
    )


def test_separable_geometry_does_not_gain_information_from_old_pose():
    wire, noise, g, a = fixture()
    sites = {"near": [0, 0, 0]}
    b = SE3.from_rodrigues([0.7, -0.5, 0.9], [-0.2, 0.3, 0.7]).matrix()
    old, new = [
        context(g, n, T, wire, sites) for n, T in zip("ab", [a, b], strict=True)
    ]
    joint = solve(wire, noise, [old, new], sites=sites, target=new)
    # Existing conservative inflation counts ALL windows. Compare identical
    # declared covariance, not a standalone solve with a different inflation.
    same_noise = deepcopy(noise)
    for key in ("within_covariance_m2", "shared_view_covariance"):
        same_noise[key] = (2 * np.array(noise[key])).tolist()
    alone = solve(wire, same_noise, [new], sites=sites)
    np.testing.assert_allclose(
        joint["T_quest_vantage"], alone["T_quest_vantage"], atol=1e-8
    )
    np.testing.assert_allclose(
        joint["conditional_covariance"],
        alone["conditional_covariance"],
        rtol=1e-7,
        atol=1e-10,
    )


def test_shared_shape_old_observations_change_and_tighten_new_pose():
    wire, noise, g, a = fixture()
    rng = np.random.default_rng(189)
    # Explicit synthetic nonrigid shared error with a translational component.
    loading = rng.normal(size=(25, 3)) * 0.02 + [0.03, 0, 0]
    noise["shared_shape_loading_m"] = loading.reshape(75, 1).tolist()
    noise["within_covariance_m2"] = (np.tile(np.eye(3) * 1e-7, (25, 1, 1))).tolist()
    noise["shared_view_covariance"] = np.zeros((6, 6)).tolist()
    sites = {"near": [0, 0, 0], "far": [0.7, 0.1, -0.3]}
    b = SE3.from_rodrigues([0.7, -0.5, 0.9], [-0.2, 0.3, 0.7]).matrix()
    old = context(g, "a", a, wire, sites, "far")
    new = context(g, "b", b, wire, sites)
    old["mean"] += loading @ a[:3, :3].T * 0.8
    # New acquisition has its own independent synthetic perturbation.
    new["mean"] += loading @ b[:3, :3].T * 0.8 + rng.normal(size=(25, 3)) * 0.0008
    joint = solve(wire, noise, [old, new], sites=sites, target=new)
    effective = deepcopy(noise)
    effective["within_covariance_m2"] = (
        2 * np.array(noise["within_covariance_m2"])
    ).tolist()
    alone = solve(wire, effective, [new], sites=sites)
    assert (
        np.linalg.norm(np.array(joint["T_quest_vantage"]) - alone["T_quest_vantage"])
        > 1e-5
    )
    assert np.trace(joint["conditional_covariance"]) < np.trace(
        alone["conditional_covariance"]
    )
    # The relative query uses joint cross covariance, not independent marginal sums.
    r = joint["references"][0]
    assert r["relative_nullity"] == 0
    assert np.isfinite(r["relative_conditional_covariance"]).all()
    relative = SE3.from_matrix(np.asarray(r["T_target_reference"]))
    A = relative.adjoint()
    independent = (
        np.asarray(joint["conditional_covariance"])
        + A @ np.asarray(r["conditional_covariance"]) @ A.T
    )
    assert np.trace(r["relative_conditional_covariance"]) < np.trace(independent)


def test_underconstrained_new_reference_reports_nullspace_and_bounds():
    wire, noise, g, a = fixture()
    sites = {"near": [0, 0, 0]}
    old = context(g, "a", a, wire, sites)
    p = {
        "id": "p",
        "name": "p",
        "session": "b",
        "reference": {"id": "b", "generation": 0, "type": "local-floor"},
        "local": [0, 0, 0],
        "observed": [1, 2, 3],
    }
    out = solve(wire, noise, [old], [p], sites=sites, target=p)
    assert out["nullity"] == 3 and out["conditional_covariance"] is None
    assert (
        next(r for r in out["references"] if r["session"] == "b")["relative_nullity"]
        == 0
    )
    assert solve(wire, noise, [old], sites=sites, target=p) is None
    with pytest.raises(ValueError, match="bounds"):
        solve(
            wire,
            noise,
            [context(g, str(i), a, wire, sites) for i in range(17)],
            sites=sites,
            target=old,
        )


def test_another_fiducial_refines_current_reference_after_early_answer():
    from nestbox.geometry.se3 import point_with_uncertainty

    wire, noise, g, pose = fixture()
    sites = {"near": [0, 0, 0], "far": [0.8, 0, -0.6]}
    noise["shared_view_covariance"] = np.zeros((6, 6)).tolist()
    old = context(g, "old", np.eye(4), wire, sites)
    first = context(g, "new", pose, wire, sites)
    next_view = context(g, "next", pose, wire, sites, "far")
    next_view.update(session=first["session"], reference=deepcopy(first["reference"]))
    early = solve(wire, noise, [old, first], sites=sites, target=first)
    refined = solve(wire, noise, [old, first, next_view], sites=sites, target=first)
    assert early["nullity"] == refined["nullity"] == 0
    query = np.asarray(sites["far"]) + np.asarray(
        list(wire["hand_fiducial"]["joints_local_m"].values())
    ).mean(0)
    variances = []
    for result in [early, refined]:
        _, cov, _ = point_with_uncertainty(
            SE3.from_matrix(np.array(result["T_quest_vantage"])),
            query,
            np.array(result["conditional_covariance"]),
            np.zeros((6, 0)),
        )
        variances.append(np.trace(cov))
    assert variances[1] < variances[0]
    np.testing.assert_allclose(refined["T_quest_vantage"], pose, atol=1e-7)
