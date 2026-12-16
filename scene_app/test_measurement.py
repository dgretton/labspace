"""Inspect declared inputs through current authorized spatial pages only."""

import copy
import hashlib
import json
from urllib.parse import urlencode, urlparse

import pytest
from nestbox.net.substrate import Capabilities
from nestbox.schema import correspondence as validation
from nestbox.schema.validation import matrix
from nestbox_substrate_reference.remote import RemoteResearchService

from observation_ingest.test_delivery import authority, setup
from reconcile_plugins.test_point_scene_selection import material as finite_material
from scene_app import runtime as runtime_module
from scene_app.measurement import original_point
from scene_app.runtime import SceneRuntime
from scene_app.server import Server
from scene_app.test_known_points import material
from scene_app.test_runtime import request, tick


@pytest.mark.parametrize("profile", ["known-native", "known-mapped", "finite"])
def test_actual_original_uncertainty_read_restart_and_grants(
    tmp_path, monkeypatch, profile
):
    replies = {"allSpatial": []}
    db = tmp_path / "new.sqlite"
    with authority(db) as (child, endpoint):
        owner, client = setup(RemoteResearchService(endpoint))
        owner.set_role_grant(client.scope, "reconciler", client.origin, allowed=True)
        owner.set_register_grant(
            client.scope, "claim-selection", client.origin, "write", allowed=True
        )
        if profile == "finite":
            model, definition, rows = finite_material(client)
            scene = model.definition
        else:
            scene, definition, rows, _ = material(
                client, native=profile.endswith("native"), shared=True
            )
        one = copy.deepcopy(rows[1] if profile != "finite" else rows[0])
        one.id = "first197"
        del one.samples[1:]
        one.samples[0].provenance.source_ids[:] = [
            validation.sample_identity(one.id, one.samples[0].slot)
        ]
        raw_one = validation.observation(one)
        clock = [100.0]
        args = {
            "directory": tmp_path / "application",
            "scene": scene,
            "definition": definition,
            "capabilities": Capabilities("workstation", True),
            "standing": "always_on",
            "clock": lambda: clock[0],
            "observation_limit": 1,
            "proposal_limit": 1,
            "max_iterations": 100,
        }

        preferred_context = None

        def get(server, state, context=None, **options):
            query = {
                "basis": state["posterior"]["basis_sha256"],
                "context": context
                or preferred_context
                or next(c["key"] for c in state["spatial"]["contexts"] if c["count"]),
                "condition": state["posterior"]["best"],
                "offset": 0,
            } | options
            code, raw = request(server, "/spatial?" + urlencode(query))
            assert code == 200, raw
            value = json.loads(raw)
            replies["allSpatial"].append(value)
            return value, query

        with SceneRuntime(client, **args) as app, Server(app) as server:
            app.ingest(raw_one)
            early = tick(app, clock)
            replies["early"] = early
            page, query = get(server, early)
            preferred_context = page["context"]["key"]
            replies["page"] = page
            selected = page["points"][0]["id"]
            before = (
                app._journal.path.read_bytes(),
                app._outbox.observations(),
                client.read_inputs(),
                copy.deepcopy(app.status()),
            )
            detail, query = get(server, early, inspect=selected)
            replies["detail"] = detail
            m = detail["original_measurement"]
            assert m["context_key"] == page["context"]["key"]
            assert (
                m["noise"]["covariance_m2"]
                == matrix(one.samples[0].noise.covariance).tolist()
            )
            assert (
                m["shared"][0]["loading"]
                == matrix(one.samples[0].shared_noise[0].loading).tolist()
            )
            assert (
                m["shared"][0]["covariance"]
                == matrix(one.samples[0].shared_noise[0].covariance).tolist()
            )
            assert m["observation_sha256"] == hashlib.sha256(raw_one).hexdigest()
            assert (
                m["sample_sha256"]
                == hashlib.sha256(
                    one.samples[0].SerializeToString(deterministic=True)
                ).hexdigest()
            )
            assert m["native_time_ns"] == str(one.native_time_ns)
            assert (m["mapped_time"] is None) == profile.endswith("native")
            assert m["provenance"]["source_ids"] == page["points"][0]["sources"]
            assert before == (
                app._journal.path.read_bytes(),
                app._outbox.observations(),
                client.read_inputs(),
                app.status(),
            )
            unchanged = copy.deepcopy(
                {k: v for k, v in detail.items() if k != "original_measurement"}
            )
            expected = copy.deepcopy(page)
            if "solver" in unchanged:
                assert (
                    unchanged["solver"]["computed_age_seconds"]
                    >= expected["solver"]["computed_age_seconds"]
                )
                unchanged["solver"].pop("computed_age_seconds")
                expected["solver"].pop("computed_age_seconds")
            assert unchanged == expected
            for extra in ["&inspect=duplicate", "&unexpected=x"]:
                assert request(server, "/spatial?" + urlencode(query) + extra)[0] == 409
            for bad in ["", "missing197", "x" * 513]:
                assert (
                    request(server, "/spatial?" + urlencode(query | {"inspect": bad}))[
                        0
                    ]
                    == 409
                )
            original = runtime_module.original_point

            def aged(*a, **k):
                result = original(*a, **k)
                clock[0] += 6
                return result

            with monkeypatch.context() as patch:
                patch.setattr(runtime_module, "original_point", aged)
                assert request(server, "/spatial?" + urlencode(query))[0] == 409
            current = tick(app, clock)
            for row in rows[:3]:
                app.ingest(validation.observation(row))
            current = tick(app, clock)
            assert current["observations"]["pending"] >= 1
            # All own pending originals are eligible for this read-only view.
            get(server, current)
            pending_id = validation.sample_identity(rows[1].id, rows[1].samples[0].slot)
            pending_context = next(
                c["key"]
                for c in current["spatial"]["contexts"]
                if c["frame"] == rows[1].native_frame
                and ("acquisition" not in c or c["acquisition"] == rows[1].session)
            )
            pending, _ = get(server, current, pending_context, inspect=pending_id)
            assert pending["original_measurement"]["observation_id"] == rows[1].id
            if profile != "finite":
                source = next(
                    c["key"]
                    for c in current["spatial"]["contexts"]
                    if c["numerical_frame"] == "recording/1"
                )
                target = next(
                    c["key"]
                    for c in current["spatial"]["contexts"]
                    if c["numerical_frame"] == "recording/0"
                )
                dual, _ = get(
                    server,
                    current,
                    source,
                    target=target,
                    target_offset=0,
                    inspect=selected,
                )
                assert dual["original_measurement"]["context_key"] == target
                replies["dual"] = dual
            for _ in range(5):
                current = tick(app, clock)
            replies["state"] = current
            full, _ = get(server, current, inspect=selected)
            replies["full"] = full
            exact = client.read_inputs()
            child.terminate()
            child.wait(timeout=5)
            offline = tick(app, clock)
            assert offline["posterior"]["evidence_scope"] == "local-only"
            local, _ = get(server, offline, inspect=selected)
            assert local["original_measurement"] == m
    with authority(db, port=urlparse(endpoint).port) as (_, endpoint):
        service = RemoteResearchService(endpoint)
        _, client = setup(service)
        owner = service.connect("person/owner144")
        with SceneRuntime(client, **args) as app, Server(app) as server:
            state = tick(app, clock)
            rebuilt, query = get(server, state, inspect=selected)
            assert rebuilt["original_measurement"] == m
            assert client.read_inputs() == exact
            owner.set_log_grant(
                client.scope, "observations", client.origin, "read", allowed=False
            )
            clock[0] += 2
            denied = app.step()
            replies["denied"] = denied
            assert denied["state"] == "refused"
            assert request(server, "/spatial?" + urlencode(query))[0] == 409
            owner.set_log_grant(
                client.scope, "observations", client.origin, "read", allowed=True
            )
            app.reconnect(client)
            assert app.step()["state"] == "refused"
            app.resume()
            resumed = tick(app, clock)
            assert (
                get(server, resumed, inspect=selected)[0]["original_measurement"] == m
            )
        (tmp_path / "actual-measurement-http.json").write_text(json.dumps(replies))


def test_original_identity_refusal_and_caller_copy(tmp_path):
    # Use a NEW authority through the same public fixture; no historical database.
    with authority(tmp_path / "new.sqlite") as (_, endpoint):
        _, client = setup(RemoteResearchService(endpoint))
        scene, definition, rows, _ = material(client, native=True, shared=True)
        from reconcile_plugins.known_point_selection import KnownPointSelection
        from reconcile_plugins.known_points import KnownPoints
        from scene_app.test_known_points import solve, view

        model = KnownPoints(scene)
        policy = KnownPointSelection(
            model, definition, domain=client.scope, author=client.origin
        )
        page = view(model, solve(policy, [rows[1]]), 0)
        raw = validation.observation(rows[1])
        key = page["points"][0]["id"]
        a = original_point(page, [raw, raw], key)
        a["noise"]["covariance_m2"][0][0] = 999
        assert original_point(page, [raw], key)["noise"]["covariance_m2"][0][0] != 999
        changed = copy.deepcopy(rows[1])
        changed.samples[0].value[0] += 1
        with pytest.raises(ValueError, match="differs from"):
            original_point(page, [validation.observation(changed)], key)
        with pytest.raises(ValueError, match="identity changed"):
            original_point(page, [raw, validation.observation(changed)], key)
        with pytest.raises(ValueError, match="unavailable"):
            original_point(page, [], key)
