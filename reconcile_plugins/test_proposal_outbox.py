"""Delivery lifecycle fixtures and NEW actual receipt/gate/HTTP crash integration."""

import hashlib
import json
import subprocess
import sys
from dataclasses import replace

import pytest
from nestbox.correspondence import CorrespondenceClient, CorrespondenceInputs
from nestbox.net.substrate import NotGranted, RecordContext, Timeout, Unreachable
from nestbox.schema import correspondence as validation
from nestbox.schema import model_pb2 as pb
from nestbox_substrate_reference.channels import ReferenceChannels
from nestbox_substrate_reference.remote import RemoteResearchService

from observation_ingest import ObservationOutbox
from observation_ingest.receipts import canonical, digest
from observation_ingest.test_delivery import authority, packet, setup
from reconcile import Journal
from reconcile_plugins.inputs import InputReader
from reconcile_plugins.proposal_outbox import ProposalOutbox
from reconcile_plugins.proposals import DeclaredSiteProposer, SiteProposals
from reconcile_plugins.test_declared_sites import reducer
from reconcile_plugins.test_inputs import Client, claim_record, observed
from reconcile_plugins.test_proposals import material
from reconcile_view.server import Inspection


def scripted_batch():
    """Transport fixture only; not numerical support or a consistency pass."""
    obs = observed()
    basis = {
        "domain": "domain",
        "author": "reader",
        "evidence": [
            {
                "origin": obs.origin,
                "sequence": obs.sequence,
                "sha256": hashlib.sha256(obs.data).hexdigest(),
            }
        ],
    }
    batch_id = digest(basis)
    claim = pb.CorrespondenceClaim.FromString(claim_record().data)
    claim.author = "reader"
    claim.reason = canonical(
        {"basis_sha256": batch_id, "assignment_proposal_ids": [claim.id]}
    ).decode()
    audit = {
        "format": "labspace-site-proposals-v1",
        "id": batch_id,
        "basis": basis,
        "claims": [claim.id],
        "estimate_consistency": "unknown",
        "input_content_sha256": "0" * 64,
        "receipts": [],
        "fixture": "scripted transport only",
    }
    return SiteProposals(
        "domain",
        "reader",
        canonical(audit),
        (validation.claim(claim),),
        canonical([{"fixture": "no gate verdict"}]),
        (obs,),
    )


class Sender(Client):
    def __init__(self, batch):
        super().__init__()
        self.value = CorrespondenceInputs(batch.observations, (), None)
        self.sent, self.send_error, self.after = [], None, lambda: None

    def append_claim(self, value, *, context):
        assert context == RecordContext()
        if self.send_error:
            raise self.send_error
        self.sent.append(validation.claim(value))
        self.after()
        return 1


def test_durable_bytes_dedup_first_audit_and_writer_binding(tmp_path):
    batch = scripted_batch()
    path = tmp_path / "queue.sqlite"
    identity = json.loads(batch.audit_json)["id"]
    with ProposalOutbox(path, origin=batch.author, scope=batch.scope) as q:
        assert q.enqueue(batch) and not q.enqueue(batch)
        audit = json.loads(batch.audit_json)
        audit["input_content_sha256"], audit["receipts"] = "1" * 64, [{"copied": True}]
        assert not q.enqueue(replace(batch, audit_json=canonical(audit)))
        assert q.load(identity) == batch
        assert q.batch_ids() == (identity,)
        with pytest.raises(BlockingIOError):
            ProposalOutbox(path, origin=batch.author, scope=batch.scope)
        changed = replace(batch, events_json=canonical([{"changed": True}]))
        with pytest.raises(ValueError, match="identity"):
            q.enqueue(changed)
        assert q.status()["queued"] == 1
    with ProposalOutbox(path, origin=batch.author, scope=batch.scope) as q:
        assert q.load(identity) == batch and q.status()["state"] == "not-contacted"
    with pytest.raises(ValueError, match="binding"):
        ProposalOutbox(path, origin="different", scope=batch.scope)


@pytest.mark.parametrize("case", ["bytes", "count", "zero-claims"])
def test_budget_atomicity_and_batches_without_claims(tmp_path, case):
    batch = scripted_batch()
    if case == "zero-claims":
        audit = json.loads(batch.audit_json)
        audit["claims"] = []
        batch = replace(batch, claims=(), audit_json=canonical(audit))
    with ProposalOutbox(
        tmp_path / "q",
        origin=batch.author,
        scope=batch.scope,
        max_bytes=1 if case == "bytes" else 64 * 1024 * 1024,
        max_batches=1,
    ) as q:
        if case == "bytes":
            with pytest.raises(ValueError, match="budget"):
                q.enqueue(batch)
            assert q.status()["batches"] == q.status()["queued"] == 0
        else:
            assert q.enqueue(batch)
            if case == "zero-claims":
                assert q.status()["queued"] == 0
            else:
                audit = json.loads(batch.audit_json)
                audit["basis"]["variant"] = 2
                audit["id"] = digest(audit["basis"])
                audit["claims"] = []
                with pytest.raises(ValueError, match="budget"):
                    q.enqueue(replace(batch, claims=(), audit_json=canonical(audit)))
                assert q.status()["batches"] == 1


def test_backoff_pending_history_permission_latch_and_resume(tmp_path):
    batch, now = scripted_batch(), [0.0]
    sender = Sender(batch)
    reader = InputReader(sender, clock=lambda: now[0])
    path = tmp_path / "queue"
    with ProposalOutbox(
        path, origin=batch.author, scope=batch.scope, clock=lambda: now[0]
    ) as q:
        q.enqueue(batch)
        sender.error = Unreachable("offline read")
        assert q.pump(sender, reader)["state"] == "waiting-inputs"
        q.pump(sender, reader)
        assert sender.calls == 1 and not sender.sent
        sender.error = None
        sender.send_error = Timeout("lost acknowledgement")
        now[0] = 2
        assert q.pump(sender, reader)["state"] == "disconnected"
        assert q.pump(sender, reader)["pending"] == 1
        sender.send_error = NotGranted("write revoked")
        now[0] = 4
        assert q.pump(sender, reader)["state"] == "blocked"
    with ProposalOutbox(
        path, origin=batch.author, scope=batch.scope, clock=lambda: now[0]
    ) as q:
        sender.send_error = None
        assert q.pump(sender, reader)["state"] == "blocked" and not sender.sent
        q.resume()
        assert q.pump(sender, reader)["delivered"] == 1
        assert q.delivered() == (("proposal-1", 1),)
        assert sender.sent == list(batch.claims)


@pytest.mark.parametrize(
    "case", ["read-permission", "changed-evidence", "checksum", "index", "wrong-client"]
)
def test_no_cached_evidence_fallback_or_corrupt_delivery(tmp_path, case):
    batch = scripted_batch()
    sender = Sender(batch)
    reader = InputReader(sender)
    with ProposalOutbox(tmp_path / "q", origin=batch.author, scope=batch.scope) as q:
        q.enqueue(batch)
        if case == "read-permission":
            sender.error = NotGranted("read revoked")
        elif case == "changed-evidence":
            sender.value = replace(sender.value, observations=())
        elif case == "checksum":
            with q._db:
                q._db.execute("UPDATE batches SET payload=?", (b"{}",))
        elif case == "index":
            with q._db:
                q._db.execute("UPDATE claims SET id='changed'")
        else:
            sender.origin = "wrong"
            with pytest.raises(ValueError, match="binding"):
                q.pump(sender, reader)
            return
        assert q.pump(sender, reader)["state"] == "blocked" and not sender.sent
        if case == "read-permission":
            assert (
                reader.current_inputs() is None and reader.status()["snapshot"] is None
            )


def test_replace_path_refuses_and_does_not_open_foreign_database(tmp_path):
    path = tmp_path / "q"
    with ProposalOutbox(path, origin="reader", scope="domain") as q:
        path.rename(tmp_path / "retained")
        path.write_bytes(b"not an application queue")
        with pytest.raises(ValueError, match="replaced"):
            q.status()
        assert path.read_bytes() == b"not an application queue"


def test_each_append_needs_current_inputs_and_slow_read_does_not_fall_back(tmp_path):
    batch, now = scripted_batch(), [0.0]
    audit = json.loads(batch.audit_json)
    original = pb.CorrespondenceClaim.FromString(batch.claims[0])
    audit["claims"] = ["one", "two"]
    claims = []
    for identity in audit["claims"]:
        original.id = identity
        reason = json.loads(original.reason)
        reason["assignment_proposal_ids"] = audit["claims"]
        original.reason = canonical(reason).decode()
        claims.append(validation.claim(original))
    batch = replace(batch, audit_json=canonical(audit), claims=tuple(claims))
    sender = Sender(batch)
    reader = InputReader(sender, clock=lambda: now[0])
    read = sender.read_inputs

    def slow(**kwargs):
        result = read(**kwargs)
        now[0] += 6
        return result

    def after():
        now[0] = 2
        sender.read_inputs = slow

    sender.after = after
    with ProposalOutbox(
        tmp_path / "q", origin=batch.author, scope=batch.scope, clock=lambda: now[0]
    ) as q:
        q.enqueue(batch)
        status = q.pump(sender, reader)
        assert status["state"] == "waiting-inputs" and status["delivered"] == 1
        assert status["pending"] == 1 and len(sender.sent) == 1
        assert reader.current_inputs() is None


def test_invalid_acknowledgement_is_not_marked_delivered(tmp_path):
    batch = scripted_batch()
    sender = Sender(batch)
    sender.append_claim = lambda *_args, **_kwargs: False
    with ProposalOutbox(tmp_path / "q", origin=batch.author, scope=batch.scope) as q:
        q.enqueue(batch)
        status = q.pump(sender, InputReader(sender))
        assert status["state"] == "blocked" and status["pending"] == 1
        assert not q.delivered()


def test_real_gates_queue_sender_crash_authority_restart_and_beliefs(tmp_path):
    database, queue_path = (
        tmp_path / "NEW-authority.sqlite",
        tmp_path / "proposals.sqlite",
    )
    with authority(database) as (authority_child, endpoint):
        service = RemoteResearchService(endpoint)
        owner, source = setup(service)
        node = service.prepare_node("proposer149", "Proposal delivery integration")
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
        config, policy, placements, binding, rows, args = material(
            tmp_path, scope=source.scope, reference="reference-149"
        )
        policy["id"] = "synthetic-delivery-149"
        for r in rows:
            for joint in r["joints"]:
                joint["position_m"][0] += 0.09
        packet(
            tmp_path, rows
        )  # NEW coordinates, replaces only this test's temporary packet.
        with ObservationOutbox(
            tmp_path / "observations.sqlite", origin=source.origin, scope=source.scope
        ) as observations:
            spec = args["packets"][0]
            observations.ingest_packet(
                spec["path"],
                spec["receipt_path"],
                session=spec["session"],
                owner=spec["owner"],
                uncertainties=args["uncertainties"],
            )
            assert observations.pump(source, limit=64)["delivered"] == 63
        reader = InputReader(client, maximum_age=60)
        reader.poll()
        batch = DeclaredSiteProposer(config, policy, binding).prepare(reader, **args)
        assert len(batch.claims) == 3
        identity = json.loads(batch.audit_json)["id"]
        with ProposalOutbox(queue_path, origin=node, scope=source.scope) as q:
            assert q.enqueue(batch)
        # A separate sender exits AFTER the real HTTP commit but BEFORE local ack.
        script = tmp_path / "owned_sender.py"
        script.write_text("""import os, sys
from nestbox.correspondence import CorrespondenceClient
from nestbox_substrate_reference.channels import ReferenceChannels
from nestbox_substrate_reference.remote import RemoteResearchService
from reconcile_plugins.inputs import InputReader
from reconcile_plugins.proposal_outbox import ProposalOutbox
endpoint, path, node, scope = sys.argv[1:]
client = CorrespondenceClient(ReferenceChannels(RemoteResearchService(endpoint).connect("node/"+node)), scope)
reader = InputReader(client)
append = client.append_claim
def lost(value, *, context):
    append(value, context=context)
    os._exit(29)
client.append_claim = lost
with ProposalOutbox(path, origin=node, scope=scope) as q:
    q.pump(client, reader, limit=1)
raise SystemExit("sender failed to reach commit")
""")
        child = subprocess.run(
            [
                sys.executable,
                str(script),
                endpoint,
                str(queue_path),
                node,
                source.scope,
            ],
            capture_output=True,
            text=True,
            timeout=30,
            check=False,
        )
        assert child.returncode == 29, (child.stdout, child.stderr)
        assert len(client.read_inputs().claims) == 1
        authority_child.kill()
        authority_child.wait(timeout=5)
        with ProposalOutbox(queue_path, origin=node, scope=source.scope) as q:
            assert q.load(identity) == batch and q.status()["pending"] == 3
            assert q.pump(client, InputReader(client))["state"] == "waiting-inputs"
    with authority(database) as (_, endpoint):
        service = RemoteResearchService(endpoint)
        client = CorrespondenceClient(
            ReferenceChannels(service.connect("node/" + node)), source.scope
        )
        owner = service.connect("person/owner144")
        with ProposalOutbox(queue_path, origin=node, scope=source.scope) as q:
            owner.set_log_grant(
                source.scope, "observations", node, "read", allowed=False
            )
            denied = InputReader(client)
            assert q.pump(client, denied)["state"] == "blocked"
            assert (
                denied.current_inputs() is None and denied.status()["snapshot"] is None
            )
            owner.set_log_grant(
                source.scope, "observations", node, "read", allowed=True
            )
            q.resume()
            owner.set_log_grant(source.scope, "claims", node, "write", allowed=False)
            assert q.pump(client, InputReader(client))["state"] == "blocked"
            owner.set_log_grant(source.scope, "claims", node, "write", allowed=True)
            assert q.pump(client, InputReader(client))["state"] == "blocked"
            q.resume()
            assert q.pump(client, InputReader(client))["delivered"] == 3
            assert [seq for _, seq in q.delivered()] == [1, 2, 3]
            retained = q.load(identity)
            inputs = client.read_inputs()
            assert tuple(r.data for r in inputs.claims) == batch.claims
            assert len(inputs.observations) == 63 and inputs.selection is None
            assert not q.enqueue(retained)
        journal_path = tmp_path / "beliefs.jsonl"
        with Journal(journal_path) as journal:
            core = reducer(config, placements, journal=journal)
            assert retained.record_beliefs(core) == 4
            assert retained.record_beliefs(core) == 0
        with Journal(journal_path) as journal:
            assert (
                retained.record_beliefs(reducer(config, placements, journal=journal))
                == 0
            )
        snapshot = Inspection(journal_path).read()["snapshot"]
        assert all(
            e["status"] == "hypothesised" and e["waiting_for"] == ["consistency"]
            for e in snapshot["entities"].values()
        )
