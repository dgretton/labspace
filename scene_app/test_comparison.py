"""Conditional reference comparison; original evidence and actual HTTP stay intact."""

import copy
import json
from urllib.parse import urlencode

import numpy as np
import pytest
from nestbox.geometry import SE3
from nestbox.schema import correspondence as validation
from nestbox.schema import model_pb2 as pb
from nestbox.solver.spatial import SpatialGraph
from nestbox_substrate_reference.remote import RemoteResearchService

from observation_ingest.test_delivery import authority
from reconcile_plugins.test_point_scene import point, scene
from scene_app.runtime import SceneRuntime
from scene_app.server import Server
from scene_app.spatial import contexts, snapshot
from scene_app.test_runtime import configured, request, tick
from scene_app.test_spatial import infer


@pytest.mark.parametrize("dense", [False, True])
def test_pair_matches_independent_dense_joint_oracle(dense):
    d = scene(translation=0.3, shared=0)
    rng = np.random.default_rng(178)
    d["shared"] = {
        f"s{i}": (np.eye(32) * 0.02).tolist() for i in range(5 if dense else 1)
    }
    rotation = np.array([[0, -1, 0], [1, 0, 0], [0, 0, 1]])
    source_rotation = np.array([[0, 0, 1], [0, 1, 0], [-1, 0, 0]])
    prior = np.diag([0.4, 0.5, 0.6])
    for c in d["conditions"].values():
        c["frames"]["native/frame"]["rotation"] = source_rotation.tolist()
        c["frames"]["second"] = {
            **copy.deepcopy(c["frames"]["native/frame"]),
            "reference": "second-ref",
            "rotation": rotation.tolist(),
            "translation_covariance": prior.tolist(),
            "translation_mean": [0.1, -0.2, 0.3],
        }
    rows = [point("first", 0.4, variance=0.01), point("second", 0.8, variance=0.02)]
    rows[1].update(frame="second", reference="second-ref")
    for row in rows:
        row["shared"] = {k: rng.normal(size=(3, 32)).tolist() for k in d["shared"]}
    model, post = infer(d, rows)
    frames, relative = model.conditioned_pair(post, "a", "native/frame", "second")
    P = np.zeros((6, 6))
    P[:3, :3] = np.eye(3) * 0.3
    P[3:, 3:] = prior
    V = P + np.diag(np.repeat([0.01, 0.02], 3))
    for k, cov in d["shared"].items():
        L = np.vstack([r["shared"][k] for r in rows])
        V += L @ cov @ L.T
    delta = np.concatenate([r["point"] for r in rows]) - np.array(
        [0, 0, 0, 0.1, -0.2, 0.3]
    )
    mean = np.array([0, 0, 0, 0.1, -0.2, 0.3]) + P @ np.linalg.solve(V, delta)
    posterior = P - P @ np.linalg.solve(V, P)
    J = np.hstack([-rotation @ source_rotation.T, np.eye(3)])
    np.testing.assert_allclose(relative["translation_mean"], J @ mean, atol=1e-12)
    np.testing.assert_allclose(
        relative["translation_covariance"], J @ posterior @ J.T, atol=1e-12
    )
    np.testing.assert_allclose(
        relative["source_target_covariance"], posterior[:3, 3:], atol=1e-12
    )
    assert frames == model.conditioned_frames(post, "a")
    reverse, again = infer(d, rows[::-1])
    assert reverse.conditioned_pair(again, "a", "native/frame", "second") == (
        frames,
        relative,
    )


def test_common_error_cancels_and_same_reference_is_exact_identity():
    d = scene(translation=1, shared=1)
    for c in d["conditions"].values():
        c["frames"]["second"] = {
            **copy.deepcopy(c["frames"]["native/frame"]),
            "reference": "second-ref",
        }
    a, b = point("a", 0.4, variance=0.01), point("b", 0.8, variance=0.01)
    b.update(frame="second", reference="second-ref")
    model, post = infer(d, [a, b])
    frames, relative = model.conditioned_pair(post, "a", "native/frame", "second")
    assert relative["translation_covariance"][0][0] == pytest.approx(2 * 0.01 / 1.01)
    naive = sum(f["translation_covariance"][0][0] for f in frames.values())
    assert relative["translation_covariance"][0][0] < naive / 10
    _, identity = model.conditioned_pair(post, "a", "native/frame", "native/frame")
    assert identity["rotation"] == np.eye(3).tolist()
    assert identity["translation_mean"] == [0, 0, 0]
    assert identity["translation_covariance"] == np.zeros((3, 3)).tolist()
    model, prior = infer(d, [a])
    _, relationship = model.conditioned_pair(prior, "a", "native/frame", "second")
    assert relationship["target_basis"] == "prior"
    assert relationship["source_target_covariance"] == np.zeros((3, 3)).tolist()
    fixed = copy.deepcopy(d)
    fixed["shared"] = {"common": [[0]]}
    for c in fixed["conditions"].values():
        for frame in c["frames"].values():
            frame["translation_covariance"] = np.zeros((3, 3)).tolist()
    fixed_model, fixed_post = infer(fixed, [a, b])
    _, fixed_pair = fixed_model.conditioned_pair(
        fixed_post, "a", "native/frame", "second"
    )
    assert fixed_pair["translation_covariance"] == np.zeros((3, 3)).tolist()
    model, empty = infer(d, [])
    _, relationship = model.conditioned_pair(empty, "a", "native/frame", "second")
    assert relationship["source_basis"] == relationship["target_basis"] == "prior"
    assert relationship["translation_covariance"] == (2 * np.eye(3)).tolist()


def test_pages_use_full_pair_covariance_and_unknown_reference_refuses():
    d = scene(translation=0.3, shared=1)
    for c in d["conditions"].values():
        c["frames"]["second"] = {
            **copy.deepcopy(c["frames"]["native/frame"]),
            "reference": "second-ref",
        }
    rows = [point(f"p{i:03}", 0.4, variance=0.01) for i in range(260)]
    second = point("target", 0.8, variance=0.02)
    second.update(frame="second", reference="second-ref")
    unknown = point("unknown", 5)
    unknown["reference"] = "unknown"
    model, post = infer(d, [*rows, second, unknown])
    refs = {c["reference"]: c["key"] for c in contexts(model, post)}
    views = [
        snapshot(
            model,
            post,
            context=refs["original-reference"],
            target=refs["second-ref"],
            condition="a",
            offset=i,
        )
        for i in (0, 256)
    ]
    assert [len(v["points"]) for v in views] == [256, 4]
    assert views[0]["projection"] == views[1]["projection"]
    assert views[0]["points"][0]["point"] == rows[0]["point"]
    with pytest.raises(ValueError, match="exact declared"):
        snapshot(
            model,
            post,
            context=refs["unknown"],
            target=refs["second-ref"],
            condition="a",
        )
    with pytest.raises(ValueError, match="exact declared"):
        snapshot(
            model,
            post,
            context=refs["original-reference"],
            target=refs["unknown"],
            condition="a",
        )
    assert (
        snapshot(model, post, context=refs["unknown"], condition="a")["points"][0][
            "point"
        ]
        == unknown["point"]
    )


def comparison_material(args, rows):
    graph = SpatialGraph.from_definition(args["definition"])
    graph.add_frame(
        pb.Frame(
            id="second/frame",
            owner="owner",
            motion=pb.Frame.STATIC,
            visibility=pb.ENVIRONMENT,
        ),
        SE3(),
    )
    args["definition"] = graph.definition_bytes()
    graph.seal_private_history()
    for c in args["scene"]["conditions"].values():
        c["frames"]["second/frame"] = {
            **copy.deepcopy(c["frames"]["sensor/frame"]),
            "reference": "second-reference178",
            "rotation": [[0, -1, 0], [1, 0, 0], [0, 0, 1]],
            "translation_mean": [0.3, 0.4, 0.5],
        }
    second = copy.deepcopy(rows[1])
    second.id = "second-original178"
    second.native_frame = "second/frame"
    second.reference = "second-reference178"
    R = np.array([[0, -1, 0], [1, 0, 0], [0, 0, 1]])
    for sample in second.samples:
        sample.value[:] = R @ sample.value + [0.3, 0.4, 0.5]
        sample.provenance.source_ids[:] = [
            validation.sample_identity(second.id, sample.slot)
        ]
    return [*rows, second]


def test_actual_http_comparison_revises_without_writes_and_reconstructs(
    tmp_path, monkeypatch
):
    saved, final = {}, []
    for n, order in enumerate([(0, 1, 2), (2, 1, 0)]):
        root = tmp_path / str(n)
        root.mkdir()
        with authority(root / "new.sqlite") as (_, endpoint):
            owner, client, args, rows, clock = configured(
                RemoteResearchService(endpoint), root, monkeypatch, proposal_limit=1
            )
            rows = comparison_material(args, rows)
            with SceneRuntime(client, **args) as runtime, Server(runtime) as server:

                def get(
                    state,
                    condition,
                    target=True,
                    target_offset=None,
                    source="sensor/frame",
                ):
                    refs = {c["frame"]: c["key"] for c in state["spatial"]["contexts"]}
                    query = {
                        "basis": state["posterior"]["basis_sha256"],
                        "context": refs[source],
                        "condition": condition,
                        "offset": 0,
                    }
                    if target:
                        query["target"] = refs["second/frame"]
                    if target_offset is not None:
                        query["target_offset"] = target_offset
                    code, raw = request(server, "/spatial?" + urlencode(query))
                    assert code == 200, raw
                    return json.loads(raw)

                snapshots = []
                for i in order:
                    runtime.ingest(validation.observation(rows[i]))
                    state = tick(runtime, clock)
                    assert state["calculation"]["snapshot"]["solver"] is not None
                    if n == 0 and i == 0:
                        assert state["posterior"]["best"] == "a"
                        before = get(state, "a")
                        assert before["projection"]["target_basis"] == "prior"
                        empty_overlay = get(state, "a", target_offset=0)
                        assert empty_overlay["overlay"]["points"] == []
                        assert empty_overlay["overlay"]["total"] == 0
                    snapshots.append(state)
                for _ in range(3):
                    state = tick(runtime, clock)
                assert state["posterior"]["best"] == "b"
                refs = {c["frame"]: c["key"] for c in state["spatial"]["contexts"]}
                for invalid in ("", "unbound", refs["second/frame"] + "-wrong"):
                    code, _ = request(
                        server,
                        "/spatial?"
                        + urlencode(
                            {
                                "basis": state["posterior"]["basis_sha256"],
                                "context": refs["sensor/frame"],
                                "condition": "b",
                                "offset": 0,
                                "target": invalid,
                            }
                        ),
                    )
                    assert code == 409
                exact = client.read_inputs()
                status = runtime.status()
                views = [
                    get(state, c, target)
                    for c in ("a", "b")
                    for target in (False, True)
                ]
                overlays = [get(state, c, target_offset=0) for c in ("a", "b")]
                target_original = get(state, "b", False, source="second/frame")
                assert overlays[-1]["overlay"]["points"] == target_original["points"]
                for view, overlay in zip(views[1::2], overlays, strict=True):
                    assert overlay["points"] == view["points"]
                    assert overlay["projection"] == view["projection"]
                    assert overlay["features"] == view["features"]
                for extra in (
                    {"target_offset": 0},
                    {"target": refs["second/frame"], "target_offset": -1},
                    {"target": refs["second/frame"], "target_offset": 4},
                    {"target": refs["sensor/frame"], "target_offset": 0},
                ):
                    code, _ = request(
                        server,
                        "/spatial?"
                        + urlencode(
                            {
                                "basis": state["posterior"]["basis_sha256"],
                                "context": refs["sensor/frame"],
                                "condition": "b",
                                "offset": 0,
                                **extra,
                            }
                        ),
                    )
                    assert code == 409
                assert runtime.status() == status and client.read_inputs() == exact
                projected = views[-1]
                assert projected["points"] == views[-2]["points"]
                assert (
                    projected["projection"]["source_basis"]
                    == projected["projection"]["target_basis"]
                    == "conditioned"
                )
                final.append(
                    (
                        state["posterior"],
                        projected["projection"],
                        overlays[-1]["overlay"],
                    )
                )
                if n == 0:
                    assert (
                        len(exact.claims)
                        > state["inputs"]["snapshot"]["selection"]["selected_count"]
                    )
                    saved = {
                        "state": state,
                        "spatial": views,
                        "overlays": overlays,
                        "empty_overlay": empty_overlay,
                        "first": snapshots[0],
                        "prior": before,
                    }
                    owner.set_log_grant(
                        client.scope,
                        "observations",
                        client.origin,
                        "read",
                        allowed=False,
                    )
                    clock[0] += 2
                    denied = runtime.step()
                    assert denied["state"] == "refused" and denied["spatial"] is None
                    with pytest.raises(ValueError):
                        runtime.spatial(
                            basis=state["posterior"]["basis_sha256"],
                            context=projected["context"]["key"],
                            target=projected["projection"]["target"]["key"],
                            condition="b",
                        )
                    owner.set_log_grant(
                        client.scope,
                        "observations",
                        client.origin,
                        "read",
                        allowed=True,
                    )
                    runtime.resume()
                    state = tick(runtime, clock)
                    assert (
                        get(state, "b", target_offset=0)["overlay"]
                        == overlays[-1]["overlay"]
                    )
            with SceneRuntime(client, **args) as reopened:
                restored = tick(reopened, clock)
                assert (
                    restored["posterior"]["basis_sha256"]
                    == state["posterior"]["basis_sha256"]
                )
                view = reopened.spatial(
                    basis=restored["posterior"]["basis_sha256"],
                    context=projected["context"]["key"],
                    target=projected["projection"]["target"]["key"],
                    condition="b",
                    target_offset=0,
                )
                assert view["overlay"] == overlays[-1]["overlay"]
                assert view["projection"] == projected["projection"]
    assert final[0][0]["basis_sha256"] == final[1][0]["basis_sha256"]
    assert final[0][0]["probabilities"] == final[1][0]["probabilities"]
    assert final[0][1:] == final[1][1:]
    (tmp_path / "actual-comparison-http.json").write_text(json.dumps(saved))


def test_overlay_pages_preserve_both_originals_and_full_joint_conditioning():
    d = scene(translation=0.3, shared=1)
    rotation = np.array([[0, -1, 0], [1, 0, 0], [0, 0, 1]])
    for c in d["conditions"].values():
        c["frames"]["second"] = {
            **copy.deepcopy(c["frames"]["native/frame"]),
            "reference": "second-ref",
            "rotation": rotation.tolist(),
        }
    rows = []
    for ref in range(2):
        for i in range(260):
            row = point(f"{ref}-{i:03}", 0.4 + 0.1 * ref, variance=0.01)
            row["time_ns"] = 9223372036854770000 + i
            if ref:
                row.update(frame="second", reference="second-ref", clock="other-clock")
            rows.append(row)
    model, post = infer(d, rows)
    original_evidence = post.evidence
    refs = {c["reference"]: c["key"] for c in contexts(model, post)}
    kwargs = {
        "context": refs["original-reference"],
        "target": refs["second-ref"],
        "condition": "a",
    }
    plain = snapshot(model, post, **kwargs)
    pages = [
        snapshot(model, post, **kwargs, offset=offset, target_offset=other)
        for offset, other in ((0, 0), (256, 0), (0, 256), (256, 256))
    ]
    assert [(len(p["points"]), len(p["overlay"]["points"])) for p in pages] == [
        (256, 256),
        (4, 256),
        (256, 4),
        (4, 4),
    ]
    assert all(p["projection"] == plain["projection"] for p in pages)
    assert all(p["features"] == plain["features"] for p in pages)
    for offset in (0, 256):
        target = snapshot(
            model, post, context=refs["second-ref"], condition="a", offset=offset
        )
        overlay = next(p["overlay"] for p in pages if p["overlay"]["offset"] == offset)
        assert overlay["points"] == target["points"]
    points = (
        pages[0]["points"]
        + pages[-1]["points"]
        + pages[0]["overlay"]["points"]
        + pages[-1]["overlay"]["points"]
    )
    assert len({p["id"] for p in points}) == 520
    originals = {r["id"]: r for r in rows}
    for p in points:
        original = originals[p["id"]]
        assert p["point"] == original["point"]
        assert p["clock"] == original["clock"]
        assert p["time_ns"] == str(original["time_ns"])
    assert post.evidence == original_evidence
    reverse, reverse_post = infer(d, rows[::-1])
    assert snapshot(reverse, reverse_post, **kwargs, target_offset=0) == pages[0]
    for bad in (-1, 260, 10001, True, 0.5):
        with pytest.raises(ValueError):
            snapshot(model, post, **kwargs, target_offset=bad)
    with pytest.raises(ValueError, match="distinct target"):
        snapshot(
            model,
            post,
            context=refs["original-reference"],
            condition="a",
            target_offset=0,
        )
    with pytest.raises(ValueError, match="distinct target"):
        snapshot(
            model,
            post,
            **{**kwargs, "target": refs["original-reference"]},
            target_offset=0,
        )


def test_actual_http_two_recording_pages_and_read_aging(tmp_path, monkeypatch):
    import scene_app.runtime as runtime_module

    with authority(tmp_path / "new-overlay.sqlite") as (_, endpoint):
        _, client, args, rows, clock = configured(
            RemoteResearchService(endpoint), tmp_path, monkeypatch, observation_limit=1
        )
        rows = comparison_material(args, rows)
        with SceneRuntime(client, **args) as runtime, Server(runtime) as server:
            for ref, original in enumerate((rows[0], rows[-1])):
                for i in range(65):
                    row = copy.deepcopy(original)
                    row.id = f"overlay181-{ref}-{i:03}"
                    for sample in row.samples:
                        sample.provenance.source_ids[:] = [
                            validation.sample_identity(row.id, sample.slot)
                        ]
                    runtime.ingest(validation.observation(row))
                    if ref == i == 0:
                        assert tick(runtime, clock)["calculation"]["snapshot"]["solver"]
            state = tick(runtime, clock)
            assert state["posterior"]["used_count"] == 520
            assert state["observations"]["pending"] > 0
            refs = {c["frame"]: c["key"] for c in state["spatial"]["contexts"]}
            query = {
                "basis": state["posterior"]["basis_sha256"],
                "context": refs["sensor/frame"],
                "condition": state["posterior"]["best"],
                "offset": 0,
                "target": refs["second/frame"],
            }
            before = client.read_inputs()
            views = []
            for target_offset in (None, 0, 256):
                q = (
                    query
                    if target_offset is None
                    else {**query, "target_offset": target_offset}
                )
                code, raw = request(server, "/spatial?" + urlencode(q))
                assert code == 200, raw
                views.append(json.loads(raw))
            assert [len(v["overlay"]["points"]) for v in views[1:]] == [256, 4]
            assert views[1]["overlay"]["next_offset"] == 256
            assert views[2]["overlay"]["next_offset"] is None
            assert all(v["projection"] == views[0]["projection"] for v in views)
            assert client.read_inputs() == before and runtime.status() == state
            (tmp_path / "actual-overlay-http.json").write_text(
                json.dumps({"state": state, "spatial": views})
            )
            original_snapshot = runtime_module.snapshot

            def age(*a, **kw):
                value = original_snapshot(*a, **kw)
                clock[0] += 6
                return value

            monkeypatch.setattr(runtime_module, "snapshot", age)
            code, raw = request(
                server, "/spatial?" + urlencode({**query, "target_offset": 0})
            )
            assert code == 409 and "aged during projection" in raw.decode()
