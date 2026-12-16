"""New synthetic mixed directions, one-shot axis ingress and durable app continuity."""

import copy
import hashlib
import json
import subprocess
from contextlib import closing
from pathlib import Path
from urllib.parse import urlencode, urlparse

import gtsam
import numpy as np
import pytest
from nestbox.correspondence import CorrespondenceClient
from nestbox.geometry import SE3
from nestbox.net.substrate import Capabilities
from nestbox.schema import correspondence as validation
from nestbox.schema import model_pb2 as pb
from nestbox.schema.validation import matrix_message
from nestbox.solver.spatial import SpatialGraph
from nestbox_substrate_reference import ContributionStore, TrustedLabAuthentication
from nestbox_substrate_reference.channels import ReferenceChannels
from nestbox_substrate_reference.remote import RemoteResearchService

from observation_ingest.test_delivery import authority, setup
from observation_ingest.webxr import observation
from reconcile.core import canonical
from reconcile_plugins.known_point_selection import KnownPointSelection
from reconcile_plugins.known_points import SPATIAL_FORMAT, KnownPoints
from scene_app.known_spatial import contexts, snapshot
from scene_app.runtime import SceneRuntime
from scene_app.server import Server
from scene_app.test_definition_extension import extension
from scene_app.test_known_points import material, solve
from scene_app.test_runtime import request, tick


def mixed(client):
    scene, definition, rows, poses = material(client, native=True, shared=True)
    graph = SpatialGraph.from_definition(definition)
    graph.add_landmark(
        pb.Landmark(
            id="feature/up",
            parent_frame=graph.gauge,
            kind=pb.Landmark.UNIT_DIRECTION,
            parameters=[0, 1, 0],
            visibility=pb.ENVIRONMENT,
        )
    )
    definition = graph.definition_bytes()
    graph.seal_private_history()
    scene["format"] = SPATIAL_FORMAT
    scene["bindings"]["axis"] = {"up": "feature/up"}
    for i, n in enumerate((0, 2, 5)):
        row = copy.deepcopy(rows[n])
        row.id = f"direction192-{i}"
        row.group = "axis"
        del row.samples[:]
        d = poses[i].matrix()[:3, :3] @ [0, 1, 0]
        basis = gtsam.Unit3(d).basis()
        sample = row.samples.add(
            slot="up",
            kind=pb.ObservationSample.UNIT_DIRECTION,
            value=d,
            tangent_basis=matrix_message(basis),
            noise=pb.NoiseModel(covariance=matrix_message(np.diag([0.0001, 0.0002]))),
            provenance=pb.Provenance(
                source_ids=[validation.sample_identity(row.id, "up")],
                model_id="synthetic191",
                noise_model_complete=True,
                origin=pb.Provenance.RAW_OBSERVATION,
            ),
        )
        sample.shared_noise.add(
            id="common191",
            covariance=matrix_message(np.eye(3) * 1e-4),
            loading=matrix_message(basis.T @ poses[i].matrix()[:3, :3]),
        )
        rows.append(row)
    return scene, definition, rows


def test_mixed_originals_reverse_and_kind_refusal(tmp_path):
    with closing(
        ContributionStore(
            tmp_path / "new.sqlite", authenticator=TrustedLabAuthentication()
        )
    ) as store:
        _, client = setup(store)
        scene, definition, rows = mixed(client)
        model = KnownPoints(scene)
        policy = KnownPointSelection(
            model, definition, domain=client.scope, author=client.origin
        )
        first = solve(policy, rows[:3] + rows[-3:-1])
        assert len(first.used) == 56
        before = [validation.observation(r) for r in rows]
        a, b = solve(policy, rows), solve(policy, list(reversed(rows)))
        assert a.basis_sha256 == b.basis_sha256
        np.testing.assert_allclose(
            a.solve().pose_joint_left, b.solve().pose_joint_left, atol=1e-9
        )
        c = next(c for c in contexts(a) if c["numerical_frame"] == "recording/1")
        view = snapshot(model, a, context=c["key"], condition="declared")
        assert len(view["directions"]) == 1 and view["directions"][0]["time_ns"] == str(
            2**60 + 2
        )
        assert view["directions"][0]["direction"] == list(rows[-2].samples[0].value)
        query = view["directions"][0]["model_direction"]
        assert query["state"] == "observable" and query["nullity"] == 0
        reverse = snapshot(model, b, context=c["key"], condition="declared")
        np.testing.assert_allclose(
            query["covariance_rad2"],
            reverse["directions"][0]["model_direction"]["covariance_rad2"],
            atol=1e-9,
        )
        assert "model_direction" not in json.loads(a.evidence[-1])
        assert "feature/up" not in view["features"]
        assert [validation.observation(r) for r in rows] == before
        wrong = copy.deepcopy(scene)
        wrong["bindings"]["axis"]["up"] = "feature/anchor0"
        with pytest.raises(ValueError, match="measurement kind"):
            solve(
                KnownPointSelection(
                    KnownPoints(wrong),
                    definition,
                    domain=client.scope,
                    author=client.origin,
                ),
                rows,
            )


def browser(tmp_path, client):
    path = tmp_path / "browser-axis.json"
    subprocess.run(
        [
            "node",
            str(Path(__file__).with_name("reference_axis.test.mjs")),
            str(path),
            client.origin,
            client.scope,
        ],
        check=True,
    )
    return json.loads(path.read_text())


def axis_fixture(client, document):
    f = lambda name: pb.Frame(
        id=name, owner="owner", motion=pb.Frame.STATIC, visibility=pb.ENVIRONMENT
    )
    graph = SpatialGraph(
        client.scope,
        pb.Epoch(id="direction192", start_ns=1000, end_ns=9000),
        "synthetic192",
        f("lab/world"),
    )
    graph.add_frame(f("sensor/a"), SE3())
    graph.add_frame(f("sensor/b"), SE3.exp([0, 0.2, 0, 0, 0, 0]))
    rng = np.random.default_rng(192)
    points = {"anchor": rng.normal(size=(4, 3)), "hand": rng.normal(size=(25, 3)) * 0.1}
    bindings = {}
    for group, ps in points.items():
        bindings[group] = {}
        for i, p in enumerate(ps):
            name = f"feature/{group}{i}"
            bindings[group][f"p{i}"] = name
            graph.add_landmark(
                pb.Landmark(
                    id=name,
                    parent_frame=graph.gauge,
                    kind=pb.Landmark.POINT,
                    parameters=p,
                    visibility=pb.ENVIRONMENT,
                ),
                estimated=group == "hand",
            )
    registrations = []
    for d in (document["first"], document["second"]):
        s = d["sample"]
        registrations.append(
            {
                "origin": client.origin,
                "native_frame": d["profile"]["frame"],
                "session": s["session"],
                "reference": s["reference"],
                "generation": s["generation"],
                "frame": d["profile"]["frame"],
            }
        )
    graph.bind_reference_frames(registrations)
    initial = graph.definition_bytes()
    graph.add_landmark(
        pb.Landmark(
            id="feature/up",
            parent_frame=graph.gauge,
            kind=pb.Landmark.UNIT_DIRECTION,
            parameters=[0, 1, 0],
            visibility=pb.ENVIRONMENT,
        )
    )
    extended = graph.definition_bytes()
    graph.seal_private_history()
    scene = {"format": SPATIAL_FORMAT, "id": "synthetic-axis192", "bindings": bindings}
    rows = []
    for n, (d, group) in enumerate(
        [
            (document["first"], "anchor"),
            (document["first"], "hand"),
            (document["second"], "hand"),
        ]
    ):
        s = d["sample"]
        row = pb.Observation(
            id=f"point192-{n}",
            origin=client.origin,
            group=group,
            native_frame=d["profile"]["frame"],
            session=s["session"],
            reference=s["reference"],
            reference_generation=s["generation"],
            clock=s["clock"],
            native_time_ns=2**60 + n,
            acquired_ns=2000 + n,
            time_uncertainty_ns=0,
        )
        t = SE3() if n < 2 else SE3.exp([0, 0.6, 0, 0.3, 0.2, -0.1])
        for i, p in enumerate(points[group]):
            row.samples.add(
                slot=f"p{i}",
                kind=pb.ObservationSample.POINT,
                value=t.act(p),
                noise=pb.NoiseModel(covariance=matrix_message(np.eye(3) * 1e-4)),
                provenance=pb.Provenance(
                    source_ids=[validation.sample_identity(row.id, f"p{i}")],
                    model_id="synthetic192",
                    noise_model_complete=True,
                    origin=pb.Provenance.RAW_OBSERVATION,
                ),
            )
        rows.append(row)
    return scene, initial, extended, rows


def test_actual_axis_http_lost_ack_extension_originals_restart_and_grants(
    tmp_path, monkeypatch
):
    db = tmp_path / "new-axis-http.sqlite"
    states = {}
    with authority(db) as (child, endpoint):
        owner, client = setup(RemoteResearchService(endpoint))
        owner.set_role_grant(client.scope, "reconciler", client.origin, allowed=True)
        owner.set_register_grant(
            client.scope, "claim-selection", client.origin, "write", allowed=True
        )
        data = browser(tmp_path, client)
        scene, initial, extended, rows = axis_fixture(client, data)
        clock = [100.0]
        args = {
            "directory": tmp_path / "application",
            "scene": scene,
            "definition": initial,
            "capabilities": Capabilities("workstation", True),
            "standing": "always_on",
            "clock": lambda: clock[0],
            "proposal_limit": 1,
            "observation_limit": 1,
            "max_iterations": 50,
        }
        with SceneRuntime(client, **args) as runtime, Server(runtime) as server:
            for row in rows[:2]:
                runtime.ingest(validation.observation(row))
            first = tick(runtime, clock)
            assert first["posterior"]["used_count"] == 29
            bad = copy.deepcopy(data["first"])
            bad["sample"]["reference"] = "unregistered"
            with pytest.raises(ValueError, match="registered"):
                runtime.ingest_webxr(canonical(bad))
            revised = copy.deepcopy(scene)
            revised["bindings"]["axis"] = {"up": "feature/up"}
            revision = extension(runtime, revised, extended)
            ack = runtime.revise_scene(revision)
            original = runtime.ingest_webxr

            def lost(raw):
                original(raw)
                raise TimeoutError("Accepted axis reply lost")

            monkeypatch.setattr(runtime, "ingest_webxr", lost)
            raw_a = canonical(data["first"])
            raw_b = canonical(data["second"])
            assert (
                request(
                    server,
                    "/xr-observations",
                    raw=raw_a,
                    token=server.token,
                    content_type="application/json",
                )[0]
                == 400
            )
            monkeypatch.setattr(runtime, "ingest_webxr", original)
            code, body = request(
                server,
                "/xr-observations",
                raw=raw_a,
                token=server.token,
                content_type="application/json",
            )
            assert code == 200 and json.loads(body)["added"] is False
            changed = copy.deepcopy(data["first"])
            changed["sample"]["callback_timestamp_ms"] += 1
            with pytest.raises(ValueError, match="identity changed"):
                runtime.ingest_webxr(canonical(changed))
            runtime.ingest_webxr(raw_b)
            state = tick(runtime, clock)
            states["partial_direction"] = state
            assert state["posterior"]["used_count"] == 31
            b = next(
                c for c in state["spatial"]["contexts"] if c["frame"] == "sensor/b"
            )
            code, raw = request(
                server,
                "/spatial?"
                + urlencode(
                    {
                        "basis": runtime._spatial.basis_sha256,
                        "context": b["key"],
                        "condition": "declared",
                        "offset": 0,
                    }
                ),
            )
            assert code == 200, raw
            partial = json.loads(raw)
            assert (
                partial["pose_status"]["nullity"] == 4
                and len(partial["directions"]) == 1
                and partial["total"] == 0
            )
            query = partial["directions"][0]["model_direction"]
            assert query["state"] == "observable" and query["nullity"] == 0
            assert partial["frame_pose"] is None
            np.testing.assert_allclose(query["mean"], [0, 1, 0], atol=1e-7)
            assert np.linalg.eigvalsh(query["covariance_rad2"]).min() > 0
            code, module = request(server, "/direction_view.mjs")
            assert code == 200 and b"directionDiagram" in module
            runtime.ingest(validation.observation(rows[2]))
            states["after"] = tick(runtime, clock)
            assert states["after"]["posterior"]["used_count"] == 56
            views = []
            for c in states["after"]["spatial"]["contexts"]:
                code, raw = request(
                    server,
                    "/spatial?"
                    + urlencode(
                        {
                            "basis": runtime._spatial.basis_sha256,
                            "context": c["key"],
                            "condition": "declared",
                            "offset": 0,
                        }
                    ),
                )
                assert code == 200, raw
                views.append(json.loads(raw))
            recovered = next(v for v in views if v["context"]["frame"] == "sensor/b")
            assert recovered["pose_status"]["nullity"] == 0 and recovered["directions"][
                0
            ]["direction"] == [0, 1, 0]
            assert (
                recovered["directions"][0]["model_direction"]["state"] == "observable"
            )
            for _ in range(6):
                states["delivered"] = tick(runtime, clock)
            originals = runtime._outbox.observations()
            inputs = client.read_inputs()
            assert len(originals) == 5 and len(inputs.observations) == 5
            assert any(
                pb.CorrespondenceClaim.FromString(c.data).bindings[0].residual
                == pb.ClaimBinding.DIRECTION_IN_FRAME
                for c in inputs.claims
            )
            assert (
                states["delivered"]["calculation"]["snapshot"]["factor_count"] == 54
            )  # Native-only axes are not silently mapped.
            child.kill()
            child.wait(5)
            states["offline"] = tick(runtime, clock)
            assert states["offline"]["posterior"]["evidence_scope"] == "local-only"
            assert runtime._outbox.observations() == originals
    with authority(db, port=urlparse(endpoint).port) as (_, endpoint):
        service = RemoteResearchService(endpoint)
        client = CorrespondenceClient(
            ReferenceChannels(service.connect("node/" + client.origin)), client.scope
        )
        with SceneRuntime(client, **args) as runtime, Server(runtime) as server:
            assert runtime.revise_scene(revision) == ack
            assert runtime.ingest_webxr(raw_a)["added"] is False
            states["restarted"] = tick(runtime, clock)
            assert runtime._outbox.observations() == originals
            now = runtime.spatial(
                basis=runtime._spatial.basis_sha256,
                context=b["key"],
                condition="declared",
            )
            np.testing.assert_allclose(
                now["frame_pose"]["pose_covariance_left"],
                recovered["frame_pose"]["pose_covariance_left"],
                atol=1e-9,
            )
            np.testing.assert_allclose(
                now["directions"][0]["model_direction"]["covariance_rad2"],
                recovered["directions"][0]["model_direction"]["covariance_rad2"],
                atol=1e-9,
            )
            owner = service.connect("person/owner144")
            owner.set_log_grant(
                client.scope, "observations", client.origin, "read", allowed=False
            )
            clock[0] += 2
            states["denied"] = runtime.step()
            assert states["denied"]["state"] == "refused" and runtime._spatial is None
            owner.set_log_grant(
                client.scope, "observations", client.origin, "read", allowed=True
            )
            runtime.reconnect(client)
            assert runtime.step()["state"] == "refused"
            runtime.resume()
            states["resumed"] = tick(runtime, clock)
    (tmp_path / "actual-axis-http.json").write_text(
        json.dumps(
            {
                "state": states["after"],
                "allSpatial": views,
                "partialDirection": partial,
                "states": states,
                "originals": [r.hex() for r in originals],
                "profile": data["profile"],
                "requests": [data["first"], data["second"]],
            }
        )
    )


def test_axis_schema_and_extension_preserve_previous_geometry(tmp_path):
    with closing(
        ContributionStore(
            tmp_path / "new.sqlite", authenticator=TrustedLabAuthentication()
        )
    ) as store:
        _, client = setup(store)
        data = browser(tmp_path, client)
        _scene, initial, extended, _ = axis_fixture(client, data)
        a = canonical(data["first"])
        _raw, value = observation(a, origin=client.origin, scope=client.scope)
        assert list(value.samples[0].value) == [0, 1, 0] and not value.HasField(
            "acquired_ns"
        )
        assert (
            value.native_time_ns == 42750000
            and value.samples[0].provenance.origin == pb.Provenance.CURATED
        )
        for change in [
            lambda d: d["profile"]["uncertainty"].pop("conditions"),
            lambda d: d["profile"]["uncertainty"].update(
                covariance_rad2=np.eye(3).tolist()
            ),
            lambda d: d["sample"].update(reference_type="viewer"),
            lambda d: d["profile"]["uncertainty"].update(shared=[{}]),
        ]:
            bad = copy.deepcopy(data["first"])
            change(bad)
            with pytest.raises((ValueError, KeyError, TypeError)):
                observation(canonical(bad), origin=client.origin, scope=client.scope)
        from scene_app.configuration import extend_definition

        request = {
            "definition": json.loads(extended),
            "expected_definition_sha256": hashlib.sha256(initial).hexdigest(),
        }
        assert extend_definition(initial, request) == extended
        bad = copy.deepcopy(request)
        point = pb.Landmark.FromString(bytes.fromhex(bad["definition"]["landmarks"][0]))
        point.parameters[0] += 0.1
        bad["definition"]["landmarks"][0] = point.SerializeToString().hex()
        with pytest.raises(ValueError):
            extend_definition(initial, bad)


def test_axis_collector_requires_closed_registration(tmp_path, monkeypatch):
    from scene_app.test_runtime import configured

    with closing(
        ContributionStore(
            tmp_path / "new.sqlite", authenticator=TrustedLabAuthentication()
        )
    ) as store:
        _, client, args, rows, _ = configured(store, tmp_path, monkeypatch)
        data = browser(tmp_path, client)
        data["first"]["profile"]["frame"] = rows[0].native_frame
        with SceneRuntime(client, **args) as runtime:
            with pytest.raises(ValueError, match="explicit context registration"):
                runtime.ingest_webxr(canonical(data["first"]))
            assert runtime._outbox.observations() == ()


def test_direction_extension_bound_preserves_large_legacy_point_definitions():
    from scene_app.configuration import extend_definition

    frame = lambda name: pb.Frame(
        id=name, owner="owner", motion=pb.Frame.STATIC, visibility=pb.ENVIRONMENT
    )
    g = SpatialGraph(
        "scope", pb.Epoch(id="epoch", start_ns=0), "model", frame("lab/world")
    )
    for i in range(129):
        g.add_landmark(
            pb.Landmark(
                id=f"point/p{i}",
                parent_frame=g.gauge,
                kind=pb.Landmark.POINT,
                parameters=[i, 0, 0],
                visibility=pb.ENVIRONMENT,
            ),
            estimated=False,
        )
    old = g.definition_bytes()
    g.add_frame(frame("sensor/new"), SE3())
    new = g.definition_bytes()
    request = {
        "definition": json.loads(new),
        "expected_definition_sha256": hashlib.sha256(old).hexdigest(),
    }
    assert extend_definition(old, request) == new
    g.add_landmark(
        pb.Landmark(
            id="feature/up",
            parent_frame=g.gauge,
            kind=pb.Landmark.UNIT_DIRECTION,
            parameters=[0, 1, 0],
            visibility=pb.ENVIRONMENT,
        )
    )
    request["definition"] = json.loads(g.definition_bytes())
    with pytest.raises(ValueError, match="128 total"):
        extend_definition(old, request)
    g.seal_private_history()
