import json
from copy import deepcopy
from pathlib import Path

import numpy as np
import pytest
from assignment import check_sites, score_assignments
from model import JOINTS, SITES, apply
from test_model import fixture


def placements(sites):
    wire, noise, group, truth = fixture()
    template = np.array([wire["hand_fiducial"]["joints_local_m"][n] for n in JOINTS])
    groups = [
        {
            **group,
            "id": f"placement-{i}",
            "site": "wrong-hint",
            "mean": apply(truth, template + SITES[site]),
            "record_ids": [f"raw-{i}"],
        }
        for i, site in enumerate(sites)
    ]
    return wire, noise, groups


def test_free_translation_is_ambiguous_then_distinct_placements_assign():
    sites = list(SITES)
    wire, noise, groups = placements([sites[2], sites[0], sites[1]])
    original = deepcopy(groups)
    single = score_assignments(wire, noise, groups[:1], SITES, JOINTS)
    assert single["status"] == "ambiguous" and single["selected"] == {}
    assert len(single["candidates"]) == 3
    for count in (2, 3):
        out = score_assignments(wire, noise, groups[:count], SITES, JOINTS)
        assert out["status"] == "assigned", out
        assert out["selected"] == dict(
            zip(
                [g["id"] for g in groups[:count]],
                [sites[2], sites[0], sites[1]][:count],
            )
        )
        assert len(out["candidates"]) == 6
        assert out["candidates"][0]["rms_m"] < 1e-7
    for before, after in zip(original, groups, strict=True):
        np.testing.assert_array_equal(before["mean"], after["mean"])
        assert after["site"] == "wrong-hint"


def test_repeated_displacement_warns_and_retains_ambiguous_assignments():
    wire, noise, groups = placements(list(SITES)[:2])
    grid = {"a": [0, 0, 0], "b": [0, 0, -0.384], "c": [0, 0, -0.768]}
    assert any("Repeated displacement" in w for w in check_sites(grid))
    out = score_assignments(wire, noise, groups, grid, JOINTS)
    assert out["status"] == "ambiguous" and out["relative_margin"] < 0.2
    assert not out["selected"]
    assert not check_sites(SITES)


def test_unmatched_context_cancel_and_invalid_covariance():
    wire, noise, groups = placements(list(SITES)[:2])
    groups[1]["mean"] += [2, 0, 0]
    out = score_assignments(wire, noise, groups, SITES, JOINTS)
    assert out["status"] in ("unmatched", "unavailable") and not out["selected"]
    wire, noise, groups = placements(list(SITES)[:2])
    groups[1]["mean"][0] += [1, 0, 0]
    out = score_assignments(wire, noise, groups, SITES, JOINTS)
    assert out["status"] == "unmatched", out
    assert not out["selected"] and "No full assignment" in out["reason"]
    groups[1]["session"] = "other"
    with pytest.raises(ValueError, match="session/reference"):
        score_assignments(wire, noise, groups, SITES, JOINTS)
    with pytest.raises(ValueError, match="cancelled"):
        score_assignments(
            wire, noise, groups[:1], SITES, JOINTS, cancelled=lambda: True
        )
    noise["within_covariance_m2"][0][0][0] = float("nan")
    with pytest.raises(ValueError, match="covariance"):
        score_assignments(wire, noise, groups[:1], SITES, JOINTS)
    with pytest.raises(ValueError, match="one to three"):
        check_sites({str(i): [i, 0, 0] for i in range(4)})


def test_anisotropic_shared_model_keeps_scores_finite_without_independence_claim():
    wire, noise, groups = placements(list(SITES))
    rng = np.random.default_rng(132)
    shared = rng.normal(size=(25, 3)) * 0.001
    noise["shared_shape_loading_m"] = (shared.ravel()[:, None]).tolist()
    for g in groups:
        g["mean"] += shared + rng.normal(size=(25, 3)) * [0.0003, 0.002, 0.0006]
    out = score_assignments(wire, noise, groups, SITES, JOINTS)
    assert out["status"] == "assigned"
    assert np.isfinite([c["score"] for c in out["candidates"]]).all()
    assert "not posterior" in out["policy"]["meaning"]


def test_configured_template_and_noise_on_new_synthetic_coordinates():
    config = json.loads(
        (
            Path(__file__).parent / "resources/vantage-20261207-conditional.json"
        ).read_text()
    )
    _, _, group, truth = fixture()
    template = np.array(
        [config["wire"]["hand_fiducial"]["joints_local_m"][n] for n in JOINTS]
    )
    names = list(config["sites"])
    groups = [
        {**group, "id": str(i), "mean": apply(truth, template + config["sites"][s])}
        for i, s in enumerate(names[::-1])
    ]
    out = score_assignments(
        config["wire"], config["noise"], groups, config["sites"], JOINTS
    )
    assert out["status"] == "assigned", out
    assert out["selected"] == dict(zip([str(i) for i in range(3)], names[::-1]))
