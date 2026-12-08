"""Verify point-only Nestbox boundary and dependence on fresh synthetic pairs."""

import copy
import json

import alignment
import generate
import numpy as np
import pairing
import pytest


def fixture():
    config, _ = generate.read(generate.HERE / "example.json")
    template = generate.prepare_template(
        generate.ROOT / "vantage/resources/vantage-20261207-conditional.json",
        generate.ROOT / "demo/lab-transfer/nominal-arm-hand-20261205.json",
    )
    model = {k: config[k] for k in ["firmware_ik", "physical_fk", "T_tool_hand"]}
    return config, template, model


def observations(config, template, model, commands):
    rows = []
    truth = np.asarray(config["T_vr_base"])
    for i, command in enumerate(commands):
        points = (
            pairing.expectation(command, model, template) @ truth[:3, :3].T
            + truth[:3, 3]
        )
        for v in range(2):
            for s in range(2):
                rows.append(
                    {
                        "id": f"{i}/{v}/{s}",
                        "session": "test",
                        "reference": {"id": "test-ref", "generation": 0},
                        "source": {"kind": "synthetic"},
                        "command": {
                            "id": f"c{i}",
                            "frame": "arm-command",
                            "xyz_m": command,
                        },
                        "view": {"id": f"v{i}-{v}", "direction_group": f"group{v}"},
                        "clocks": {
                            "basis": "synthetic-elapsed-ms",
                            "sample_ms": i * 1000 + v * 200 + s * 100,
                        },
                        "joints": [
                            {"name": n, "position_m": p.tolist()}
                            for n, p in zip(template["names"], points)
                        ],
                    }
                )
    return rows


def test_point_only_alignment_and_reference_refusals():
    config, template, model = fixture()
    rows = observations(config, template, model, [[0.23, -0.1, 0.1], [0.33, 0.1, 0.2]])
    pairs, manifest = pairing.make_pairs(rows, model, template, config["noise"])
    assert len(pairs) == 100 and len(manifest) == 4
    payload = json.dumps(pairs)
    for forbidden in [
        "command",
        "xyz_m",
        "grip",
        "firmware",
        "kinematic",
        "joint",
        "wrist",
    ]:
        assert forbidden not in payload
    graph, _ = alignment.build_graph(pairs)
    definition = graph.definition_bytes()
    for forbidden in [
        b"command",
        b"xyz_m",
        b"grip",
        b"firmware",
        b"kinematic",
        b"wrist",
    ]:
        assert forbidden not in definition
    result = alignment.solve_pairs(pairs)
    np.testing.assert_allclose(
        result["T_target_source"], config["T_vr_base"], atol=2e-7
    )
    assert result["status"] == "STATIONARY" and result["nullity"] == 0
    assert result["observability"] == "OBSERVABLE"
    assert result["solver_snapshot"]["uncertainty"] == "LOCAL_NONLINEAR"
    assert "constrained_covariance" in result["solver_snapshot"]
    assert "nullspace" in result["solver_snapshot"]
    assert result["physical_accuracy_covariance"] is None
    assert np.linalg.eigvalsh(result["conditional_covariance"]).min() > 0
    with pytest.raises(ValueError, match="Duplicate"):
        alignment.build_graph(pairs + pairs[:1])
    mixed = copy.deepcopy(pairs)
    mixed[-1]["reference"]["generation"] = 1
    with pytest.raises(ValueError, match="Mixed"):
        alignment.build_graph(mixed)
    overlap = copy.deepcopy(pairs)
    overlap[1]["source_ids"] = overlap[0]["source_ids"]
    with pytest.raises(ValueError, match="Overlapping"):
        alignment.build_graph(overlap)


def test_command_key_stays_local_and_shared_noise_survives_more_frames():
    config, template, model = fixture()
    rows = observations(config, template, model, [[0.25, 0.1, 0.15]])
    pairs, _ = pairing.make_pairs(rows, model, template, config["noise"])
    renamed = copy.deepcopy(rows)
    for row in renamed:
        row["command"]["id"] = "totally-different-key"
    identical, _ = pairing.make_pairs(renamed, model, template, config["noise"])
    assert pairs == identical  # opaque command key is never numerical input to Nestbox
    only_first = [r for r in rows if r["clocks"]["sample_ms"] % 200 == 0]
    single, _ = pairing.make_pairs(only_first, model, template, config["noise"])
    for many, one in zip(pairs, single):
        assert many["shared"] == one["shared"]
        np.testing.assert_allclose(
            2 * np.asarray(many["covariance_m2"]), one["covariance_m2"], atol=1e-15
        )
    broken = copy.deepcopy(rows)
    broken[-1]["command"]["xyz_m"] = [0.28, 0.1, 0.15]
    with pytest.raises(ValueError, match="identity"):
        pairing.make_pairs(broken, model, template, config["noise"])
    broken = copy.deepcopy(rows)
    broken[-1]["clocks"]["basis"] = "different-clock"
    with pytest.raises(ValueError, match="Mixed context"):
        pairing.make_pairs(broken, model, template, config["noise"])
