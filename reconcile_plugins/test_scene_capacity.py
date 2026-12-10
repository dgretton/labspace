"""Full-evidence Gaussian marginalization, compared with independent dense algebra."""

import copy
import math

import numpy as np
import pytest

from reconcile import Journal, PosteriorReconciler
from reconcile_plugins.point_scene import MAX_POINTS, PointSceneModel
from reconcile_plugins.test_point_scene import point, scene


def dense(model, rows, key):
    """Independent covariance assembly and general solve, only for small cases."""
    d = model.definition
    size = 3 * len(rows)
    joint = np.zeros((size, size))
    for i, a in enumerate(rows):
        for j, b in enumerate(rows):
            block = np.zeros((3, 3))
            if i == j:
                block += a["covariance"]
            if a["frame"] == b["frame"]:
                block += d["conditions"][key]["frames"][a["frame"]][
                    "translation_covariance"
                ]
            for name in a["shared"].keys() & b["shared"].keys():
                block += (
                    np.asarray(a["shared"][name])
                    @ d["shared"][name]
                    @ np.asarray(b["shared"][name]).T
                )
            joint[3 * i : 3 * i + 3, 3 * j : 3 * j + 3] = block
    delta = np.concatenate(
        [np.asarray(r["point"]) - model.prediction(key, r) for r in rows]
    )
    sign, logdet = np.linalg.slogdet(joint)
    assert sign == 1
    return -0.5 * (
        delta @ np.linalg.solve(joint, delta) + logdet + size * math.log(2 * math.pi)
    )


@pytest.mark.parametrize("count", [1, 7, 63, 64, 65, 131])
def test_square_root_matches_dense_joint_with_shared_frames_motion_and_normalizer(
    count,
):
    rng = np.random.default_rng(162)
    definition = scene(translation=0.3)
    definition["shared"] = {
        "common": [[0.12, 0.02], [0.02, 0.08]],
        "rank-one": [[0, 0], [0, 0.07]],
    }
    definition["features"]["feature/b"]["motion"] = {
        "clock": "native-clock",
        "origin_ns": 7,
        "velocity": [0.1, -0.2, 0.3],
    }
    for name, condition in definition["conditions"].items():
        first = condition["frames"]["native/frame"]
        first["rotation"] = [[0, -1, 0], [1, 0, 0]] + [[0, 0, 1]]
        condition["frames"]["second/frame"] = copy.deepcopy(first)
        second = condition["frames"]["second/frame"]
        second["reference"] = "second-reference"
        second["translation_mean"] = [1, -0.2, 0.3]
        second["translation_covariance"] = np.diag(
            [0.3 if name == "a" else 0.8, 0, 0.1]
        ).tolist()
    rows = []
    for i in range(count):
        row = point(f"p{i:04}", 0.2, time=i * 101)
        row["point"] = rng.normal(size=3).tolist()
        root = rng.normal(size=(3, 3))
        row["covariance"] = (root @ root.T + np.eye(3) * 0.2).tolist()
        row["shared"] = {
            name: rng.normal(size=(3, 2)).tolist()
            for name in definition["shared"]
            if i % 3 or name == "common"
        }
        if i % 2:
            row.update(frame="second/frame", reference="second-reference")
        rows.append(row)
    model = PointSceneModel(definition)
    actual, used, waiting = model.evaluate(rows)
    assert len(used) == count and not waiting
    for name in actual:
        assert actual[name] == pytest.approx(
            dense(model, rows, name), rel=1e-11, abs=1e-9
        )
    assert model.evaluate(rows[::-1]) == (actual, used, waiting)


@pytest.mark.parametrize("common,translation", [(1, 0), (0, 1), (1, 2), (1e6, 0)])
def test_ten_thousand_points_keep_shared_uncertainty_floor(common, translation):
    count = MAX_POINTS
    model = PointSceneModel(scene(shared=common, translation=translation))
    core = PosteriorReconciler(
        model, max_records=MAX_POINTS, max_bytes=64 * 1024 * 1024
    )
    for i in range(count):
        core.submit(point(f"p{i:05}", 0, variance=1e-4))
    result = core.infer()
    expected = 1 / (1 + math.exp(-0.5 / (common + translation + 1e-4 / count)))
    assert dict(result.probabilities)["a"] == pytest.approx(expected, abs=1e-10)
    assert len(result.evidence) == count and len(result.used) == count


def test_early_relabelling_and_full_history_journal_reconstruction(tmp_path):
    model = PointSceneModel(scene(shared=0.1, translation=0.2))
    rows = [point("0000", 0.1)] + [
        point(f"{i:04}", 0.99, variance=0.01, time=-i) for i in range(1, 161)
    ]
    with Journal(tmp_path / "fresh-journal") as journal:
        core = PosteriorReconciler(model, journal=journal)
        core.submit(rows[0])
        assert core.infer().best == "a"
        for row in rows[1:]:
            core.submit(row)
        final = core.infer()
        assert final.best == "b" and len(final.used) == 161
    with Journal(tmp_path / "fresh-journal") as journal:
        assert PosteriorReconciler(model, journal=journal).infer() == final
    reverse = PosteriorReconciler(model)
    for row in rows[::-1]:
        reverse.submit(row)
    assert reverse.infer() == final


def wide_scene():
    definition = scene()
    definition["shared"] = {f"s{i}": np.eye(32).tolist() for i in range(5)}
    row = point("one", 0.2)
    row["shared"] = {
        k: np.hstack((np.eye(3), np.zeros((3, 29)))).tolist()
        for k in definition["shared"]
    }
    return PointSceneModel(definition), row


def test_previous_small_high_latent_profile_and_large_expansion_refusal():
    model, row = wide_scene()
    logs, used, waiting = model.evaluate([row])
    assert used == ("one",) and not waiting
    assert logs["a"] == pytest.approx(dense(model, [row], "a"))
    rows = [dict(row, id=f"{i:04}", sources=[f"source/{i}"]) for i in range(129)]
    with pytest.raises(ValueError, match="128 active Gaussian"):
        model.evaluate(rows)
    with pytest.raises(ValueError, match="10000 point"):
        model.evaluate([row] * (MAX_POINTS + 1))


def test_waiting_points_do_not_consume_latent_expansion_or_block_supported_data():
    model = PointSceneModel(scene(shared=1))
    rows = [point(f"{i:04}", 1, variance=0.01) for i in range(160)]
    rows.append(dict(point("unknown", 100), reference="unknown-reference"))
    result = PosteriorReconciler(model)
    for row in rows:
        result.submit(row)
    posterior = result.infer()
    assert posterior.best == "b" and len(posterior.used) == 160
    assert len(posterior.waiting) == 1


def test_exact_latent_boundary_and_tiny_positive_modes():
    model, row = wide_scene()
    definition = model.definition
    del definition["shared"]["s4"]
    del row["shared"]["s4"]
    model = PointSceneModel(definition)  # Exactly128 modes, including zero loadings.
    rows = [dict(row, id=f"{i:04}", sources=[f"source/{i}"]) for i in range(129)]
    result, used, waiting = model.evaluate(rows)
    assert len(used) == 129 and not waiting
    for key in result:
        assert result[key] == pytest.approx(dense(model, rows, key), abs=1e-9)
    definition = scene(shared=1e-16)
    definition["features"]["feature/b"]["point"] = [1e-8, 0, 0]
    model = PointSceneModel(definition)
    core = PosteriorReconciler(model)
    core.submit(point("tiny", 0, variance=1e-20))
    expected = 1 / (1 + math.exp(-0.5 * 1e-16 / (1e-16 + 1e-20)))
    assert dict(core.infer().probabilities)["a"] == pytest.approx(expected)


def test_expansion_refusal_keeps_original_journal(tmp_path):
    model, row = wide_scene()
    path = tmp_path / "new-high-latent-history"
    with Journal(path) as journal:
        core = PosteriorReconciler(model, journal=journal)
        for i in range(129):
            core.submit(dict(row, id=f"{i:04}", sources=[f"source/{i}"]))
        with pytest.raises(ValueError, match="128 active Gaussian"):
            core.infer()
        assert len(journal.events) == 129
    with Journal(path) as journal:
        recovered = PosteriorReconciler(model, journal=journal)
        with pytest.raises(ValueError, match="128 active Gaussian"):
            recovered.infer()
        assert len(journal.events) == 129
