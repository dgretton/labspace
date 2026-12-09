"""New read-only API/view integration; no acquisition, solve or instrument."""

import json
import subprocess
import sys
import threading
from contextlib import contextmanager
from types import ModuleType
from urllib.parse import urlsplit
from urllib.request import urlopen

import pytest
from nestbox.correspondence import CorrespondenceClient
from nestbox.net.substrate import Capabilities, NoServer, NotGranted, Unreachable
from nestbox.schema import model_pb2 as pb
from nestbox_substrate_reference.channels import ReferenceChannels
from nestbox_substrate_reference.remote import RemoteResearchService

from observation_ingest import ObservationOutbox
from observation_ingest.test_delivery import authority, ingest, packet, row, setup
from reconcile_plugins.test_inputs import selection
from reconcile_view.server import InputConnection, Inspection, Server, load_inputs


@contextmanager
def viewer(path, inputs):
    server = Server(0, Inspection(path), inputs=inputs)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:

        def read(route):
            with urlopen(
                f"http://127.0.0.1:{server.server_port}{route}", timeout=3
            ) as response:
                assert response.headers["Cache-Control"] == "no-store"
                return json.load(response)

        yield read
    finally:
        server.shutdown()
        server.server_close()
        thread.join()


def test_setup_is_deferred_bounded_and_explicit(monkeypatch):
    module = ModuleType("synthetic_setup146")
    calls, clock = [], [0.0]

    def factory():
        calls.append(1)
        raise Unreachable("Authority unavailable")

    module.factory = factory
    monkeypatch.setitem(sys.modules, module.__name__, module)
    source = load_inputs(module.__name__ + ":factory")
    source._clock = lambda: clock[0]
    assert calls == []
    first = source.poll()
    assert first["delivery"] == "disconnected" and first["scope"] is None
    assert source.poll() == first and len(calls) == 1
    clock[0] = 1
    assert source.poll()["retry_after_seconds"] == 2 and len(calls) == 2
    module.factory = lambda: object()
    clock[0] = 3
    refused = source.poll()
    assert refused["delivery"] == "refused" and refused["snapshot"] is None
    clock[0] = 100
    assert source.poll()["delivery"] == "refused"
    for invalid in ["", "module", "module:", ":factory", "module:a:b"]:
        with pytest.raises(ValueError):
            load_inputs(invalid)


def test_permission_before_binding_has_no_identity_or_snapshot():
    clock = [0.0]

    def denied():
        raise NotGranted("No read permission")

    source = InputConnection(denied, clock=lambda: clock[0])
    state = source.poll()
    assert state["delivery"] == "not-permitted"
    assert state["scope"] is state["snapshot"] is None
    assert state["retry_after_seconds"] == 30


def test_unconfigured_view_does_not_create_a_reader(tmp_path):
    server = Server(0, Inspection(tmp_path / "not-created"))
    try:
        assert server.input_state() == {
            "format": "labspace-input-view-v1",
            "configured": False,
        }
    finally:
        server.server_close()
    assert not list(tmp_path.iterdir())


def test_real_http_receipts_restart_permission_to_browser_and_renderer(tmp_path):
    clock, configured = [0.0], {}

    def factory():
        if not configured:
            raise NoServer("Nestbox setup is not ready")
        service = RemoteResearchService(configured["endpoint"], timeout=0.5)
        return CorrespondenceClient(
            ReferenceChannels(service.connect("node/" + configured["node"])),
            configured["scope"],
        )

    source = InputConnection(factory, clock=lambda: clock[0])
    database = tmp_path / "new146-authority.sqlite"
    sequence = {}
    with viewer(tmp_path / "missing-journal", source) as read:
        assert read("/inputs")["delivery"] == "disconnected"
        assert read("/state")["snapshot"] is None
        with authority(database) as (child, endpoint):
            service = RemoteResearchService(endpoint)
            owner, writer = setup(service)
            configured.update(endpoint=endpoint, node=writer.origin, scope=writer.scope)
            clock[0] = 1
            sequence["empty"] = read("/inputs")
            assert sequence["empty"]["snapshot"]["observations"] == 0
            # Receipt-backed NEW synthetic rows use the existing real delivery path.
            with ObservationOutbox(
                tmp_path / "outbox.sqlite", origin=writer.origin, scope=writer.scope
            ) as outbox:
                ingest(outbox, packet(tmp_path))
                assert outbox.pump(writer)["delivered"] == 1
            owner.set_role_grant(
                writer.scope, "reconciler", writer.origin, allowed=True
            )
            owner.set_register_grant(
                writer.scope, "claim-selection", writer.origin, "write", allowed=True
            )
            role = service.connect("node/" + writer.origin)
            lease = role.claim_role(
                writer.scope,
                "reconciler",
                Capabilities("workstation", True),
                "always_on",
                {},
            )
            value = pb.ClaimSelection.FromString(selection())
            value.reconciler = writer.origin
            writer.select(value, lease)
            clock[0] = 3
            sequence["live"] = read("/inputs?check=1")
            assert sequence["live"]["snapshot"]["selection"]["missing_claim_count"] == 1
            assert sequence["live"]["estimate_consistency"] == "unknown"
            child.kill()
            child.wait(timeout=5)
            clock[0] = 5
            sequence["outage"] = read("/inputs")
            assert sequence["outage"]["delivery"] == "disconnected"
            assert sequence["outage"]["snapshot"] == sequence["live"]["snapshot"]
            assert read("/state")["snapshot"] is None
        # Reuse only this test's closed authority port and new temporary database.
        with authority(database, port=urlsplit(endpoint).port) as (_, resumed_endpoint):
            assert resumed_endpoint == endpoint
            service = RemoteResearchService(endpoint)
            writer = factory()
            second = [row(2, session="acquisition146", ref="reference146")]
            with ObservationOutbox(
                tmp_path / "outbox.sqlite", origin=writer.origin, scope=writer.scope
            ) as outbox:
                ingest(outbox, packet(tmp_path, second, seq=1), second)
                # Delivered counts retained acknowledgements across queue reopen.
                assert outbox.pump(writer)["delivered"] == 2
            clock[0] = 7
            sequence["caught"] = read("/inputs")
            assert sequence["caught"]["snapshot"]["observations"] == 2
            assert sequence["caught"]["snapshot"]["reference_context_count"] == 2
            owner = service.connect("person/owner144")
            owner.set_log_grant(
                writer.scope, "observations", writer.origin, "read", allowed=False
            )
            clock[0] = 9
            sequence["denied"] = read("/inputs")
            assert sequence["denied"]["delivery"] == "not-permitted"
            assert sequence["denied"]["snapshot"] is None
            owner.set_log_grant(
                writer.scope, "observations", writer.origin, "read", allowed=True
            )
            clock[0] = 39
            sequence["restored"] = read("/inputs")
            assert sequence["restored"]["snapshot"] == sequence["caught"]["snapshot"]
            # A restarted view reconstructs from the same real application API.
            resumed = InputConnection(factory, clock=lambda: clock[0])
            assert resumed.poll()["snapshot"] == sequence["caught"]["snapshot"]
    path = tmp_path / "actual-input-replies.json"
    path.write_text(json.dumps(sequence))
    # '-' skips the older numerical fixture; this turn runs no old gate calculation.
    subprocess.run(
        [
            "node",
            "--experimental-vm-modules",
            "reconcile_view/client.test.mjs",
            "-",
            str(path),
        ],
        check=True,
        capture_output=True,
        text=True,
    )
