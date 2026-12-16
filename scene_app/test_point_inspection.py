"""Private joint point inspection through fresh authorities and the real app."""

import copy
import json
from urllib.parse import urlencode

import numpy as np
import pytest
from nestbox.net.substrate import Capabilities
from nestbox.schema import correspondence as validation
from nestbox_substrate_reference.remote import RemoteResearchService

from observation_ingest.test_delivery import authority, setup
from scene_app.runtime import SceneRuntime
from scene_app.server import Server
from scene_app.test_known_points import material, view
from scene_app.test_runtime import request, tick


@pytest.mark.parametrize("native", [False, True])
def test_joint_point_http_partial_restart_and_permissions(tmp_path, native):
    replies = {"allSpatial": []}
    with authority(tmp_path / "new.sqlite") as (_, endpoint):
        owner, client = setup(RemoteResearchService(endpoint))
        owner.set_role_grant(client.scope, "reconciler", client.origin, allowed=True)
        owner.set_register_grant(
            client.scope, "claim-selection", client.origin, "write", allowed=True
        )
        scene, definition, rows, _ = material(client, native=native, shared=True)
        one = copy.deepcopy(rows[2])
        one.id = "first-point196"
        del one.samples[1:]
        one.samples[0].provenance.source_ids[:] = [
            validation.sample_identity(one.id, "p0")
        ]
        exact = validation.observation(one)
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

        def page(server, state, frame, **extra):
            context = next(
                c for c in state["spatial"]["contexts"] if c["numerical_frame"] == frame
            )
            code, raw = request(
                server,
                "/spatial?"
                + urlencode(
                    {
                        "basis": state["posterior"]["basis_sha256"],
                        "context": context["key"],
                        "condition": "declared",
                        "offset": 0,
                    }
                    | extra
                ),
            )
            assert code == 200, raw
            result = json.loads(raw)
            replies["allSpatial"].append(result)
            return result

        with SceneRuntime(client, **args) as runtime, Server(runtime) as server:
            runtime.ingest(exact)
            partial = tick(runtime, clock)
            replies["partialState"] = partial
            p = page(server, partial, "recording/1")
            replies["partialPoint"] = p
            assert p["frame_pose"] is None and not p["features"] and not p["objects"]
            assert p["pose_status"]["nullity"] == 6
            original = p["points"][0]
            q = original["model_point"]
            assert original["predicted"] is None and original["used"]
            assert q["state"] == "observable" and q["nullity"] == 0
            np.testing.assert_allclose(q["mean"], one.samples[0].value, atol=1e-7)
            np.testing.assert_allclose(
                q["covariance_m2"], np.eye(3) * 0.00011, atol=1e-9
            )
            assert original["point"] == list(one.samples[0].value)
            assert original["time_ns"] == str(one.native_time_ns)
            assert partial["posterior"]["used_count"] == 1
            assert partial["calculation"]["snapshot"]["factor_count"] == (
                0 if native else 1
            )
            code, raw = request(server, "/point_view.mjs")
            assert code == 200 and b"pointDiagram" in raw
            old = client.read_inputs()
            for row in rows[:3]:
                runtime.ingest(validation.observation(row))
            prefix = tick(runtime, clock)
            assert prefix["observations"]["pending"] == 2
            assert prefix["posterior"]["used_count"] == 55
            full = page(server, prefix, "recording/1")
            assert full["frame_pose"] is not None
            assert all(
                row["model_point"]["state"] == "observable" for row in full["points"]
            )
            assert full["points"][0]["model_point"]["basis"] == "joint"
            for _ in range(5):
                final = tick(runtime, clock)
            replies["state"] = final
            target = next(
                c["key"]
                for c in final["spatial"]["contexts"]
                if c["numerical_frame"] == "recording/0"
            )
            replies["spatial"] = page(
                server, final, "recording/1", target=target, target_offset=0
            )
            for i in range(3):
                page(server, final, f"recording/{i}")
            records = client.read_inputs()
            assert set(old.observations) <= set(records.observations)
            assert set(old.claims) <= set(records.claims)
            assert exact in [r.data for r in records.observations]
            before = view(runtime._model, runtime._spatial, 1)
        with SceneRuntime(client, **args) as rebuilt, Server(rebuilt) as server:
            state = tick(rebuilt, clock)
            after = page(server, state, "recording/1")
            for a, b in zip(before["points"], after["points"], strict=True):
                assert a["point"] == b["point"] and a["time_ns"] == b["time_ns"]
                np.testing.assert_allclose(
                    a["model_point"]["mean"], b["model_point"]["mean"], atol=1e-9
                )
                np.testing.assert_allclose(
                    a["model_point"]["covariance_m2"],
                    b["model_point"]["covariance_m2"],
                    atol=1e-9,
                )
            assert client.read_inputs() == records
            owner.set_log_grant(
                client.scope, "observations", client.origin, "read", allowed=False
            )
            clock[0] += 2
            denied = rebuilt.step()
            replies["denied"] = denied
            assert denied["state"] == "refused" and rebuilt._spatial is None
            assert (
                request(
                    server,
                    "/spatial?"
                    + urlencode(
                        {
                            "basis": state["posterior"]["basis_sha256"],
                            "context": after["context"]["key"],
                            "condition": "declared",
                            "offset": 0,
                        }
                    ),
                )[0]
                != 200
            )
            owner.set_log_grant(
                client.scope, "observations", client.origin, "read", allowed=True
            )
            rebuilt.reconnect(client)
            assert rebuilt.step()["state"] == "refused"
            rebuilt.resume()
            resumed = tick(rebuilt, clock)
            recovered = page(server, resumed, "recording/1")
            np.testing.assert_allclose(
                recovered["points"][0]["model_point"]["covariance_m2"],
                after["points"][0]["model_point"]["covariance_m2"],
                atol=1e-9,
            )
        (tmp_path / "actual-point-http.json").write_text(json.dumps(replies))
