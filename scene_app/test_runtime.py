"""Fresh scenes through actual ingress, proposals, leased selection and solver."""

import copy
import json
import sqlite3
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from urllib.error import HTTPError
from urllib.parse import urlencode, urlparse
from urllib.request import Request, urlopen

import numpy as np
import pytest
from nestbox.correspondence import CorrespondenceClient
from nestbox.net.substrate import Capabilities, Timeout, Unreachable
from nestbox.schema import correspondence as validation
from nestbox_substrate_reference import ContributionStore, TrustedLabAuthentication
from nestbox_substrate_reference.channels import ReferenceChannels
from nestbox_substrate_reference.remote import RemoteResearchService

from observation_ingest.test_delivery import authority, setup
from reconcile_plugins.test_point_scene_selection import material
from scene_app.runtime import SceneRuntime
from scene_app.server import Server


def configured(service, tmp_path, monkeypatch, **options):
    owner, client = setup(service)
    owner.set_role_grant(client.scope, "reconciler", client.origin, allowed=True)
    owner.set_register_grant(
        client.scope, "claim-selection", client.origin, "write", allowed=True
    )
    model, definition, rows = material(client)
    clock = [100.0]
    args = dict(
        directory=tmp_path / "application",
        scene=model.definition,
        definition=definition,
        capabilities=Capabilities("workstation", True),
        standing="always_on",
        clock=lambda: clock[0],
        max_iterations=30,
        **options,
    )
    return owner, client, args, rows, clock


def tick(runtime, clock):
    clock[0] += 2
    state = runtime.step()
    assert state["state"] != "refused", state
    return state


@pytest.mark.parametrize("order", [(0, 1), (1, 0)])
def test_early_progress_revises_old_labels_and_restart(tmp_path, monkeypatch, order):
    with closing(
        ContributionStore(
            tmp_path / "new.sqlite", authenticator=TrustedLabAuthentication()
        )
    ) as store:
        _, client, args, rows, clock = configured(
            store, tmp_path, monkeypatch, proposal_limit=1
        )
        with SceneRuntime(client, **args) as runtime:
            for index in order:
                assert runtime.ingest(validation.observation(rows[index]))
                first = tick(runtime, clock)
                assert first["posterior"]["best"] == (
                    "a" if index == 0 and order[0] == 0 else "b"
                )
                # A numerical result exists in the SAME step, even when another
                # desired claim remains undelivered after a revision.
                assert first["calculation"]["snapshot"]["solver"] is not None
                for _ in range(2):
                    final = tick(runtime, clock)
            posterior = final["posterior"]
            assert posterior["best"] == "b"
            exact = client.read_inputs()
            assert len(exact.observations) == 2
            if order == (0, 1):
                assert len(exact.claims) == 3  # Old A label remains retained.
            estimate = client.estimate_current(args["definition"])
        with SceneRuntime(client, **args) as resumed:
            restored = tick(resumed, clock)
            assert restored["posterior"]["basis_sha256"] == posterior["basis_sha256"]
            assert restored["posterior"]["probabilities"] == posterior["probabilities"]
            assert client.read_inputs() == exact
            assert not resumed.ingest(validation.observation(rows[0]))
            rebuilt = client.estimate_current(args["definition"])
            np.testing.assert_allclose(
                dict(rebuilt.result.poses)["sensor/frame"],
                dict(estimate.result.poses)["sensor/frame"],
                atol=1e-8,
            )
        (tmp_path / "final.json").write_text(json.dumps(final))


def test_batched_and_reverse_delivery_equivalent_information(tmp_path, monkeypatch):
    results, states = [], []
    for n, order in enumerate([(0, 1), (1, 0)]):
        root = tmp_path / str(n)
        root.mkdir()
        with closing(
            ContributionStore(
                root / "new.sqlite", authenticator=TrustedLabAuthentication()
            )
        ) as store:
            _, client, args, rows, clock = configured(
                store, root, monkeypatch, observation_limit=1, proposal_limit=1
            )
            with SceneRuntime(client, **args) as runtime:
                for index in order:
                    runtime.ingest(validation.observation(rows[index]))
                early = tick(runtime, clock)
                assert early["observations"]["pending"] == 1
                assert (
                    early["posterior"]["best"] == "b"
                )  # Includes the unsent owned observation.
                assert early["calculation"]["snapshot"]["solver"] is not None
                for _ in range(3):
                    final = tick(runtime, clock)
                states.append(final["posterior"])
                results.append(
                    dict(client.estimate_current(args["definition"]).result.poses)[
                        "sensor/frame"
                    ]
                )
    assert states[0]["basis_sha256"] == states[1]["basis_sha256"]
    assert states[0]["probabilities"] == states[1]["probabilities"]
    np.testing.assert_allclose(results[0], results[1], atol=1e-8)


def test_http_owned_authority_lost_ack_restart_and_grants(tmp_path, monkeypatch):
    database = tmp_path / "new-http.sqlite"
    replies, spatial_replies = {}, {}

    def capture(runtime, name):
        state = replies[name]
        if state["posterior"] is None:
            assert runtime._spatial is None and state["spatial"] is None
            spatial_replies[name] = []
            return
        values = []
        with Server(runtime) as server:
            for condition in state["posterior"]["probabilities"]:
                for context in state["spatial"]["contexts"]:
                    query = urlencode(
                        {
                            "basis": state["posterior"]["basis_sha256"],
                            "context": context["key"],
                            "condition": condition,
                            "offset": 0,
                        }
                    )
                    code, raw = request(server, "/spatial?" + query)
                    assert code == 200
                    value = json.loads(raw)
                    assert value["basis_sha256"] == state["posterior"]["basis_sha256"]
                    assert value["points"]
                    values.append(value)
        spatial_replies[name] = values

    with authority(database) as (child, endpoint):
        _owner, client, args, rows, clock = configured(
            RemoteResearchService(endpoint),
            tmp_path,
            monkeypatch,
            observation_limit=1,
            proposal_limit=1,
        )
        original_append = client.append_observation
        sequences = []

        def lost_reply(*a, **kw):
            sequence = original_append(*a, **kw)
            sequences.append(sequence)
            if len(sequences) == 1:
                raise Timeout("Lost after real commit")
            return sequence

        monkeypatch.setattr(client, "append_observation", lost_reply)
        with SceneRuntime(client, **args) as runtime:
            runtime.ingest(validation.observation(rows[0]))
            first = tick(runtime, clock)
            assert first["observations"]["pending"] == 1
            assert first["calculation"]["snapshot"]["solver"] is not None
        with SceneRuntime(client, **args) as runtime:
            replies["first"] = tick(runtime, clock)
            capture(runtime, "first")
            assert sequences == [1, 1]
            runtime.ingest(validation.observation(rows[1]))
            for _ in range(3):
                replies["revised"] = tick(runtime, clock)
            capture(runtime, "revised")
            original = client.read_inputs()
            assert len(original.observations) == 2
            child.kill()
            child.wait(timeout=5)
            replies["offline"] = tick(runtime, clock)
            capture(runtime, "offline")
            assert replies["offline"]["state"] == "local-only"
            assert replies["offline"]["posterior"]["best"] == "b"
            assert replies["offline"]["calculation"] is None
        node, scope = client.origin, client.scope
    with authority(database, port=urlparse(endpoint).port) as (_, endpoint):
        service = RemoteResearchService(endpoint)
        fresh = CorrespondenceClient(
            ReferenceChannels(service.connect("node/" + node)), scope
        )
        with SceneRuntime(fresh, **args) as runtime:
            replies["restored"] = tick(runtime, clock)
            capture(runtime, "restored")
            assert fresh.read_inputs() == original
            assert (
                replies["restored"]["posterior"]["basis_sha256"]
                == replies["revised"]["posterior"]["basis_sha256"]
            )
            # Permission can disappear after reader success, during estimation.
            original_estimate = fresh.estimate_current

            def revoke(*a, **kw):
                service.connect("person/owner144").set_log_grant(
                    scope, "observations", node, "read", allowed=False
                )
                return original_estimate(*a, **kw)

            runtime._estimate.clear()
            monkeypatch.setattr(fresh, "estimate_current", revoke)
            clock[0] += 2
            replies["denied"] = runtime.step()
            capture(runtime, "denied")
            assert replies["denied"]["state"] == "refused"
            assert replies["denied"]["posterior"] is None
            assert replies["denied"]["calculation"] is None
            assert runtime._reader.current_inputs() is None
            assert runtime._selection._reader.current_inputs() is None
            service.connect("person/owner144").set_log_grant(
                scope, "observations", node, "read", allowed=True
            )
            monkeypatch.setattr(fresh, "estimate_current", original_estimate)
            runtime.reconnect(fresh)
            assert runtime.step()["state"] == "refused"
            runtime.resume()
            replies["resumed"] = tick(runtime, clock)
            capture(runtime, "resumed")
            assert (
                replies["resumed"]["posterior"]["basis_sha256"]
                == replies["revised"]["posterior"]["basis_sha256"]
            )
    (tmp_path / "actual-http-replies.json").write_text(json.dumps(replies, indent=2))
    (tmp_path / "actual-spatial-replies.json").write_text(
        json.dumps(spatial_replies, indent=2)
    )


def test_offline_start_ingress_and_model_change_refusal_before_queue(
    tmp_path, monkeypatch
):
    with closing(
        ContributionStore(
            tmp_path / "new.sqlite", authenticator=TrustedLabAuthentication()
        )
    ) as store:
        _, client, args, rows, clock = configured(store, tmp_path, monkeypatch)

        def offline(*_, **__):
            raise Unreachable("offline")

        monkeypatch.setattr(client, "append_observation", offline)
        monkeypatch.setattr(client, "read_inputs", offline)
        with SceneRuntime(client, **args) as runtime:
            runtime.ingest(validation.observation(rows[1]))
            state = tick(runtime, clock)
            assert state["state"] == "local-only" and state["posterior"]["best"] == "b"
            queue = args["directory"] / "observations.sqlite"
        before = queue.read_bytes()
        changed = copy.deepcopy(args["scene"])
        changed["conditions"]["a"]["prior"] = 0.8
        with pytest.raises(ValueError, match="declaration differs"):
            SceneRuntime(client, **{**args, "scene": changed})
        assert queue.read_bytes() == before
        with SceneRuntime(client, **args) as runtime:
            assert tick(runtime, clock)["posterior"]["best"] == "b"


def test_queue_corruption_duplicate_schema_and_lock_cleanup(tmp_path, monkeypatch):
    with closing(
        ContributionStore(
            tmp_path / "new.sqlite", authenticator=TrustedLabAuthentication()
        )
    ) as store:
        _, client, args, rows, _clock = configured(store, tmp_path, monkeypatch)
        with SceneRuntime(client, **args) as runtime:
            raw = validation.observation(rows[0])
            assert runtime.ingest(raw) and not runtime.ingest(raw)
            changed = copy.deepcopy(rows[0])
            changed.samples[0].value[0] += 1
            with pytest.raises(ValueError, match="identity changed"):
                runtime.ingest(validation.observation(changed))
            with pytest.raises(BlockingIOError):
                SceneRuntime(client, **args)
            bad = copy.deepcopy(rows[1])
            bad.samples[0].ClearField("noise")
            with pytest.raises(ValueError):
                runtime.ingest(bad.SerializeToString(deterministic=True))
        with sqlite3.connect(args["directory"] / "observations.sqlite") as db:
            db.execute("UPDATE observations SET sha='bad'")
        with pytest.raises(ValueError, match="checksum"):
            SceneRuntime(client, **args)
        # Failed construction releases both locks; a second open sees corruption,
        # not an ownership leak.
        with pytest.raises(ValueError, match="checksum"):
            SceneRuntime(client, **args)


def test_native_only_inference_revises_without_numerical_fit(tmp_path, monkeypatch):
    with closing(
        ContributionStore(
            tmp_path / "new.sqlite", authenticator=TrustedLabAuthentication()
        )
    ) as store:
        _, client, args, rows, clock = configured(store, tmp_path, monkeypatch)
        with SceneRuntime(client, **args) as runtime:
            for row in rows:
                row.ClearField("acquired_ns")
                row.ClearField("time_uncertainty_ns")
                runtime.ingest(validation.observation(row))
                state = tick(runtime, clock)
            assert state["posterior"]["best"] == "b"
            assert state["calculation"]["snapshot"]["state"] == "pending"
            assert state["calculation"]["snapshot"]["solver"] is None


def test_slow_reader_age_and_reentry(tmp_path, monkeypatch):
    with closing(
        ContributionStore(
            tmp_path / "new.sqlite", authenticator=TrustedLabAuthentication()
        )
    ) as store:
        _, client, args, rows, clock = configured(store, tmp_path, monkeypatch)
        with SceneRuntime(client, **args) as runtime:
            runtime.ingest(validation.observation(rows[0]))
            original = client.append_observation

            def guarded(*a, **kw):
                with pytest.raises(RuntimeError):
                    runtime.step()
                with pytest.raises(RuntimeError):
                    runtime.ingest(validation.observation(rows[1]))
                return original(*a, **kw)

            monkeypatch.setattr(client, "append_observation", guarded)
            state = tick(runtime, clock)
            assert state["posterior"] is not None
            clock[0] += 6
            assert runtime.status()["posterior"] is None
            assert runtime.status()["calculation"] is None
            original_read = client.read_inputs

            def slow(*a, **kw):
                value = original_read(*a, **kw)
                clock[0] += 6
                return value

            monkeypatch.setattr(client, "read_inputs", slow)
            assert tick(runtime, clock)["state"] == "local-only"


def request(
    server,
    path,
    *,
    raw=None,
    token=None,
    origin=None,
    content_type="application/octet-stream",
):
    headers = {}
    if token:
        headers["X-Labspace-Token"] = token
    if origin:
        headers["Origin"] = origin
    if raw is not None:
        headers["Content-Type"] = content_type
    req = Request(server.address + path, data=raw, headers=headers)

    def fetch():
        try:
            response = urlopen(req, timeout=5)
        except HTTPError as error:
            response = error
        with response:
            return response.status, response.read()

    with ThreadPoolExecutor(max_workers=1) as worker:
        future = worker.submit(fetch)
        previous_timeout = server.timeout
        server.timeout = 3
        try:
            server.handle_request()
        finally:
            server.timeout = previous_timeout
        return future.result(timeout=5)


def test_real_app_http_explicit_ingress_and_progress_without_viewer(
    tmp_path, monkeypatch
):
    with authority(tmp_path / "new-http-app.sqlite") as (_, endpoint):
        _, client, args, rows, clock = configured(
            RemoteResearchService(endpoint), tmp_path, monkeypatch
        )
        with SceneRuntime(client, **args) as runtime, Server(runtime) as server:
            server.timeout = 0.001
            code, raw = request(server, "/session")
            token = json.loads(raw)["token"]
            assert code == 200
            observation = validation.observation(rows[0])
            assert request(server, "/observations", raw=observation)[0] == 403
            assert (
                request(
                    server,
                    "/observations",
                    raw=observation,
                    token=token,
                    origin="http://unrelated.invalid",
                )[0]
                == 403
            )
            assert (
                request(
                    server,
                    "/observations",
                    raw=observation,
                    token=token,
                    content_type="text/plain",
                )[0]
                == 400
            )
            code, raw = request(server, "/observations", raw=observation, token=token)
            assert code == 200 and json.loads(raw)["added"]
            # Continuous owner loop advances even when nobody polls /state.
            clock[0] += 2
            server.cycle()
            assert len(client.read_inputs().claims) == 1
            code, raw = request(server, "/state")
            state = json.loads(raw)
            assert state["posterior"]["best"] == "a"
            assert state["calculation"]["snapshot"]["solver"] is not None
            (tmp_path / "actual-app-state.json").write_bytes(raw)
            code, raw = request(server, "/observations", raw=observation, token=token)
            assert code == 200 and not json.loads(raw)["added"]
            assert request(server, "/resume", raw=b"", token=token)[0] == 200
            assert request(server, "/../../etc/passwd")[0] == 404
            # The actual client imports these assets; all remain on the same app.
            for path, marker in [
                ("/interaction.mjs", b"ScenePointer"),
                ("/demo/lab-view/bird.mjs", b"class Bird"),
                ("/shared/view.mjs", b"draw.surface"),
            ]:
                code, content = request(server, path)
                assert code == 200 and marker in content


def test_claim_lost_reply_rederives_without_duplicate_or_fit_feedback(
    tmp_path, monkeypatch
):
    with closing(
        ContributionStore(
            tmp_path / "new.sqlite", authenticator=TrustedLabAuthentication()
        )
    ) as store:
        _, client, args, rows, clock = configured(store, tmp_path, monkeypatch)
        append = client.append_claim
        sequences = []

        def lost(*a, **kw):
            result = append(*a, **kw)
            sequences.append(result)
            if len(sequences) == 1:
                raise Timeout("Lost claim acknowledgement after real commit")
            return result

        monkeypatch.setattr(client, "append_claim", lost)
        with SceneRuntime(client, **args) as runtime:
            runtime.ingest(validation.observation(rows[0]))
            assert tick(runtime, clock)["state"] == "local-only"
        with SceneRuntime(client, **args) as runtime:
            restored = tick(runtime, clock)
            assert restored["posterior"]["best"] == "a"
            assert sequences == [1]  # Actual read recovered the exact committed claim.

            def unavailable(*a, **kw):
                raise Unreachable("Solver unavailable")

            monkeypatch.setattr(client, "estimate_current", unavailable)
            runtime.ingest(validation.observation(rows[1]))
            revised = tick(runtime, clock)
            assert revised["posterior"]["best"] == "b"
            assert revised["calculation"]["snapshot"] is None
            assert len(client.read_inputs().claims) == 3


@pytest.mark.parametrize("missing", ["binding.jsonl", "observations.sqlite"])
def test_missing_application_files_never_silently_start_fresh(
    tmp_path, monkeypatch, missing
):
    with closing(
        ContributionStore(
            tmp_path / "new.sqlite", authenticator=TrustedLabAuthentication()
        )
    ) as store:
        _, client, args, rows, _ = configured(store, tmp_path, monkeypatch)
        with SceneRuntime(client, **args) as runtime:
            runtime.ingest(validation.observation(rows[0]))
        path = args["directory"] / missing
        path.rename(path.with_suffix(path.suffix + ".retained"))
        with pytest.raises(ValueError, match="missing"):
            SceneRuntime(client, **args)
        assert not path.exists()


@pytest.mark.parametrize(
    "option",
    [
        {"maximum_age": 0},
        {"proposal_limit": 0},
        {"observation_limit": 129},
        {"max_iterations": 1001},
    ],
)
def test_invalid_settings_before_application_files(tmp_path, monkeypatch, option):
    with closing(
        ContributionStore(
            tmp_path / "new.sqlite", authenticator=TrustedLabAuthentication()
        )
    ) as store:
        _, client, args, _, _ = configured(store, tmp_path, monkeypatch)
        with pytest.raises(ValueError):
            SceneRuntime(client, **{**args, **option})
        assert not args["directory"].exists()


def test_unknown_reference_waits_while_supported_measurements_progress(
    tmp_path, monkeypatch
):
    with closing(
        ContributionStore(
            tmp_path / "new.sqlite", authenticator=TrustedLabAuthentication()
        )
    ) as store:
        _, client, args, rows, clock = configured(store, tmp_path, monkeypatch)
        rows[1].reference = "new-unrelated-reference"
        with SceneRuntime(client, **args) as runtime:
            for row in rows:
                runtime.ingest(validation.observation(row))
            state = tick(runtime, clock)
            assert state["posterior"]["used_count"] == 4
            assert state["posterior"]["waiting_count"] == 4
            assert state["posterior"]["best"] == "a"
            assert state["calculation"]["snapshot"]["solver"] is not None
            assert len(client.read_inputs().observations) == 2


def test_caller_cannot_mutate_state_and_exact_reread_reuses_calculation(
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
            state = tick(runtime, clock)
            original = runtime._estimate._estimate
            state["posterior"]["probabilities"].clear()
            state["posterior"]["best"] = "false"
            second = tick(runtime, clock)
            assert second["posterior"]["best"] == "a"
            assert second["posterior"]["probabilities"]
            assert runtime._estimate._estimate is original


def test_actual_command_application_crash_reconstructs_owned_queue(tmp_path):
    import os
    import selectors
    import subprocess
    import sys
    from contextlib import contextmanager

    with authority(tmp_path / "new-command-authority.sqlite") as (_, endpoint):
        owner, client = setup(RemoteResearchService(endpoint))
        owner.set_role_grant(client.scope, "reconciler", client.origin, allowed=True)
        owner.set_register_grant(
            client.scope, "claim-selection", client.origin, "write", allowed=True
        )
        model, definition, rows = material(client)
        (tmp_path / "scene.json").write_text(json.dumps(model.definition))
        (tmp_path / "definition.json").write_bytes(definition)
        (tmp_path / "owned_setup.py").write_text(
            "from nestbox.correspondence import CorrespondenceClient\n"
            "from nestbox.net.substrate import Capabilities\n"
            "from nestbox_substrate_reference.channels import ReferenceChannels\n"
            "from nestbox_substrate_reference.remote import RemoteResearchService\n"
            "def configured():\n"
            f"    service = RemoteResearchService({endpoint!r})\n"
            f"    client = CorrespondenceClient(ReferenceChannels(service.connect({('node/' + client.origin)!r})), {client.scope!r})\n"
            '    return dict(client=client, capabilities=Capabilities("workstation", True), standing="always_on")\n'
        )

        @contextmanager
        def app(name, port):
            with (tmp_path / f"{name}.stderr").open("w") as stderr:
                child = subprocess.Popen(
                    [
                        sys.executable,
                        "-m",
                        "scene_app.server",
                        "--setup",
                        "owned_setup:configured",
                        "--scene",
                        str(tmp_path / "scene.json"),
                        "--definition",
                        str(tmp_path / "definition.json"),
                        "--directory",
                        str(tmp_path / "application"),
                        "--port",
                        str(port),
                    ],
                    stdout=subprocess.PIPE,
                    stderr=stderr,
                    text=True,
                    env={
                        **os.environ,
                        "PYTHONPATH": str(tmp_path)
                        + os.pathsep
                        + os.environ["PYTHONPATH"],
                    },
                )
                try:
                    with selectors.DefaultSelector() as selector:
                        selector.register(child.stdout, selectors.EVENT_READ)
                        assert selector.select(10), "Application startup timed out"
                    address = child.stdout.readline().strip()
                    assert address.startswith("http://127.0.0.1:"), (
                        tmp_path / f"{name}.stderr"
                    ).read_text()
                    yield child, address
                finally:
                    if child.poll() is None:
                        child.terminate()
                    try:
                        child.wait(timeout=5)
                    except subprocess.TimeoutExpired:
                        child.kill()
                        child.wait(timeout=5)
                    child.stdout.close()

        def get(address, path):
            with urlopen(address + path, timeout=10) as response:
                return json.loads(response.read())

        with app("first", 0) as (child, address):
            token = get(address, "/session")["token"]
            request = Request(
                address + "/observations",
                data=validation.observation(rows[0]),
                headers={
                    "Content-Type": "application/octet-stream",
                    "X-Labspace-Token": token,
                },
            )
            with urlopen(request, timeout=10) as response:
                assert json.loads(response.read())["added"]
            revised = copy.deepcopy(model.definition)
            revised["id"] = "command-revision173"
            from scene_app.configuration import digest

            revision = {
                "operation_id": "command-revision173",
                "expected_scene_sha256": digest(model.definition),
                "scene": revised,
                "geometry": None,
            }
            with urlopen(
                Request(
                    address + "/configuration",
                    data=json.dumps(revision).encode(),
                    headers={
                        "Content-Type": "application/json",
                        "X-Labspace-Token": token,
                    },
                ),
                timeout=10,
            ) as response:
                ack = json.loads(response.read())
                assert ack["revision"] == 1
            # Crash after durable acknowledgement; no graceful queue close.
            port = urlparse(address).port
            child.kill()
            child.wait(timeout=5)
        with app("resumed", port) as (_, address):
            state = get(address, "/state")
            assert state["observations"]["queued"] == 1
            assert state["configuration"]["scene_sha256"] == digest(revised)
            assert state["configuration"]["revision"] == 1
            assert state["posterior"]["best"] == "a"
            assert state["calculation"]["snapshot"]["solver"] is not None
            (tmp_path / "actual-command-state.json").write_text(
                json.dumps(state, indent=2)
            )
            assert len(client.read_inputs().observations) == 1
