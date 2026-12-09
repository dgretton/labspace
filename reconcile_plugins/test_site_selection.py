"""New synthetic site-policy inputs; actual gates/API/lease integration below."""

import json
from copy import deepcopy
from dataclasses import replace

import pytest
from nestbox.correspondence import (
    CorrespondenceClient,
    CorrespondenceInputs,
    InputRecord,
)
from nestbox.net.correspondence import CorrespondenceJoin
from nestbox.net.substrate import RecordContext
from nestbox.schema import correspondence as validation
from nestbox.schema import model_pb2 as pb
from nestbox_substrate_reference.channels import ReferenceChannels
from nestbox_substrate_reference.remote import RemoteResearchService

from observation_ingest import ObservationOutbox
from observation_ingest.receipts import canonical, observation
from observation_ingest.test_delivery import authority, packet, setup
from reconcile import Journal
from reconcile_plugins.inputs import InputReader
from reconcile_plugins.proposal_outbox import ProposalOutbox
from reconcile_plugins.proposals import DeclaredSiteProposer
from reconcile_plugins.site_selection import DeclaredSiteSelection
from reconcile_plugins.test_declared_sites import reducer
from reconcile_plugins.test_inputs import Client, claim_record, selection
from reconcile_plugins.test_proposals import material
from reconcile_plugins.test_selection import Client as SelectionClient
from reconcile_plugins.test_selection import add_reconciler, loop
from reconcile_view.server import Inspection


def fresh_material(path, *, scope="domain", suffix="a"):
    config, gates, placements, binding, rows, args = material(path, scope=scope)
    # New coordinates and native acquisition/reference, never a historical replay.
    for row in rows:
        row["session"] = "synthetic-acquisition-151-" + suffix
        row["reference"]["id"] = "synthetic-reference-151-" + suffix
        for joint in row["joints"]:
            joint["position_m"][1] += 0.071
    for window in args["windows"]:
        window["session"] = rows[0]["session"]
    paths = packet(path, rows)
    args["packets"] = [
        {
            "path": paths[0],
            "receipt_path": paths[1],
            "session": rows[0]["session"],
            "owner": "browser",
        }
    ]
    return config, gates, placements, binding, rows, args


@pytest.fixture(scope="module")
def prepared(tmp_path_factory):
    path = tmp_path_factory.mktemp("site-policy-151")
    config, gates, _, binding, rows, args = fresh_material(path)
    client = Client()
    records = tuple(
        InputRecord(
            "source",
            i + 1,
            observation(
                r, args["uncertainties"][r["id"]], origin="source", scope="domain"
            )[1],
        )
        for i, r in enumerate(rows)
    )
    client.value = CorrespondenceInputs(records, (), None)
    reader = InputReader(client, maximum_age=60)
    reader.poll()
    proposer = DeclaredSiteProposer(config, gates, binding)
    batch = proposer.prepare(reader, **args)
    assert len(batch.claims) == 3
    # A second actual preparation over the same source evidence is a competitor,
    # even when a different local placement ID happens to get the same site labels.
    alternative = deepcopy(args)
    for w in alternative["windows"]:
        w["id"] += "-alternative"
    competing = proposer.prepare(reader, **alternative)
    incomplete_args = deepcopy(args)
    incomplete_args["windows"] = incomplete_args["windows"][:1]
    wanted = incomplete_args["windows"][0]["row_ids"]
    incomplete_args["uncertainties"] = {
        k: v for k, v in args["uncertainties"].items() if k in wanted
    }
    ambiguous = proposer.prepare(reader, **incomplete_args)
    assert not ambiguous.claims
    return config, gates, binding, batch, competing, ambiguous


def current(batch, count=None):
    return CorrespondenceInputs(
        batch.observations,
        tuple(
            InputRecord(batch.author, i + 1, raw)
            for i, raw in enumerate(batch.claims[:count])
        ),
        None,
    )


def test_whole_siblings_only_detached_and_stable_reason(prepared):
    config, gates, binding, batch, _, _ = prepared
    policy = DeclaredSiteSelection(config, gates, binding, (batch,))
    partial, report = policy.evaluate(current(batch, 2))
    assert not partial.claims
    assert report["batches"][0]["waiting_for"] == ["incomplete-siblings"]
    choice, report = policy.evaluate(current(batch))
    assert len(choice.claims) == 3 and report["estimate_consistency"] == "unknown"
    report["selected"].clear()
    assert policy(current(batch)) == choice
    assert (
        policy(replace(current(batch), selection=selection(claims=choice.claims)))
        == choice
    )
    duplicate = DeclaredSiteSelection(config, gates, binding, (batch, batch))
    assert duplicate(current(batch)) == choice


def test_empty_snapshot_cannot_withdraw_in_another_domain(prepared):
    config, gates, binding, _, _, _ = prepared
    policy = DeclaredSiteSelection(config, gates, binding, ())
    client = SelectionClient()
    client.scope = "other-domain"
    client.value = CorrespondenceInputs((), (), None)
    task = loop(client, [0.0])
    assert task.step(policy)["state"] == "refused"
    assert not client.writes and client.claims == 0


@pytest.mark.parametrize(
    "competitor", ["complete", "partial", "unpublished", "ambiguous"]
)
def test_overlap_with_any_competing_batch_withholds_whole_assignment(
    prepared, competitor
):
    config, gates, binding, batch, other, ambiguous = prepared
    if competitor == "ambiguous":
        other = ambiguous
    policy = DeclaredSiteSelection(config, gates, binding, (batch, other))
    count = {"complete": 3, "partial": 1, "unpublished": 0, "ambiguous": 0}[competitor]
    inputs = current(batch)
    extra = tuple(
        InputRecord(other.author, i + 4, raw)
        for i, raw in enumerate(other.claims[:count])
    )
    choice, report = policy.evaluate(replace(inputs, claims=inputs.claims + extra))
    assert not choice.claims
    assert all(
        "overlapping-original-sources" in b["waiting_for"] for b in report["batches"]
    )


@pytest.mark.parametrize(
    "case", ["unknown", "selected-missing", "evidence", "changed-claim", "wrong-domain"]
)
def test_no_weaker_fallback_or_changed_claim(prepared, case):
    config, gates, binding, batch, _, _ = prepared
    policy = DeclaredSiteSelection(config, gates, binding, (batch,))
    inputs = current(batch)
    if case == "unknown":
        inputs = replace(inputs, claims=inputs.claims + (claim_record(),))
    elif case == "selected-missing":
        inputs = replace(inputs, selection=selection(claims=("missing",)))
    elif case == "evidence":
        inputs = replace(inputs, observations=inputs.observations[1:])
    else:
        c = pb.CorrespondenceClaim.FromString(inputs.claims[0].data)
        if case == "changed-claim":
            c.reason += " "
        else:
            c.domain = "other"
        inputs = replace(
            inputs,
            claims=(
                replace(inputs.claims[0], data=validation.claim(c)),
                *inputs.claims[1:],
            ),
        )
        with pytest.raises(ValueError):
            policy(inputs)
        return
    if case == "selected-missing":
        assert policy(inputs) is None
        client = SelectionClient()
        client.value = inputs
        clock = [0.0]
        task = loop(client, clock)
        assert task.step(policy)["state"] == "held"
        clock[0] = 2
        assert task.step(policy)["state"] == "held" and not client.writes
        assert client.value.selection == inputs.selection
    else:
        assert not policy(inputs).claims


@pytest.mark.parametrize(
    "case",
    ["policy", "competitors", "consistency", "target", "row-assignment", "budget"],
)
def test_catalog_refuses_configuration_report_or_wire_changes(prepared, case):
    config, gates, binding, batch, _, _ = prepared
    audit = json.loads(batch.audit_json)
    if case == "policy":
        gates = {**gates, "id": "different-policy"}
    elif case in ("competitors", "consistency"):
        candidates = audit["report"]["events"][0]["candidates"]
        if case == "competitors":
            candidates.pop(next(iter(candidates)))
        else:
            next(iter(candidates.values()))["consistency"] = "pass"
        batch = replace(batch, audit_json=canonical(audit))
    elif case in ("target", "row-assignment"):
        claim = pb.CorrespondenceClaim.FromString(batch.claims[0])
        if case == "target":
            claim.bindings[0].variables[0] = "not-declared"
        else:
            second = pb.CorrespondenceClaim.FromString(batch.claims[1])
            claim.observations[0].CopyFrom(second.observations[0])
        batch = replace(batch, claims=(validation.claim(claim), *batch.claims[1:]))
    with pytest.raises(ValueError):
        DeclaredSiteSelection(
            config, gates, binding, (batch,) * (129 if case == "budget" else 1)
        )


def test_actual_receipts_gates_partial_delivery_leased_selection_restart(tmp_path):
    database, clock = tmp_path / "new-authority.sqlite", [0.0]
    with authority(database) as (child, endpoint):
        service = RemoteResearchService(endpoint)
        owner, source = setup(service)
        selector = add_reconciler(service, owner, source.scope, "selector151")
        config, gates, placements, binding, rows, args = fresh_material(
            tmp_path, scope=source.scope
        )
        with ObservationOutbox(
            tmp_path / "observations.sqlite", origin=source.origin, scope=source.scope
        ) as q:
            spec = args["packets"][0]
            q.ingest_packet(
                spec["path"],
                spec["receipt_path"],
                session=spec["session"],
                owner=spec["owner"],
                uncertainties=args["uncertainties"],
            )
            assert q.pump(source, limit=64)["delivered"] == len(rows) == 63
        reader = InputReader(source, maximum_age=60)
        reader.poll()
        batch = DeclaredSiteProposer(config, gates, binding).prepare(reader, **args)
        policy = DeclaredSiteSelection(config, gates, binding, (batch,))
        task = loop(selector, clock)
        queue_path = tmp_path / "proposals.sqlite"
        with ProposalOutbox(queue_path, origin=source.origin, scope=source.scope) as q:
            q.enqueue(batch)
            assert q.pump(source, reader, limit=1)["delivered"] == 1
            assert task.step(policy)["state"] == "written"
            first = pb.ClaimSelection.FromString(source.read_inputs().selection)
            assert not first.claims
            assert q.pump(source, reader)["delivered"] == 3
            clock[0] = 2
            assert task.step(policy)["state"] == "written"
            selected = source.read_inputs()
            chosen = pb.ClaimSelection.FromString(selected.selection)
            assert len(chosen.claims) == 3 and chosen.revision == 2
            clock[0] = 4
            assert task.step(policy)["state"] == "unchanged"
        # Selection is provisional input choice, not mapped time or confirmation.
        join = CorrespondenceJoin()
        for channel in ("observations", "claims"):
            for r in getattr(selected, channel):
                join.ingest(channel, r.origin, r.sequence, r.data)
        join.select(chosen)
        result = join.build(
            domain=source.scope,
            epoch=pb.Epoch(id=binding["epoch_id"], start_ns=0, end_ns=1000),
            definition_sha256=binding["definition_sha256"],
        )
        assert not result.factors and all(
            "mapped acquisition time" in s.waiting_for for s in result.statuses
        )
        join.close()
        journal_path = tmp_path / "beliefs.jsonl"
        with Journal(journal_path) as journal:
            core = reducer(config, placements, journal=journal)
            batch.record_beliefs(core)
        assert all(
            e["status"] == "hypothesised" and e["waiting_for"] == ["consistency"]
            for e in Inspection(journal_path).read()["snapshot"]["entities"].values()
        )
        child.kill()
        child.wait(timeout=5)
        clock[0] = 6
        assert task.step(policy)["state"] == "disconnected"
    with authority(database) as (_, endpoint):
        service = RemoteResearchService(endpoint)
        selector = CorrespondenceClient(
            ReferenceChannels(service.connect("node/" + selector.origin)), source.scope
        )
        source = CorrespondenceClient(
            ReferenceChannels(service.connect("node/" + source.origin)), source.scope
        )
        # Rebuild policy from exact locally retained work, read the real authority.
        with ProposalOutbox(queue_path, origin=source.origin, scope=source.scope) as q:
            restored = q.load(q.batch_ids()[0])
        policy = DeclaredSiteSelection(config, gates, binding, (restored,))
        fresh = loop(selector, clock)
        assert fresh.step(policy)["state"] == "unchanged"
        assert selector.read_inputs() == selected
        # A new acquisition/reference stays in the same domain. Shared uncertainty
        # remains shared; disjoint source IDs only prevent original-data reuse.
        second_path = tmp_path / "second-acquisition"
        second_path.mkdir()
        _, _, _, _, second_rows, second_args = fresh_material(
            second_path, scope=source.scope, suffix="b"
        )
        with ObservationOutbox(
            second_path / "observations.sqlite",
            origin=source.origin,
            scope=source.scope,
        ) as q:
            spec = second_args["packets"][0]
            q.ingest_packet(
                spec["path"],
                spec["receipt_path"],
                session=spec["session"],
                owner=spec["owner"],
                uncertainties=second_args["uncertainties"],
            )
            assert q.pump(source, limit=64)["delivered"] == len(second_rows) == 63
        reader = InputReader(source, maximum_age=60)
        reader.poll()
        second_batch = DeclaredSiteProposer(config, gates, binding).prepare(
            reader, **second_args
        )
        with ProposalOutbox(queue_path, origin=source.origin, scope=source.scope) as q:
            q.enqueue(second_batch)
            assert q.pump(source, reader)["delivered"] == 6
        policy = DeclaredSiteSelection(config, gates, binding, (restored, second_batch))
        clock[0] = 8
        assert fresh.step(policy)["state"] == "written"
        combined = source.read_inputs()
        assert len(pb.ClaimSelection.FromString(combined.selection).claims) == 6
        assert len(combined.observations) == 126
        assert (
            len(
                {
                    pb.Observation.FromString(r.data).reference
                    for r in combined.observations
                }
            )
            == 2
        )
        assert all(
            not pb.Observation.FromString(r.data).HasField("acquired_ns")
            for r in combined.observations
        )
        # An independent unsupported interpretation cannot silently be ignored.
        extra = pb.CorrespondenceClaim.FromString(batch.claims[0])
        extra.id, extra.reason = "unsupported-151", "An unreviewed interpretation"
        source.append_claim(extra, context=RecordContext())
        clock[0] = 10
        assert fresh.step(policy)["state"] == "written"
        after = source.read_inputs()
        assert not pb.ClaimSelection.FromString(after.selection).claims
        assert len(after.claims) == 7 and after.observations == combined.observations
