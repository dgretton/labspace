"""Explicit setup -> ordinary revision -> original capture, with fresh authorities."""

import copy
import json
from contextlib import closing
from urllib.parse import urlparse

import pytest
from nestbox.correspondence import CorrespondenceClient
from nestbox.schema import correspondence as validation
from nestbox_substrate_reference import ContributionStore, TrustedLabAuthentication
from nestbox_substrate_reference.channels import ReferenceChannels
from nestbox_substrate_reference.remote import RemoteResearchService

from observation_ingest.test_delivery import authority, setup
from observation_ingest.webxr import observation
from reconcile.core import canonical
from reconcile_plugins.site_scene import compile_scene
from reconcile_plugins.test_site_scene import declaration
from scene_app import configuration
from scene_app.capture_setup import prepare
from scene_app.runtime import SceneRuntime
from scene_app.server import Server
from scene_app.test_capture import browser, configured
from scene_app.test_runtime import request, tick
from scene_app.test_sites import grant


def proposal(scene, descriptor=None):
    d = scene["site_profile"]
    return {
        "format": "labspace-capture-scene-setup-v1",
        "operation_id": "setup177",
        "expected_scene_sha256": configuration.digest(scene),
        "descriptor": descriptor
        or {
            "frame": "sensor/frame",
            "reference": "new177",
            "generation": 4,
            "clock": "native177",
            "group": "position-c",
        },
        "declaration": {
            "position": {
                "label": "Explicit placement",
                "site_priors": {"front": 2, "rear": 1},
            },
            "frame_priors": {
                k: {
                    x: copy.deepcopy(p["frames"]["sensor/frame"][x])
                    for x in ("rotation", "translation_mean", "translation_covariance")
                }
                for k, p in d["frame_hypotheses"].items()
            },
        },
    }


def test_complete_setup_preserves_other_declarations_and_geometry():
    d = declaration()
    d["frame_hypotheses"]["tilted"] = copy.deepcopy(d["frame_hypotheses"]["upright"])
    scene = compile_scene(d)
    current = configuration.initial({"scene_sha256": configuration.digest(scene)})
    value = proposal(scene)
    value["declaration"]["frame_priors"]["tilted"]["rotation"] = [
        [0, -1, 0],
        [1, 0, 0],
        [0, 0, 1],
    ]
    geometry = {
        "scene_sha256": current["scene_sha256"],
        "objects": [{"original": True}],
    }
    saved = canonical([scene, geometry, value])
    revision, review = prepare(scene, geometry, current, value)
    new = revision["scene"]["site_profile"]
    assert len(revision["scene"]["conditions"]) == 16  # All combinations, no pruning.
    for key in ("template", "sites", "shared", "id"):
        assert new[key] == d[key]
    for key in d["positions"]:
        assert new["positions"][key] == d["positions"][key]
    assert (
        new["frame_hypotheses"]["tilted"]["frames"]["sensor/frame"]["rotation"]
        == value["declaration"]["frame_priors"]["tilted"]["rotation"]
    )
    assert review["previous_frame_priors"]["upright"]["reference"] == "original174"
    assert revision["geometry"]["objects"] == geometry["objects"]
    assert revision["geometry"]["scene_sha256"] == configuration.digest(
        revision["scene"]
    )
    assert canonical([scene, geometry, value]) == saved


@pytest.mark.parametrize(
    "change",
    [
        lambda x: x["descriptor"].update(generation=True),
        lambda x: x["descriptor"].update(reference=""),
        lambda x: x.update(expected_scene_sha256="0" * 64),
        lambda x: x["declaration"].update(frame_priors={}),
        lambda x: x["declaration"]["frame_priors"]["upright"].pop(
            "translation_covariance"
        ),
        lambda x: x["declaration"]["frame_priors"]["upright"].update(
            rotation=[[-1, 0, 0], [0, 1, 0], [0, 0, 1]]
        ),
        lambda x: x["declaration"]["position"].update(site_priors={"front": 1}),
    ],
)
def test_setup_refuses_missing_or_invented_bindings(change):
    scene = compile_scene(declaration())
    current = configuration.initial({"scene_sha256": configuration.digest(scene)})
    value = proposal(scene)
    change(value)
    with pytest.raises((ValueError, TypeError)):
        prepare(scene, None, current, value)


def test_actual_http_prepare_apply_capture_restart_and_equivalence(tmp_path):
    samples = browser(tmp_path)
    artifacts = {"states": {}, "requests": []}
    finals = []
    for k, order in enumerate(((0, 1), (1, 0))):
        root = tmp_path / str(k)
        root.mkdir()
        db = root / "new-authority.sqlite"
        with authority(db) as (child, endpoint):
            owner, client = setup(RemoteResearchService(endpoint))
            grant(owner, client)
            args, raws, clock = configured(client, root / "app", samples)
            d = args["scene"]["site_profile"]
            d["frame_hypotheses"]["upright"]["frames"]["sensor/frame"]["reference"] = (
                "previous177"
            )
            args["scene"] = compile_scene(d)
            original = json.loads(raws[0])
            original["sample"].update(
                reference="previous177", session="old177", id="old177"
            )
            _, anchor = observation(
                canonical(original), origin=client.origin, scope=client.scope
            )
            anchor.acquired_ns = 2000  # Explicit artificial mapped-time anchor.
            anchor.time_uncertainty_ns = 0
            descriptor = {
                "frame": "sensor/frame",
                "group": samples[0]["profile"]["group"],
                **{
                    key: samples[0]["sample"][key]
                    for key in ("reference", "generation", "clock")
                },
            }
            value = proposal(args["scene"], descriptor)
            value["declaration"]["position"] = copy.deepcopy(
                d["positions"][descriptor["group"]]
            )
            with SceneRuntime(client, **args) as runtime, Server(runtime) as server:
                runtime.ingest(validation.observation(anchor))
                before = tick(runtime, clock)
                assert before["calculation"]["snapshot"]["solver"] is not None
                # First new-reference original waits, while unrelated evidence works.
                runtime.ingest_webxr(raws[order[0]])
                before = tick(runtime, clock)
                assert before["posterior"]["used_count"] == 25
                assert before["posterior"]["waiting_count"] == 25
                journal = (root / "app/binding.jsonl").read_bytes()
                originals = runtime._outbox.observations()
                inputs = client.read_inputs()
                code, raw = request(
                    server,
                    "/capture-scene",
                    raw=canonical(value),
                    token=server.token,
                    content_type="application/json",
                )
                assert code == 200, raw
                preview = json.loads(raw)
                assert runtime.status() == before
                assert (root / "app/binding.jsonl").read_bytes() == journal
                assert runtime._outbox.observations() == originals
                assert client.read_inputs() == inputs
                assert (
                    preview["review"]["previous_frame_priors"]["upright"]["reference"]
                    == "previous177"
                )
                # Ordinary durable revision, not a second acceptance path.
                code, raw = request(
                    server,
                    "/configuration",
                    raw=canonical(preview["request"]),
                    token=server.token,
                    content_type="application/json",
                )
                assert code == 200, raw
                ack = json.loads(raw)
                immediate = runtime.status()
                assert immediate["posterior"]["used_count"] == 25
                assert immediate["posterior"]["waiting_count"] == 25
                assert client.read_inputs() == inputs
                if k == 0:
                    assert (
                        immediate["posterior"]["interpretation"]["positions"][
                            "position-a"
                        ]["site"]
                        == "front"
                    )
                code, raw = request(
                    server,
                    "/xr-observations",
                    raw=raws[order[1]],
                    token=server.token,
                    content_type="application/json",
                )
                assert code == 200, raw
                after = tick(runtime, clock)
                assert after["posterior"]["used_count"] == 50
                assert after["posterior"]["waiting_count"] == 25
                assert (
                    after["posterior"]["interpretation"]["positions"]["position-a"][
                        "site"
                    ]
                    == "rear"
                )
                assert after["calculation"]["snapshot"]["state"] == "pending"
                assert len(runtime._outbox.observations()) == 3
                for _ in range(3):
                    final = tick(runtime, clock)
                finals.append(final["posterior"])
                exact = client.read_inputs()
                assert {x.data for x in inputs.claims} <= {x.data for x in exact.claims}
                if k == 0:
                    artifacts.update(
                        proposal=value,
                        preview=preview,
                        ack=ack,
                        profile=samples[0]["profile"],
                    )
                    artifacts["states"].update(before=before, after=after)
                    child.kill()
                    child.wait(timeout=5)
                    offline = tick(runtime, clock)
                    assert offline["posterior"]["used_count"] == 50
                    assert offline["posterior"]["evidence_scope"] == "local-only"
        # Reopen only this test's own just-closed authority and app.
        with authority(db, port=urlparse(endpoint).port) as (_, endpoint):
            service = RemoteResearchService(endpoint)
            restored = CorrespondenceClient(
                ReferenceChannels(service.connect("node/" + client.origin)),
                client.scope,
            )
            with SceneRuntime(restored, **args) as runtime, Server(runtime) as server:
                # Lost acknowledgement after commit: exact retry after restart.
                code, raw = request(
                    server,
                    "/configuration",
                    raw=canonical(preview["request"]),
                    token=server.token,
                    content_type="application/json",
                )
                assert code == 200 and json.loads(raw) == ack
                resumed = tick(runtime, clock)
                assert (
                    resumed["posterior"]["basis_sha256"]
                    == final["posterior"]["basis_sha256"]
                )
                assert restored.read_inputs() == exact
                if k == 0:
                    artifacts["states"]["restarted"] = resumed
    assert finals[0]["basis_sha256"] == finals[1]["basis_sha256"]
    assert finals[0]["probabilities"] == finals[1]["probabilities"]
    (tmp_path / "actual-capture-setup-http.json").write_text(json.dumps(artifacts))


def test_setup_refusal_stale_scope_and_validation_preserve_history(
    tmp_path, monkeypatch
):
    samples = browser(tmp_path)
    with closing(
        ContributionStore(
            tmp_path / "new.sqlite", authenticator=TrustedLabAuthentication()
        )
    ) as store:
        owner, client = setup(store)
        grant(owner, client)
        args, raws, clock = configured(client, tmp_path / "app", samples)
        with SceneRuntime(client, **args) as runtime, Server(runtime) as server:
            runtime.ingest_webxr(raws[0])
            tick(runtime, clock)
            value = proposal(args["scene"])
            baseline = (tmp_path / "app/binding.jsonl").read_bytes()
            for options in (
                {"token": "wrong", "content_type": "application/json"},
                {"token": server.token, "content_type": "text/plain"},
            ):
                code, _ = request(
                    server, "/capture-scene", raw=canonical(value), **options
                )
                assert code in (400, 403)
            bad = copy.deepcopy(value)
            bad["descriptor"]["frame"] = "unallocated177"
            with pytest.raises(ValueError):
                runtime.prepare_capture_scene(bad)
            clock[0] += 6
            with pytest.raises(ValueError, match="aged"):
                runtime.prepare_capture_scene(value)
            tick(runtime, clock)
            owner.set_log_grant(
                client.scope, "observations", client.origin, "read", allowed=False
            )
            clock[0] += 2
            assert runtime.step()["state"] == "refused"
            preview = runtime.prepare_capture_scene(value)
            assert preview["review"]["application_refused"]
            assert preview["review"]["validation_scope"] == "local-only"
            runtime.revise_scene(preview["request"])
            assert (
                runtime.status()["state"] == "refused"
                and runtime.status()["posterior"] is None
            )
            assert (tmp_path / "app/binding.jsonl").read_bytes().startswith(baseline)


def test_additional_reference_keeps_previous_frame_and_refuses_expansion():
    scene = compile_scene(declaration())
    current = configuration.initial({"scene_sha256": configuration.digest(scene)})
    value = proposal(scene)
    value["descriptor"]["frame"] = "predeclared/other"
    revised, review = prepare(scene, None, current, value)
    old = scene["site_profile"]["frame_hypotheses"]["upright"]["frames"]["sensor/frame"]
    frames = revised["scene"]["site_profile"]["frame_hypotheses"]["upright"]["frames"]
    assert frames["sensor/frame"] == old
    assert frames["predeclared/other"]["reference"] == value["descriptor"]["reference"]
    assert review["previous_frame_priors"] == {"upright": None}
    with pytest.raises(ValueError, match="rigid-site"):
        prepare(
            {k: v for k, v in scene.items() if k != "site_profile"},
            None,
            current,
            value,
        )
    d = declaration(tuple("group-" + str(i) for i in range(8)))
    full = compile_scene(d)
    current = configuration.initial({"scene_sha256": configuration.digest(full)})
    with pytest.raises(ValueError, match="bounds"):
        prepare(full, None, current, proposal(full))
