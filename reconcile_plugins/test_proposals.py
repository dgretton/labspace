"""New synthetic receipt/gate/proposal integration; no capture or old run replay."""

import json
from copy import deepcopy
from dataclasses import replace

import numpy as np
import pytest
from nestbox.correspondence import (
    CorrespondenceClient,
    CorrespondenceInputs,
    InputRecord,
)
from nestbox.net.correspondence import CorrespondenceJoin
from nestbox.net.substrate import RecordContext, Revoked, Timeout
from nestbox.schema import correspondence as validation
from nestbox.schema import model_pb2 as pb
from nestbox_substrate_reference.channels import ReferenceChannels
from nestbox_substrate_reference.remote import RemoteResearchService

from observation_ingest import ObservationOutbox
from observation_ingest.receipts import digest, observation
from observation_ingest.test_delivery import authority, noise, packet, row, setup
from reconcile import Journal
from reconcile_plugins.inputs import InputReader
from reconcile_plugins.proposals import DeclaredSiteProposer
from reconcile_plugins.test_declared_sites import fixture, reducer
from reconcile_plugins.test_inputs import Client
from reconcile_view.server import Inspection


def material(tmp_path, *, scope="domain", reference="reference-147"):
    config, policy, placements = fixture()
    # A NEW translated coordinate set and explicitly synthetic scoring covariance.
    # The live empirical configuration and its existing refusals are unchanged.
    config["noise"]["within_covariance_m2"] = [(0.0001 * np.eye(3)).tolist()] * 25
    config["noise"]["shared_shape_loading_m"] = np.zeros((75, 1)).tolist()
    config["noise"]["shared_view_covariance"] = np.zeros((6, 6)).tolist()
    policy["id"] = "synthetic-proposals-147"
    rows, windows = [], []
    for p in placements:
        for r in p["rows"]:
            r["id"] = "proposal-147-" + r["id"]
            r["session"] = "synthetic-acquisition-147"
            r["reference"]["id"] = reference
            r["view_id"] = p["id"]
            r["clocks"]["callback_timestamp_ms"] = r["clocks"]["performance_now_ms"]
            for joint in r["joints"]:
                joint["position_m"] = (
                    np.array(joint["position_m"]) + [0.17, -0.23, 0.31]
                ).tolist()
        rows.extend(p["rows"])
        windows.append(
            {
                "id": p["id"],
                "session": p["rows"][0]["session"],
                "row_ids": [r["id"] for r in p["rows"]],
            }
        )
    paths = packet(tmp_path, rows)
    specs = [
        {
            "path": paths[0],
            "receipt_path": paths[1],
            "session": rows[0]["session"],
            "owner": "browser",
        }
    ]
    # Explicit proposed feature references; no live definition/epoch is invented.
    binding = {
        "domain": scope,
        "epoch_id": "synthetic-unmapped-epoch",
        "definition_sha256": digest({"synthetic-feature-resource": config["sites"]}),
        "landmarks": {
            s: {n: f"synthetic/{s}/{n}" for n in config["noise"]["joint_names"]}
            for s in config["sites"]
        },
    }
    uncertainties = {r["id"]: noise() for r in rows}
    return (
        config,
        policy,
        placements,
        binding,
        rows,
        {"packets": specs, "windows": windows, "uncertainties": uncertainties},
    )


@pytest.fixture
def prepared_source(tmp_path):
    config, policy, _placements, binding, rows, args = material(tmp_path)
    clock, client = [0.0], Client()
    records = tuple(
        InputRecord(
            "source",
            2 * i + 1,
            observation(
                r, args["uncertainties"][r["id"]], origin="source", scope="domain"
            )[1],
        )
        for i, r in enumerate(rows)
    )
    client.value = CorrespondenceInputs(records, (), None)
    reader = InputReader(client, clock=lambda: clock[0])
    reader.poll()
    return DeclaredSiteProposer(config, policy, binding), reader, client, clock, args


@pytest.mark.parametrize(
    "case",
    [
        "receipt",
        "missing",
        "noise",
        "position",
        "context",
        "duplicate",
        "stale",
        "shared-conflict",
    ],
)
def test_bound_inputs_refuse_before_calculation(prepared_source, monkeypatch, case):
    proposer, reader, client, clock, args = prepared_source
    monkeypatch.setattr(
        proposer._gates,
        "evaluate",
        lambda _: pytest.fail("Refusal must precede calculation"),
    )
    if case == "receipt":
        args["packets"][0]["receipt_path"].write_bytes(b"{}")
    elif case == "missing":
        client.value = replace(client.value, observations=client.value.observations[1:])
        reader.reopen()
        reader.poll()
    elif case == "noise":
        args["uncertainties"][args["windows"][0]["row_ids"][0]]["model_id"] = "changed"
    elif case in {"position", "context", "shared-conflict"}:
        record = client.value.observations[0]
        value = pb.Observation.FromString(record.data)
        if case == "position":
            value.samples[0].value[0] += 1
        elif case == "context":
            value.reference = "other-reference"
        else:
            # Both the explicit declaration and observed bytes agree locally,
            # but one shared ID now conflicts across the joint assignment.
            n = args["uncertainties"][args["windows"][0]["row_ids"][0]]
            for sample in value.samples:
                n["joints"][sample.slot]["shared"][0]["covariance"][0][0] *= 2
                sample.shared_noise[0].covariance.data[0] *= 2
        client.value = replace(
            client.value,
            observations=(
                replace(record, data=validation.observation(value)),
                *client.value.observations[1:],
            ),
        )
        reader.reopen()
        reader.poll()
    elif case == "duplicate":
        args["windows"][1]["row_ids"][0] = args["windows"][0]["row_ids"][0]
    else:
        clock[0] = 6
    with pytest.raises(ValueError):
        proposer.prepare(reader, **args)


def test_exact_binding_and_budgets(tmp_path, prepared_source):
    config, policy, _, binding, _, _ = material(tmp_path)
    missing = deepcopy(binding)
    missing["landmarks"].pop(next(iter(config["sites"])))
    with pytest.raises(ValueError, match="competitor"):
        DeclaredSiteProposer(config, policy, missing)
    missing = deepcopy(binding)
    missing["landmarks"][next(iter(config["sites"]))].pop("wrist")
    with pytest.raises(ValueError, match="25"):
        DeclaredSiteProposer(config, policy, missing)
    proposer, reader, _, _, args = prepared_source
    args["packets"] *= 193
    with pytest.raises(ValueError, match="Bounded"):
        proposer.prepare(reader, **args)


def test_ambiguous_geometry_emits_no_wire_proposal(prepared_source):
    proposer, reader, _, _, args = prepared_source
    args["windows"] = args["windows"][:1]
    args["uncertainties"] = {
        i: args["uncertainties"][i] for i in args["windows"][0]["row_ids"]
    }
    batch = proposer.prepare(reader, **args)
    report = json.loads(batch.audit_json)["report"]
    assert report["assignment"]["status"] != "assigned"
    assert not batch.claims
    assert all(
        v["assignment"] == v["consistency"] == "unknown"
        for v in report["events"][0]["candidates"].values()
    )


def test_calculation_that_outlives_read_refuses(prepared_source, monkeypatch):
    proposer, reader, _, clock, args = prepared_source

    def expire(_):
        clock[0] = 6
        return {}  # No geometry result can repair an expired input read.

    monkeypatch.setattr(proposer._gates, "evaluate", expire)
    with pytest.raises(ValueError, match="current"):
        proposer.prepare(reader, **args)


def test_noncontiguous_sources_detached_audit_and_publish_checks(prepared_source):
    proposer, reader, client, clock, args = prepared_source
    batch = proposer.prepare(reader, **args)
    assert len(batch.claims) == 3
    for raw in batch.claims:
        claim = pb.CorrespondenceClaim.FromString(raw)
        assert all(
            ref.first == ref.last and ref.first % 2 for ref in claim.observations
        )
        assert len(json.loads(claim.reason)["assignment_proposal_ids"]) == 3
    events = json.loads(batch.events_json)
    assert all(len(e["sources"]) == 1575 for e in events[1:])
    altered = json.loads(batch.audit_json)
    altered["estimate_consistency"] = "pass"
    assert json.loads(batch.audit_json)["estimate_consistency"] == "unknown"
    with pytest.raises(ValueError, match="index"):
        batch.publish_one(-1, client=client, reader=reader)
    client.origin = "another-writer"
    with pytest.raises(ValueError, match="binding"):
        batch.publish_one(0, client=client, reader=reader)
    client.origin = batch.author
    clock[0] = 6
    with pytest.raises(ValueError, match="current"):
        batch.publish_one(0, client=client, reader=reader)
    client.value = replace(client.value, observations=client.value.observations[1:])
    reader.reopen()
    reader.poll()
    with pytest.raises(ValueError, match="evidence"):
        batch.publish_one(0, client=client, reader=reader)


def test_real_http_independent_proposals_journal_and_restart(tmp_path, monkeypatch):
    database = tmp_path / "new-proposal-authority.sqlite"
    with authority(database) as (child, endpoint):
        service = RemoteResearchService(endpoint)
        owner, source = setup(service)
        node = service.prepare_node("proposer147", "Independent application proposer")
        owner.enroll(node)
        for channel in ("observations", "claims"):
            owner.set_log_grant(source.scope, channel, node, "read", allowed=True)
        owner.set_log_grant(source.scope, "claims", node, "write", allowed=True)
        owner.set_register_grant(
            source.scope, "claim-selection", node, "read", allowed=True
        )
        client = CorrespondenceClient(
            ReferenceChannels(service.connect("node/" + node)), source.scope
        )
        config, policy, placements, binding, _rows, args = material(
            tmp_path, scope=source.scope
        )
        with ObservationOutbox(
            tmp_path / "outbox.sqlite", origin=source.origin, scope=source.scope
        ) as outbox:
            spec = args["packets"][0]
            outbox.ingest_packet(
                spec["path"],
                spec["receipt_path"],
                session=spec["session"],
                owner=spec["owner"],
                uncertainties=args["uncertainties"],
            )
            assert outbox.pump(source, limit=64)["delivered"] == 63
        # An unrelated source row is never included by a broad min/max range.
        _, raw = observation(row(99), noise(), origin=source.origin, scope=source.scope)
        source.append_observation(
            pb.Observation.FromString(raw), context=RecordContext()
        )
        reader = InputReader(client, maximum_age=60)
        reader.poll()
        proposer = DeclaredSiteProposer(config, policy, binding)
        batch = proposer.prepare(reader, **args)
        audit = json.loads(batch.audit_json)
        assert len(batch.claims) == 3, audit["report"]["assignment"]
        assert audit["estimate_consistency"] == "unknown"
        original = client.read_inputs()
        assert original.selection is None and len(original.observations) == 64
        selected_addresses = set()
        for raw in batch.claims:
            claim = pb.CorrespondenceClaim.FromString(raw)
            assert claim.author == node and claim.role == claim.PROPOSER
            assert len(claim.bindings) == 25 and len(claim.observations) == 21
            assert all(
                r.origin == source.origin and r.first == r.last
                for r in claim.observations
            )
            selected_addresses.update((r.origin, r.first) for r in claim.observations)
        assert (
            len(selected_addresses) == 63
            and (source.origin, 64) not in selected_addresses
        )
        for record in batch.observations:
            observed = pb.Observation.FromString(record.data)
            assert not observed.HasField("acquired_ns")
            assert all(
                s.shared_noise[0].id == "synthetic-shared" for s in observed.samples
            )

        journal_path = tmp_path / "beliefs.jsonl"
        with Journal(journal_path) as journal:
            core = reducer(config, placements, journal=journal)
            assert batch.record_beliefs(core) == 4
            assert batch.record_beliefs(core) == 0
            assert all(
                s["status"] == "hypothesised" and s["waiting_for"] == ["consistency"]
                for s in core.snapshot()["entities"].values()
            )
            assert not any(p["kind"] == "commit" for p in core.plans())
        with Journal(journal_path) as journal:
            resumed = reducer(config, placements, journal=journal)
            assert batch.record_beliefs(resumed) == 0
        # The existing view reads the actual persisted hypotheses, not a scripted pass.
        state = Inspection(journal_path).read()
        for entity in state["snapshot"]["entities"].values():
            assert entity["status"] == "hypothesised"
            assert entity["waiting_for"] == ["consistency"]
            assert entity["evidence"][0]["source_count"] == 1575
            assert len(entity["evidence"][0]["sources"]) == 16

        actual_append = client.append_claim

        def lost_ack(value, *, context):
            actual_append(value, context=context)
            raise Timeout("Injected lost acknowledgement after real server commit")

        monkeypatch.setattr(client, "append_claim", lost_ack)
        with pytest.raises(Timeout):
            batch.publish_one(0, client=client, reader=reader)
        monkeypatch.setattr(client, "append_claim", actual_append)
        assert batch.publish_one(0, client=client, reader=reader) == 1
        assert batch.publish_one(1, client=client, reader=reader) == 2
        assert batch.publish_one(2, client=client, reader=reader) == 3
        after = client.read_inputs()
        assert after.observations == original.observations and after.selection is None
        assert tuple(r.data for r in after.claims) == batch.claims
        assert len(after.claims) == 3
        owner.set_log_grant(source.scope, "claims", node, "write", allowed=False)
        with pytest.raises(Revoked):
            batch.publish_one(0, client=client, reader=reader)
        owner.set_log_grant(source.scope, "claims", node, "write", allowed=True)
        # Generic join only: even an explicit test selection cannot invent time.
        join = CorrespondenceJoin()
        for channel in ("observations", "claims"):
            for record in getattr(after, channel):
                join.ingest(channel, record.origin, record.sequence, record.data)
        join.select(
            pb.ClaimSelection(
                id="test-selection",
                revision=1,
                reconciler=node,
                claims=audit["claims"],
                reason="Test pending native clocks, not a production decision",
            )
        )
        joined = join.build(
            domain=source.scope,
            epoch=pb.Epoch(id=binding["epoch_id"], start_ns=0, end_ns=1000),
            definition_sha256=binding["definition_sha256"],
        )
        assert not joined.factors and all(
            s.state == "pending" and "mapped acquisition time" in s.waiting_for
            for s in joined.statuses
        )
        join.close()
        # Revoke read access: no retained-read fallback can publish another claim.
        owner.set_log_grant(source.scope, "observations", node, "read", allowed=False)
        denied = InputReader(client)
        denied.poll()
        with pytest.raises(ValueError, match="current"):
            batch.publish_one(0, client=client, reader=denied)
        owner.set_log_grant(source.scope, "observations", node, "read", allowed=True)
        child.kill()
        child.wait(timeout=5)
    # Reconstruct from the actual restarted authority and exact saved receipt inputs.
    with authority(database) as (_, endpoint):
        service = RemoteResearchService(endpoint)
        client = CorrespondenceClient(
            ReferenceChannels(service.connect("node/" + node)), source.scope
        )
        reader = InputReader(client, maximum_age=60)
        reader.poll()
        rebuilt = proposer.prepare(reader, **args)
        assert (
            rebuilt.claims == batch.claims and rebuilt.events_json == batch.events_json
        )
        assert (
            json.loads(rebuilt.audit_json)["input_content_sha256"]
            != audit["input_content_sha256"]
        )
        assert rebuilt.publish_one(0, client=client, reader=reader) == 1
        assert len(client.read_inputs().claims) == 3
