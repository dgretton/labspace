"""Read lifecycle and real reference API tests; no old input archive or device."""

from dataclasses import replace

import pytest
from nestbox.correspondence import (
    CorrespondenceClient,
    CorrespondenceInputs,
    InputRecord,
)
from nestbox.net.substrate import (
    Capabilities,
    NotGranted,
    RecordContext,
    Unreachable,
)
from nestbox.schema import correspondence as validation
from nestbox.schema import model_pb2 as pb
from nestbox_substrate_reference.channels import ReferenceChannels
from nestbox_substrate_reference.remote import RemoteResearchService

from observation_ingest.receipts import observation
from observation_ingest.test_delivery import authority, noise, row, setup
from reconcile_plugins.inputs import InputReader


def observed(i=1):
    _, raw = observation(row(i), noise(), origin="source", scope="domain")
    return InputRecord("source", i, raw)


def claim_record(i=1):
    value = pb.CorrespondenceClaim(
        id=f"proposal-{i}",
        author="editor",
        role=pb.CorrespondenceClaim.PROPOSER,
        reason="Explicit synthetic proposal",
        domain="domain",
        epoch_id="unbound",
        definition_sha256="0" * 64,
    )
    value.observations.add(origin="source", first=i, last=i)
    value.bindings.add(
        slot="wrist", residual=pb.ClaimBinding.POINT_IN_FRAME, variables=["feature/a"]
    )
    return InputRecord("editor", i, validation.claim(value))


def selection(revision=1, claims=("proposal-1",)):
    value = pb.ClaimSelection(
        id=f"selection-{revision}",
        revision=revision,
        previous=f"selection-{revision - 1}" if revision > 1 else "",
        reconciler="editor",
        reason="Synthetic selection state only",
        claims=claims,
    )
    return validation.selection(value)


class Client:
    origin, scope = "reader", "domain"

    def __init__(self):
        self.value = CorrespondenceInputs((), (), None)
        self.error = None
        self.calls = 0

    def read_inputs(self, **budgets):
        assert budgets == {"max_records": 10000, "max_bytes": 64 * 1024 * 1024}
        self.calls += 1
        if self.error is not None:
            raise self.error
        return self.value


def test_outage_catchup_freshness_and_no_effects():
    clock, client = [0.0], Client()
    reader = InputReader(client, clock=lambda: clock[0])
    assert reader.current_inputs() is None
    client.value = CorrespondenceInputs((observed(),), (), selection())
    first = reader.poll()
    assert first["snapshot_current"]
    assert first["snapshot"]["selection"]["missing_claim_count"] == 1
    assert first["observation_recency"] == first["estimate_consistency"] == "unknown"
    assert first["snapshot"]["native_clock_only_observations"] == 1
    assert reader.poll() == first and client.calls == 1
    clock[0] = 2
    client.error = Unreachable("temporary")
    state = reader.poll()
    assert state["delivery"] == "disconnected" and not state["snapshot_current"]
    assert state["snapshot"] == first["snapshot"] and reader.current_inputs() is None
    reader.poll()
    assert client.calls == 2
    clock[0] = 4
    client.error = None
    client.value = CorrespondenceInputs(
        (observed(), observed(2)), (claim_record(),), selection()
    )
    restored = reader.poll()
    assert restored["snapshot"]["observations"] == 2
    assert restored["snapshot"]["selection"]["missing_claim_count"] == 0
    assert restored["estimate_consistency"] == "unknown"
    assert restored["snapshot"]["content_sha256"] != first["snapshot"]["content_sha256"]
    assert reader.current_inputs().observations[1].sequence == 2
    restored["snapshot"]["observations"] = -1
    assert reader.status()["snapshot"]["observations"] == 2
    clock[0] = 10
    assert reader.current_inputs() is None and reader.status()["delivery"] == "stale"


def test_permission_loss_clears_copies_and_restoration_reads_again():
    clock, client = [0.0], Client()
    client.value = CorrespondenceInputs((observed(),), (), None)
    reader = InputReader(client, clock=lambda: clock[0])
    reader.poll()
    clock[0] = 2
    client.error = NotGranted("read revoked")
    assert reader.poll()["snapshot"] is None
    assert (
        reader.status()["delivery"] == "not-permitted"
        and reader.current_inputs() is None
    )
    client.error = None
    clock[0] = 10
    assert reader.poll()["snapshot"] is None and client.calls == 2
    clock[0] = 32
    assert reader.poll()["snapshot_current"] and client.calls == 3


@pytest.mark.parametrize(
    "case",
    [
        "missing-record",
        "rewrite",
        "selection-missing",
        "selection-rollback",
        "same-revision",
        "predecessor",
    ],
)
def test_history_refusal_never_falls_back_to_weaker_input(case):
    clock, client = [0.0], Client()
    original = CorrespondenceInputs((observed(),), (claim_record(),), selection())
    client.value = original
    reader = InputReader(client, clock=lambda: clock[0])
    reader.poll()
    clock[0] = 2
    if case == "missing-record":
        client.value = replace(original, observations=())
    elif case == "rewrite":
        client.value = replace(
            original, observations=(replace(observed(), data=observed(2).data),)
        )
    elif case == "selection-missing":
        client.value = replace(original, selection=None)
    elif case == "selection-rollback":
        client.value = replace(original, selection=selection(2))
        reader.poll()
        clock[0] = 4
        client.value = original
    elif case == "same-revision":
        client.value = replace(original, selection=selection(claims=()))
    else:
        invalid = pb.ClaimSelection.FromString(selection(2))
        invalid.previous = "different"
        client.value = replace(original, selection=invalid.SerializeToString())
    state = reader.poll()
    assert state["delivery"] == "refused" and state["snapshot"] is None
    assert reader.current_inputs() is None
    client.value = original
    clock[0] = 100
    assert reader.poll()["delivery"] == "refused"
    reader.reopen()
    assert reader.poll()["snapshot_current"]


def test_skipped_selection_revisions_are_authorized_current_reads():
    clock, client = [0.0], Client()
    client.value = CorrespondenceInputs((observed(),), (claim_record(),), selection())
    reader = InputReader(client, clock=lambda: clock[0])
    reader.poll()
    clock[0] = 2
    client.value = replace(client.value, selection=selection(4, ()))
    assert reader.poll()["snapshot"]["selection"]["revision"] == 4


def test_slow_read_and_replacement_binding():
    clock, client = [0.0], Client()
    reader = InputReader(client, clock=lambda: clock[0])
    normal = client.read_inputs

    def slow(**kwargs):
        clock[0] += 6
        return normal(**kwargs)

    client.read_inputs = slow
    assert reader.poll()["delivery"] == "disconnected"
    assert reader.current_inputs() is None
    other = Client()
    other.scope = "other-domain"
    with pytest.raises(ValueError, match="binding"):
        reader.reconnect(other)
    replacement = Client()
    reader.reconnect(replacement)
    assert reader.poll()["snapshot_current"]


def test_projection_limits_contexts_without_claiming_independence():
    client = Client()
    rows = []
    for i in range(40):
        r = row(i)
        r["reference"]["id"] = f"reference-{i}"
        _, raw = observation(r, noise(), origin="source", scope="domain")
        rows.append(InputRecord("source", i + 1, raw))
    client.value = CorrespondenceInputs(tuple(rows), (), None)
    reader = InputReader(client)
    state = reader.poll()
    assert state["snapshot"]["reference_context_count"] == 40
    assert len(state["snapshot"]["reference_contexts"]) == 32
    assert state["snapshot"]["samples"] == 1000
    assert state["estimate_consistency"] == "unknown"


def test_real_http_reader_restart_catchup_permissions_and_proposal_addresses(tmp_path):
    database = tmp_path / "new-reader-authority.sqlite"
    clock = [0.0]
    with authority(database) as (child, endpoint):
        service = RemoteResearchService(endpoint)
        owner, client = setup(service)
        source, scope = client.origin, client.scope
        reader = InputReader(client, clock=lambda: clock[0])
        assert reader.poll()["snapshot"]["observations"] == 0
        _, raw = observation(row(), noise(), origin=source, scope=scope)
        client.append_observation(
            pb.Observation.FromString(raw), context=RecordContext()
        )
        clock[0] = 2
        assert reader.poll()["snapshot"]["observations"] == 1
        record = reader.current_inputs().observations[0]
        proposal = pb.CorrespondenceClaim.FromString(claim_record().data)
        proposal.author = source
        proposal.domain = scope
        proposal.observations[0].origin = record.origin
        proposal.observations[0].first = proposal.observations[0].last = record.sequence
        client.append_claim(proposal, context=RecordContext())
        owner.set_role_grant(scope, "reconciler", source, allowed=True)
        owner.set_register_grant(
            scope, "claim-selection", source, "write", allowed=True
        )
        role = service.connect("node/" + source)
        lease = role.claim_role(
            scope, "reconciler", Capabilities("workstation", True), "always_on", {}
        )
        selected = pb.ClaimSelection.FromString(selection())
        selected.reconciler = source
        client.select(selected, lease)
        clock[0] = 4
        live = reader.poll()
        assert live["snapshot"]["selection"]["missing_claim_count"] == 0
        assert live["estimate_consistency"] == "unknown"
        child.kill()
        child.wait(timeout=5)
        clock[0] = 6
        outage = reader.poll()
        assert (
            outage["delivery"] == "disconnected"
            and outage["snapshot"] == live["snapshot"]
        )
        assert reader.current_inputs() is None
    with authority(database) as (_, endpoint):
        service = RemoteResearchService(endpoint)
        client = CorrespondenceClient(
            ReferenceChannels(service.connect("node/" + source)), scope
        )
        r = row(2, session="new-acquisition", ref="new-reference")
        _, raw = observation(r, noise(), origin=source, scope=scope)
        client.append_observation(
            pb.Observation.FromString(raw), context=RecordContext()
        )
        reader.reconnect(client)
        clock[0] = 8
        caught = reader.poll()
        assert (
            caught["snapshot"]["observations"] == 2
            and caught["snapshot"]["reference_context_count"] == 2
        )
        assert len(reader.current_inputs().claims) == 1
        assert (
            caught["snapshot"]["content_sha256"] != live["snapshot"]["content_sha256"]
        )
        # A restarted reader rebuilds from authority history, not a local fallback.
        resumed = InputReader(client, clock=lambda: clock[0])
        assert resumed.poll()["snapshot"] == caught["snapshot"]
        owner = service.connect("person/owner144")
        owner.set_log_grant(scope, "observations", source, "read", allowed=False)
        clock[0] = 10
        assert reader.poll()["delivery"] == "not-permitted"
        assert reader.status()["snapshot"] is None and reader.current_inputs() is None
        owner.set_log_grant(scope, "observations", source, "read", allowed=True)
        clock[0] = 40
        assert reader.poll()["snapshot"]["observations"] == 2
