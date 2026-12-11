"""Rigid-site scenes through original ingress, real authority and continuous app."""

import copy
import json
from urllib.parse import urlencode, urlparse

import numpy as np
import pytest
from nestbox.correspondence import CorrespondenceClient
from nestbox.geometry import SE3
from nestbox.net.substrate import Capabilities
from nestbox.schema import correspondence as validation
from nestbox.schema import model_pb2 as pb
from nestbox.solver.spatial import SpatialGraph
from nestbox_substrate_reference.channels import ReferenceChannels
from nestbox_substrate_reference.remote import RemoteResearchService

from observation_ingest.receipts import JOINTS, observation
from observation_ingest.test_delivery import authority, noise, packet, row, setup
from reconcile_plugins.site_scene import compile_scene
from reconcile_plugins.test_site_scene import declaration
from scene_app.runtime import SceneRuntime
from scene_app.server import Server
from scene_app.test_runtime import request, tick


def material(client, directory, *, wire_frame=False):
    rows = [row(i, session="original-site174") for i in range(2)]
    template = declaration(slots=JOINTS)["template"]
    uncertainties, observations = {}, []
    for i, r in enumerate(rows):
        r["view_id"] = f"position-{i}"
        r["reference"]["generation"] = 3
        r["site_id"] = (
            "front"  # Intentionally wrong for the first position; audit only.
        )
        uncertainties[r["id"]] = noise()
        for joint in r["joints"]:
            joint["position_m"] = (
                np.array(template[joint["name"]]) + [0, 0, 0.384 * i]
            ).tolist()
        for n in uncertainties[r["id"]]["joints"].values():
            n["shared"][0]["id"] = "common174"
        _, raw = observation(
            r, uncertainties[r["id"]], origin=client.origin, scope=client.scope
        )
        observations.append(pb.Observation.FromString(raw))
    if wire_frame:
        # Independently constructed synthetic wire observations use the same
        # declared frame across the two separately owned test authorities.
        for value in observations:
            value.native_frame = "synthetic/site-frame174"
    d = declaration(tuple(o.group for o in observations), JOINTS)
    pose = d["frame_hypotheses"]["upright"]["frames"].pop("sensor/frame")
    pose.update(reference=observations[0].reference, generation=3)
    d["frame_hypotheses"]["upright"]["frames"][observations[0].native_frame] = pose
    scene = compile_scene(d)
    frame = lambda name: pb.Frame(
        id=name, owner="owner", motion=pb.Frame.STATIC, visibility=pb.ENVIRONMENT
    )
    graph = SpatialGraph(
        client.scope,
        pb.Epoch(id="synthetic174", start_ns=1000, end_ns=9000),
        "synthetic144",
        frame("lab/world"),
    )
    graph.add_frame(frame(observations[0].native_frame), SE3())
    for name, feature in scene["features"].items():
        graph.add_landmark(
            pb.Landmark(
                id=name,
                parent_frame="lab/world",
                kind=pb.Landmark.POINT,
                parameters=feature["point"],
                visibility=pb.ENVIRONMENT,
            ),
            estimated=False,
        )
    definition = graph.definition_bytes()
    graph.seal_private_history()
    clock = [100.0]
    args = {
        "directory": directory,
        "scene": scene,
        "definition": definition,
        "capabilities": Capabilities("workstation", True),
        "standing": "always_on",
        "clock": lambda: clock[0],
        "observation_limit": 1,
        "proposal_limit": 1,
    }
    return args, rows, uncertainties, observations, clock


def grant(owner, client):
    owner.set_role_grant(client.scope, "reconciler", client.origin, allowed=True)
    owner.set_register_grant(
        client.scope, "claim-selection", client.origin, "write", allowed=True
    )


def capture(runtime, server, state, artifacts):
    code, raw = request(server, "/state")
    assert code == 200
    assert json.loads(raw) == state
    for condition in state["posterior"]["probabilities"]:
        q = urlencode(
            {
                "basis": state["posterior"]["basis_sha256"],
                "context": state["spatial"]["contexts"][0]["key"],
                "condition": condition,
                "offset": 0,
            }
        )
        code, raw = request(server, "/spatial?" + q)
        assert code == 200
        artifacts.append(json.loads(raw))


def test_actual_site_app_revision_order_restart_outage_and_permission(tmp_path):
    finals, poses = [], []
    artifacts, states = [], {}
    for index, order in enumerate(((0, 1), (1, 0))):
        root = tmp_path / str(index)
        root.mkdir()
        db = root / "new-authority.sqlite"
        with authority(db) as (child, endpoint):
            service = RemoteResearchService(endpoint)
            owner, client = setup(service)
            grant(owner, client)
            args, _, _, observations, clock = material(
                client, root / "application", wire_frame=True
            )
            for i, o in enumerate(observations):
                o.acquired_ns = (
                    2000 + i
                )  # Explicit artificial mapped times for this test.
                o.time_uncertainty_ns = 0
            originals = tuple(validation.observation(o) for o in observations)
            with SceneRuntime(client, **args) as runtime, Server(runtime) as server:
                for n, i in enumerate(order):
                    assert runtime.ingest(originals[i])
                    early = tick(runtime, clock)
                    assert early["calculation"]["snapshot"]["solver"] is not None
                    if index == 0:
                        states["first" if n == 0 else "revised"] = early
                        capture(runtime, server, early, artifacts)
                    if n == 0 and index == 0:
                        assert (
                            early["posterior"]["interpretation"]["positions"][
                                observations[0].group
                            ]["site"]
                            == "front"
                        )
                for _ in range(3):
                    final = tick(runtime, clock)
                positions = final["posterior"]["interpretation"]["positions"]
                assert positions[observations[0].group]["site"] == "rear"
                assert positions[observations[1].group]["site"] == "front"
                exact = client.read_inputs()
                assert {x.data for x in exact.observations} == set(originals)
                if index == 0:
                    assert len(exact.claims) == 3  # Earlier provisional claim retained.
                finals.append(final["posterior"])
                poses.append(
                    dict(client.estimate_current(args["definition"]).result.poses)
                )
                if index == 0:
                    child.kill()
                    child.wait(timeout=5)
                    states["offline"] = tick(runtime, clock)
                    assert (
                        states["offline"]["posterior"]["evidence_scope"] == "local-only"
                    )
                    assert states["offline"]["posterior"]["used_count"] == 50
                    capture(runtime, server, states["offline"], artifacts)
        # Same owned authority DB and its just-closed port, not a historical fixture.
        with authority(db, port=urlparse(endpoint).port) as (_, endpoint):
            service = RemoteResearchService(endpoint)
            restored_client = CorrespondenceClient(
                ReferenceChannels(service.connect("node/" + client.origin)),
                client.scope,
            )
            with (
                SceneRuntime(restored_client, **args) as runtime,
                Server(runtime) as server,
            ):
                resumed = tick(runtime, clock)
                assert (
                    resumed["posterior"]["basis_sha256"]
                    == final["posterior"]["basis_sha256"]
                )
                assert restored_client.read_inputs() == exact
                if index == 0:
                    states["restarted"] = resumed
                    capture(runtime, server, resumed, artifacts)
                    owner = service.connect("person/owner144")
                    owner.set_log_grant(
                        client.scope,
                        "observations",
                        client.origin,
                        "read",
                        allowed=False,
                    )
                    clock[0] += 2
                    states["denied"] = runtime.step()
                    assert (
                        states["denied"]["state"] == "refused"
                        and states["denied"]["posterior"] is None
                    )
                    owner.set_log_grant(
                        client.scope,
                        "observations",
                        client.origin,
                        "read",
                        allowed=True,
                    )
                    runtime.reconnect(restored_client)
                    assert runtime.step()["state"] == "refused"
                    runtime.resume()
                    states["resumed"] = tick(runtime, clock)
    assert finals[0]["basis_sha256"] == finals[1]["basis_sha256"]
    assert finals[0]["probabilities"] == finals[1]["probabilities"]
    for key in poses[0]:
        np.testing.assert_allclose(poses[0][key], poses[1][key], atol=1e-8)
    (tmp_path / "actual-site-http.json").write_text(
        json.dumps({"states": states, "spatial": artifacts})
    )


def test_receipted_positions_keep_native_time_and_raw_labels_audit_only(tmp_path):
    with authority(tmp_path / "new-native.sqlite") as (_, endpoint):
        owner, client = setup(RemoteResearchService(endpoint))
        grant(owner, client)
        args, rows, uncertainties, observations, clock = material(
            client, tmp_path / "application"
        )
        original_rows = copy.deepcopy(rows)
        packet_path, receipt_path = packet(tmp_path, rows)
        with SceneRuntime(client, **args) as runtime:
            added = runtime.ingest_packet_bytes(
                packet_path.read_bytes(),
                receipt_path.read_bytes(),
                uncertainties=uncertainties,
                session=rows[0]["session"],
                owner="browser",
            )
            assert added == 2
            result = tick(runtime, clock)
            assert result["posterior"]["used_count"] == 50
            assert (
                result["posterior"]["interpretation"]["positions"][
                    observations[0].group
                ]["site"]
                == "rear"
            )
            assert result["calculation"]["snapshot"]["solver"] is None
            assert result["calculation"]["snapshot"]["state"] == "pending"
            assert runtime._outbox.observations() == tuple(
                validation.observation(o)
                for o in sorted(observations, key=lambda o: o.id)
            )
            assert rows == original_rows
            revised = copy.deepcopy(args["scene"]["site_profile"])
            revised["id"] = "explicit-site-profile-revision174"
            runtime.revise_scene(
                {
                    "operation_id": "site-profile-revision174",
                    "expected_scene_sha256": runtime.status()["configuration"][
                        "scene_sha256"
                    ],
                    "scene": compile_scene(revised),
                    "geometry": None,
                }
            )
            assert runtime.status()["posterior"]["used_count"] == 50
            # Projection checks actual spatial-definition bindings before queue creation.
        with SceneRuntime(client, **args) as rebuilt:
            assert rebuilt.status()["configuration"]["revision"] == 1
            assert (
                tick(rebuilt, clock)["posterior"]["interpretation"]["positions"][
                    observations[0].group
                ]["site"]
                == "rear"
            )
        bad = copy.deepcopy(args)
        bad["directory"] = tmp_path / "bad"
        profile = bad["scene"]["site_profile"]
        profile["sites"]["front"]["transform"][0][3] += 1
        bad["scene"] = compile_scene(profile)
        with pytest.raises(ValueError, match="matching static"):
            SceneRuntime(client, **bad)
        assert not bad["directory"].exists()
