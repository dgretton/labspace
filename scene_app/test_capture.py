"""Actual browser sampler -> durable app ingress -> independent scene and authority."""

import copy
import hashlib
import json
import sqlite3
import subprocess
from pathlib import Path
from urllib.parse import urlencode, urlparse

import pytest
from nestbox.correspondence import CorrespondenceClient
from nestbox.geometry import SE3
from nestbox.net.substrate import Capabilities
from nestbox.schema import model_pb2 as pb
from nestbox.solver.spatial import SpatialGraph
from nestbox_substrate_reference.channels import ReferenceChannels
from nestbox_substrate_reference.remote import RemoteResearchService

from observation_ingest import ObservationOutbox
from observation_ingest.receipts import canonical
from observation_ingest.test_delivery import authority, setup
from observation_ingest.webxr import observation
from reconcile_plugins.site_scene import compile_scene
from reconcile_plugins.test_site_scene import declaration
from scene_app.runtime import SceneRuntime
from scene_app.server import Server
from scene_app.test_runtime import request, tick
from scene_app.test_sites import grant


def browser(tmp_path):
    output = tmp_path / "browser-originals.json"
    subprocess.run(
        ["node", str(Path(__file__).with_name("capture.test.mjs")), str(output)],
        check=True,
    )
    return [json.loads(s) for s in json.loads(output.read_text())["requests"]]


def configured(client, directory, samples):
    samples = copy.deepcopy(samples)
    for s in samples:
        s.update(origin=client.origin, scope=client.scope)
    d = declaration(slots=[j["name"] for j in samples[0]["sample"]["joints"]])
    d["template"] = {j["name"]: j["position_m"] for j in samples[0]["sample"]["joints"]}
    f = d["frame_hypotheses"]["upright"]["frames"]["sensor/frame"]
    f.update(reference=samples[0]["sample"]["reference"], generation=0)
    d["shared"] = {"synthetic175-common": [[0.0004]]}
    scene = compile_scene(d)
    frame = lambda name: pb.Frame(
        id=name, owner="owner", motion=pb.Frame.STATIC, visibility=pb.ENVIRONMENT
    )
    graph = SpatialGraph(
        client.scope,
        pb.Epoch(id="synthetic175", start_ns=0, end_ns=9000),
        "synthetic144",
        frame("lab/world"),
    )
    graph.add_frame(frame("sensor/frame"), SE3())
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
    return args, list(map(canonical, samples)), clock


def test_browser_originals_actual_http_revise_restart_order_and_refusal(tmp_path):
    samples = browser(tmp_path)
    finals = []
    artifacts = {"states": {}, "spatial": [], "requests": []}
    for k, order in enumerate(((0, 1), (1, 0))):
        root = tmp_path / str(k)
        root.mkdir()
        database = root / "new-authority.sqlite"
        with authority(database) as (child, endpoint):
            owner, client = setup(RemoteResearchService(endpoint))
            grant(owner, client)
            args, raws, clock = configured(client, root / "app", samples)
            with SceneRuntime(client, **args) as runtime, Server(runtime) as server:
                for n, i in enumerate(order):
                    code, reply = request(
                        server,
                        "/xr-observations",
                        raw=raws[i],
                        token=server.token,
                        content_type="application/json",
                    )
                    assert code == 200, reply
                    ack = json.loads(reply)
                    assert ack["sha256"] == hashlib.sha256(raws[i]).hexdigest()
                    assert ack["accepted"] and ack["added"]
                    # Simulated reply loss AFTER actual commit: explicit exact resend.
                    code, repeated = request(
                        server,
                        "/xr-observations",
                        raw=raws[i],
                        token=server.token,
                        content_type="application/json",
                    )
                    assert code == 200 and not json.loads(repeated)["added"]
                    state = tick(runtime, clock)
                    assert state["posterior"]["used_count"] == 25 * (n + 1)
                    assert state["calculation"]["snapshot"]["state"] == "pending"
                    if k == 0:
                        artifacts["requests"].append(
                            {"raw": raws[i].decode(), "ack": ack}
                        )
                        code, state_reply = request(server, "/state")
                        assert code == 200 and json.loads(state_reply) == state
                        artifacts["states"]["first" if n == 0 else "revised"] = (
                            json.loads(state_reply)
                        )
                        assert state["posterior"]["interpretation"]["positions"][
                            "position-a"
                        ]["site"] == ("front" if n == 0 else "rear")
                for _ in range(3):
                    state = tick(runtime, clock)
                originals = runtime._outbox.observations()
                assert all(
                    not pb.Observation.FromString(v).HasField("acquired_ns")
                    for v in originals
                )
                finals.append(state["posterior"])
                if k == 0:
                    context = state["spatial"]["contexts"][0]
                    query = urlencode(
                        {
                            "basis": state["posterior"]["basis_sha256"],
                            "context": context["key"],
                            "condition": state["posterior"]["best"],
                            "offset": 0,
                        }
                    )
                    code, spatial_reply = request(server, "/spatial?" + query)
                    assert code == 200
                    artifacts["spatial"].append(json.loads(spatial_reply))
                    assert context["reference"] == samples[0]["sample"]["reference"]
                    assert (
                        request(
                            server,
                            "/xr-observations",
                            raw=raws[0],
                            content_type="application/json",
                        )[0]
                        == 403
                    )
                    assert (
                        request(
                            server,
                            "/xr-observations",
                            raw=raws[0],
                            token=server.token,
                            origin="http://elsewhere",
                            content_type="application/json",
                        )[0]
                        == 403
                    )
                    assert (
                        request(
                            server, "/xr-observations", raw=raws[0], token=server.token
                        )[0]
                        == 400
                    )
                    bad = json.loads(raws[0])
                    bad["sample"]["wallclock_ms"] += 1
                    assert (
                        request(
                            server,
                            "/xr-observations",
                            raw=canonical(bad),
                            token=server.token,
                            content_type="application/json",
                        )[0]
                        == 400
                    )
                    bad = json.loads(raws[0])
                    bad["sample"]["id"] += "new"
                    bad["profile"]["frame"] = "undeclared"
                    assert (
                        request(
                            server,
                            "/xr-observations",
                            raw=canonical(bad),
                            token=server.token,
                            content_type="application/json",
                        )[0]
                        == 400
                    )
                    child.kill()
                    child.wait(timeout=5)
                    offline = tick(runtime, clock)
                    assert offline["posterior"]["evidence_scope"] == "local-only"
                    artifacts["states"]["offline"] = offline
            with sqlite3.connect(args["directory"] / "observations.sqlite") as db:
                audit = [
                    json.loads(v[0])
                    for v in db.execute("SELECT audit FROM observations ORDER BY local")
                ]
                assert [bytes.fromhex(a["request_hex"]) for a in audit] == [
                    raws[i] for i in order
                ]
        with authority(database, port=urlparse(endpoint).port) as (_, endpoint):
            service = RemoteResearchService(endpoint)
            restored = CorrespondenceClient(
                ReferenceChannels(service.connect("node/" + client.origin)),
                client.scope,
            )
            with SceneRuntime(restored, **args) as runtime:
                state = tick(runtime, clock)
                assert runtime._outbox.observations() == originals
                assert state["posterior"]["basis_sha256"] == finals[-1]["basis_sha256"]
                assert len(restored.read_inputs().observations) == 2
                if k == 0:
                    artifacts["states"]["restarted"] = state
    assert finals[0]["basis_sha256"] == finals[1]["basis_sha256"]
    assert finals[0]["probabilities"] == finals[1]["probabilities"]
    (tmp_path / "actual-capture-http.json").write_text(json.dumps(artifacts, indent=2))


@pytest.mark.parametrize("wire_first", [False, True])
def test_capture_atomic_audit_and_wire_dedup(tmp_path, wire_first):
    request_value = browser(tmp_path)[0]
    raw = canonical(request_value)
    encoded, value = observation(
        raw, origin=request_value["origin"], scope=request_value["scope"]
    )
    assert value.native_time_ns == 123123457
    with ObservationOutbox(
        tmp_path / "new.sqlite", origin=value.origin, scope=request_value["scope"]
    ) as queue:
        if wire_first:
            assert queue.ingest_observation(encoded)
        added, _ = queue.ingest_webxr(raw)
        assert added is not wire_first
        assert not queue.ingest_observation(encoded)
        assert queue.ingest_webxr(raw)[0] is False
        assert queue.observations() == (encoded,)
        altered = copy.deepcopy(request_value)
        altered["sample"]["joints"][0]["radius_m"] = 0.02
        with pytest.raises(ValueError, match="audit changed"):
            queue.ingest_webxr(canonical(altered))
        altered = copy.deepcopy(request_value)
        altered["sample"]["id"] += "new"
        altered["profile"]["uncertainty"]["joints"]["wrist"]["shared"][0][
            "covariance"
        ] = [[0.002]]
        with pytest.raises(ValueError, match="covariance changed"):
            queue.ingest_webxr(canonical(altered))
        assert queue.observations() == (encoded,)


@pytest.mark.parametrize(
    "fault",
    [
        "missing-joint",
        "missing-noise",
        "emulated",
        "bad-clock",
        "wrong-scope",
        "bad-generation",
        "bound",
        "collapsed",
    ],
)
def test_original_validation_refuses_before_acceptance(tmp_path, fault):
    d = browser(tmp_path)[0]
    if fault == "missing-joint":
        d["sample"]["joints"].pop()
    if fault == "missing-noise":
        d["profile"]["uncertainty"]["joints"].pop("wrist")
    if fault == "emulated":
        d["sample"]["joints"][0]["emulated_position"] = True
    if fault == "bad-clock":
        d["sample"]["callback_timestamp_ms"] = -1
    if fault == "wrong-scope":
        d["scope"] = "wrong"
    if fault == "bad-generation":
        d["sample"]["generation"] = -1
    if fault == "bound":
        d["profile"]["maximum_samples"] = 129
    if fault == "collapsed":
        for joint in d["sample"]["joints"]:
            joint["position_m"] = [0, 0, 0]
    with pytest.raises(ValueError):
        observation(
            canonical(d), origin="replace-test-origin", scope="replace-test-domain"
        )
