"""New original collector -> explicit setup -> durable joint reset recovery."""

import copy
import hashlib
import json
import subprocess
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest
from nestbox.geometry import SE3
from nestbox.net.substrate import Capabilities
from nestbox.schema import correspondence as validation
from nestbox.schema import model_pb2 as pb
from nestbox.schema.validation import matrix_message
from nestbox.solver.spatial import SpatialGraph
from nestbox_substrate_reference.remote import RemoteResearchService

from observation_ingest.receipts import JOINTS
from observation_ingest.test_delivery import authority, setup
from reconcile.core import canonical
from reconcile_plugins.known_point_selection import KnownPointSelection, KnownSolution
from reconcile_plugins.known_points import SPATIAL_FORMAT, KnownPoints
from scene_app import configuration
from scene_app.known_capture_setup import FORMAT, prepare
from scene_app.runtime import SceneRuntime
from scene_app.server import Server
from scene_app.test_known_points import material, solve
from scene_app.test_runtime import request, tick
from scene_app.test_sites import grant


def fixture(client):
    scene, definition, rows, poses = material(client, shared=True)
    doc = json.loads(definition)
    doc["frames"] = [
        r
        for r in doc["frames"]
        if pb.Frame.FromString(bytes.fromhex(r["definition"])).id
        not in {"recording/1", "recording/2"}
    ]
    doc["reference_frames"] = doc["reference_frames"][:1]
    graph = SpatialGraph.from_definition(canonical(doc))
    up = poses[1].matrix()[:3, :3].T @ [0.0, 1.0, 0.0]
    graph.add_landmark(
        pb.Landmark(
            id="feature/up",
            kind=pb.Landmark.UNIT_DIRECTION,
            parent_frame=graph.gauge,
            parameters=up,
            visibility=pb.ENVIRONMENT,
        )
    )
    definition = graph.definition_bytes()
    graph.seal_private_history()
    scene["format"] = SPATIAL_FORMAT
    scene["bindings"]["old-axis"] = {"up": "feature/up"}
    old = pb.Observation()
    old.CopyFrom(rows[0])
    old.id = "old-axis193"
    old.group = "old-axis"
    old.ClearField("samples")
    direction = poses[0].matrix()[:3, :3] @ up
    a = np.cross(direction, [0.0, 0.0, 1.0])
    a /= np.linalg.norm(a)
    basis = np.column_stack([a, np.cross(direction, a)])
    old.samples.add(
        slot="up",
        kind=pb.ObservationSample.UNIT_DIRECTION,
        value=direction,
        tangent_basis=matrix_message(basis),
        noise=pb.NoiseModel(covariance=matrix_message(np.eye(2) * 0.001)),
        provenance=pb.Provenance(
            source_ids=[validation.sample_identity(old.id, "up")],
            model_id="synthetic191",
            noise_model_complete=True,
            origin=pb.Provenance.RAW_OBSERVATION,
        ),
    )
    originals = [*rows[:2], old]
    descriptor = {
        "origin": client.origin,
        "native_frame": "capture/new",
        "session": "new193",
        "reference": "reference193",
        "generation": 0,
        "group": "capture-hand",
        "clock": "native193",
        "kind": "hand",
        "slots": list(JOINTS),
    }
    value = {
        "format": FORMAT,
        "operation_id": "setup193",
        "expected_scene_sha256": configuration.digest(scene),
        "expected_definition_sha256": hashlib.sha256(definition).hexdigest(),
        "descriptors": [
            descriptor,
            descriptor | {"kind": "reference-axis", "group": "axis", "slots": ["up"]},
        ],
        "declaration": {
            "frames": {
                "capture/new": {
                    "owner": client.origin,
                    "initial": SE3.exp([0.1, -0.1, 0.1, 0.2, -0.3, 0.1])
                    .matrix()
                    .tolist(),
                }
            },
            "bindings": {
                "capture-hand": dict(
                    zip(JOINTS, scene["bindings"]["fiducial"].values(), strict=True)
                ),
                "axis": {"up": "feature/up"},
            },
        },
    }
    return scene, definition, originals, value, rows[2]


def test_pure_preparation_preserves_all_old_assumptions_and_geometry():
    client = SimpleNamespace(origin="owner193", scope="scope193")
    scene, definition, originals, value, _ = fixture(client)
    current = configuration.initial({"scene_sha256": configuration.digest(scene)})
    geometry = {
        "format": "labspace-scene-geometry-v1",
        "frame": "lab/world",
        "scene_sha256": current["scene_sha256"],
        "definition_sha256": hashlib.sha256(definition).hexdigest(),
        "objects": [
            {
                "id": "object",
                "label": "Declared",
                "provenance": "synthetic193",
                "segments": [[[0, 0, 0], [1, 0, 0]]],
            }
        ],
    }
    before = canonical([scene, geometry, value, json.loads(definition)])
    revision, review = prepare(
        scene, geometry, definition, current, value, origin=client.origin
    )
    assert canonical([scene, geometry, value, json.loads(definition)]) == before
    assert revision["geometry"]["objects"] == geometry["objects"]
    assert revision["geometry"]["definition_sha256"] == configuration.digest(
        revision["definition"]
    )
    assert (
        review["registered_references_before"]
        == json.loads(definition)["reference_frames"]
    )
    assert (
        len(review["registered_references_after"]) == 2
    )  # Hand+axis share actual one frame.
    assert len(revision["definition"]["frames"]) == 3
    old = json.loads(definition)
    for key in ("landmarks", "fixed_landmarks", "epoch", "model_id", "gauge"):
        assert revision["definition"].get(key) == old.get(key)
    assert all(row in revision["definition"]["frames"] for row in old["frames"])
    for group, slots in scene["bindings"].items():
        assert revision["scene"]["bindings"][group] == slots
    # Repeated setup may add groups to already registered reference, but never reseeds it.
    again = copy.deepcopy(value)
    again["expected_scene_sha256"] = configuration.digest(revision["scene"])
    again["expected_definition_sha256"] = configuration.digest(revision["definition"])
    again["declaration"]["frames"] = {}
    second, _ = prepare(
        revision["scene"],
        revision["geometry"],
        canonical(revision["definition"]),
        {
            "scene_sha256": again["expected_scene_sha256"],
            "revision": 1,
            "revision_sha256": "a" * 64,
        },
        again,
        origin=client.origin,
    )
    assert second["definition"] == revision["definition"]
    p = KnownPointSelection(
        KnownPoints(revision["scene"]),
        canonical(revision["definition"]),
        domain=client.scope,
        author=client.origin,
    )
    assert len(solve(p, originals).used) == 30


@pytest.mark.parametrize(
    "change",
    [
        lambda v: v.update(expected_definition_sha256="0" * 64),
        lambda v: v["descriptors"][0].update(origin="other"),
        lambda v: v["descriptors"][1].update(session="other"),
        lambda v: v["descriptors"][1].update(clock="other"),
        lambda v: v["descriptors"][1].update(generation=True),
        lambda v: v["descriptors"].append(v["descriptors"][0]),
        lambda v: v["descriptors"][0]["slots"].pop(),
        lambda v: v["descriptors"][1]["slots"].append("extra"),
        lambda v: v["declaration"].update(frames={}),
        lambda v: v["declaration"]["frames"]["capture/new"].pop("owner"),
        lambda v: v["declaration"]["frames"]["capture/new"]["initial"][0].__setitem__(
            0, -1
        ),
        lambda v: v["declaration"]["frames"].update(
            {"recording/0": {"owner": "owner", "initial": np.eye(4).tolist()}}
        ),
        lambda v: v["declaration"]["bindings"]["capture-hand"].pop("wrist"),
        lambda v: v["declaration"]["bindings"]["axis"].update(up="feature/anchor0"),
        lambda v: v["declaration"]["bindings"]["capture-hand"].update(wrist="unknown"),
    ],
)
def test_atomic_invalid_preparation(change):
    client = SimpleNamespace(origin="owner193", scope="scope193")
    scene, definition, _, value, _ = fixture(client)
    before = canonical(scene)
    change(value)
    with pytest.raises((TypeError, ValueError)):
        prepare(
            scene,
            None,
            definition,
            configuration.initial({"scene_sha256": configuration.digest(scene)}),
            value,
            origin=client.origin,
        )
    assert canonical(scene) == before


def test_reused_frame_and_existing_correspondence_do_not_silently_change():
    client = SimpleNamespace(origin="owner193", scope="scope193")
    scene, definition, _, value, _ = fixture(client)
    current = configuration.initial({"scene_sha256": configuration.digest(scene)})
    bad = copy.deepcopy(value)
    for d in bad["descriptors"]:
        d["native_frame"] = "recording/0"
    bad["declaration"]["frames"] = {}
    with pytest.raises(ValueError, match="distinct"):
        prepare(scene, None, definition, current, bad, origin=client.origin)
    scene["bindings"]["axis"] = {"up": "feature/anchor0"}
    value["expected_scene_sha256"] = configuration.digest(scene)
    current["scene_sha256"] = value["expected_scene_sha256"]
    with pytest.raises(ValueError, match="old correspondences"):
        prepare(scene, None, definition, current, value, origin=client.origin)


def test_actual_http_known_capture_setup_partial_recovery_retry_and_restart(
    tmp_path, monkeypatch
):
    with authority(tmp_path / "new-authority.sqlite") as (_, endpoint):
        owner, client = setup(RemoteResearchService(endpoint))
        grant(owner, client)
        scene, definition, old, value, newhand = fixture(client)
        source = tmp_path / "browser-input.json"
        output = tmp_path / "browser-output.json"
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
        browser = json.loads(output.read_text())
        value["descriptors"] = browser["descriptors"]
        requests = [canonical(d) for d in browser["requests"]]
        clock = [100.0]
        args = {
            "directory": tmp_path / "app",
            "scene": scene,
            "definition": definition,
            "capabilities": Capabilities("workstation", True),
            "standing": "always_on",
            "clock": lambda: clock[0],
            "proposal_limit": 1,
            "observation_limit": 1,
        }
        with SceneRuntime(client, **args) as runtime, Server(runtime) as server:
            for row in old:
                runtime.ingest(validation.observation(row))
            before = tick(runtime, clock)
            assert before["posterior"]["used_count"] == 30
            original_bytes = runtime._outbox.observations()
            oldclaims = tuple(r.data for r in client.read_inputs().claims)
            with pytest.raises(ValueError, match="already exist"):
                runtime.ingest_webxr(requests[0])
            saved = canonical(runtime.status())
            journal = runtime._journal.events
            code, raw = request(
                server,
                "/capture-scene",
                raw=canonical(value),
                token=server.token,
                content_type="application/json",
            )
            assert code == 200, raw
            preview = json.loads(raw)
            assert (
                runtime._journal.events == journal
                and canonical(runtime.status()) == saved
                and runtime._outbox.observations() == original_bytes
            )
            assert preview["review"]["validation_scope"] == "local-and-authorized"
            # Preparation never invokes pose fitting and checks the entire authorized read age.
            with monkeypatch.context() as patch:

                def no_solve(_):
                    raise AssertionError("Preparation must not solve or consult a fit")

                patch.setattr(KnownSolution, "solve", no_solve)
                assert runtime.prepare_capture_scene(value) == preview
            original_prepare = KnownPointSelection.prepare
            with monkeypatch.context() as patch:

                def aged(policy, *args, **kwargs):
                    result = original_prepare(policy, *args, **kwargs)
                    clock[0] += 10
                    return result

                patch.setattr(KnownPointSelection, "prepare", aged)
                with pytest.raises(ValueError, match="aged while"):
                    runtime.prepare_capture_scene(value)
            with pytest.raises(ValueError, match="aged before"):
                runtime.prepare_capture_scene(value)
            assert runtime._journal.events == journal
            tick(runtime, clock)
            revision = preview["request"]
            original_revise = runtime.revise_scene

            def lost(v):
                original_revise(v)
                raise TimeoutError("Accepted revision reply lost")

            monkeypatch.setattr(runtime, "revise_scene", lost)
            code, _ = request(
                server,
                "/configuration",
                raw=canonical(revision),
                token=server.token,
                content_type="application/json",
            )
            assert code == 400
            monkeypatch.setattr(runtime, "revise_scene", original_revise)
            code, raw = request(
                server,
                "/configuration",
                raw=canonical(revision),
                token=server.token,
                content_type="application/json",
            )
            assert code == 200, raw
            ack = json.loads(raw)
            assert runtime._outbox.observations() == original_bytes
            # Current reference initially has no measurement; then one full labelled hand progresses.
            registered = tick(runtime, clock)
            assert registered["posterior"]["used_count"] == 30
            runtime.ingest_webxr(requests[0])
            after_hand = tick(runtime, clock)
            assert after_hand["posterior"]["used_count"] == 55
            context = next(
                c
                for c in after_hand["spatial"]["contexts"]
                if c["frame"] == "capture/new"
            )
            view = runtime.spatial(
                basis=runtime._spatial.basis_sha256,
                context=context["key"],
                condition="declared",
            )
            assert view["pose_status"]["nullity"] == 0
            runtime.ingest_webxr(requests[1])
            after = tick(runtime, clock)
            assert after["posterior"]["used_count"] == 56
            assert after["posterior"]["local_observations"] >= len(old) + 2
            views = [
                runtime.spatial(
                    basis=runtime._spatial.basis_sha256,
                    context=c["key"],
                    condition="declared",
                )
                for c in after["spatial"]["contexts"]
            ]
            final = runtime._spatial
            factor_bytes = runtime._outbox.observations()
            assert factor_bytes[: len(original_bytes)] == original_bytes
            assert all(
                r in [c.data for c in client.read_inputs().claims] for r in oldclaims
            )
            # Reverse original arrival has the same basis and joint calculation; no previous fit input.
            policy = KnownPointSelection(
                KnownPoints(revision["scene"]),
                canonical(revision["definition"]),
                domain=client.scope,
                author=client.origin,
            )
            rows = [pb.Observation.FromString(r) for r in factor_bytes]
            reverse = solve(policy, list(reversed(rows)))
            assert reverse.basis_sha256 == final.basis_sha256
            np.testing.assert_allclose(
                reverse.solve().pose_joint_left,
                final.solve().pose_joint_left,
                atol=1e-9,
            )
            artifact = {
                "before": before,
                "registered": registered,
                "after": after,
                "proposal": value,
                "preview": preview,
                "ack": ack,
                "browser": browser,
                "allSpatial": views,
            }
            owner.set_log_grant(
                client.scope, "observations", client.origin, "read", allowed=False
            )
            clock[0] += 2
            refused = runtime.step()
            assert refused["state"] == "refused"
            local_preview = runtime.prepare_capture_scene(
                dict(
                    value,
                    operation_id="local-only",
                    expected_scene_sha256=ack["scene_sha256"],
                    expected_definition_sha256=ack["definition_sha256"],
                    declaration={**value["declaration"], "frames": {}},
                )
            )
            assert (
                local_preview["review"]["application_refused"]
                and local_preview["review"]["validation_scope"] == "local-only"
            )
            owner.set_log_grant(
                client.scope, "observations", client.origin, "read", allowed=True
            )
            runtime.resume()
            assert tick(runtime, clock)["state"] != "refused"
        with SceneRuntime(client, **args) as runtime:
            assert (
                runtime.revise_scene(revision) == ack
                and runtime._outbox.observations() == factor_bytes
            )
            state = tick(runtime, clock)
            assert state["posterior"]["used_count"] == 56
            np.testing.assert_allclose(
                runtime._spatial.solve().pose_joint_left,
                final.solve().pose_joint_left,
                atol=1e-9,
            )
        (tmp_path / "actual-known-setup-http.json").write_text(json.dumps(artifact))


def test_all_placements_axis_only_and_retained_context_bound():
    client = SimpleNamespace(origin="owner193", scope="scope193")
    scene, definition, _, value, _ = fixture(client)
    current = configuration.initial({"scene_sha256": configuration.digest(scene)})
    many = copy.deepcopy(value)
    hand = many["descriptors"][0]
    many["descriptors"] = [hand | {"group": f"group-{i}"} for i in range(8)] + many[
        "descriptors"
    ][1:]
    many["declaration"]["bindings"] = {
        f"group-{i}": copy.deepcopy(value["declaration"]["bindings"]["capture-hand"])
        for i in range(8)
    } | {"axis": {"up": "feature/up"}}
    revision, _ = prepare(scene, None, definition, current, many, origin=client.origin)
    assert len(revision["scene"]["bindings"]) == len(scene["bindings"]) + 9
    assert len(revision["definition"]["reference_frames"]) == 2
    axis = copy.deepcopy(value)
    axis["descriptors"] = axis["descriptors"][1:]
    axis["declaration"]["bindings"] = {"axis": {"up": "feature/up"}}
    revision, _ = prepare(scene, None, definition, current, axis, origin=client.origin)
    assert "capture-hand" not in revision["scene"]["bindings"]
    graph = SpatialGraph.from_definition(definition)
    registrations = json.loads(definition)["reference_frames"]
    for i in range(14):
        name = f"old/frame{i}"
        graph.add_frame(
            pb.Frame(
                id=name,
                owner=client.origin,
                motion=pb.Frame.STATIC,
                visibility=pb.ENVIRONMENT,
            ),
            SE3(),
        )
        registrations.append(
            {
                "origin": client.origin,
                "native_frame": name,
                "session": "old193",
                "reference": f"old-{i}",
                "generation": 0,
                "frame": name,
            }
        )
    graph.bind_reference_frames(registrations)
    fifteen = graph.definition_bytes()
    proposal = copy.deepcopy(value)
    proposal["expected_definition_sha256"] = hashlib.sha256(fifteen).hexdigest()
    result, _ = prepare(scene, None, fifteen, current, proposal, origin=client.origin)
    assert len(result["definition"]["reference_frames"]) == 16
    name = "old/last"
    graph.add_frame(
        pb.Frame(
            id=name,
            owner=client.origin,
            motion=pb.Frame.STATIC,
            visibility=pb.ENVIRONMENT,
        ),
        SE3(),
    )
    registrations.append(
        {
            "origin": client.origin,
            "native_frame": name,
            "session": "old193",
            "reference": "old-last",
            "generation": 0,
            "frame": name,
        }
    )
    graph.bind_reference_frames(registrations)
    sixteen = graph.definition_bytes()
    graph.seal_private_history()
    proposal["expected_definition_sha256"] = hashlib.sha256(sixteen).hexdigest()
    with pytest.raises(ValueError, match="16 retained"):
        prepare(scene, None, sixteen, current, proposal, origin=client.origin)
