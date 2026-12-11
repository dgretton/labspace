"""New artificial rigid-site scenes; no retained run or live noise calibration."""

import copy
import json
import subprocess
import sys

import numpy as np
import pytest

from reconcile import PosteriorReconciler
from reconcile.core import canonical
from reconcile_plugins.point_scene import PointSceneModel
from reconcile_plugins.site_scene import compile_scene, expand


def declaration(groups=("position-a", "position-b"), slots=None):
    slots = slots or [f"joint-{i}" for i in range(25)]
    template = {
        s: [i * 0.004, (i % 5) * 0.01, (i % 3) * 0.02] for i, s in enumerate(slots)
    }
    sites = {}
    for key, z in [("front", 0.0), ("rear", -0.384)]:
        t = np.eye(4)
        t[2, 3] = z
        sites[key] = {
            "label": key.title(),
            "transform": t.tolist(),
            "features": {s: f"{key}/{s}" for s in slots},
        }
    return {
        "format": "labspace-rigid-site-scene-v1",
        "id": "artificial-sites174",
        "template": template,
        "sites": sites,
        "positions": {
            g: {"label": f"Position {i + 1}", "site_priors": {"front": 1, "rear": 1}}
            for i, g in enumerate(groups)
        },
        "frame_hypotheses": {
            "upright": {
                "label": "Declared upright",
                "prior": 1,
                "frames": {
                    "sensor/frame": {
                        "rotation": np.eye(3).tolist(),
                        "translation_mean": [0, 0, 0],
                        "translation_covariance": np.eye(3).tolist(),
                        "reference": "original174",
                        "generation": 3,
                    }
                },
            }
        },
        "shared": {"common174": (np.eye(3) * 1e-5).tolist()},
    }


def records(d):
    result = []
    for index, group in enumerate(d["positions"]):
        for slot, point in d["template"].items():
            key = group + "/" + slot
            result.append(
                {
                    "id": key,
                    "sources": [key],
                    "entity": group,
                    "slot": slot,
                    "frame": "sensor/frame",
                    "reference": "original174",
                    "generation": 3,
                    "clock": "native174",
                    "time_ns": 100 - index,
                    "acquisition": "original174",
                    "point": (np.array(point) + [0, 0, index * 0.384]).tolist(),
                    "covariance": np.diag([1e-6, 2e-6, 3e-6]).tolist(),
                    "shared": {"common174": np.eye(3).tolist()},
                }
            )
    return result


def test_whole_position_revision_full_originals_and_order():
    d = declaration()
    scene = compile_scene(d)
    model = PointSceneModel(scene)
    rows = records(d)
    results = []
    for order in (rows, rows[::-1]):
        core = PosteriorReconciler(model)
        for i, row in enumerate(order):
            core.submit(row)
            if i == 24:
                first = model.interpretation(core.infer())
                assert first["bindings"]  # Ambiguity never prevents a working answer.
                if order is rows:
                    assert first["positions"]["position-a"]["site"] == "front"
        posterior = core.infer()
        result = model.interpretation(posterior)
        assert result["positions"]["position-a"]["site"] == "rear"
        assert result["positions"]["position-b"]["site"] == "front"
        assert len(posterior.used) == 50 and len(posterior.evidence) == 50
        results.append(posterior)
    assert results[0] == results[1]
    # Metadata contributes no extra likelihood term and changes no noise blocks.
    base, _ = expand(d)
    assert model.evaluate(rows) == PointSceneModel(base).evaluate(rows)
    # A whole-site condition cannot mix per-joint marginal winners into a new hand.
    for g, slots in result["bindings"].items():
        assert slots == d["sites"][result["positions"][g]["site"]]["features"]


def test_explicit_rotation_transform_prior_and_canonical_expansion():
    d = declaration()
    r = [[0, -1, 0], [1, 0, 0], [0, 0, 1]]
    t = np.eye(4)
    t[:3, :3] = r
    t[:3, 3] = [1, 2, 3]
    d["sites"]["front"]["transform"] = t.tolist()
    d["positions"]["position-a"]["site_priors"] = {"front": 3, "rear": 1}
    d["frame_hypotheses"]["tilted"] = copy.deepcopy(d["frame_hypotheses"]["upright"])
    d["frame_hypotheses"]["tilted"]["prior"] = 3
    d["frame_hypotheses"]["tilted"]["frames"]["sensor/frame"]["rotation"] = r
    model = PointSceneModel(compile_scene(d))
    core = PosteriorReconciler(model)
    prior = model.interpretation(core.infer())
    assert prior["positions"]["position-a"]["probabilities"]["front"] == pytest.approx(
        0.75
    )
    point = np.array(d["template"]["joint-7"])
    np.testing.assert_allclose(
        model.definition["features"]["front/joint-7"]["point"],
        np.array(r) @ point + [1, 2, 3],
    )
    permuted = json.loads(json.dumps(d, sort_keys=True))
    assert canonical(compile_scene(permuted)) == canonical(model.definition)
    d["template"]["joint-7"][0] += 1
    assert compile_scene(d) != model.definition


@pytest.mark.parametrize(
    "change",
    [
        lambda d: d["sites"]["front"]["transform"][0].__setitem__(0, -1),
        lambda d: d["sites"]["front"]["features"].pop("joint-0"),
        lambda d: d["sites"]["front"]["features"].update({"joint-0": "rear/joint-0"}),
        lambda d: d["positions"]["position-a"]["site_priors"].pop("rear"),
        lambda d: d["positions"]["position-a"]["site_priors"].update(front=0, rear=0),
        lambda d: d["positions"]["position-a"]["site_priors"].update(front=-1),
        lambda d: d["positions"].update(
            {
                f"extra-{i}": copy.deepcopy(d["positions"]["position-a"])
                for i in range(7)
            }
        ),
        lambda d: d["frame_hypotheses"]["upright"]["frames"]["sensor/frame"].pop(
            "reference"
        ),
        lambda d: d["positions"]["position-a"]["site_priors"].update(
            front=1e-300, rear=1e300
        ),
    ],
)
def test_malformed_or_excessive_profile_refuses_without_truncation(change):
    d = declaration()
    change(d)
    with pytest.raises((ValueError, TypeError)):
        compile_scene(d)


def test_embedded_declaration_must_reproduce_exact_expansion():
    scene = compile_scene(declaration())
    scene["conditions"][next(iter(scene["conditions"]))]["prior"] = 0.25 + 0.01
    with pytest.raises(ValueError, match="differ"):
        PointSceneModel(scene)


def test_complete_condition_limit_zero_prior_and_joint_underflow():
    d = declaration(tuple(f"position-{i}" for i in range(8)), ["point"])
    scene = compile_scene(d)
    assert len(scene["conditions"]) == 256
    # Same-site assignments remain alternatives; no implicit uniqueness constraint.
    assert any(
        len({next(iter(c["bindings"][g].values())) for g in d["positions"]}) == 1
        for c in scene["conditions"].values()
    )
    d["frame_hypotheses"]["second"] = copy.deepcopy(d["frame_hypotheses"]["upright"])
    with pytest.raises(ValueError, match="expansion"):
        compile_scene(d)
    d = declaration()
    d["positions"]["position-a"]["site_priors"]["front"] = 0
    scene = compile_scene(d)
    assert len(scene["conditions"]) == 4
    assert sum(c["prior"] == 0 for c in scene["conditions"].values()) == 2
    d = declaration(tuple(f"p{i}" for i in range(4)))
    for p in d["positions"].values():
        p["site_priors"] = {"front": 1e-100, "rear": 1}
    with pytest.raises(ValueError, match="underflows"):
        compile_scene(d)


def test_cli_creates_portable_scene_and_never_replaces_existing_output(tmp_path):
    source, output = tmp_path / "source.json", tmp_path / "scene.json"
    d = declaration()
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
    assert json.loads(output.read_bytes()) == compile_scene(d)
    before = output.read_bytes()
    assert subprocess.run(cmd, check=False, capture_output=True).returncode
    assert output.read_bytes() == before
