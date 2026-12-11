"""Original evidence -> conditional geometry -> HTTP, no physical XR or devices."""

import copy
import json
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from urllib.parse import urlencode
from urllib.request import urlopen

import numpy as np
import pytest
from nestbox.schema import correspondence as validation
from nestbox_substrate_reference import ContributionStore, TrustedLabAuthentication

from reconcile import PosteriorReconciler
from reconcile_plugins.point_scene import PointSceneModel
from reconcile_plugins.test_point_scene import point, scene
from scene_app.geometry import lab_geometry
from scene_app.runtime import SceneRuntime
from scene_app.server import Server
from scene_app.spatial import contexts, geometry_config, snapshot
from scene_app.test_runtime import configured, tick


def test_http_spatial_pages_keep_full_evidence_for_bird_inspection(
    tmp_path, monkeypatch
):
    from nestbox_substrate_reference.remote import RemoteResearchService

    from observation_ingest.test_delivery import authority
    from scene_app.test_runtime import request

    with authority(tmp_path / "new-pages.sqlite") as (_, endpoint):
        _, client, args, rows, clock = configured(
            RemoteResearchService(endpoint), tmp_path, monkeypatch, observation_limit=1
        )
        with SceneRuntime(client, **args) as runtime, Server(runtime) as server:
            for i in range(65):
                row = copy.deepcopy(rows[0])
                row.id = f"spatial176-{i:03}"
                for sample in row.samples:
                    sample.provenance.source_ids[:] = [
                        validation.sample_identity(row.id, sample.slot)
                    ]
                runtime.ingest(validation.observation(row))
                if i == 0:
                    assert tick(runtime, clock)["calculation"]["snapshot"]["solver"]
            tick(runtime, clock)
            code, raw = request(server, "/state")
            state = json.loads(raw)
            assert code == 200 and state["posterior"]["used_count"] == 260
            assert state["observations"]["pending"] > 0
            before = client.read_inputs()
            context = next(c for c in state["spatial"]["contexts"] if c["count"])
            pages = []
            for offset in (0, 256):
                query = urlencode(
                    {
                        "basis": state["posterior"]["basis_sha256"],
                        "context": context["key"],
                        "condition": state["posterior"]["best"],
                        "offset": offset,
                    }
                )
                code, raw = request(server, "/spatial?" + query)
                assert code == 200
                pages.append(json.loads(raw))
            assert [len(p["points"]) for p in pages] == [256, 4]
            assert pages[0]["frame_pose"] == pages[1]["frame_pose"]
            assert len({p["id"] for page in pages for p in page["points"]}) == 260
            assert client.read_inputs() == before
            (tmp_path / "actual-paged-http.json").write_text(
                json.dumps({"state": state, "pages": pages})
            )


def infer(d, rows):
    model = PointSceneModel(d)
    core = PosteriorReconciler(model, max_records=10000, max_bytes=64 * 1024 * 1024)
    for row in rows:
        core.submit(row)
    return model, core.infer()


@pytest.mark.parametrize("count", [1, 65, 257, 10000])
def test_conditional_translation_full_evidence_shared_floor_and_paging(count):
    d = scene(translation=1, shared=1)
    rows = [point(f"p{i:05}", 0.4, variance=0.01) for i in range(count)]
    model, posterior = infer(d, rows)
    pose = model.conditioned_frames(posterior, "a")["native/frame"]
    # common loading is x only; x translation and shared error are confounded.
    expected_mean = 0.4 / (2 + 0.01 / count)
    expected_variance = 1 - 1 / (2 + 0.01 / count)
    assert pose["translation_mean"][0] == pytest.approx(expected_mean, abs=1e-10)
    assert pose["translation_covariance"][0][0] == pytest.approx(
        expected_variance, abs=1e-10
    )
    key = contexts(model, posterior)[0]["key"]
    view = snapshot(model, posterior, context=key, condition="a")
    assert len(view["points"]) == min(count, 256) and view["total"] == count
    assert (
        view["frame_pose"] == pose
        or view["frame_pose"]["translation_mean"] == pose["translation_mean"]
    )
    assert view["points"][0]["point"] == rows[0]["point"]
    assert view["points"][0]["time_ns"] == str(rows[0]["time_ns"])
    if count > 256:
        page = snapshot(model, posterior, context=key, condition="a", offset=256)
        assert page["frame_pose"] == view["frame_pose"]
        assert not (
            {p["id"] for p in page["points"]} & {p["id"] for p in view["points"]}
        )


def test_zero_latents_prior_empty_and_new_reference_no_identity():
    d = scene(translation=0, shared=0)
    model, prior = infer(d, [])
    key = contexts(model, prior)[0]["key"]
    empty = snapshot(model, prior, context=key, condition="a")
    assert empty["frame_pose"]["basis"] == "prior" and not empty["points"]
    known = point("known", 0.2)
    unknown = point("unknown", 3)
    unknown["reference"] = "different-reference"
    model, post = infer(d, [known, unknown])
    frames = contexts(model, post)
    new = next(f for f in frames if f["reference"] == "different-reference")
    view = snapshot(model, post, context=new["key"], condition="a")
    assert view["frame_pose"] is None and not view["features"]
    assert (
        view["points"][0]["point"] == unknown["point"]
        and view["points"][0]["predicted"] is None
    )
    old = next(f for f in frames if f["reference"] == "original-reference")
    assert snapshot(model, post, context=old["key"], condition="a")["frame_pose"][
        "translation_mean"
    ] == [0, 0, 0]


def test_dense_high_latent_frame_moments_match_independent_covariance():
    d = scene(translation=0.3, shared=0)
    d["shared"] = {f"s{i}": (np.eye(32) * 0.02).tolist() for i in range(5)}
    rows = [point("one", 0.4, variance=0.01), point("two", 0.5, variance=0.02)]
    rng = np.random.default_rng(172)
    for row in rows:
        row["shared"] = {k: rng.normal(size=(3, 32)).tolist() for k in d["shared"]}
    model, post = infer(d, rows)
    pose = model.conditioned_frames(post, "a")["native/frame"]
    cov = np.diag(np.repeat([0.01, 0.02], 3))
    load = np.vstack([np.eye(3), np.eye(3)])
    cov += load @ (0.3 * np.eye(3)) @ load.T
    for k in d["shared"]:
        loading = np.vstack([r["shared"][k] for r in rows])
        cov += loading @ np.array(d["shared"][k]) @ loading.T
    delta = np.concatenate([r["point"] for r in rows])
    cross = load * 0.3
    np.testing.assert_allclose(
        pose["translation_mean"], cross.T @ np.linalg.solve(cov, delta), atol=1e-12
    )
    np.testing.assert_allclose(
        pose["translation_covariance"],
        0.3 * np.eye(3) - cross.T @ np.linalg.solve(cov, cross),
        atol=1e-12,
    )


def test_geometry_exact_bindings_and_existing_lab_resources(tmp_path, monkeypatch):
    with closing(
        ContributionStore(
            tmp_path / "new.sqlite", authenticator=TrustedLabAuthentication()
        )
    ) as store:
        _, client, args, rows, clock = configured(store, tmp_path, monkeypatch)
        g = lab_geometry(args["scene"], args["definition"], np.eye(4).tolist())
        assert "23/4" in g["objects"][1]["label"]
        assert g["frame"] == json.loads(args["definition"])["gauge"]
        moved = np.eye(4)
        moved[:3, 3] = [1, 2, 3]
        shifted = lab_geometry(args["scene"], args["definition"], moved)
        for a, b in zip(g["objects"], shifted["objects"], strict=True):
            np.testing.assert_allclose(
                np.array(b["segments"]) - np.array(a["segments"]),
                np.broadcast_to([1, 2, 3], np.array(a["segments"]).shape),
                atol=1e-12,
            )
        for change in [
            dict(g, frame="other"),
            dict(g, scene_sha256="0" * 64),
            dict(g, definition_sha256="0" * 64),
        ]:
            with pytest.raises(ValueError):
                geometry_config(change, args["scene"], args["definition"])
        reflect = np.eye(4)
        reflect[0, 0] = -1
        with pytest.raises(ValueError):
            lab_geometry(args["scene"], args["definition"], reflect)
        with SceneRuntime(client, **args, geometry=g) as runtime:
            prior = tick(runtime, clock)
            assert prior["spatial"]["state"] == "available"
            runtime.ingest(validation.observation(rows[0]))
            first = tick(runtime, clock)
            f = next(f for f in first["spatial"]["contexts"] if f["count"])
            before = client.read_inputs()
            view = runtime.spatial(
                basis=first["posterior"]["basis_sha256"],
                context=f["key"],
                condition="a",
            )
            assert len(view["objects"]) == 2 and view["points"][0]["sources"]
            assert client.read_inputs() == before
            runtime.ingest(validation.observation(rows[1]))
            revised = tick(runtime, clock)
            with pytest.raises(ValueError):
                runtime.spatial(
                    basis=first["posterior"]["basis_sha256"],
                    context=f["key"],
                    condition="a",
                )
            second = runtime.spatial(
                basis=revised["posterior"]["basis_sha256"],
                context=f["key"],
                condition="b",
            )
            assert second["best"] == "b" and second["points"][0]["feature"].startswith(
                "feature/b"
            )
            assert first["posterior"]["best"] == "a"
            (tmp_path / "spatial-states.json").write_text(
                json.dumps(
                    {
                        "first": first,
                        "revised": revised,
                        "view": second,
                        "first_view": view,
                    }
                )
            )
            clock[0] += 10
            with pytest.raises(ValueError):
                runtime.spatial(
                    basis=revised["posterior"]["basis_sha256"],
                    context=f["key"],
                    condition="b",
                )
        with SceneRuntime(client, **args, geometry=g) as runtime:
            restored = tick(runtime, clock)
            same = runtime.spatial(
                basis=restored["posterior"]["basis_sha256"],
                context=f["key"],
                condition="b",
            )
            assert same == second


def test_real_http_spatial_basis_and_no_writes(tmp_path, monkeypatch):
    with closing(
        ContributionStore(
            tmp_path / "new.sqlite", authenticator=TrustedLabAuthentication()
        )
    ) as store:
        _, client, args, rows, clock = configured(store, tmp_path, monkeypatch)
        with SceneRuntime(client, **args) as runtime, Server(runtime) as server:
            runtime.ingest(validation.observation(rows[0]))
            status = tick(runtime, clock)
            key = next(c["key"] for c in status["spatial"]["contexts"] if c["count"])
            before = client.read_inputs()
            query = {
                "basis": status["posterior"]["basis_sha256"],
                "context": key,
                "condition": "a",
                "offset": 0,
            }

            def get():
                with urlopen(
                    server.address + "/spatial?" + urlencode(query), timeout=3
                ) as response:
                    return json.load(response)

            with ThreadPoolExecutor(max_workers=1) as pool:
                future = pool.submit(get)
                server.handle_request()
                reply = future.result(timeout=4)
            assert reply["points"] and client.read_inputs() == before
            (tmp_path / "actual-spatial-http.json").write_text(json.dumps(reply))
            runtime._refuse(PermissionError("explicit test refusal"))
            assert runtime.status()["spatial"] is None
            with pytest.raises(ValueError):
                runtime.spatial(**{k: v for k, v in query.items() if k != "offset"})


def test_two_frames_share_error_but_unobserved_frame_keeps_prior():
    d = scene(translation=1, shared=1)
    for condition in d["conditions"].values():
        original = condition["frames"]["native/frame"]
        condition["frames"]["second"] = {
            **copy.deepcopy(original),
            "reference": "second-ref",
        }
        condition["frames"]["unobserved"] = copy.deepcopy(original)
    a, b = point("a", 0.4, variance=0.01), point("b", 0.8, variance=0.02)
    b.update(frame="second", reference="second-ref")
    model, posterior = infer(d, [a, b])
    moments = model.conditioned_frames(posterior, "a")
    covariance = np.array([[2.01, 1], [1, 2.02]])
    mean = np.linalg.solve(covariance, [0.4, 0.8])
    variances = np.diag(np.eye(2) - np.linalg.inv(covariance))
    for i, frame in enumerate(["native/frame", "second"]):
        assert moments[frame]["translation_mean"][0] == pytest.approx(mean[i])
        assert moments[frame]["translation_covariance"][0][0] == pytest.approx(
            variances[i]
        )
    assert moments["unobserved"]["basis"] == "prior"
    assert moments["unobserved"]["translation_covariance"] == np.eye(3).tolist()
    reverse, reordered = infer(d, [b, a])
    assert reverse.conditioned_frames(reordered, "a") == moments


def test_spatial_read_aging_during_projection_withholds_reply(tmp_path, monkeypatch):
    import scene_app.runtime as module

    with closing(
        ContributionStore(
            tmp_path / "new.sqlite", authenticator=TrustedLabAuthentication()
        )
    ) as store:
        _, client, args, rows, clock = configured(store, tmp_path, monkeypatch)
        with SceneRuntime(client, **args) as runtime:
            runtime.ingest(validation.observation(rows[0]))
            state = tick(runtime, clock)
            original = module.snapshot

            def slow(*a, **kw):
                result = original(*a, **kw)
                clock[0] += 10
                return result

            monkeypatch.setattr(module, "snapshot", slow)
            with pytest.raises(ValueError, match="aged"):
                runtime.spatial(
                    basis=state["posterior"]["basis_sha256"],
                    context=state["spatial"]["contexts"][0]["key"],
                    condition="a",
                )
            assert runtime.status()["spatial"] is None
