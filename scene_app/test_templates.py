"""Template alternatives in the actual continuous application, with NEW stores."""

import copy
import json
from urllib.parse import urlparse

import numpy as np
import pytest
from nestbox.correspondence import CorrespondenceClient
from nestbox.schema import correspondence as validation
from nestbox.schema import model_pb2 as pb
from nestbox.solver.spatial import SpatialGraph
from nestbox_substrate_reference.channels import ReferenceChannels
from nestbox_substrate_reference.remote import RemoteResearchService

from observation_ingest.test_delivery import authority, setup
from reconcile.core import canonical
from reconcile_plugins.site_scene import compile_scene
from reconcile_plugins.test_joint_scene import complete_rows, coupled
from reconcile_plugins.test_template_scene import alternatives
from scene_app.runtime import SceneRuntime
from scene_app.server import Server
from scene_app.test_capture import browser, configured
from scene_app.test_capture_setup import proposal
from scene_app.test_runtime import request, tick
from scene_app.test_sites import capture, grant, material


def replace_scene(args, declaration):
    scene = compile_scene(declaration)
    graph = SpatialGraph.from_definition(args["definition"])
    for key, feature in scene["features"].items():
        graph.add_landmark(
            pb.Landmark(
                id=key,
                parent_frame="lab/world",
                kind=pb.Landmark.POINT,
                parameters=feature["point"],
                visibility=pb.ENVIRONMENT,
            ),
            estimated=False,
        )
    args.update(scene=scene, definition=graph.definition_bytes())
    graph.seal_private_history()


def templates_material(client, directory, *, joint=False):
    args, _, _, observations, clock = material(client, directory, wire_frame=True)
    d = alternatives(args["scene"]["site_profile"])
    if joint:
        d = coupled(d)
    replace_scene(args, d)
    for i, obs in enumerate(observations):
        obs.acquired_ns = 2000 + i  # Explicit artificial mapped time, never arrival.
        obs.time_uncertainty_ns = 0
        for sample in obs.samples:
            if i == 0:
                sample.noise.covariance.data[:] = (np.eye(3) * 1e-4).ravel().tolist()
            else:
                sample.value[:] = np.array(
                    d["templates"]["extended"]["points"][sample.slot]
                ) + [0, 0, 0.384]
    return args, observations, clock


@pytest.mark.parametrize("joint", [False, True], ids=["independent", "joint"])
def test_actual_http_templates_revise_with_early_solve_order_recovery_and_refusal(
    tmp_path,
    joint,
):
    finals, poses = [], []
    artifacts = {"states": {}, "spatial": []}
    for k, order in enumerate(((0, 1), (1, 0))):
        root = tmp_path / str(k)
        root.mkdir()
        database = root / "new-authority.sqlite"
        with authority(database) as (child, endpoint):
            service = RemoteResearchService(endpoint)
            owner, client = setup(service)
            grant(owner, client)
            args, observations, clock = templates_material(
                client, root / "app", joint=joint
            )
            originals = tuple(validation.observation(o) for o in observations)
            with SceneRuntime(client, **args) as runtime, Server(runtime) as server:
                old_claims = set()
                for n, i in enumerate(order):
                    code, raw = request(
                        server, "/observations", raw=originals[i], token=server.token
                    )
                    assert code == 200, raw
                    state = tick(runtime, clock)
                    assert state["posterior"]["used_count"] == 25 * (n + 1)
                    assert state["calculation"]["snapshot"]["solver"] is not None
                    if k == 0:
                        name = "first" if n == 0 else "revised"
                        artifacts["states"][name] = state
                        before = client.read_inputs()
                        capture(runtime, server, state, artifacts["spatial"])
                        assert client.read_inputs() == before
                        for view in artifacts["spatial"]:
                            selected = view["points"][0]["feature"].split("/", 1)[0]
                            assert len(view["features"]) == 50
                            assert all(
                                f.startswith(selected + "/") for f in view["features"]
                            )
                        interpretation = state["posterior"]["interpretation"]
                        if joint:
                            assert interpretation["prior_kind"] == "explicit-joint"
                        assert interpretation["template"]["choice"] == (
                            "compact" if n == 0 else "extended"
                        )
                        assert interpretation["positions"][observations[0].group][
                            "site"
                        ] == ("front" if n == 0 else "rear")
                        if n == 0:
                            old_claims = {c.data for c in before.claims}
                        else:
                            assert (
                                state["inputs"]["snapshot"]["selection"][
                                    "selected_count"
                                ]
                                == 1
                            )
                for _ in range(3):
                    final = tick(runtime, clock)
                finals.append(final["posterior"])
                poses.append(
                    dict(client.estimate_current(args["definition"]).result.poses)
                )
                exact = client.read_inputs()
                assert {x.data for x in exact.observations} == set(originals)
                assert old_claims <= {c.data for c in exact.claims}
                assert len(runtime._outbox.observations()) == len(originals)
                assert set(runtime._outbox.observations()) == set(originals)
                if k == 0:
                    artifacts["states"]["final"] = final
                    child.kill()
                    child.wait(timeout=5)
                    offline = tick(runtime, clock)
                    artifacts["states"]["offline"] = offline
                    assert offline["posterior"]["evidence_scope"] == "local-only"
                    assert (
                        offline["posterior"]["probabilities"]
                        == final["posterior"]["probabilities"]
                    )
        # Same DB and port ONLY for the authority owned and closed above in this test.
        with authority(database, port=urlparse(endpoint).port) as (_, endpoint):
            service = RemoteResearchService(endpoint)
            restored = CorrespondenceClient(
                ReferenceChannels(service.connect("node/" + client.origin)),
                client.scope,
            )
            with SceneRuntime(restored, **args) as runtime, Server(runtime) as server:
                state = tick(runtime, clock)
                assert state["posterior"] == final["posterior"]
                assert restored.read_inputs() == exact
                if k == 0:
                    artifacts["states"]["restarted"] = state
                    owner = service.connect("person/owner144")
                    owner.set_log_grant(
                        client.scope,
                        "observations",
                        client.origin,
                        "read",
                        allowed=False,
                    )
                    clock[0] += 2
                    denied = runtime.step()
                    artifacts["states"]["denied"] = denied
                    assert denied["state"] == "refused" and denied["posterior"] is None
                    owner.set_log_grant(
                        client.scope,
                        "observations",
                        client.origin,
                        "read",
                        allowed=True,
                    )
                    assert runtime.step()["state"] == "refused"
                    runtime.resume()
                    resumed = tick(runtime, clock)
                    artifacts["states"]["resumed"] = resumed
                    assert (
                        resumed["posterior"]["probabilities"]
                        == final["posterior"]["probabilities"]
                    )
    assert {k: v for k, v in finals[0].items() if k != "input_sha256"} == {
        k: v for k, v in finals[1].items() if k != "input_sha256"
    }
    for key in poses[0]:
        np.testing.assert_allclose(poses[0][key], poses[1][key], atol=1e-8)
    (tmp_path / "actual-template-http.json").write_text(json.dumps(artifacts))


@pytest.mark.parametrize("joint", [False, True], ids=["independent", "joint"])
def test_browser_capture_setup_revision_keeps_all_templates_and_restarts(
    tmp_path, joint
):
    samples = browser(tmp_path)
    with authority(tmp_path / "new-capture.sqlite") as (_, endpoint):
        owner, client = setup(RemoteResearchService(endpoint))
        grant(owner, client)
        args, raws, clock = configured(client, tmp_path / "app", samples)
        declaration = alternatives(args["scene"]["site_profile"])
        if joint:
            declaration = coupled(declaration)
        replace_scene(args, declaration)
        with SceneRuntime(client, **args) as runtime, Server(runtime) as server:
            for raw in raws:
                code, reply = request(
                    server,
                    "/xr-observations",
                    raw=raw,
                    token=server.token,
                    content_type="application/json",
                )
                assert code == 200, reply
            state = tick(runtime, clock)
            assert state["posterior"]["used_count"] == 50
            assert state["calculation"]["snapshot"]["state"] == "pending"
            originals = runtime._outbox.observations()
            assert all(
                not pb.Observation.FromString(raw).HasField("acquired_ns")
                for raw in originals
            )
            value = proposal(
                args["scene"],
                {
                    "frame": "sensor/frame",
                    "reference": samples[0]["sample"]["reference"],
                    "generation": 0,
                    "group": "position-c",
                    "clock": samples[0]["sample"]["clock"],
                },
            )
            if joint:
                value["declaration"]["position"] = {"label": "Explicit placement"}
                extended = copy.deepcopy(declaration)
                extended["positions"][value["descriptor"]["group"]] = value[
                    "declaration"
                ]["position"]
                value["declaration"]["joint_prior"] = complete_rows(extended)
            history = (args["directory"] / "binding.jsonl").read_bytes()
            code, raw = request(
                server,
                "/capture-scene",
                raw=canonical(value),
                token=server.token,
                content_type="application/json",
            )
            assert code == 200, raw
            preview = json.loads(raw)
            revision = preview["request"]
            if joint:
                assert (
                    json.loads(raw)["review"]["previous_joint_prior"]
                    == declaration["joint_prior"]
                )
                assert (
                    revision["scene"]["site_profile"]["joint_prior"]
                    == value["declaration"]["joint_prior"]
                )
            assert (
                revision["scene"]["site_profile"]["templates"]
                == declaration["templates"]
            )
            assert (args["directory"] / "binding.jsonl").read_bytes() == history
            assert runtime.status() == state
            code, raw = request(
                server,
                "/configuration",
                raw=canonical(revision),
                token=server.token,
                content_type="application/json",
            )
            assert code == 200, raw
            ack = json.loads(raw)  # Deliberately treat acknowledgement as lost.
            final = tick(runtime, clock)
            assert final["posterior"]["used_count"] == 50
            assert len(final["posterior"]["probabilities"]) == 16
            assert runtime._outbox.observations() == originals
            if joint:
                (tmp_path / "actual-joint-setup-http.json").write_text(
                    json.dumps(
                        {
                            "before": state,
                            "after": final,
                            "proposal": value,
                            "preview": preview,
                            "ack": ack,
                            "profile": {**samples[0]["profile"], "group": "position-c"},
                        }
                    )
                )
        with SceneRuntime(client, **args) as runtime, Server(runtime) as server:
            code, raw = request(
                server,
                "/configuration",
                raw=canonical(revision),
                token=server.token,
                content_type="application/json",
            )
            assert code == 200 and json.loads(raw) == ack
            restored = tick(runtime, clock)["posterior"]
            # Claim/selection delivery advances the read hash, not the evidence basis.
            assert {k: v for k, v in restored.items() if k != "input_sha256"} == {
                k: v for k, v in final["posterior"].items() if k != "input_sha256"
            }
            assert runtime._outbox.observations() == originals
        bad = copy.deepcopy(args)
        bad["directory"] = tmp_path / "not-created"
        d = copy.deepcopy(declaration)
        d["templates"]["extended"]["points"][
            next(iter(d["templates"]["extended"]["points"]))
        ][0] += 0.01
        bad["scene"] = compile_scene(d)
        with pytest.raises(ValueError, match="matching static"):
            SceneRuntime(client, **bad)
        assert not bad["directory"].exists()
