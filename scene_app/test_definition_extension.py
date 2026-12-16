"""Atomic numerical frame extension through the existing continuous application."""

import copy
import hashlib
import json
from contextlib import closing
from urllib.parse import urlencode, urlparse

import numpy as np
import pytest
from nestbox.correspondence import CorrespondenceClient
from nestbox.geometry import SE3
from nestbox.schema import correspondence as validation
from nestbox.schema import model_pb2 as pb
from nestbox.schema.reference_frames import FIELDS, context
from nestbox.solver.spatial import SpatialGraph
from nestbox_substrate_reference import ContributionStore, TrustedLabAuthentication
from nestbox_substrate_reference.channels import ReferenceChannels
from nestbox_substrate_reference.remote import RemoteResearchService

from observation_ingest.test_delivery import authority
from reconcile.core import canonical
from scene_app import configuration
from scene_app.runtime import EMPTY, SceneRuntime
from scene_app.server import Server
from scene_app.test_configuration import new_reference, revision
from scene_app.test_runtime import configured, request, tick


def extended(args, rows):
    # Unlike the earlier preallocated-frame fixture, startup keeps the OLD definition.
    modified = copy.deepcopy(args)
    scene = new_reference(modified, rows)
    graph = SpatialGraph.from_definition(modified["definition"])
    graph.bind_reference_frames(
        [
            dict(zip(FIELDS, context(row), strict=True)) | {"frame": row.native_frame}
            for row in rows
        ]
    )
    definition = graph.definition_bytes()
    graph.seal_private_history()
    return scene, definition


def extension(runtime, scene, definition):
    return revision(runtime, scene, "extension190") | {
        "definition": json.loads(definition),
        "expected_definition_sha256": hashlib.sha256(runtime._definition).hexdigest(),
    }


@pytest.mark.parametrize("order", [(0, 1), (1, 0)])
def test_definition_extension_partial_claims_and_original_reconstruction(
    tmp_path, monkeypatch, order
):
    with closing(
        ContributionStore(
            tmp_path / "new.sqlite", authenticator=TrustedLabAuthentication()
        )
    ) as store:
        _, client, args, rows, clock = configured(
            store, tmp_path, monkeypatch, proposal_limit=1
        )
        scene, definition = extended(args, rows)
        with SceneRuntime(client, **args) as runtime:
            for i in order:
                runtime.ingest(validation.observation(rows[i]))
                state = tick(runtime, clock)
                if i == 0:
                    assert state["calculation"]["snapshot"]["solver"] is not None
            old = client.read_inputs()
            value = extension(runtime, scene, definition)
            ack = runtime.revise_scene(value)
            assert ack["definition_sha256"] == hashlib.sha256(definition).hexdigest()
            assert runtime.status()["posterior"]["used_count"] == 8
            assert runtime.status()["calculation"] is None
            assert client.read_inputs() == old
            partial = tick(runtime, clock)
            assert partial["calculation"]["snapshot"]["factor_count"] == 4
            assert partial["calculation"]["snapshot"]["solver"] is not None
            assert partial["posterior"]["desired_claims"] == 2
            final = tick(runtime, clock)
            exact = client.read_inputs()
            assert exact.observations == old.observations
            assert {r.data for r in old.claims} <= {r.data for r in exact.claims}
            selected = pb.ClaimSelection.FromString(exact.selection)
            new_claims = [
                pb.CorrespondenceClaim.FromString(r.data)
                for r in exact.claims
                if pb.CorrespondenceClaim.FromString(r.data).id in selected.claims
            ]
            assert all(
                c.definition_sha256 == ack["definition_sha256"] for c in new_claims
            )
            result = client.estimate_current(definition).result
            # Ordinary later scene edits retain the extended numerical definition.
            scene = copy.deepcopy(scene)
            scene["id"] += "-later"
            later = runtime.revise_scene(revision(runtime, scene, "later190"))
            assert later["definition_sha256"] == ack["definition_sha256"]
            assert runtime.revise_scene(value) == ack
        with SceneRuntime(client, **args) as rebuilt:
            assert rebuilt._definition == definition
            assert rebuilt.revise_scene(value) == ack
            current = tick(rebuilt, clock)
            assert current["posterior"]["used_count"] == 8
            current = tick(rebuilt, clock)
            restored = client.estimate_current(definition).result
            for name, pose in result.poses:
                np.testing.assert_allclose(dict(restored.poses)[name], pose, atol=1e-8)
            assert current["configuration"] == {
                k: v for k, v in later.items() if k != "accepted"
            }
            assert (
                final["posterior"]["probabilities"]
                == current["posterior"]["probabilities"]
            )


def test_extension_refuses_mutation_and_bounds_without_touching_journal(
    tmp_path, monkeypatch
):
    with closing(
        ContributionStore(
            tmp_path / "new.sqlite", authenticator=TrustedLabAuthentication()
        )
    ) as store:
        _, client, args, rows, clock = configured(store, tmp_path, monkeypatch)
        scene, definition = extended(args, rows)
        with SceneRuntime(client, **args) as runtime:
            runtime.ingest(validation.observation(rows[0]))
            tick(runtime, clock)
            original = runtime._journal.path.read_bytes()
            good = extension(runtime, scene, definition)
            variants = []
            bad = copy.deepcopy(good)
            bad["definition"]["reference_frames"] = [
                r
                for r in bad["definition"]["reference_frames"]
                if r["frame"] != rows[0].native_frame
            ]
            variants.append(bad)
            for field in (
                "epoch",
                "domain",
                "model_id",
                "gauge",
                "landmarks",
                "fixed_landmarks",
            ):
                bad = copy.deepcopy(good)
                bad["definition"][field] = (
                    [] if isinstance(bad["definition"][field], list) else "changed"
                )
                variants.append(bad)
            bad = copy.deepcopy(good)
            bad["definition"]["frames"][1]["initial"][3] += 1
            variants.append(bad)
            bad = copy.deepcopy(good)
            bad["expected_definition_sha256"] = "0" * 64
            variants.append(bad)
            graph = SpatialGraph.from_definition(definition)
            for i in range(126):
                graph.add_frame(
                    pb.Frame(
                        id=f"extra/f{i}",
                        owner="owner",
                        motion=pb.Frame.STATIC,
                        visibility=pb.ENVIRONMENT,
                    ),
                    SE3(),
                )
            bad = copy.deepcopy(good)
            bad["definition"] = json.loads(graph.definition_bytes())
            variants.append(bad)
            for bad in variants:
                with pytest.raises(ValueError):
                    runtime.revise_scene(bad)
                assert runtime._journal.path.read_bytes() == original
                assert runtime._definition == args["definition"]
            runtime.revise_scene(good)
            new = copy.deepcopy(good)
            new["operation_id"] = "illegal-rebind"
            new["expected_scene_sha256"] = runtime.status()["configuration"][
                "scene_sha256"
            ]
            new["expected_definition_sha256"] = hashlib.sha256(definition).hexdigest()
            new["definition"]["reference_frames"][0]["session"] += "changed"
            with pytest.raises(ValueError, match="removed or rebound"):
                runtime.revise_scene(new)
            with pytest.raises(ValueError, match="reused"):
                runtime.revise_scene(good | {"geometry": {}})


def test_http_extension_lost_ack_outage_restart_and_grant_latch(tmp_path, monkeypatch):
    db = tmp_path / "new-http.sqlite"
    states, spatial = {}, []
    with authority(db) as (child, endpoint):
        owner, client, args, rows, clock = configured(
            RemoteResearchService(endpoint), tmp_path, monkeypatch, proposal_limit=1
        )
        scene, definition = extended(args, rows)
        with SceneRuntime(client, **args) as runtime, Server(runtime) as server:
            for row in rows:
                runtime.ingest(validation.observation(row))
            states["before"] = tick(runtime, clock)
            value = extension(runtime, scene, definition)
            old = client.read_inputs()
            original = runtime.revise_scene

            def lost(request):
                original(request)
                raise TimeoutError("Accepted extension reply lost")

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
            ack = configuration.receipt(runtime._journal.events[-1])
            for _ in range(3):
                states["after"] = tick(runtime, clock)
            for ctx in states["after"]["spatial"]["contexts"]:
                query = urlencode(
                    {
                        "basis": states["after"]["posterior"]["basis_sha256"],
                        "context": ctx["key"],
                        "condition": states["after"]["posterior"]["best"],
                        "offset": 0,
                    }
                )
                code, raw = request(server, "/spatial?" + query)
                assert code == 200
                spatial.append(json.loads(raw))
            exact = client.read_inputs()
            child.kill()
            child.wait(timeout=5)
            states["offline"] = tick(runtime, clock)
            assert states["offline"]["posterior"]["used_count"] == 8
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
            runtime.reconnect(client)
            assert runtime.step()["state"] == "refused"
            runtime.resume()
            states["resumed"] = tick(runtime, clock)
    (tmp_path / "actual-definition-http.json").write_text(
        json.dumps({"states": states, "request": value, "ack": ack, "spatial": spatial})
    )


@pytest.mark.parametrize("known", [False, True])
def test_future_capture_requires_exact_registration_before_queue_acceptance(
    tmp_path, monkeypatch, known
):
    from observation_ingest.test_delivery import setup
    from observation_ingest.webxr import observation
    from scene_app.test_capture import browser
    from scene_app.test_capture import configured as capture_configured

    samples = browser(tmp_path)
    with closing(
        ContributionStore(
            tmp_path / "new-capture.sqlite", authenticator=TrustedLabAuthentication()
        )
    ) as store:
        _, client = setup(store)
        args, raws, _clock = capture_configured(
            client, tmp_path / "capture-app", samples
        )
        if known:
            args["scene"] = {
                "format": "labspace-known-point-scene-v1",
                "id": "explicit-capture191",
                "bindings": copy.deepcopy(
                    next(iter(args["scene"]["conditions"].values()))["bindings"]
                ),
            }
        _, original = observation(raws[0], origin=client.origin, scope=client.scope)
        graph = SpatialGraph.from_definition(args["definition"])
        graph.bind_reference_frames(
            [
                dict(zip(FIELDS, context(original), strict=True))
                | {"frame": original.native_frame}
            ]
        )
        args["definition"] = graph.definition_bytes()
        graph.seal_private_history()
        with SceneRuntime(client, **args) as runtime:
            assert runtime.ingest_webxr(raws[0])["added"]
            before = runtime._outbox.observations()
            future = json.loads(raws[0])
            future["sample"]["reference"] = "fresh-reset-reference"
            future["sample"]["generation"] = 1
            future["sample"]["id"] = "fresh-original190"
            with pytest.raises(ValueError, match="registered"):
                runtime.ingest_webxr(canonical(future))
            future["profile"]["frame"] = "sensor/new"
            with pytest.raises(ValueError, match="already exist"):
                runtime.ingest_webxr(canonical(future))
            assert runtime._outbox.observations() == before
            graph = SpatialGraph.from_definition(args["definition"])
            graph.add_frame(
                pb.Frame(
                    id="sensor/new",
                    owner="owner",
                    motion=pb.Frame.STATIC,
                    visibility=pb.ENVIRONMENT,
                ),
                SE3(),
            )
            _, new_original = observation(
                canonical(future), origin=client.origin, scope=client.scope
            )
            table = json.loads(args["definition"])["reference_frames"]
            table.append(
                dict(zip(FIELDS, context(new_original), strict=True))
                | {"frame": new_original.native_frame}
            )
            graph.bind_reference_frames(table)
            raw_definition = graph.definition_bytes()
            graph.seal_private_history()
            scene = copy.deepcopy(args["scene"])
            # This fixture supplies explicit finite pose priors; production does not copy them.
            if not known:
                scene.pop("site_profile")
                for condition in scene["conditions"].values():
                    pose = copy.deepcopy(condition["frames"]["sensor/frame"])
                    pose.update(reference=new_original.reference, generation=1)
                    condition["frames"]["sensor/new"] = pose
            value = extension(runtime, scene, raw_definition)
            runtime.revise_scene(value)
            assert runtime.ingest_webxr(canonical(future))["added"]
            assert runtime._outbox.observations()[0] == before[0]
            assert not runtime.ingest_webxr(raws[0])["added"]
            current = runtime._policy.prepare(
                EMPTY,
                local_observations=runtime._outbox.observations(),
            )[0]
            assert len(current.used) == 50
            assert len(runtime.status()["registered_references"]) == 2
