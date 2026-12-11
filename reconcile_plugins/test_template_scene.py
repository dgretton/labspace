"""Explicit finite shared templates; entirely artificial geometry and uncertainty."""

import copy
import json
import subprocess
import sys
from dataclasses import replace

import numpy as np
import pytest

from reconcile import PosteriorReconciler
from reconcile.core import canonical
from reconcile_plugins.point_scene import PointSceneModel
from reconcile_plugins.site_scene import TEMPLATE_FORMAT, compile_scene, expand
from reconcile_plugins.test_site_scene import declaration, records
from scene_app import configuration
from scene_app.capture_setup import prepare
from scene_app.test_capture_setup import proposal


def alternatives(d):
    d = copy.deepcopy(d)
    points = d.pop("template")
    features = {s: v.pop("features") for s, v in d["sites"].items()}
    d["format"] = TEMPLATE_FORMAT
    d["templates"] = {}
    for name in ("compact", "extended"):
        geometry = copy.deepcopy(points)
        if name == "extended":
            for i, p in enumerate(geometry.values()):
                p[0] += 0.008 * (i % 3)  # Deliberate nonrigid synthetic alternative.
        d["templates"][name] = {
            "label": name.title() + " synthetic template",
            "prior": 1,
            "points": geometry,
            "features": {
                s: {slot: name + "/" + f for slot, f in v.items()}
                for s, v in features.items()
            },
        }
    return d


def test_joint_template_revision_matches_original_point_model_and_reversed_arrival():
    original = declaration()
    d = alternatives(original)
    scene = compile_scene(d)
    expanded, catalogue = expand(d)
    assert len(expanded["conditions"]) == 8
    assert sum(c["prior"] for c in expanded["conditions"].values()) == 1
    rows = records(original)
    for i, row in enumerate(rows):
        if i < 25:
            row["covariance"] = (np.eye(3) * 1e-4).tolist()
        else:
            p = d["templates"]["extended"]["points"][row["slot"]]
            row["point"] = (np.array(p) + [0, 0, 0.384]).tolist()
    results = []
    for order in (rows, rows[::-1]):
        model = PointSceneModel(scene)
        core = PosteriorReconciler(model)
        for i, row in enumerate(order):
            core.submit(row)
            if i == 24:
                early = model.interpretation(core.infer())
                assert early["bindings"]
                if order is rows:
                    assert early["template"]["choice"] == "compact"
                    assert early["positions"]["position-a"]["site"] == "front"
        posterior = core.infer()
        interpretation = model.interpretation(posterior)
        assert interpretation["template"]["choice"] == "extended"
        assert interpretation["positions"]["position-a"]["site"] == "rear"
        assert interpretation["positions"]["position-b"]["site"] == "front"
        assert set(interpretation["template"]["probabilities"]) == set(d["templates"])
        # Marginals are sums of complete conditions; one template shared by all groups.
        for key, c in scene["conditions"].items():
            t = catalogue[key]["template"]
            assert all(
                f.startswith(t + "/")
                for slots in c["bindings"].values()
                for f in slots.values()
            )
        plain = PosteriorReconciler(PointSceneModel(expanded))
        for row in order:
            plain.submit(row)
        assert plain.infer().probabilities == posterior.probabilities
        results.append(posterior)
    assert results[0] == results[1]
    assert compile_scene(json.loads(canonical(d))) == scene
    # Caller declarations and original labels/coordinates are not mutated.
    assert original == declaration()


def test_priors_geometry_limits_and_complete_zero_mass_alternatives():
    d = alternatives(declaration(tuple(f"p{i}" for i in range(7)), ["joint"]))
    scene = compile_scene(d)
    assert len(scene["conditions"]) == 256
    assert any(
        len({s["joint"] for s in c["bindings"].values()}) == 1
        for c in scene["conditions"].values()
    )
    d["positions"]["p7"] = copy.deepcopy(d["positions"]["p0"])
    with pytest.raises(ValueError, match="expansion"):
        compile_scene(d)
    d = alternatives(declaration())
    d["templates"]["compact"]["prior"] = 0
    scene, catalogue = expand(d)
    assert len(scene["conditions"]) == 8
    assert all(
        c["prior"] == 0
        for k, c in scene["conditions"].items()
        if catalogue[k]["template"] == "compact"
    )
    d["templates"]["compact"]["prior"] = 3
    _, catalogue = expand(d)
    scene = compile_scene(d)
    assert (
        sum(
            c["prior"]
            for k, c in scene["conditions"].items()
            if catalogue[k]["template"] == "compact"
        )
        == 0.75
    )
    d["sites"]["front"]["transform"] = [
        [0, -1, 0, 1],
        [1, 0, 0, 2],
        [0, 0, 1, 3],
        [0, 0, 0, 1],
    ]
    scene = compile_scene(d)
    p = d["templates"]["extended"]["points"]["joint-1"]
    np.testing.assert_allclose(
        scene["features"]["extended/front/joint-1"]["point"],
        [-p[1] + 1, p[0] + 2, p[2] + 3],
    )
    d["templates"]["compact"]["prior"] = 1e-200
    for p in d["positions"].values():
        p["site_priors"]["front"] = 1e-100
    with pytest.raises(ValueError, match="underflows"):
        compile_scene(d)


@pytest.mark.parametrize(
    "change",
    [
        lambda d: d["templates"]["extended"]["points"].pop("joint-0"),
        lambda d: d["templates"]["extended"]["features"].pop("front"),
        lambda d: d["templates"]["extended"]["features"].update(
            front=d["templates"]["compact"]["features"]["front"]
        ),
        lambda d: d["templates"]["extended"].update(prior=-1),
        lambda d: d["templates"]["extended"]["points"].update(
            {"joint-0": [float("inf"), 0, 0]}
        ),
        lambda d: d["sites"]["front"]["transform"][0].__setitem__(0, -1),
        lambda d: d["templates"]["compact"].pop("prior"),
    ],
)
def test_invalid_alternatives_refuse(change):
    d = alternatives(declaration())
    change(d)
    with pytest.raises((ValueError, TypeError)):
        compile_scene(d)


def test_capture_setup_full_revision_and_cli_keep_template_choices(tmp_path):
    d = alternatives(declaration())
    scene = compile_scene(d)
    current = configuration.initial({"scene_sha256": configuration.digest(scene)})
    revision, _ = prepare(scene, None, current, proposal(scene))
    assert revision["scene"]["site_profile"]["templates"] == d["templates"]
    assert len(revision["scene"]["conditions"]) == 16
    altered = copy.deepcopy(scene)
    altered["site_profile"]["templates"]["compact"]["prior"] = 2
    with pytest.raises(ValueError, match="differ"):
        PointSceneModel(altered)
    source, output = tmp_path / "declaration.json", tmp_path / "scene.json"
    source.write_bytes(canonical(d))
    cmd = [
        sys.executable,
        "-m",
        "scene_app.sites",
        "--declaration",
        str(source),
        "--output",
        str(output),
    ]
    subprocess.run(cmd, check=True, capture_output=True)
    assert json.loads(output.read_bytes()) == scene
    assert subprocess.run(cmd, capture_output=True, check=False).returncode
    assert json.loads(output.read_bytes()) == scene


def test_template_marginal_winner_does_not_override_complete_joint_map():
    scene = compile_scene(alternatives(declaration()))
    model = PointSceneModel(scene)
    p = PosteriorReconciler(model).infer()
    _, catalogue = expand(scene["site_profile"])
    compact = sorted(k for k, c in catalogue.items() if c["template"] == "compact")
    extended = sorted(k for k, c in catalogue.items() if c["template"] == "extended")
    probabilities = tuple(
        sorted(
            [
                (compact[0], 0.3),
                *[(k, 0.0) for k in compact[1:]],
                *[(k, 0.175) for k in extended],
            ]
        )
    )
    p = replace(p, probabilities=probabilities, best=compact[0])
    result = model.interpretation(p)
    assert result["template"]["choice"] == "compact"
    assert result["template"]["probabilities"]["extended"] == 0.7
    assert result["bindings"] == scene["conditions"][compact[0]]["bindings"]


def test_total_feature_budget_counts_every_template_and_site():
    d = alternatives(declaration(["position"], [f"p{i}" for i in range(128)]))
    for name in ("extra-a", "extra-b"):
        d["sites"][name] = copy.deepcopy(d["sites"]["front"])
    d["positions"]["position"]["site_priors"] = dict.fromkeys(d["sites"], 1)
    for name, t in d["templates"].items():
        t["features"] = {
            s: {slot: f"{name}/{s}/{slot}" for slot in t["points"]} for s in d["sites"]
        }
    assert len(compile_scene(d)["features"]) == 1024
    third = copy.deepcopy(d["templates"]["compact"])
    third["features"] = {
        s: {slot: f"third/{s}/{slot}" for slot in third["points"]} for s in d["sites"]
    }
    d["templates"]["third"] = third
    with pytest.raises(ValueError, match="feature bounds"):
        compile_scene(d)
