"""Explicit revisions through real originals, claims, HTTP and owned journals."""

import copy
import json
from contextlib import closing

import numpy as np
import pytest
from nestbox.geometry import SE3
from nestbox.net.substrate import Unreachable
from nestbox.schema import correspondence as validation
from nestbox.schema import model_pb2 as pb
from nestbox.solver.spatial import SpatialGraph
from nestbox_substrate_reference import ContributionStore, TrustedLabAuthentication
from nestbox_substrate_reference.remote import RemoteResearchService

from observation_ingest.test_delivery import authority
from reconcile.core import canonical
from scene_app.runtime import SceneRuntime
from scene_app.server import Server
from scene_app.test_runtime import configured, request, tick


def revision(runtime, scene, key="revision-1", geometry=None):
    return {
        "operation_id": key,
        "expected_scene_sha256": runtime.status()["configuration"]["scene_sha256"],
        "scene": scene,
        "geometry": geometry,
    }


def new_reference(args, rows):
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
    args["definition"] = graph.definition_bytes()
    graph.seal_private_history()
    rows[1].native_frame = "sensor/new"
    rows[1].reference = "new-original-reference"
    rows[1].reference_generation = 3
    scene = copy.deepcopy(args["scene"])
    scene["id"] = "explicit-reference-revision173"
    for condition in scene["conditions"].values():
        pose = copy.deepcopy(condition["frames"]["sensor/frame"])
        pose.update(reference=rows[1].reference, generation=3)
        condition["frames"]["sensor/new"] = pose
    return scene


@pytest.mark.parametrize("order", [(0, 1), (1, 0)])
def test_new_reference_revision_preserves_originals_and_eventual_result(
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
        scene = new_reference(args, rows)
        with SceneRuntime(client, **args) as runtime:
            for index in order:
                runtime.ingest(validation.observation(rows[index]))
                early = tick(runtime, clock)
                if index == 0:
                    assert early["calculation"]["snapshot"]["solver"] is not None
            assert early["posterior"]["used_count"] == 4
            assert early["posterior"]["waiting_count"] == 4
            old_inputs = client.read_inputs()
            value = revision(runtime, scene)
            ack = runtime.revise_scene(value)
            immediate = runtime.status()
            assert immediate["posterior"]["used_count"] == 8
            assert immediate["posterior"]["best"] == "b"
            assert immediate["calculation"] is None
            assert (
                client.read_inputs() == old_inputs
            )  # Revision itself never writes remotely.
            for _ in range(4):
                final = tick(runtime, clock)
            assert final["calculation"]["snapshot"]["solver"] is not None
            selected = client.read_inputs()
            assert selected.observations == old_inputs.observations
            assert {r.data for r in old_inputs.claims} <= {
                r.data for r in selected.claims
            }
            expected = runtime._policy.prepare(selected, local_observations=())[0]
            assert final["posterior"]["basis_sha256"] == expected.basis_sha256
            estimate = client.estimate_current(args["definition"])
            old_pose = dict(estimate.result.poses)
            # A detached returned acknowledgement cannot alter reconstruction.
            ack_copy = copy.deepcopy(ack)
            ack["scene_sha256"] = "bad"
        with SceneRuntime(client, **args) as rebuilt:
            assert rebuilt.revise_scene(value) == ack_copy
            resumed = tick(rebuilt, clock)
            assert (
                resumed["posterior"]["probabilities"]
                == final["posterior"]["probabilities"]
            )
            assert (
                resumed["posterior"]["basis_sha256"]
                == final["posterior"]["basis_sha256"]
            )
            assert client.read_inputs() == selected
            new_pose = dict(client.estimate_current(args["definition"]).result.poses)
            for name, prior_pose in old_pose.items():
                np.testing.assert_allclose(new_pose[name], prior_pose, atol=1e-8)
        (tmp_path / "states.json").write_text(
            json.dumps(
                {
                    "initial": early,
                    "revised": immediate,
                    "final": final,
                    "ack": ack_copy,
                    "request": value,
                }
            )
        )


def test_http_lost_revision_reply_authority_restart_and_permission_latch(
    tmp_path, monkeypatch
):
    db = tmp_path / "new-http.sqlite"
    states, spatial = {}, []

    def capture(runtime, server, state):
        from urllib.parse import urlencode

        for context in state["spatial"]["contexts"]:
            query = urlencode(
                {
                    "basis": state["posterior"]["basis_sha256"],
                    "context": context["key"],
                    "condition": state["posterior"]["best"],
                    "offset": 0,
                }
            )
            code, raw = request(server, "/spatial?" + query)
            assert code == 200
            spatial.append(json.loads(raw))

    with authority(db) as (child, endpoint):
        owner, client, args, rows, clock = configured(
            RemoteResearchService(endpoint), tmp_path, monkeypatch
        )
        scene = new_reference(args, rows)
        with SceneRuntime(client, **args) as runtime, Server(runtime) as server:
            for row in rows:
                runtime.ingest(validation.observation(row))
            states["before"] = tick(runtime, clock)
            capture(runtime, server, states["before"])
            value = revision(runtime, scene)
            raw = canonical(value)
            token = server.token
            assert request(server, "/configuration", raw=raw)[0] == 403
            assert (
                request(
                    server,
                    "/configuration",
                    raw=raw,
                    token=token,
                    origin="http://wrong.invalid",
                    content_type="application/json",
                )[0]
                == 403
            )
            assert request(server, "/configuration", raw=raw, token=token)[0] == 400
            original = runtime.revise_scene

            def lost(value):
                original(value)
                raise TimeoutError("Reply lost after actual durable revision")

            monkeypatch.setattr(runtime, "revise_scene", lost)
            assert (
                request(
                    server,
                    "/configuration",
                    raw=raw,
                    token=token,
                    content_type="application/json",
                )[0]
                == 400
            )
            monkeypatch.setattr(runtime, "revise_scene", original)
            code, reply = request(
                server,
                "/configuration",
                raw=raw,
                token=token,
                content_type="application/json",
            )
            assert code == 200
            ack = json.loads(reply)
            assert ack["revision"] == 1 and len(runtime._journal.events) == 2
            for _ in range(3):
                states["after"] = tick(runtime, clock)
            capture(runtime, server, states["after"])
            exact = client.read_inputs()
            child.kill()
            child.wait(timeout=5)
            states["offline"] = tick(runtime, clock)
            assert states["offline"]["posterior"]["used_count"] == 8
            assert states["offline"]["posterior"]["evidence_scope"] == "local-only"
    from urllib.parse import urlparse

    with authority(db, port=urlparse(endpoint).port) as (_, endpoint):
        from nestbox.correspondence import CorrespondenceClient
        from nestbox_substrate_reference.channels import ReferenceChannels

        service = RemoteResearchService(endpoint)
        client = CorrespondenceClient(
            ReferenceChannels(service.connect("node/" + client.origin)), client.scope
        )
        with SceneRuntime(client, **args) as runtime:
            states["restarted"] = tick(runtime, clock)
            assert client.read_inputs() == exact
            assert runtime.revise_scene(value) == ack
            owner = service.connect("person/owner144")
            owner.set_log_grant(
                client.scope, "observations", client.origin, "read", allowed=False
            )
            assert runtime.step()  # Existing cadence; advance below to inspect refusal.
            clock[0] += 2
            assert runtime.step()["state"] == "refused"
            changed = copy.deepcopy(scene)
            changed["id"] = "explicit-correction173"
            runtime.revise_scene(revision(runtime, changed, "revision-2"))
            states["denied"] = runtime.status()
            assert (
                states["denied"]["state"] == "refused"
                and states["denied"]["posterior"] is None
            )
            owner.set_log_grant(
                client.scope, "observations", client.origin, "read", allowed=True
            )
            runtime.reconnect(client)
            assert runtime.step()["state"] == "refused"
            runtime.resume()
            states["resumed"] = tick(runtime, clock)
            assert states["resumed"]["configuration"]["revision"] == 2
    (tmp_path / "actual-revision-http.json").write_text(
        json.dumps({"states": states, "ack": ack, "request": value, "spatial": spatial})
    )


def test_invalid_revisions_preserve_running_model_and_pending_measurements(
    tmp_path, monkeypatch
):
    with closing(
        ContributionStore(
            tmp_path / "new.sqlite", authenticator=TrustedLabAuthentication()
        )
    ) as store:
        _, client, args, rows, clock = configured(store, tmp_path, monkeypatch)
        with SceneRuntime(client, **args) as runtime:
            runtime.ingest(validation.observation(rows[0]))
            tick(runtime, clock)
            before = runtime.status()
            journal = runtime._journal.path.read_bytes()
            variants = []
            changed = copy.deepcopy(args["scene"])
            changed["shared"]["shared159"][0][0] *= 2
            variants.append(revision(runtime, changed))
            changed = copy.deepcopy(args["scene"])
            changed["features"]["feature/a0"]["point"][0] += 0.1
            variants.append(revision(runtime, changed))
            changed = revision(runtime, args["scene"])
            changed["expected_scene_sha256"] = "f" * 64
            variants.append(changed)
            changed = revision(runtime, args["scene"])
            changed["scene"]["id"] = "x" * (2 * 1024 * 1024)
            variants.append(changed)
            for value in variants:
                with pytest.raises((ValueError, KeyError)):
                    runtime.revise_scene(value)
                assert runtime.status() == before
                assert runtime._journal.path.read_bytes() == journal


def test_unknown_durable_write_requires_reopen_not_resume(tmp_path, monkeypatch):
    with closing(
        ContributionStore(
            tmp_path / "new.sqlite", authenticator=TrustedLabAuthentication()
        )
    ) as store:
        _, client, args, rows, clock = configured(store, tmp_path, monkeypatch)
        with SceneRuntime(client, **args) as runtime:
            runtime.ingest(validation.observation(rows[0]))
            tick(runtime, clock)
            value = revision(runtime, args["scene"])
            original = runtime._journal.append

            def lost(event):
                original(event)
                raise OSError("Lost after actual fsync")

            monkeypatch.setattr(runtime._journal, "append", lost)
            with pytest.raises(OSError):
                runtime.revise_scene(value)
            assert runtime.status()["posterior"] is None
            with pytest.raises(ValueError, match="Reopen"):
                runtime.resume()
            with pytest.raises(ValueError, match="Reopen"):
                runtime.revise_scene(value)
        with SceneRuntime(client, **args) as runtime:
            assert runtime.revise_scene(value)["revision"] == 1
            assert tick(runtime, clock)["posterior"]["best"] == "a"


def test_history_corruption_changed_retries_and_bounds(tmp_path, monkeypatch):
    with closing(
        ContributionStore(
            tmp_path / "new.sqlite", authenticator=TrustedLabAuthentication()
        )
    ) as store:
        _, client, args, _, _ = configured(store, tmp_path, monkeypatch)
        with SceneRuntime(client, **args) as runtime:
            first = revision(runtime, args["scene"])
            ack = runtime.revise_scene(first)
            bad = copy.deepcopy(first)
            bad["scene"]["id"] = "changed"
            with pytest.raises(ValueError, match="reused"):
                runtime.revise_scene(bad)
            for index in range(2, 33):
                runtime.revise_scene(revision(runtime, args["scene"], str(index)))
            assert runtime.revise_scene(first) == ack
            with pytest.raises(ValueError, match="full"):
                runtime.revise_scene(revision(runtime, args["scene"], "33"))
            path = runtime._journal.path
        raw = path.read_bytes()
        lines = raw.splitlines()
        event = json.loads(lines[2])
        event["event"]["request"]["scene"]["id"] = "rewritten"
        lines[2] = canonical(event)
        path.write_bytes(b"\n".join(lines) + b"\n")
        with pytest.raises(ValueError, match="history changed"):
            SceneRuntime(client, **args)


def test_revision_validation_age_and_reentry(tmp_path, monkeypatch):
    with closing(
        ContributionStore(
            tmp_path / "new.sqlite", authenticator=TrustedLabAuthentication()
        )
    ) as store:
        _, client, args, rows, clock = configured(store, tmp_path, monkeypatch)
        with SceneRuntime(client, **args) as runtime:
            runtime.ingest(validation.observation(rows[0]))
            tick(runtime, clock)
            original = runtime._build_configuration

            def slow(value):
                result = original(value)
                prepare = result[1].prepare

                def aged(*a, **kw):
                    with pytest.raises(RuntimeError):
                        runtime.revise_scene(value)
                    out = prepare(*a, **kw)
                    clock[0] += 6
                    return out

                result[1].prepare = aged
                return result

            monkeypatch.setattr(runtime, "_build_configuration", slow)
            with pytest.raises(ValueError, match="aged"):
                runtime.revise_scene(revision(runtime, args["scene"]))
            assert len(runtime._journal.events) == 1


def test_offline_revision_does_not_bypass_availability_backoff(tmp_path, monkeypatch):
    with closing(
        ContributionStore(
            tmp_path / "new.sqlite", authenticator=TrustedLabAuthentication()
        )
    ) as store:
        _, client, args, rows, clock = configured(store, tmp_path, monkeypatch)
        with SceneRuntime(client, **args) as runtime:
            runtime.ingest(validation.observation(rows[0]))

            def unavailable(*a, **kw):
                raise Unreachable("offline")

            monkeypatch.setattr(client, "read_inputs", unavailable)
            tick(runtime, clock)
            before = runtime.status()["retry_after_seconds"]
            runtime.revise_scene(revision(runtime, args["scene"]))
            state = runtime.status()
            assert state["posterior"]["evidence_scope"] == "local-only"
            assert state["retry_after_seconds"] == before


def test_revision_preserves_component_backoff_and_input_history(tmp_path, monkeypatch):
    with closing(
        ContributionStore(
            tmp_path / "new.sqlite", authenticator=TrustedLabAuthentication()
        )
    ) as store:
        _, client, args, rows, clock = configured(store, tmp_path, monkeypatch)
        counts = {"lease": 0, "estimate": 0}

        def unavailable(name):
            def call(*a, **kw):
                counts[name] += 1
                raise Unreachable("temporarily unavailable")

            return call

        monkeypatch.setattr(client, "claim_reconciler", unavailable("lease"))
        monkeypatch.setattr(client, "estimate_current", unavailable("estimate"))
        with SceneRuntime(client, **args) as runtime:
            runtime.ingest(validation.observation(rows[0]))
            tick(runtime, clock)
            state = tick(runtime, clock)
            assert counts == {"lease": 2, "estimate": 2}
            reader = runtime._reader.current_inputs()
            runtime.revise_scene(revision(runtime, args["scene"]))
            assert runtime._reader.current_inputs() == reader
            clock[0] += 1
            runtime.step()
            assert counts == {"lease": 2, "estimate": 2}
            assert state["selection"]["retry_after_seconds"] == 2
