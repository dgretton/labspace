"""Explicit coupled priors; no calibrated geometry or live noise assumptions."""

import copy
import itertools

import numpy as np
import pytest

from reconcile import PosteriorReconciler
from reconcile.core import canonical
from reconcile_plugins.point_scene import PointSceneModel
from reconcile_plugins.site_scene import JOINT_FORMAT, compile_scene, expand
from reconcile_plugins.test_site_scene import declaration, records
from reconcile_plugins.test_template_scene import alternatives
from scene_app import configuration
from scene_app.capture_setup import prepare
from scene_app.test_capture_setup import proposal


def complete_rows(d):
    groups = sorted(d["positions"])
    rows = []
    for template, frame, sites in itertools.product(
        sorted(d["templates"]),
        sorted(d["frame_hypotheses"]),
        itertools.product(sorted(d["sites"]), repeat=len(groups)),
    ):
        rows.append(
            {
                "template": template,
                "frame_hypothesis": frame,
                "sites": dict(zip(groups, sites, strict=True)),
                # Deliberately coupled artificial assumptions, not an installed model.
                "weight": 0
                if all(s == "rear" for s in sites)
                else (3 if template == "compact" and sites[0] == "front" else 1),
            }
        )
    return rows


def coupled(d):
    d = copy.deepcopy(d)
    d["format"] = JOINT_FORMAT
    for t in d["templates"].values():
        del t["prior"]
    for p in d["positions"].values():
        del p["site_priors"]
    for f in d["frame_hypotheses"].values():
        del f["prior"]
    d["joint_prior"] = complete_rows(d)
    return d


def test_complete_joint_mass_is_not_product_of_marginals_and_keeps_zero_modes():
    d = coupled(alternatives(declaration()))
    # Also couple the finite frame choice, not merely the two geometry families.
    d["frame_hypotheses"]["turned"] = copy.deepcopy(d["frame_hypotheses"]["upright"])
    d["frame_hypotheses"]["turned"]["frames"]["sensor/frame"]["rotation"] = [
        [0, -1, 0],
        [1, 0, 0],
        [0, 0, 1],
    ]
    d["joint_prior"] = complete_rows(d)
    for r in d["joint_prior"]:
        if r["frame_hypothesis"] == "turned" and r["template"] == "extended":
            r["weight"] *= 5
    original = canonical(d)
    scene, catalogue = expand(d)
    assert len(scene["conditions"]) == 16
    weights = {
        canonical({k: v for k, v in r.items() if k != "weight"}): r["weight"]
        for r in d["joint_prior"]
    }
    total = sum(weights.values())
    for key, choice in catalogue.items():
        assert scene["conditions"][key]["prior"] == pytest.approx(
            weights[canonical(choice)] / total
        )
    model = PointSceneModel(compile_scene(d))
    posterior = PosteriorReconciler(model).infer()
    result = model.interpretation(posterior)
    assert result["prior_kind"] == "explicit-joint"
    marginal = result["template"]["probabilities"]["compact"]
    site_mass = result["positions"]["position-a"]["probabilities"]["front"]
    joint = sum(
        p
        for k, p in posterior.probabilities
        if catalogue[k]["template"] == "compact"
        and catalogue[k]["sites"]["position-a"] == "front"
    )
    assert abs(joint - marginal * site_mass) > 0.01
    assert any(p == 0 for _, p in posterior.probabilities)
    assert any(len(set(c["sites"].values())) == 1 for c in catalogue.values())
    reordered = copy.deepcopy(d)
    reordered["joint_prior"].reverse()
    assert expand(reordered) == (scene, catalogue)
    assert canonical(d) == original
    bad = compile_scene(d)
    bad["site_profile"]["joint_prior"][0]["weight"] += 1
    with pytest.raises(ValueError, match="differ"):
        PointSceneModel(bad)


def test_joint_inference_uses_all_originals_and_matches_plain_point_likelihood():
    d = coupled(alternatives(declaration()))
    scene, _ = expand(d)
    rows = records(declaration())
    for i, row in enumerate(rows):
        if i < 25:
            row["covariance"] = (np.eye(3) * 1e-4).tolist()
        else:
            row["point"] = (
                np.array(d["templates"]["extended"]["points"][row["slot"]])
                + [0, 0, 0.384]
            ).tolist()
    results = []
    for order in (rows, rows[::-1]):
        model = PointSceneModel(compile_scene(d))
        core, plain = (
            PosteriorReconciler(model),
            PosteriorReconciler(PointSceneModel(scene)),
        )
        for i, row in enumerate(order):
            core.submit(row)
            plain.submit(row)
            if i == 24:
                early = model.interpretation(core.infer())
                assert early["bindings"]
                if order is rows:
                    assert early["template"]["choice"] == "compact"
        final = core.infer()
        assert final.probabilities == plain.infer().probabilities
        result = model.interpretation(final)
        assert result["template"]["choice"] == "extended"
        assert result["positions"]["position-a"]["site"] == "rear"
        results.append(final)
    assert results[0] == results[1]


@pytest.mark.parametrize(
    "change",
    [
        lambda d: d["joint_prior"].pop(),
        lambda d: d["joint_prior"].append(copy.deepcopy(d["joint_prior"][0])),
        lambda d: d["joint_prior"].__setitem__(1, copy.deepcopy(d["joint_prior"][0])),
        lambda d: d["joint_prior"][0]["sites"].pop("position-a"),
        lambda d: d["joint_prior"][0]["sites"].update(unknown="front"),
        lambda d: d["joint_prior"][0].update(template="unknown"),
        lambda d: d["joint_prior"][0].update(frame_hypothesis="unknown"),
        lambda d: d["joint_prior"][0].update(weight=-1),
        lambda d: d["joint_prior"][0].update(weight=True),
        lambda d: d["joint_prior"][0].update(weight=float("inf")),
        lambda d: d["templates"]["compact"].update(prior=1),
        lambda d: d["positions"]["position-a"].update(
            site_priors={"front": 1, "rear": 1}
        ),
        lambda d: d["frame_hypotheses"]["upright"].update(prior=1),
    ],
)
def test_incomplete_ambiguous_or_invalid_joint_declaration_refuses(change):
    d = coupled(alternatives(declaration()))
    change(d)
    with pytest.raises((ValueError, TypeError)):
        compile_scene(d)


def test_joint_bounds_zero_mass_and_underflow_refuse_without_pruning():
    d = coupled(alternatives(declaration(tuple(f"p{i}" for i in range(7)), ["joint"])))
    assert len(compile_scene(d)["conditions"]) == 256
    d["positions"]["p7"] = {"label": "Extra"}
    d["joint_prior"] = complete_rows(d)
    with pytest.raises(ValueError, match="expansion"):
        compile_scene(d)
    d = coupled(alternatives(declaration()))
    for r in d["joint_prior"]:
        r["weight"] = 0
    with pytest.raises(ValueError, match="Positive prior mass"):
        compile_scene(d)
    d["joint_prior"][0]["weight"] = 1e308
    d["joint_prior"][1]["weight"] = 1e-308
    with pytest.raises(ValueError, match="underflows"):
        compile_scene(d)


def test_setup_requires_complete_new_joint_table_and_preserves_originals():
    d = coupled(alternatives(declaration()))
    scene = compile_scene(d)
    current = configuration.initial({"scene_sha256": configuration.digest(scene)})
    value = proposal(scene)
    value["declaration"]["position"] = {"label": "Explicit new placement"}
    with pytest.raises(ValueError, match="COMPLETE joint"):
        prepare(scene, None, current, value)
    value["declaration"]["joint_prior"] = d["joint_prior"]
    with pytest.raises(ValueError, match="EVERY complete"):
        prepare(scene, None, current, value)
    extended = copy.deepcopy(d)
    extended["positions"][value["descriptor"]["group"]] = value["declaration"][
        "position"
    ]
    value["declaration"]["joint_prior"] = complete_rows(extended)
    original = canonical([scene, value])
    revision, review = prepare(scene, None, current, value)
    assert len(revision["scene"]["conditions"]) == 16
    assert review["previous_joint_prior"] == d["joint_prior"]
    assert review["joint_prior"] == value["declaration"]["joint_prior"]
    assert revision["scene"]["site_profile"]["templates"] == d["templates"]
    assert canonical([scene, value]) == original


def test_joint_map_is_selected_even_when_combined_marginal_winners_differ():
    d = coupled(alternatives(declaration()))
    for r in d["joint_prior"]:
        r["weight"] = {
            ("compact", "front", "rear"): 45,
            ("extended", "rear", "front"): 35,
            ("extended", "front", "front"): 20,
        }.get((r["template"], r["sites"]["position-a"], r["sites"]["position-b"]), 0)
    model = PointSceneModel(compile_scene(d))
    result = model.interpretation(PosteriorReconciler(model).infer())
    assert result["template"]["choice"] == "compact"
    assert result["template"]["probabilities"]["extended"] == pytest.approx(0.55)
    assert result["positions"]["position-a"]["site"] == "front"
    assert result["positions"]["position-b"]["site"] == "rear"
    assert result["positions"]["position-b"]["probabilities"]["front"] == pytest.approx(
        0.55
    )
