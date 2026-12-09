"""New selection lifecycle inputs; no physical gates, old data or solver run."""

import json
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from dataclasses import replace

import pytest
from nestbox.correspondence import CorrespondenceClient, CorrespondenceInputs
from nestbox.net.correspondence import CorrespondenceJoin
from nestbox.net.substrate import Capabilities, RecordContext, Revoked, Timeout
from nestbox.schema import correspondence as validation
from nestbox.schema import model_pb2 as pb
from nestbox_substrate_reference import ContributionStore, TrustedLabAuthentication
from nestbox_substrate_reference.channels import ReferenceChannels
from nestbox_substrate_reference.remote import RemoteResearchService

from observation_ingest.receipts import observation
from observation_ingest.test_delivery import authority, noise, row, setup
from reconcile_plugins.selection import SelectionChoice, SelectionReconciler
from reconcile_plugins.test_inputs import claim_record, observed

CAPS = Capabilities("workstation", True)


class Client:
    origin, scope = "reader", "domain"

    def __init__(self):
        self.value = CorrespondenceInputs((observed(),), (claim_record(),), None)
        self.holder, self.renewable, self.failure = True, True, None
        self.writes, self.claims, self.renewals = [], 0, 0

    def claim_reconciler(self, caps, standing):
        assert caps == CAPS and standing == "always_on"
        self.claims += 1
        return "opaque-handle" if self.holder else None

    def renew_reconciler(self, lease):
        assert lease == "opaque-handle"
        self.renewals += 1
        return self.renewable

    def read_inputs(self, **kwargs):
        if self.failure:
            raise self.failure
        return self.value

    def select(self, selected, lease):
        assert lease == "opaque-handle"
        self.writes.append(validation.selection(selected))
        self.value = replace(self.value, selection=self.writes[-1])


def loop(client, clock):
    return SelectionReconciler(
        client, capabilities=CAPS, standing="always_on", clock=lambda: clock[0]
    )


def choose(inputs):
    return SelectionChoice(("proposal-1",), "Synthetic policy; not a consistency pass")


def test_complete_sets_hold_idempotence_withdrawal_and_reselection():
    clock, client = [0.0], Client()
    task = loop(client, clock)
    assert task.step(choose)["state"] == "written"
    first = pb.ClaimSelection.FromString(client.writes[-1])
    assert first.revision == 1 and not first.previous
    assert json.loads(first.reason)["domain"] == client.scope
    clock[0] = 2
    assert task.step(choose)["state"] == "unchanged" and len(client.writes) == 1
    clock[0] = 4
    assert task.step(lambda _: None)["state"] == "held"
    assert len(client.writes) == 1
    clock[0] = 6
    assert (
        task.step(lambda _: SelectionChoice((), "Explicit withdrawal"))["state"]
        == "written"
    )
    empty = pb.ClaimSelection.FromString(client.writes[-1])
    assert not empty.claims and empty.previous == first.id
    clock[0] = 8
    assert task.step(choose)["state"] == "written"
    third = pb.ClaimSelection.FromString(client.writes[-1])
    assert (
        third.revision == 3
        and third.previous == empty.id
        and third.claims == first.claims
    )
    assert third.id != first.id
    assert task.status()["estimate_consistency"] == "unknown"
    state = task.status()
    state["last_write"]["id"] = "changed"
    assert task.status()["last_write"]["id"] == third.id


@pytest.mark.parametrize(
    "case", ["unknown", "duplicate", "list", "long-reason", "other-domain"]
)
def test_invalid_policy_refuses_without_weaker_selection(case):
    clock, client = [0.0], Client()
    task = loop(client, clock)
    choice = choose(None)
    if case == "unknown":
        choice = SelectionChoice(("proposal-1", "missing"), "No partial fallback")
    elif case == "duplicate":
        choice = SelectionChoice(("proposal-1", "proposal-1"), "Duplicate")
    elif case == "list":
        choice = SelectionChoice(["proposal-1"], "Mutable")
    elif case == "long-reason":
        choice = SelectionChoice((), "x" * 2049)
    else:
        record = client.value.claims[0]
        claim = pb.CorrespondenceClaim.FromString(record.data)
        claim.domain = "other"
        client.value = replace(
            client.value, claims=(replace(record, data=validation.claim(claim)),)
        )
    assert task.step(lambda _: choice)["state"] == "refused"
    clock[0] = 100
    assert task.step(choose)["state"] == "refused" and not client.writes
    with pytest.raises(ValueError):
        task.reconnect(type("Wrong", (), {"origin": "other", "scope": "domain"})())
    task.reconnect(client)
    assert task.step(choose)["state"] == "refused"


def test_policy_input_race_slow_decision_and_lease_loss_never_write():
    clock, client = [0.0], Client()
    task = loop(client, clock)

    def racing(inputs):
        client.value = replace(
            inputs, observations=inputs.observations + (observed(2),)
        )
        return choose(inputs)

    assert task.step(racing)["state"] == "inputs-changed" and not client.writes
    clock[0] = 2

    def slow(inputs):
        clock[0] += 6
        return choose(inputs)

    assert task.step(slow)["state"] == "disconnected" and not client.writes
    assert task.status()["last_write"] is None
    clock[0] = 10

    def lose(inputs):
        client.renewable = False
        return choose(inputs)

    assert task.step(lose)["state"] == "lease-lost" and not client.writes
    clock[0] = 12
    client.holder = False
    assert (
        task.step(lambda _: pytest.fail("not-holder ran policy"))["state"]
        == "not-holder"
    )


def test_write_failure_has_no_queued_retry_and_permission_or_refusal_clears(
    monkeypatch,
):
    clock, client = [0.0], Client()
    task = loop(client, clock)
    actual = client.select

    def lost(selected, lease):
        actual(selected, lease)
        raise Timeout("Lost after commit")

    monkeypatch.setattr(client, "select", lost)
    assert task.step(choose)["last_write"]["outcome"] == "unknown"
    assert task.step(choose)["state"] == "disconnected" and len(client.writes) == 1
    clock[0] = 2
    assert task.step(lambda _: None)["last_write"]["outcome"] == "observed-in-register"
    assert len(client.writes) == 1
    clock[0] = 4
    client.failure = Revoked("Read withdrawn")
    assert task.step(choose)["last_write"] is None
    assert task.status()["input_delivery"] == "not-permitted"
    clock[0] = 36
    client.failure = None
    assert task.step(choose)["state"] == "unchanged"
    clock[0] = 38
    assert task.step(lambda _: object())["state"] == "refused"
    task.reopen()
    assert task.step(lambda _: None)["state"] == "held"


def test_serialized_steps_and_slow_final_renewal(monkeypatch):
    clock, client = [0.0], Client()
    task = loop(client, clock)
    with ThreadPoolExecutor(max_workers=2) as pool:
        replies = list(pool.map(lambda _: task.step(choose), range(2)))
    assert len(client.writes) == 1 and all(r["state"] == "written" for r in replies)
    clock[0] = 2
    calls = [0]

    def slow_renew(lease):
        calls[0] += 1
        if calls[0] == 2:
            clock[0] += 6
        return True

    monkeypatch.setattr(client, "renew_reconciler", slow_renew)
    assert (
        task.step(lambda _: SelectionChoice((), "New decision"))["state"]
        == "disconnected"
    )
    assert len(client.writes) == 1


def test_actual_reference_ttl_expiry_and_same_domain_transfer(tmp_path):
    with closing(
        ContributionStore(
            tmp_path / "new-ttl.sqlite", authenticator=TrustedLabAuthentication()
        )
    ) as store:
        owner, source = setup(store)
        now, clock = [1000], [0.0]
        store._roles.now = lambda: now[0]
        a_client = add_reconciler(store, owner, source.scope, "ttl-a")
        b_client = add_reconciler(store, owner, source.scope, "ttl-b")
        a, b = loop(a_client, clock), loop(b_client, clock)
        assert (
            a.step(lambda _: SelectionChoice((), "Explicit empty initial set"))["state"]
            == "written"
        )
        old = a._lease
        now[0] += 60_000_000_001
        clock[0] = 2
        assert (
            a.step(lambda _: pytest.fail("Expired lease ran policy"))["state"]
            == "lease-lost"
        )
        assert (
            b.step(lambda _: SelectionChoice((), "Re-derived after expiry"))["state"]
            == "written"
        )
        assert not a_client.renew_reconciler(old)
        selected = pb.ClaimSelection.FromString(source.read_inputs().selection)
        assert selected.reconciler == b_client.origin and selected.revision == 2


def add_reconciler(service, owner, scope, name):
    node = service.prepare_node(name, name)
    owner.enroll(node)
    for channel in ("observations", "claims"):
        owner.set_log_grant(scope, channel, node, "read", allowed=True)
    for mode in ("read", "write"):
        owner.set_register_grant(scope, "claim-selection", node, mode, allowed=True)
    owner.set_role_grant(scope, "reconciler", node, allowed=True)
    return CorrespondenceClient(
        ReferenceChannels(service.connect("node/" + node)), scope
    )


def test_actual_http_reconciliation_failover_restart_and_unknown_reply(
    tmp_path, monkeypatch
):
    database, clock = tmp_path / "new-selection-authority.sqlite", [0.0]
    with authority(database) as (child, endpoint):
        service = RemoteResearchService(endpoint)
        owner, source = setup(service)
        first = add_reconciler(service, owner, source.scope, "reconciler148a")
        second = add_reconciler(service, owner, source.scope, "reconciler148b")
        a, b = loop(first, clock), loop(second, clock)
        # New native-clock observations in two references, with declared uncertainty.
        for i in (1, 2):
            _, raw = observation(
                row(i, ref=f"reference148-{i}"),
                noise(),
                origin=source.origin,
                scope=source.scope,
            )
            source.append_observation(
                pb.Observation.FromString(raw), context=RecordContext()
            )
            c = pb.CorrespondenceClaim.FromString(claim_record(i).data)
            c.author, c.domain = source.origin, source.scope
            c.observations[0].origin = source.origin
            source.append_claim(c, context=RecordContext())
        originals = source.read_inputs()
        assert a.step(choose)["state"] == "written"
        assert (
            b.step(lambda _: pytest.fail("second holder ran policy"))["state"]
            == "not-holder"
        )
        clock[0] = 2
        assert (
            a.step(lambda _: SelectionChoice(("proposal-2",), "Relabel complete set"))[
                "state"
            ]
            == "written"
        )
        assert list(
            pb.ClaimSelection.FromString(source.read_inputs().selection).claims
        ) == ["proposal-2"]
        # Revocation ends A's lease; B reconstructs current register and withdraws.
        old_lease = a._lease
        owner.set_role_grant(source.scope, "reconciler", first.origin, allowed=False)
        clock[0] = 4
        assert a.step(choose)["state"] == "lease-lost"
        assert (
            b.step(lambda _: SelectionChoice((), "Explicit withdrawal"))["state"]
            == "written"
        )
        empty = source.read_inputs().selection
        assert pb.ClaimSelection.FromString(empty).revision == 3
        with pytest.raises(Revoked):
            stale = pb.ClaimSelection.FromString(empty)
            stale.id, stale.previous, stale.revision = "old-handle-attempt", stale.id, 4
            stale.reconciler = first.origin
            first.select(stale, old_lease)
        # B reselects the old proposal; a lost reply is observed without replay.
        actual = second.select

        def lost(value, lease):
            actual(value, lease)
            raise Timeout("Injected after actual commit")

        monkeypatch.setattr(second, "select", lost)
        clock[0] = 6
        assert b.step(choose)["last_write"]["outcome"] == "unknown"
        monkeypatch.setattr(second, "select", actual)
        clock[0] = 8
        assert b.step(choose)["state"] == "unchanged"
        assert b.status()["last_write"]["outcome"] == "observed-in-register"
        current = source.read_inputs()
        assert pb.ClaimSelection.FromString(current.selection).revision == 4
        assert (
            current.observations == originals.observations
            and current.claims == originals.claims
        )
        # Selection alone cannot invent mapped time or produce a consistency pass.
        join = CorrespondenceJoin()
        for channel in ("observations", "claims"):
            for r in getattr(current, channel):
                join.ingest(channel, r.origin, r.sequence, r.data)
        join.select(pb.ClaimSelection.FromString(current.selection))
        result = join.build(
            domain=source.scope,
            epoch=pb.Epoch(id="unbound", start_ns=0, end_ns=1000),
            definition_sha256="0" * 64,
        )
        assert not result.factors and any(
            "mapped acquisition time" in s.waiting_for for s in result.statuses
        )
        join.close()
        surviving_lease = b._lease
        child.kill()
        child.wait(timeout=5)
        clock[0] = 10
        assert b.step(choose)["state"] == "disconnected"
    with authority(database) as (_, endpoint):
        service = RemoteResearchService(endpoint)
        reader = CorrespondenceClient(
            ReferenceChannels(service.connect("node/" + second.origin)), source.scope
        )
        assert not reader.renew_reconciler(surviving_lease)
        b.reconnect(reader)
        clock[0] = 12
        assert b.step(choose)["state"] == "unchanged"
        assert reader.read_inputs() == current
        fresh = loop(reader, clock)
        assert fresh.step(lambda _: None)["state"] == "held"
        # Write grant revocation refuses a newly derived decision; no queued payload.
        owner = service.connect("person/owner144")
        owner.set_register_grant(
            source.scope, "claim-selection", reader.origin, "write", allowed=False
        )
        clock[0] = 14
        assert (
            b.step(lambda _: SelectionChoice((), "Withdraw after restart"))["state"]
            == "lease-lost"
        )
        clock[0] = 16
        assert (
            b.step(lambda _: SelectionChoice((), "Withdraw after restart"))["state"]
            == "not-permitted"
        )
        assert b.status()["last_write"] is None
        owner.set_register_grant(
            source.scope, "claim-selection", reader.origin, "write", allowed=True
        )
        clock[0] = 46
        assert (
            b.step(lambda _: SelectionChoice((), "New decision after restored grant"))[
                "state"
            ]
            == "written"
        )
        assert (
            pb.ClaimSelection.FromString(reader.read_inputs().selection).revision == 5
        )
