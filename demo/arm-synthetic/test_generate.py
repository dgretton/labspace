"""Synthetic-only mathematical and output checks; no device/old fit is run."""

import copy
import hashlib
import itertools
import json

import generate as g
import numpy as np
import pytest


@pytest.fixture
def inputs():
    config, _ = g.read(g.HERE / "example.json")
    template = g.prepare_template(
        g.ROOT / "vantage/resources/vantage-20261207-conditional.json",
        g.ROOT / "demo/lab-transfer/nominal-arm-hand-20261205.json",
    )
    return config, template


def test_nominal_ik_fk_and_extended_link(inputs):
    config, _ = inputs
    fw = config["firmware_ik"]
    commands = np.random.default_rng(44).uniform(*g.validate(config), size=(100, 3))
    for c in commands:
        angles = g.inverse(c, fw)
        nominal = g.forward(angles, fw)
        np.testing.assert_allclose(nominal[:3, 3], c, atol=1e-14)
        np.testing.assert_allclose(
            nominal[:3, :3].T @ nominal[:3, :3], np.eye(3), atol=1e-14
        )
        extended = g.forward(angles, config["physical_fk"])
        np.testing.assert_allclose(
            extended[:3, 3] - c, 0.08 * nominal[:3, 0], atol=1e-14
        )
    # Known planar geometry: equal links, right angle, endpoint [L, 0, L].
    equal = {"upper_m": 0.2, "forearm_m": 0.2, "shoulder_height_m": 0}
    np.testing.assert_allclose(
        g.inverse([0.2, 0, 0.2], equal), [0, np.pi / 2, np.pi / 2], atol=1e-14
    )


def test_unreachable_and_invalid_frame_refused(inputs):
    config, _ = inputs
    for c in [[2, 0, 0], [0, 0, 0.2], [0.01, 0, 0], [float("nan"), 0, 0.2]]:
        with pytest.raises(ValueError):
            g.inverse(c, config["firmware_ik"])
    config["command_bounds_m"][0] = [-0.1, -0.1, -0.1]
    with pytest.raises(ValueError, match="singularity"):
        g.validate(config)
    bad = np.eye(4)
    bad[0, 0] = -1
    with pytest.raises(ValueError, match="reflection"):
        g.transform(bad)


def test_far_origin_and_rotation_equivariance(inputs):
    config, template = inputs
    commands = [[0.25, -0.1, 0.1], [0.3, 0.15, 0.2]]
    points, poses = g.predict_hand(commands, config, template)
    moved = copy.deepcopy(config)
    change = np.eye(4)
    change[:3, :3] = g.Rotation.from_euler("xyz", [0.3, -0.5, 1.2]).as_matrix()
    change[:3, 3] = [20, -30, 40]
    moved["T_vr_base"] = (change @ np.asarray(config["T_vr_base"])).tolist()
    actual, changed_poses = g.predict_hand(commands, moved, template)
    np.testing.assert_allclose(
        actual, points @ change[:3, :3].T + change[:3, 3], atol=1e-13
    )
    np.testing.assert_allclose(changed_poses, change @ poses, atol=1e-13)


def test_no_grip_field_or_joint_orientation_required(inputs, tmp_path):
    _, template = inputs
    cad, _ = g.read(g.ROOT / "demo/lab-transfer/nominal-arm-hand-20261205.json")
    minimal = {"hand_features": cad["hand_features"]}
    path = tmp_path / "cad.json"
    path.write_bytes(g.encoded(minimal))
    result = g.prepare_template(
        g.ROOT / "vantage/resources/vantage-20261207-conditional.json", path
    )
    np.testing.assert_allclose(result["points"], template["points"])
    assert result["points"].shape == (25, 3)
    # The transferred template retains empirical, non-ideal geometry.
    assert result["provenance"]["registration_rms_m"] > 0.001


def test_output_determinism_truth_separation_and_correlated_noise(inputs, tmp_path):
    config, template = inputs
    config["noise"].update(jitter_scale=0, shared_view_fraction=1)
    commands = np.array([[0.25, -0.1, 0.1], [0.3, 0.15, 0.2]])
    out = tmp_path / "one"
    manifest = g.generate(out, config, template, commands, views=2, samples=3, seed=8)
    g.generate(tmp_path / "two", config, template, commands, views=2, samples=3, seed=8)
    assert manifest["records"] == 12
    for p in out.iterdir():
        assert p.read_bytes() == (tmp_path / "two" / p.name).read_bytes()
    for name, entry in manifest["files"].items():
        raw = (out / name).read_bytes()
        assert len(raw) == entry["bytes"]
        assert hashlib.sha256(raw).hexdigest() == entry["sha256"]
    rows = [
        json.loads(line)
        for line in (out / "observations.jsonl").read_text().splitlines()
    ]
    truth, _ = g.read(out / "ground-truth.json")
    assert (
        rows[0]["joints"] == rows[1]["joints"]
    )  # extra frames do not wash away view bias
    assert rows[0]["joints"] != rows[3]["joints"]
    assert (
        truth["views"][0]["bias_about_hand_center_rad_m"]
        == truth["views"][2]["bias_about_hand_center_rad_m"]
    )
    assert all(len(r["joints"]) == 25 and r["synthetic"] for r in rows)
    assert all(
        "T_vr_hand" not in r and "config" not in r and "bias" not in r for r in rows
    )
    assert all(r["clocks"]["basis"] == "synthetic-elapsed-ms" for r in rows)
    assert all(
        a["clocks"]["sample_ms"] < b["clocks"]["sample_ms"]
        for a, b in itertools.pairwise(rows)
    )
    reach, _ = g.read(out / "reach.json")
    assert np.all(commands @ np.array(reach["A"]).T <= np.array(reach["b"]) + 1e-14)
    with pytest.raises(FileExistsError):
        g.generate(out, config, template, commands)


def test_zero_noise_matches_pure_map_and_budget_retains_partial(inputs, tmp_path):
    config, template = inputs
    config["noise"].update(
        jitter_scale=0, shape_scale=0, view_translation_rms_m=0, view_rotation_scale=0
    )
    commands = np.array([[0.25, 0.1, 0.1]])
    target, _ = g.predict_hand(commands, config, template)
    g.generate(tmp_path / "zero", config, template, commands, views=1, samples=1)
    row = json.loads((tmp_path / "zero/observations.jsonl").read_text())
    np.testing.assert_allclose(
        [j["position_m"] for j in row["joints"]], target[0], atol=1e-14
    )
    with pytest.raises(ValueError, match="budget"):
        g.generate(tmp_path / "short", config, template, commands, max_bytes=10)
    assert (tmp_path / "short/observations.jsonl").exists()
    assert not (tmp_path / "short/manifest.json").exists()
