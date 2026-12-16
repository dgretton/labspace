"""New synthetic original-only reset recovery in the continuous application."""

import copy
import json
from contextlib import closing
from urllib.parse import urlencode, urlparse

import numpy as np
import pytest
from nestbox.correspondence import CorrespondenceClient
from nestbox.geometry import SE3
from nestbox.net.substrate import Capabilities, RecordContext
from nestbox.schema import correspondence as validation
from nestbox.schema import model_pb2 as pb
from nestbox.schema.reference_frames import FIELDS, context
from nestbox.schema.validation import matrix_message
from nestbox.solver.spatial import SpatialGraph
from nestbox_substrate_reference import ContributionStore, TrustedLabAuthentication
from nestbox_substrate_reference.channels import ReferenceChannels
from nestbox_substrate_reference.remote import RemoteResearchService

from observation_ingest.test_delivery import authority, setup
from reconcile.core import canonical
from reconcile_plugins.known_point_selection import KnownPointSelection
from reconcile_plugins.known_points import FORMAT, KnownPoints
from scene_app import configuration
from scene_app.known_spatial import contexts, snapshot
from scene_app.runtime import EMPTY, SceneRuntime
from scene_app.server import Server
from scene_app.test_definition_extension import extension
from scene_app.test_runtime import request, tick


def material(client, *, fixed=False, native=False, shared=False):
    frame = lambda name: pb.Frame(
        id=name, owner="owner", motion=pb.Frame.STATIC, visibility=pb.ENVIRONMENT
    )
    graph = SpatialGraph(
        client.scope,
        pb.Epoch(id="reset191", start_ns=1000, end_ns=9000),
        "synthetic191",
        frame("lab/world"),
    )
    poses = [
        SE3.exp([0.4, -0.3, 0.6, 0.3, -0.2, 0.7]),
        SE3.exp([-0.5, 0.7, -0.4, -0.3, 0.9, 0.2]),
        SE3.exp([0.7, 0.4, -0.2, 0.4, 0.3, -0.6]),
    ]
    for i in range(3):
        graph.add_frame(frame(f"recording/{i}"), SE3.exp([0.05, -0.05, 0.1, 0, 0, 0]))
    rng = np.random.default_rng(191)
    points = {
        "anchor": rng.normal(size=(4, 3)),
        "fiducial": rng.normal(size=(25, 3)) * 0.08 + [0.2, 0.4, 0.6],
    }
    bindings = {}
    for group, values in points.items():
        bindings[group] = {}
        for i, point in enumerate(values):
            name = f"feature/{group}{i}"
            bindings[group][f"p{i}"] = name
            graph.add_landmark(
                pb.Landmark(
                    id=name,
                    parent_frame=graph.gauge,
                    kind=pb.Landmark.POINT,
                    parameters=point,
                    visibility=pb.ENVIRONMENT,
                ),
                estimated=group == "fiducial" and not fixed,
            )
    rows = []
    # Separate original clocks are not compared. All contexts deliberately reuse
    # the same historical native frame name and reference/generation.
    for i, group, n in [
        (0, "anchor", 0),
        (0, "fiducial", 1),
        (1, "fiducial", 2),
        (0, "anchor", 3),
        (0, "fiducial", 4),
        (2, "fiducial", 5),
    ]:
        row = pb.Observation(
            id=f"reset191-{n}",
            origin=client.origin,
            group=group,
            native_frame="historical/reused",
            session=f"acquisition191-{i}",
            reference="reused-reference",
            reference_generation=0,
            clock=f"clock191-{i}",
            native_time_ns=2**60 + n,
        )
        if not native:
            row.acquired_ns = 2000 + n
            row.time_uncertainty_ns = 0
        rotation = poses[i].matrix()[:3, :3]
        for j, point in enumerate(points[group]):
            sample = row.samples.add(
                slot=f"p{j}",
                kind=pb.ObservationSample.POINT,
                value=rotation @ point + poses[i].matrix()[:3, 3],
                noise=pb.NoiseModel(covariance=matrix_message(np.eye(3) * 1e-5)),
                provenance=pb.Provenance(
                    source_ids=[validation.sample_identity(row.id, f"p{j}")],
                    model_id="synthetic191",
                    noise_model_complete=True,
                    origin=pb.Provenance.RAW_OBSERVATION,
                ),
            )
            if shared:
                sample.shared_noise.add(
                    id="common191",
                    covariance=matrix_message(np.eye(3) * 1e-4),
                    loading=matrix_message(rotation),
                )
        rows.append(row)
    graph.bind_reference_frames(
        [
            dict(zip(FIELDS, context(rows[n]), strict=True))
            | {"frame": f"recording/{i}"}
            for i, n in enumerate((0, 2, 5))
        ]
    )
    definition = graph.definition_bytes()
    graph.seal_private_history()
    return (
        {"format": FORMAT, "id": "synthetic-known191", "bindings": bindings},
        definition,
        rows,
        poses,
    )


def solve(policy, rows):
    return policy.prepare(
        EMPTY, local_observations=[validation.observation(row) for row in rows]
    )[0]


def view(model, solution, i, target=None, overlay=None):
    frames = {c["numerical_frame"]: c["key"] for c in contexts(solution)}
    return snapshot(
        model,
        solution,
        context=frames[f"recording/{i}"],
        condition="declared",
        target=None if target is None else frames[f"recording/{target}"],
        target_offset=overlay,
    )


def test_shared_geometry_early_progress_refinement_reverse_and_native_time(tmp_path):
    with closing(
        ContributionStore(
            tmp_path / "new.sqlite", authenticator=TrustedLabAuthentication()
        )
    ) as store:
        _, client = setup(store)
        scene, definition, rows, poses = material(client, native=True)
        model = KnownPoints(scene)
        policy = KnownPointSelection(
            model, definition, domain=client.scope, author=client.origin
        )
        isolated = solve(policy, [rows[2]])
        missing = view(model, isolated, 1)
        assert missing["frame_pose"] is None and missing["pose_status"]["nullity"] > 0
        early = solve(policy, rows[:3])
        value = view(model, early, 1)
        assert value["pose_status"]["nullity"] == 0 and len(value["points"]) == 25
        np.testing.assert_allclose(
            value["frame_pose"]["rotation"], poses[1].matrix()[:3, :3], atol=1e-7
        )
        np.testing.assert_allclose(
            value["frame_pose"]["translation_mean"], poses[1].matrix()[:3, 3], atol=1e-7
        )
        assert value["probability"] is None and early.probabilities == ()
        assert value["points"][0]["time_ns"] == str(2**60 + 2)
        later = solve(policy, rows)
        refined = view(model, later, 1)
        assert np.trace(refined["frame_pose"]["pose_covariance_left"]) < np.trace(
            value["frame_pose"]["pose_covariance_left"]
        )
        reverse = solve(policy, list(reversed(rows)))
        assert reverse.basis_sha256 == later.basis_sha256
        np.testing.assert_allclose(
            view(model, reverse, 1)["frame_pose"]["pose_covariance_left"],
            refined["frame_pose"]["pose_covariance_left"],
            atol=1e-10,
        )
        comparison = view(model, later, 0, 1, 0)
        assert comparison["overlay"]["points"][0]["point"] == list(
            rows[2].samples[0].value
        )
        assert comparison["points"][0]["point"] == list(rows[0].samples[0].value)
        expected = poses[1].compose(poses[0].inverse()).matrix()
        np.testing.assert_allclose(
            comparison["projection"]["rotation"], expected[:3, :3], atol=1e-7
        )
        np.testing.assert_allclose(
            comparison["projection"]["translation_mean"], expected[:3, 3], atol=1e-7
        )
        self_query = view(model, later, 1, 1)
        assert (
            self_query["projection"]["translation_covariance"]
            == np.zeros((3, 3)).tolist()
        )
        # Same native name/reference/generation; session retains distinct pages.
        assert len({c["key"] for c in contexts(later)}) == 3
        assert {c["acquisition"] for c in contexts(later)} == {
            f"acquisition191-{i}" for i in range(3)
        }


@pytest.mark.parametrize("shared", [False, True])
def test_fixed_geometry_separable_case_and_joint_shared_covariance(tmp_path, shared):
    with closing(
        ContributionStore(
            tmp_path / "new.sqlite", authenticator=TrustedLabAuthentication()
        )
    ) as store:
        _, client = setup(store)
        scene, definition, rows, _ = material(client, fixed=True, shared=shared)
        model = KnownPoints(scene)
        policy = KnownPointSelection(
            model, definition, domain=client.scope, author=client.origin
        )
        alone = solve(policy, [rows[2]])
        combined = solve(policy, rows[:3])
        a = view(model, alone, 1)
        b = view(model, combined, 1)
        np.testing.assert_allclose(
            a["frame_pose"]["pose_covariance_left"],
            b["frame_pose"]["pose_covariance_left"],
            atol=1e-9,
        )
        result = combined.solve()
        names = [name for name, _ in result.poses]
        i = names.index("recording/0")
        j = names.index("recording/1")
        cross = np.asarray(result.pose_joint_left)[6 * i : 6 * i + 6, 6 * j : 6 * j + 6]
        if shared:
            assert np.linalg.norm(cross) > 1e-5
        else:
            assert np.linalg.norm(cross) < 1e-10


def test_partial_claims_http_restart_and_permissions(tmp_path):
    with closing(
        ContributionStore(
            tmp_path / "new.sqlite", authenticator=TrustedLabAuthentication()
        )
    ) as store:
        owner, client = setup(store)
        owner.set_role_grant(client.scope, "reconciler", client.origin, allowed=True)
        owner.set_register_grant(
            client.scope, "claim-selection", client.origin, "write", allowed=True
        )
        scene, definition, rows, _ = material(client)
        clock = [100.0]
        args = {
            "directory": tmp_path / "application",
            "scene": scene,
            "definition": definition,
            "capabilities": Capabilities("workstation", True),
            "standing": "always_on",
            "clock": lambda: clock[0],
            "proposal_limit": 1,
            "max_iterations": 30,
        }
        replies = {}
        with SceneRuntime(client, **args) as runtime:
            for row in rows[:3]:
                runtime.ingest(validation.observation(row))
            first = tick(runtime, clock)
            assert (
                first["posterior"]["used_count"] == 54
                and first["posterior"]["desired_claims"] == 3
            )
            assert first["calculation"]["snapshot"]["factor_count"] == 4
            with Server(runtime) as server:
                replies["state"] = first
                contexts_by_frame = {
                    c["numerical_frame"]: c["key"] for c in first["spatial"]["contexts"]
                }
                query = urlencode(
                    {
                        "basis": first["posterior"]["basis_sha256"],
                        "context": contexts_by_frame["recording/0"],
                        "condition": "declared",
                        "target": contexts_by_frame["recording/1"],
                        "target_offset": 0,
                        "offset": 0,
                    }
                )
                code, raw = request(server, "/spatial?" + query)
                assert code == 200, raw
                replies["spatial"] = json.loads(raw)
                replies["allSpatial"] = [replies["spatial"]]
                for context_key in contexts_by_frame.values():
                    code, raw = request(
                        server,
                        "/spatial?"
                        + urlencode(
                            {
                                "basis": first["posterior"]["basis_sha256"],
                                "context": context_key,
                                "condition": "declared",
                                "offset": 0,
                            }
                        ),
                    )
                    assert code == 200, raw
                    replies["allSpatial"].append(json.loads(raw))
            for _ in range(3):
                last = tick(runtime, clock)
            originals = client.read_inputs().observations
            before = view(runtime._model, runtime._spatial, 1)
        with SceneRuntime(client, **args) as rebuilt:
            current = tick(rebuilt, clock)
            assert (
                current["posterior"]["basis_sha256"]
                == last["posterior"]["basis_sha256"]
            )
            assert client.read_inputs().observations == originals
            np.testing.assert_allclose(
                view(rebuilt._model, rebuilt._spatial, 1)["frame_pose"][
                    "pose_covariance_left"
                ],
                before["frame_pose"]["pose_covariance_left"],
                atol=1e-10,
            )
        (tmp_path / "actual-known-http.json").write_text(json.dumps(replies))


def test_declarations_and_no_solve_admission_gate(tmp_path, monkeypatch):
    from reconcile_plugins.known_point_selection import KnownSolution

    with closing(
        ContributionStore(
            tmp_path / "new.sqlite", authenticator=TrustedLabAuthentication()
        )
    ) as store:
        _, client = setup(store)
        scene, definition, rows, _ = material(client)
        policy = KnownPointSelection(
            KnownPoints(scene), definition, domain=client.scope, author=client.origin
        )
        monkeypatch.setattr(
            KnownSolution,
            "solve",
            lambda self: (_ for _ in ()).throw(
                AssertionError("No solve for eligibility")
            ),
        )
        for row in rows[:3]:
            client.append_observation(
                row, context=RecordContext(acquired_ns=row.acquired_ns)
            )
        solution, claims, _ = policy.prepare(client.read_inputs())
        assert len(claims) == 3 and len(solution.used) == 54
        bad = copy.deepcopy(scene)
        bad["bindings"]["fiducial"]["p0"] = "missing/point"
        with pytest.raises(ValueError, match="declared gauge-frame"):
            KnownPointSelection(
                KnownPoints(bad), definition, domain=client.scope, author=client.origin
            )
        duplicated = copy.deepcopy(rows[2])
        duplicated.id = "duplicate191"
        for sample in duplicated.samples:
            sample.provenance.origin = pb.Provenance.CURATED
        with pytest.raises(ValueError, match="source already"):
            solve(policy, [rows[2], duplicated])


def test_empty_one_point_unknown_reference_and_disconnected_relative(tmp_path):
    with closing(
        ContributionStore(
            tmp_path / "new.sqlite", authenticator=TrustedLabAuthentication()
        )
    ) as store:
        _, client = setup(store)
        scene, definition, rows, _ = material(client, fixed=True, native=True)
        model = KnownPoints(scene)
        policy = KnownPointSelection(
            model, definition, domain=client.scope, author=client.origin
        )
        empty = view(model, solve(policy, []), 1)
        assert (
            empty["frame_pose"] is None
            and empty["pose_status"]["state"] == "unobserved"
        )
        one = copy.deepcopy(rows[2])
        del one.samples[1:]
        provisional = solve(policy, [one])
        v = view(model, provisional, 1)
        assert (
            provisional.used
            and v["frame_pose"] is None
            and v["pose_status"]["nullity"] == 3
        )
        with pytest.raises(ValueError, match="unavailable"):
            view(model, provisional, 1, 0)
        unknown = copy.deepcopy(rows[2])
        unknown.session = "unregistered191"
        solution = solve(policy, [unknown])
        c = next(c for c in contexts(solution) if c["count"])
        unknown_view = snapshot(model, solution, context=c["key"], condition="declared")
        assert (
            unknown_view["frame_pose"] is None
            and unknown_view["pose_status"]["state"] == "unregistered"
        )
        assert len(unknown_view["points"]) == 25 and len(solution.waiting) == 25
        # Both free poses can have an observable relative relationship even when
        # neither has a constrained relationship to the declared gauge.
        scene, definition, rows, _ = material(client, native=True)
        model = KnownPoints(scene)
        policy = KnownPointSelection(
            model, definition, domain=client.scope, author=client.origin
        )
        disconnected = solve(policy, [rows[1], rows[2]])
        relation = view(model, disconnected, 0, 1, 0)
        assert relation["frame_pose"] is None and relation["projection"] is not None
        assert not relation["features"] and not relation["objects"]
        assert all(
            p["used"] and p["feature"] and p["predicted"] is None
            for p in relation["points"]
        )
        # An unrelated anchored pose must not expose a disconnected free point's
        # arbitrary gauge initialization as estimated geometry.
        anchored = solve(policy, [rows[0], rows[2]])
        anchor_view = view(model, anchored, 0)
        assert anchor_view["frame_pose"] is not None
        assert all("anchor" in name for name in anchor_view["features"])


def test_context_and_iteration_bounds(tmp_path):
    with closing(
        ContributionStore(
            tmp_path / "new.sqlite", authenticator=TrustedLabAuthentication()
        )
    ) as store:
        _, client = setup(store)
        scene, definition, _, _ = material(client)
        model = KnownPoints(scene)
        graph = SpatialGraph.from_definition(definition)
        table = json.loads(definition)["reference_frames"]
        for i in range(3, 17):
            graph.add_frame(
                pb.Frame(
                    id=f"recording/{i}",
                    owner="owner",
                    motion=pb.Frame.STATIC,
                    visibility=pb.ENVIRONMENT,
                ),
                SE3(),
            )
            table.append(
                table[0] | {"session": f"acquisition191-{i}", "frame": f"recording/{i}"}
            )
            graph.bind_reference_frames(table)
            if i == 15:
                KnownPointSelection(
                    model,
                    graph.definition_bytes(),
                    domain=client.scope,
                    author=client.origin,
                    max_iterations=0,
                )
        with pytest.raises(ValueError, match="1..16"):
            KnownPointSelection(
                model,
                graph.definition_bytes(),
                domain=client.scope,
                author=client.origin,
            )
        graph.seal_private_history()
        for iterations in (-1, True, 1001):
            with pytest.raises(ValueError, match="Iterations"):
                KnownPointSelection(
                    model,
                    definition,
                    domain=client.scope,
                    author=client.origin,
                    max_iterations=iterations,
                )


@pytest.mark.parametrize("native", [False, True])
def test_http_extension_unknown_ack_crash_grants_and_native_progress(
    tmp_path, monkeypatch, native
):
    db = tmp_path / "new-http.sqlite"
    states = {}
    with authority(db) as (child, endpoint):
        owner, client = setup(RemoteResearchService(endpoint))
        owner.set_role_grant(client.scope, "reconciler", client.origin, allowed=True)
        owner.set_register_grant(
            client.scope, "claim-selection", client.origin, "write", allowed=True
        )
        scene, definition, rows, _ = material(client, native=native)
        initial = json.loads(definition)
        initial["reference_frames"] = [
            r for r in initial["reference_frames"] if r["frame"] == "recording/0"
        ]
        initial["frames"] = [
            f
            for f in initial["frames"]
            if pb.Frame.FromString(bytes.fromhex(f["definition"])).id
            in {"lab/world", "recording/0"}
        ]
        clock = [100.0]
        args = {
            "directory": tmp_path / "application",
            "scene": scene,
            "definition": canonical(initial),
            "capabilities": Capabilities("workstation", True),
            "standing": "always_on",
            "clock": lambda: clock[0],
            "proposal_limit": 1,
            "observation_limit": 1,
            "max_iterations": 30,
        }
        with SceneRuntime(client, **args) as runtime, Server(runtime) as server:
            for row in rows[:3]:
                runtime.ingest(validation.observation(row))
            before = tick(runtime, clock)
            assert (
                before["posterior"]["used_count"] == 29
                and before["posterior"]["waiting_count"] == 25
            )
            assert before["observations"]["pending"] == 2
            old = client.read_inputs()
            value = extension(runtime, scene, definition)
            original = runtime.revise_scene

            def lost(value):
                original(value)
                raise TimeoutError("Accepted reply lost")

            monkeypatch.setattr(runtime, "revise_scene", lost)
            assert (
                request(
                    server,
                    "/configuration",
                    raw=canonical(value),
                    token=server.token,
                    content_type="application/json",
                )[0]
                == 400
            )
            ack = configuration.receipt(runtime._journal.events[-1])
            assert client.read_inputs() == old
            assert runtime.status()["posterior"]["used_count"] == 54
            recovered = view(runtime._model, runtime._spatial, 1)
            assert recovered["pose_status"]["nullity"] == 0
            for _ in range(4):
                states["after"] = tick(runtime, clock)
            if native:
                assert states["after"]["calculation"]["snapshot"]["factor_count"] == 0
            else:
                assert states["after"]["calculation"]["snapshot"]["factor_count"] == 54
            exact = client.read_inputs()
            assert [r.data for r in exact.observations] == [
                validation.observation(r) for r in rows[:3]
            ]
            assert {r.data for r in old.claims} <= {r.data for r in exact.claims}
            # Age during the first local solve makes the entire reply unavailable.
            original_solve = runtime._spatial.solve

            def aged():
                result = original_solve()
                clock[0] += 6
                return result

            monkeypatch.setattr(runtime._spatial, "solve", aged)
            source = states["after"]["spatial"]["contexts"][0]["key"]
            with pytest.raises(ValueError, match="aged"):
                runtime.spatial(
                    basis=runtime._spatial.basis_sha256,
                    context=source,
                    condition="declared",
                )
            monkeypatch.setattr(runtime._spatial, "solve", original_solve)
            child.kill()
            child.wait(timeout=5)
            states["offline"] = tick(runtime, clock)
            assert states["offline"]["posterior"]["evidence_scope"] == "local-only"
            np.testing.assert_allclose(
                view(runtime._model, runtime._spatial, 1)["frame_pose"][
                    "translation_mean"
                ],
                recovered["frame_pose"]["translation_mean"],
                atol=1e-9,
            )
    with authority(db, port=urlparse(endpoint).port) as (_, endpoint):
        service = RemoteResearchService(endpoint)
        client = CorrespondenceClient(
            ReferenceChannels(service.connect("node/" + client.origin)), client.scope
        )
        with SceneRuntime(client, **args) as runtime, Server(runtime) as server:
            code, raw = request(
                server,
                "/configuration",
                raw=canonical(value),
                token=server.token,
                content_type="application/json",
            )
            assert code == 200 and json.loads(raw) == ack
            states["restarted"] = tick(runtime, clock)
            assert client.read_inputs() == exact
            np.testing.assert_allclose(
                view(runtime._model, runtime._spatial, 1)["frame_pose"][
                    "pose_covariance_left"
                ],
                recovered["frame_pose"]["pose_covariance_left"],
                atol=1e-9,
            )
            owner = service.connect("person/owner144")
            owner.set_log_grant(
                client.scope, "observations", client.origin, "read", allowed=False
            )
            clock[0] += 2
            states["denied"] = runtime.step()
            assert (
                states["denied"]["state"] == "refused"
                and states["denied"]["posterior"] is None
                and runtime._spatial is None
            )
            owner.set_log_grant(
                client.scope, "observations", client.origin, "read", allowed=True
            )
            runtime.reconnect(client)
            assert runtime.step()["state"] == "refused"
            runtime.resume()
            states["resumed"] = tick(runtime, clock)
    (tmp_path / "actual-known-continuity.json").write_text(json.dumps(states))
