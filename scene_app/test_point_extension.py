"""New point features join retained originals through ordinary durable revisions."""

import copy
import hashlib
import json
import subprocess
from pathlib import Path
from types import SimpleNamespace
from urllib.parse import urlencode, urlparse

import numpy as np
import pytest
from nestbox.correspondence import CorrespondenceClient
from nestbox.net.substrate import Capabilities
from nestbox.schema import correspondence as validation
from nestbox.schema import model_pb2 as pb
from nestbox.solver.spatial import SpatialGraph
from nestbox_substrate_reference.channels import ReferenceChannels
from nestbox_substrate_reference.remote import RemoteResearchService

from observation_ingest.test_delivery import authority, setup
from reconcile.core import canonical
from reconcile_plugins.known_point_selection import KnownPointSelection, KnownSolution
from reconcile_plugins.known_points import SPATIAL_FORMAT, KnownPoints
from scene_app import configuration
from scene_app.runtime import SceneRuntime
from scene_app.server import Server
from scene_app.test_definition_extension import extension
from scene_app.test_known_points import material, solve, view
from scene_app.test_runtime import request, tick
from scene_app.test_sites import grant


def declarations(client, *, fixed=False, mixed=False, native=False):
    scene, definition, rows, poses = material(
        client, fixed=fixed, native=native, shared=True
    )
    if mixed:
        graph = SpatialGraph.from_definition(definition)
        graph.add_landmark(
            pb.Landmark(
                id="feature/direction195",
                parent_frame=graph.gauge,
                kind=pb.Landmark.UNIT_DIRECTION,
                parameters=[0, 1, 0],
                visibility=pb.ENVIRONMENT,
            )
        )
        definition = graph.definition_bytes()
        graph.seal_private_history()
        scene["format"] = SPATIAL_FORMAT
        scene["bindings"]["axis"] = {"up": "feature/direction195"}
    initial_scene = copy.deepcopy(scene)
    del initial_scene["bindings"]["fiducial"]
    initial = json.loads(definition)
    initial["landmarks"] = [
        raw
        for raw in initial["landmarks"]
        if "fiducial" not in pb.Landmark.FromString(bytes.fromhex(raw)).id
    ]
    initial["fixed_landmarks"] = [
        name for name in initial["fixed_landmarks"] if "fiducial" not in name
    ]
    return initial_scene, canonical(initial), scene, definition, rows, poses


def extend(initial, definition):
    return configuration.extend_definition(
        initial,
        {
            "definition": json.loads(definition),
            "expected_definition_sha256": hashlib.sha256(initial).hexdigest(),
        },
    )


def test_finite_policy_keeps_normalized_alternatives_with_appended_points():
    from reconcile_plugins.point_scene import PointSceneModel
    from reconcile_plugins.point_scene_selection import PointSceneSelection
    from reconcile_plugins.test_point_scene_selection import material as finite_material
    from scene_app.runtime import EMPTY

    client = SimpleNamespace(origin="origin195", scope="domain195")
    model, initial, rows = finite_material(client)
    scene = copy.deepcopy(model.definition)
    graph = SpatialGraph.from_definition(initial)
    for name, x in (("a", 0), ("b", 1)):
        feature = f"feature/new-{name}"
        scene["features"][feature] = {"point": [x, 0.4, 0.5], "motion": None}
        scene["conditions"][name]["bindings"]["new195"] = {"p0": feature}
        graph.add_landmark(
            pb.Landmark(
                id=feature,
                kind=pb.Landmark.POINT,
                parent_frame=graph.gauge,
                parameters=[x, 0.4, 0.5],
                visibility=pb.ENVIRONMENT,
            ),
            estimated=False,
        )
    definition = extend(initial, graph.definition_bytes())
    graph.seal_private_history()

    def infer(scene, definition, rows):
        policy = PointSceneSelection(
            PointSceneModel(scene),
            definition,
            domain=client.scope,
            author=client.origin,
        )
        return policy.prepare(
            EMPTY, local_observations=[validation.observation(r) for r in rows]
        )[0]

    before = infer(model.definition, initial, rows[:1])
    added = infer(scene, definition, rows[:1])
    assert before.probabilities == added.probabilities
    fresh = copy.deepcopy(rows[0])
    fresh.id, fresh.group = "new-original195", "new195"
    del fresh.samples[1:]
    fresh.samples[0].value[:] = [1, 0.4, 0.5]
    fresh.samples[0].provenance.source_ids[:] = [
        validation.sample_identity(fresh.id, "p0")
    ]
    final = infer(scene, definition, [rows[0], fresh])
    assert dict(final.probabilities)["b"] > dict(before.probabilities)["b"]
    assert sum(p for _, p in final.probabilities) == pytest.approx(1)
    assert (
        infer(scene, definition, [fresh, rows[0]]).probabilities == final.probabilities
    )


@pytest.mark.parametrize("fixed", [False, True])
@pytest.mark.parametrize("mixed", [False, True])
def test_point_extension_retained_waiting_originals_and_order(fixed, mixed):
    client = SimpleNamespace(origin="origin195", scope="domain195")
    initial_scene, initial, scene, definition, rows, poses = declarations(
        client, fixed=fixed, mixed=mixed, native=True
    )
    original_bytes = [validation.observation(row) for row in rows]

    def policy(s, d):
        return KnownPointSelection(
            KnownPoints(s), d, domain=client.scope, author=client.origin
        )

    before = solve(policy(initial_scene, initial), rows[:3])
    assert len(before.used) == 4 and len(before.waiting) == 50
    assert view(KnownPoints(initial_scene), before, 0)["frame_pose"] is not None
    assert view(KnownPoints(initial_scene), before, 1)["frame_pose"] is None
    accepted = extend(initial, definition)
    assert accepted == definition
    assert json.loads(accepted)["format"] == json.loads(initial)["format"]
    old = json.loads(initial)
    new = json.loads(accepted)
    assert all(raw in new["landmarks"] for raw in old["landmarks"])
    assert new["frames"] == old["frames"]
    assert new["reference_frames"] == old["reference_frames"]

    model = KnownPoints(scene)
    current = policy(scene, accepted)
    # Adding unobserved estimated geometry supplies no pose information by itself.
    no_new = solve(current, rows[:1])
    assert view(model, no_new, 1)["frame_pose"] is None
    early = solve(current, rows[:3])
    first = view(model, early, 1)
    assert first["pose_status"]["nullity"] == 0 and len(early.used) == 54
    np.testing.assert_allclose(
        first["frame_pose"]["rotation"], poses[1].matrix()[:3, :3], atol=1e-7
    )
    later = solve(current, rows)
    final = view(model, later, 1)
    assert np.trace(final["frame_pose"]["pose_covariance_left"]) < np.trace(
        first["frame_pose"]["pose_covariance_left"]
    )
    reverse = solve(current, list(reversed(rows)))
    assert reverse.basis_sha256 == later.basis_sha256
    np.testing.assert_allclose(
        view(model, reverse, 1)["frame_pose"]["pose_covariance_left"],
        final["frame_pose"]["pose_covariance_left"],
        atol=1e-10,
    )
    # Split declaration arrival reaches the identical complete definition.
    part = json.loads(initial)
    added = [raw for raw in new["landmarks"] if raw not in old["landmarks"]]
    part["landmarks"] += added[:7]
    ids = {pb.Landmark.FromString(bytes.fromhex(raw)).id for raw in added[:7]}
    part["fixed_landmarks"] += sorted(ids & set(new["fixed_landmarks"]))
    halfway = extend(initial, canonical(part))
    assert extend(halfway, definition) == accepted
    assert [validation.observation(row) for row in rows] == original_bytes


def test_point_extension_bounds_and_old_feature_mutations():
    client = SimpleNamespace(origin="origin195", scope="domain195")
    _, initial, _, definition, _, _ = declarations(client)
    graph = SpatialGraph.from_definition(initial)
    for i in range(124):
        graph.add_landmark(
            pb.Landmark(
                id=f"feature/new{i}",
                parent_frame=graph.gauge,
                kind=pb.Landmark.POINT,
                parameters=[i / 100, 0.2, 0.3],
                visibility=pb.ENVIRONMENT,
            ),
            estimated=i % 2 == 0,
        )
    boundary = graph.definition_bytes()
    assert extend(initial, boundary) == boundary  # Four old plus124 new points.
    graph.add_landmark(
        pb.Landmark(
            id="feature/overflow",
            parent_frame=graph.gauge,
            kind=pb.Landmark.POINT,
            parameters=[0, 0, 0],
            visibility=pb.ENVIRONMENT,
        )
    )
    with pytest.raises(ValueError, match="128 total"):
        extend(initial, graph.definition_bytes())
    graph.seal_private_history()
    for mutation in ("value", "fixed", "remove", "kind"):
        changed = json.loads(definition)
        if mutation == "fixed":
            changed["fixed_landmarks"].remove("feature/anchor0")
        else:
            index = next(
                i
                for i, raw in enumerate(changed["landmarks"])
                if pb.Landmark.FromString(bytes.fromhex(raw)).id == "feature/anchor0"
            )
            feature = pb.Landmark.FromString(bytes.fromhex(changed["landmarks"][index]))
            if mutation == "value":
                feature.parameters[0] += 0.1
            elif mutation == "kind":
                feature.kind = pb.Landmark.UNIT_DIRECTION
                feature.parameters[:] = [0, 1, 0]
                changed["format"] = "nestbox.spatial-definition/v6"
            if mutation == "remove":
                changed["landmarks"].pop(index)
                changed["fixed_landmarks"].remove(feature.id)
            else:
                changed["landmarks"][index] = feature.SerializeToString(
                    deterministic=True
                ).hex()
        with pytest.raises(ValueError, match="preserves old features"):
            extend(initial, canonical(changed))

    for kind, parameters in (
        (pb.Landmark.POINT, [0, 1]),
        (pb.Landmark.PLANE, [0, 0, 1, 0]),
    ):
        changed = json.loads(definition)
        invalid = pb.Landmark(
            id="feature/last",
            parent_frame="lab/world",
            kind=kind,
            parameters=parameters,
            visibility=pb.ENVIRONMENT,
        )
        changed["landmarks"].append(invalid.SerializeToString(deterministic=True).hex())
        with pytest.raises(ValueError):
            extend(initial, canonical(changed))


def test_appended_points_then_known_capture_setup_and_collector(tmp_path):
    from scene_app.test_known_capture_setup import fixture

    with authority(tmp_path / "new-capture195.sqlite") as (_, endpoint):
        owner, client = setup(RemoteResearchService(endpoint))
        grant(owner, client)
        scene, definition, old, proposal, newhand = fixture(client)
        initial_scene = copy.deepcopy(scene)
        del initial_scene["bindings"]["fiducial"]
        initial = json.loads(definition)
        initial["landmarks"] = [
            raw
            for raw in initial["landmarks"]
            if "fiducial" not in pb.Landmark.FromString(bytes.fromhex(raw)).id
        ]
        source, output = (
            tmp_path / "collector-input.json",
            tmp_path / "collector-output.json",
        )
        source.write_text(
            json.dumps(
                {
                    "origin": client.origin,
                    "scope": client.scope,
                    "model_id": "synthetic191",
                    "points": [list(s.value) for s in newhand.samples],
                }
            )
        )
        subprocess.run(
            [
                "node",
                str(Path(__file__).with_name("known_capture_setup.test.mjs")),
                str(source),
                str(output),
            ],
            check=True,
        )
        generated = json.loads(output.read_text())
        proposal["descriptors"] = generated["descriptors"]
        hand, axis = map(canonical, generated["requests"])
        clock = [100.0]
        args = {
            "directory": tmp_path / "owned-app",
            "scene": initial_scene,
            "definition": canonical(initial),
            "capabilities": Capabilities("workstation", True),
            "standing": "always_on",
            "clock": lambda: clock[0],
        }
        with SceneRuntime(client, **args) as runtime, Server(runtime) as server:
            for row in old:
                runtime.ingest(validation.observation(row))
            before = tick(runtime, clock)
            assert before["posterior"]["used_count"] == 5
            queued = runtime._outbox.observations()
            declaration = extension(runtime, scene, definition)
            code, raw = request(
                server,
                "/configuration",
                raw=canonical(declaration),
                token=server.token,
                content_type="application/json",
            )
            assert code == 200, raw
            tick(runtime, clock)
            assert runtime.status()["posterior"]["used_count"] == 30
            # The feature extension does not silently register or start a collector.
            assert (
                request(
                    server,
                    "/xr-observations",
                    raw=hand,
                    token=server.token,
                    content_type="application/json",
                )[0]
                == 400
            )
            proposal["expected_scene_sha256"] = runtime.status()["configuration"][
                "scene_sha256"
            ]
            proposal["expected_definition_sha256"] = hashlib.sha256(
                runtime._definition
            ).hexdigest()
            journal = runtime._journal.path.read_bytes()
            code, raw = request(
                server,
                "/capture-scene",
                raw=canonical(proposal),
                token=server.token,
                content_type="application/json",
            )
            assert code == 200, raw
            preview = json.loads(raw)
            assert runtime._journal.path.read_bytes() == journal
            assert runtime._outbox.observations() == queued
            code, raw = request(
                server,
                "/configuration",
                raw=canonical(preview["request"]),
                token=server.token,
                content_type="application/json",
            )
            assert code == 200, raw
            assert runtime._outbox.observations() == queued
            code, raw = request(
                server,
                "/xr-observations",
                raw=hand,
                token=server.token,
                content_type="application/json",
            )
            assert code == 200, raw
            after_hand = tick(runtime, clock)
            assert after_hand["posterior"]["used_count"] == 55
            code, raw = request(
                server,
                "/xr-observations",
                raw=axis,
                token=server.token,
                content_type="application/json",
            )
            assert code == 200, raw
            after_axis = tick(runtime, clock)
            assert after_axis["posterior"]["used_count"] == 56
            ctx = next(
                c
                for c in after_axis["spatial"]["contexts"]
                if c["frame"] == "capture/new"
            )
            code, raw = request(
                server,
                "/spatial?"
                + urlencode(
                    {
                        "basis": after_axis["posterior"]["basis_sha256"],
                        "context": ctx["key"],
                        "condition": "declared",
                        "offset": 0,
                    }
                ),
            )
            assert code == 200, raw
            spatial = json.loads(raw)
            assert spatial["pose_status"]["nullity"] == 0
            assert len(spatial["points"]) == 25 and len(spatial["directions"]) == 1
            assert set(queued) <= set(runtime._outbox.observations())
        with SceneRuntime(client, **args) as rebuilt:
            state = tick(rebuilt, clock)
            assert state["configuration"]["revision"] == 2
            assert (
                state["posterior"]["basis_sha256"]
                == after_axis["posterior"]["basis_sha256"]
            )
        (tmp_path / "capture-flow.json").write_text(
            json.dumps(
                {
                    "before": before,
                    "after_hand": after_hand,
                    "after_axis": after_axis,
                    "spatial": spatial,
                    "feature_revision": declaration,
                    "capture_preview": preview,
                }
            )
        )


def test_actual_http_point_extension_waiting_retry_restart_and_grants(
    tmp_path, monkeypatch
):
    database = tmp_path / "new195.sqlite"
    states, spatial = {}, []
    with authority(database) as (child, endpoint):
        owner, client = setup(RemoteResearchService(endpoint))
        grant(owner, client)
        initial_scene, initial, scene, definition, rows, _ = declarations(client)
        clock = [100.0]
        args = {
            "directory": tmp_path / "owned-app",
            "scene": initial_scene,
            "definition": initial,
            "capabilities": Capabilities("workstation", True),
            "standing": "always_on",
            "clock": lambda: clock[0],
            "proposal_limit": 1,
        }
        with SceneRuntime(client, **args) as runtime, Server(runtime) as server:
            for row in rows[:3]:
                code, raw = request(
                    server,
                    "/observations",
                    raw=validation.observation(row),
                    token=server.token,
                )
                assert code == 200, raw
            states["before"] = tick(runtime, clock)
            assert states["before"]["posterior"]["used_count"] == 4
            old = client.read_inputs()
            queued = runtime._outbox.observations()
            journal = runtime._journal.path.read_bytes()
            value = extension(runtime, scene, definition)
            value["operation_id"] = "points195"
            bad = copy.deepcopy(value)
            bad["definition"]["fixed_landmarks"].remove("feature/anchor0")
            assert (
                request(
                    server,
                    "/configuration",
                    raw=canonical(bad),
                    token=server.token,
                    content_type="application/json",
                )[0]
                == 400
            )
            assert runtime._journal.path.read_bytes() == journal
            assert runtime._outbox.observations() == queued
            revise = runtime.revise_scene

            def lost(value):
                # A declared correspondence revision never runs a fit for eligibility.
                with monkeypatch.context() as m:
                    m.setattr(
                        KnownSolution, "solve", lambda self: pytest.fail("fit gate")
                    )
                    revise(value)
                raise TimeoutError("Accepted point extension acknowledgement lost")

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
            assert client.read_inputs() == old
            assert runtime._outbox.observations() == queued
            ack = configuration.receipt(runtime._journal.events[-1])
            monkeypatch.setattr(runtime, "revise_scene", revise)
            code, raw = request(
                server,
                "/configuration",
                raw=canonical(value),
                token=server.token,
                content_type="application/json",
            )
            assert code == 200 and json.loads(raw) == ack
            partial = tick(runtime, clock)
            assert partial["posterior"]["used_count"] == 54
            assert partial["calculation"]["snapshot"]["solver"] is not None
            assert partial["calculation"]["snapshot"]["factor_count"] < 54
            early = view(runtime._model, runtime._spatial, 1)
            assert early["frame_pose"] is not None
            for row in rows[3:]:
                runtime.ingest(validation.observation(row))
            for _ in range(6):
                states["after"] = tick(runtime, clock)
            final = view(runtime._model, runtime._spatial, 1)
            assert np.trace(final["frame_pose"]["pose_covariance_left"]) < np.trace(
                early["frame_pose"]["pose_covariance_left"]
            )
            for ctx in states["after"]["spatial"]["contexts"]:
                code, raw = request(
                    server,
                    "/spatial?"
                    + urlencode(
                        {
                            "basis": states["after"]["posterior"]["basis_sha256"],
                            "context": ctx["key"],
                            "condition": "declared",
                            "offset": 0,
                        }
                    ),
                )
                assert code == 200, raw
                spatial.append(json.loads(raw))
            exact = client.read_inputs()
            assert {r.data for r in old.observations} <= {
                r.data for r in exact.observations
            }
            assert {r.data for r in old.claims} <= {r.data for r in exact.claims}
            selection = pb.ClaimSelection.FromString(exact.selection)
            selected = [
                pb.CorrespondenceClaim.FromString(r.data)
                for r in exact.claims
                if pb.CorrespondenceClaim.FromString(r.data).id in selection.claims
            ]
            assert all(
                c.definition_sha256 == ack["definition_sha256"] for c in selected
            )
            child.kill()
            child.wait(timeout=5)
            states["offline"] = tick(runtime, clock)
            assert states["offline"]["posterior"]["used_count"] == 108
    with authority(database, port=urlparse(endpoint).port) as (_, endpoint):
        service = RemoteResearchService(endpoint)
        client = CorrespondenceClient(
            ReferenceChannels(service.connect("node/" + client.origin)), client.scope
        )
        with SceneRuntime(client, **args) as runtime, Server(runtime) as server:
            assert runtime._definition == definition
            assert runtime.revise_scene(value) == ack
            states["restarted"] = tick(runtime, clock)
            assert client.read_inputs() == exact
            restored = view(runtime._model, runtime._spatial, 1)
            np.testing.assert_allclose(
                restored["frame_pose"]["pose_covariance_left"],
                final["frame_pose"]["pose_covariance_left"],
                atol=1e-10,
            )
            owner = service.connect("person/owner144")
            owner.set_log_grant(
                client.scope, "observations", client.origin, "read", allowed=False
            )
            clock[0] += 2
            states["denied"] = runtime.step()
            assert states["denied"]["state"] == "refused"
            owner.set_log_grant(
                client.scope, "observations", client.origin, "read", allowed=True
            )
            assert runtime.revise_scene(value) == ack
            assert runtime.step()["state"] == "refused"
            runtime.resume()
            states["resumed"] = tick(runtime, clock)
    (tmp_path / "actual-point-extension-http.json").write_text(
        json.dumps({"states": states, "spatial": spatial, "request": value, "ack": ack})
    )
