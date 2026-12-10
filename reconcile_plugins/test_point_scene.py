"""New synthetic generative scenes; no fitted gate outcomes or live sensor model."""

import copy
import itertools
import math

import numpy as np
import pytest

from reconcile import Journal, PosteriorReconciler
from reconcile_plugins.point_scene import PointSceneModel


def scene(*, translation=0.0, shared=0.0):
    pose = {
        "rotation": np.eye(3).tolist(),
        "translation_mean": [0, 0, 0],
        "translation_covariance": (np.eye(3) * translation).tolist(),
        "reference": "original-reference",
        "generation": 0,
    }
    return {
        "id": "explicit-synthetic-159",
        "features": {
            "feature/a": {"point": [0, 0, 0], "motion": None},
            "feature/b": {"point": [1, 0, 0], "motion": None},
        },
        "shared": {"common": [[shared]]},
        "conditions": {
            "a": {
                "prior": 0.5,
                "bindings": {"object": {"point": "feature/a"}},
                "frames": {"native/frame": copy.deepcopy(pose)},
            },
            "b": {
                "prior": 0.5,
                "bindings": {"object": {"point": "feature/b"}},
                "frames": {"native/frame": copy.deepcopy(pose)},
            },
        },
    }


def point(key, x, *, variance=1.0, time=0):
    return {
        "id": key,
        "sources": ["source/" + key],
        "entity": "object",
        "slot": "point",
        "frame": "native/frame",
        "clock": "native-clock",
        "time_ns": time,
        "reference": "original-reference",
        "generation": 0,
        "acquisition": "synthetic-acquisition",
        "point": [x, 0, 0],
        "covariance": (np.eye(3) * variance).tolist(),
        "shared": {"common": [[1], [0], [0]]},
    }


def infer(definition, records):
    core = PosteriorReconciler(PointSceneModel(definition))
    for record in records:
        core.submit(record)
    return core.infer()


def test_prior_ambiguity_and_early_wrong_mode_are_exposed_then_revised():
    core = PosteriorReconciler(PointSceneModel(scene()))
    prior = core.infer()
    assert prior.state == "prior" and prior.best == "a" and prior.tied == ("a", "b")
    core.submit(point("first", 0.1))
    first = core.infer()
    assert first.best == "a" and 0.5 < dict(first.probabilities)["a"] < 0.7
    core.submit(point("late", 1.0, variance=0.01, time=-100))
    final = core.infer()
    assert final.best == "b" and dict(final.probabilities)["b"] > 0.99
    assert len(final.evidence) == 2  # Earlier mistaken interpretation erased no data.


def test_analytic_posterior_and_full_gaussian_normalizer():
    result = infer(scene(), [point("one", 0.2)])
    expected = 1 / (1 + math.exp(-0.3))
    assert dict(result.probabilities)["a"] == pytest.approx(expected)
    definition = scene()
    definition["features"]["feature/b"]["point"] = [0, 0, 0]
    definition["conditions"]["b"]["frames"]["native/frame"][
        "translation_covariance"
    ] = (np.eye(3) * 3).tolist()
    result = infer(definition, [point("origin", 0)])
    # Equal residual, but density normalizers differ by sqrt(det(4I)) = 8.
    assert dict(result.probabilities)["a"] == pytest.approx(8 / 9)


@pytest.mark.parametrize("order", list(itertools.permutations(range(3))))
def test_every_arrival_order_and_journal_restart_reconstruct_same_posterior(
    tmp_path, order
):
    records = [
        point("early", 0.1, time=100),
        point("middle", 0.7, time=50),
        point("late", 0.9, time=10),
    ]
    expected = infer(scene(), records)
    path = tmp_path / "new-observation-journal"
    with Journal(path) as journal:
        core = PosteriorReconciler(PointSceneModel(scene()), journal=journal)
        for i in order:
            core.submit(records[i])
            assert core.infer().best is not None  # Progress on EVERY prefix.
        assert core.infer() == expected
        assert not core.submit(records[0])
    with Journal(path) as journal:
        assert (
            PosteriorReconciler(PointSceneModel(scene()), journal=journal).infer()
            == expected
        )


def test_shared_noise_and_translation_are_integrated_not_averaged_away():
    records = [point(str(i), 0, variance=0.01) for i in range(20)]
    common = infer(scene(shared=1), records)
    translated = infer(scene(translation=1), records)
    independent = infer(scene(), records)
    expected = 1 / (1 + math.exp(-0.5 / (1 + 0.01 / 20)))
    assert dict(common.probabilities)["a"] == pytest.approx(expected)
    assert dict(translated.probabilities)["a"] == pytest.approx(expected)
    assert dict(independent.probabilities)["a"] > 0.999


def test_observation_time_drives_motion_not_ingest_order():
    definition = scene()
    definition["features"]["feature/b"] = {
        "point": [0, 0, 0],
        "motion": {"clock": "native-clock", "origin_ns": 0, "velocity": [1, 0, 0]},
    }
    records = [
        point("two", 2, variance=0.01, time=2_000_000_000),
        point("one", 1, variance=0.01, time=1_000_000_000),
    ]
    forward = infer(definition, records)
    assert forward == infer(definition, records[::-1]) and forward.best == "b"
    assert infer(definition, [dict(r, time_ns=0) for r in records]).tied == ("a", "b")


def test_unknown_frame_or_clock_keeps_other_evidence_progressing_and_can_be_reinterpreted():
    definition = scene()
    supported, extra = point("known", 0), point("new-reference", 1, variance=0.01)
    extra["frame"] = "other/frame"
    partial = infer(definition, [supported, extra])
    assert partial.best == "a" and partial.used == ("known",) and partial.waiting
    for condition in definition["conditions"].values():
        condition["frames"]["other/frame"] = copy.deepcopy(
            condition["frames"]["native/frame"]
        )
    final = infer(definition, [extra, supported])
    assert final.best == "b" and not final.waiting
    definition["features"]["feature/b"]["motion"] = {
        "clock": "unmapped",
        "origin_ns": 0,
        "velocity": [1, 0, 0],
    }
    assert infer(definition, [supported]).state == "prior"


def test_duplicates_corruption_and_budgets_preserve_previous_evidence(tmp_path):
    core = PosteriorReconciler(PointSceneModel(scene()), max_records=1)
    record = point("one", 0)
    core.submit(record)
    original = core.infer()
    for invalid in [
        dict(record, point=[1, 0, 0]),
        dict(record, id="copy"),
        point("two", 1),
    ]:
        with pytest.raises(ValueError):
            core.submit(invalid)
        assert core.infer() == original
    record["point"][0] = 100
    assert core.infer() == original
    definition = scene()
    definition["conditions"]["a"]["prior"] = -1
    with pytest.raises(ValueError):
        infer(definition, [])
    with pytest.raises(ValueError):
        infer(scene(), [dict(point("bad", 0), covariance=np.zeros((3, 3)).tolist())])


def test_model_mismatch_does_not_certify_or_destroy_evidence():
    class Impossible:
        def __init__(self):
            self.definition = {"conditions": {"a": {"prior": 1}}}

        def validate(self, record):
            pass

        def evaluate(self, records):
            return {"a": -math.inf}, tuple(r["id"] for r in records), ()

    core = PosteriorReconciler(Impossible())
    core.submit({"id": "observed", "sources": ["source"]})
    result = core.infer()
    assert result.best is None and result.state == "model-mismatch" and result.evidence


def test_joint_map_is_not_independent_marginal_assignment():
    definition = scene()
    definition["conditions"]["a"]["bindings"]["second"] = {"point": "feature/b"}
    definition["conditions"]["b"]["bindings"]["second"] = {"point": "feature/a"}
    model = PointSceneModel(definition)
    core = PosteriorReconciler(model)
    result = model.interpretation(core.infer())
    assert (
        result["bindings"]["object"]["point"] != result["bindings"]["second"]["point"]
    )
    assert result["marginals"]["object"]["point"] == {
        "feature/a": 0.5,
        "feature/b": 0.5,
    }


def test_reference_mismatch_and_explicit_rotation_never_assume_alignment():
    definition = scene()
    rotation = [[0, -1, 0], [1, 0, 0], [0, 0, 1]]
    for condition in definition["conditions"].values():
        condition["frames"]["native/frame"]["rotation"] = rotation
    observation = point("rotated", 0, variance=0.01)
    observation["point"] = [0, 1, 0]
    assert infer(definition, [observation]).best == "b"
    wrong_reference = dict(observation, reference="reset-reference")
    result = infer(definition, [wrong_reference])
    assert result.state == "prior" and not result.used and result.waiting
    assert result.tied == ("a", "b")


def test_legacy_gate_reducer_cannot_forget_conflict_by_arrival_order():
    from reconcile.test_core import claim, opened

    events = [
        claim("A1"),
        claim("B1", source="second", chosen="b"),
        claim("A2", source="third"),
    ]
    for order in itertools.permutations(events):
        core = opened()
        for event in order:
            core.submit(event)
        state = core.snapshot()["entities"]["object"]
        assert state["status"] == "conflicting" and state["option"] is None
        assert state["committed_claim"] is None
