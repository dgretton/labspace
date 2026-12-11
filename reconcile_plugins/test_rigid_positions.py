"""Real retained fixture plus independent dense contrast likelihood oracle."""

import json
from copy import deepcopy
from pathlib import Path

import numpy as np
import pytest
from scipy.linalg import block_diag, null_space

from devtools.reconcile_positions import definition_for, run_fixture
from reconcile import Journal
from reconcile.posterior import PosteriorReconciler
from reconcile_plugins.rigid_positions import RigidPositionsModel

FIXTURE = Path(__file__).with_name("fixtures") / "mixed-nest-2120i.json"


def fixture():
    return json.loads(FIXTURE.read_bytes())


def test_actual_mixed_nest_early_progress_revised_claims_order_and_reconstruction(
    tmp_path,
):
    f = fixture()
    before = FIXTURE.read_bytes()
    d = definition_for(f)
    m = RigidPositionsModel(d)
    with Journal(tmp_path / "journal") as journal:
        r = PosteriorReconciler(m, journal=journal)
        r.submit(f["records"][0])
        first = r.infer()
        assert len(first.used) == 1 and first.best is not None
        # A single translated hand cannot identify its absolute nest.
        result = run_fixture(f)
        assert all(
            abs(p - 1 / 3) < 1e-12
            for p in result["prefixes"][0]["marginals"][f["records"][0]["id"]].values()
        )
        r.submit(f["records"][1])
        final = r.infer()
    expected = ["vantage-nest-17-front", "vantage-nest-17-rear"]
    assert [
        d["conditions"][final.best]["assignment"][record["id"]]
        for record in f["records"]
    ] == expected
    assert (
        result["prefixes"][-1]["marginals"][f["records"][1]["id"]][expected[1]] > 0.99
    )
    assert result["interpretations"][-1]["supersedes"].startswith("declared-")
    with Journal(tmp_path / "journal") as journal:
        assert PosteriorReconciler(m, journal=journal).infer() == final
    reverse = PosteriorReconciler(m)
    for record in reversed(f["records"]):
        reverse.submit(record)
        assert reverse.infer().best is not None
    assert reverse.infer() == final
    assert m.evaluate(f["records"]) == m.evaluate(list(reversed(f["records"])))
    assert FIXTURE.read_bytes() == before
    # Raw labels and a made-up downstream fit are never likelihood inputs.
    altered = deepcopy(f["records"])
    for record in altered:
        record["declared_label_audit"] = "different"
        record["nestbox_fit"] = {"arbitrary": True}
    assert m.evaluate(altered) == m.evaluate(f["records"])


def test_correlated_likelihood_matches_independent_dense_contrast_oracle():
    f = fixture()
    d = definition_for(f)
    m = RigidPositionsModel(d)
    records = f["records"]
    logs, _, _ = m.evaluate(records)
    records = sorted(records, key=lambda r: r["id"])
    n = 75 * len(records)
    shared = np.tile(m.shape, (len(records), 1))
    cov = block_diag(*([m.block] * len(records))) + shared @ shared.T
    a = np.tile(np.eye(3), (n // 3, 1))
    u = null_space(a.T)
    contrast_cov = u.T @ cov @ u
    sign, logdet = np.linalg.slogdet(contrast_cov)
    assert sign == 1
    observed = np.concatenate([r["points_m"] for r in records])
    keys = list(logs)[::31]
    differences = []
    for key in keys:
        c = d["conditions"][key]
        local = np.concatenate(
            [
                m.template + np.array(d["sites"][c["assignment"][r["id"]]])
                for r in records
            ]
        )
        residual = u.T @ (observed @ np.asarray(c["rotation"]) - local).ravel()
        oracle = -0.5 * (
            residual @ np.linalg.solve(contrast_cov, residual)
            + logdet
            + (n - 3) * np.log(2 * np.pi)
        )
        differences.append(logs[key] - oracle)
    np.testing.assert_allclose(
        differences, -0.5 * np.linalg.slogdet(a.T @ a)[1], rtol=0, atol=1e-8
    )


def test_reference_waits_sources_deduplicate_and_model_refusals():
    f = fixture()
    d = definition_for(f)
    m = RigidPositionsModel(d)
    r = PosteriorReconciler(m)
    r.submit(f["records"][0])
    assert not r.submit(f["records"][0])
    changed = deepcopy(f["records"][1])
    changed["reference"]["id"] = "unrelated"
    r.submit(changed)
    p = r.infer()
    assert len(p.used) == 1 and len(p.waiting) == 1 and p.best
    duplicate = deepcopy(f["records"][0])
    duplicate["id"] = "duplicate"
    with pytest.raises(ValueError, match="source"):
        r.submit(duplicate)
    for mutate in [
        lambda x: x.update(independent_covariance_scale=0),
        lambda x: x["conditions"][next(iter(x["conditions"]))].update(
            rotation=np.diag([-1, 1, 1]).tolist()
        ),
        lambda x: x["shared_view_covariance"][0].__setitem__(0, -1),
        lambda x: x.update(positions=["a"] * 4),
    ]:
        bad = deepcopy(d)
        mutate(bad)
        with pytest.raises(ValueError):
            RigidPositionsModel(bad)
    d["conditions"][next(iter(d["conditions"]))]["prior"] = 0
    assert m.definition != d  # owns a copy
