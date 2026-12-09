"""Receipt-bound declared-site hypotheses through the Nestbox application API.

Only proposals are appended. Selection, time mapping, estimator consistency and
physical effects are deliberately not supplied by a geometric assignment.
"""

import hashlib
import json
import re
from dataclasses import dataclass

from nestbox.correspondence import InputRecord
from nestbox.net.substrate import RecordContext
from nestbox.schema import correspondence as validation
from nestbox.schema import model_pb2 as pb
from nestbox.schema.validation import identifier

from observation_ingest.receipts import canonical, digest, observation, read_packet
from reconcile_plugins.declared_sites import DeclaredSiteGates

MAX_PACKETS = 192
MAX_PACKET_TOTAL = 8 * 1024 * 1024
MAX_UNCERTAINTY = 8 * 1024 * 1024
MAX_PREPARED_BYTES = 16 * 1024 * 1024


def _current(reader, scope, author):
    status = reader.status()
    if (status["scope"], status["reader_origin"]) != (scope, author):
        raise ValueError("Proposal reader/writer/domain binding differs")
    inputs = reader.current_inputs()
    if inputs is None:
        raise ValueError("A current authorized input read is required")
    return inputs


@dataclass(frozen=True)
class SiteProposals:
    """Caller-owned immutable proposal material; not a delivery queue or cache.

    Audit JSON contains the full report, exact input/address/receipt bindings and
    all competing sites. Journal events retain original sample IDs. Consumers own
    retention/disposal of these copies under their ordinary research permissions.
    """

    scope: str
    author: str
    audit_json: bytes
    claims: tuple[bytes, ...]
    events_json: bytes
    observations: tuple[InputRecord, ...]

    def record_beliefs(self, core):
        """Persist hypotheses with the existing journal, never a passing consistency.

        Each event is validated before its write. An I/O or declaration failure
        can leave a prefix; resume/re-submit is idempotent, not atomic cross-store
        delivery or effect replay. No claim delivery is triggered here.
        """
        events = json.loads(self.events_json)
        return sum(core.submit(event) for event in events)

    def publish_one(self, index, *, client, reader):
        """One explicit append; exceptions propagate and no retry is scheduled.

        Recheck the exact evidence against a current read. New unrelated inputs or
        a changed selection do not rewrite this historical proposal. Every append
        still receives the backend's current write-permission check.
        """
        if type(index) is not int or not 0 <= index < len(self.claims):
            raise ValueError("A prepared proposal index is required")
        if (client.scope, client.origin) != (self.scope, self.author):
            raise ValueError("Proposal client binding differs")
        inputs = _current(reader, self.scope, self.author)
        current = {(r.origin, r.sequence): r.data for r in inputs.observations}
        if any(
            current.get((r.origin, r.sequence)) != r.data for r in self.observations
        ):
            raise ValueError("Proposal evidence is missing or changed")
        return client.append_claim(
            pb.CorrespondenceClaim.FromString(self.claims[index]),
            context=RecordContext(),  # No fabricated acquisition/shared time.
        )


class DeclaredSiteProposer:
    """Application configuration supplies every site/joint target explicitly.

    Binding fields: domain, epoch_id, definition_sha256 and landmarks[site][joint].
    These are proposed references, not proof of a deployed/current definition; the
    Nestbox join independently requires its exact definition and supported times.
    """

    def __init__(self, config, policy, binding):
        self._gates = DeclaredSiteGates(config, policy)
        raw_binding = canonical(binding)
        if len(raw_binding) > 256 * 1024:
            raise ValueError("Feature binding budget exceeded")
        binding = json.loads(raw_binding)
        if set(binding) != {"domain", "epoch_id", "definition_sha256", "landmarks"}:
            raise ValueError("Explicit exact feature binding required")
        for field in ("domain", "epoch_id"):
            identifier(binding[field])
        if not isinstance(binding["definition_sha256"], str) or not re.fullmatch(
            r"[a-f0-9]{64}", binding["definition_sha256"]
        ):
            raise ValueError("Exact feature definition hash required")
        landmarks = binding["landmarks"]
        if set(landmarks) != set(config["sites"]):
            raise ValueError("Every declared competitor needs feature bindings")
        targets = []
        for joints in landmarks.values():
            if set(joints) != set(self._gates.names):
                raise ValueError("All 25 joint bindings required at every site")
            for target in joints.values():
                identifier(target)
                targets.append(target)
        if len(set(targets)) != len(targets):
            raise ValueError("Distinct configured site/joint targets required")
        self._binding = binding

    def prepare(self, reader, *, packets, windows, uncertainties):
        """Verify saved receipts and observed bytes, then compute new gate proposals.

        packets: explicit path/receipt_path/session/owner dictionaries (<=192).
        windows: 1..3 dictionaries with id, session and ordered row_ids (<=64 each).
        uncertainties: the exact explicit per-row declarations used at admission.
        No scanning, segmentation, default noise, source relabel or network write.
        """
        scope, author = self._binding["domain"], reader.status()["reader_origin"]
        inputs = _current(reader, scope, author)
        if not isinstance(packets, list) or not 1 <= len(packets) <= MAX_PACKETS:
            raise ValueError("Bounded explicit receipt packets required")
        if not isinstance(windows, list) or not 1 <= len(windows) <= 3:
            raise ValueError("One to three explicit windows required")
        windows = json.loads(canonical(windows))
        keys = []
        for window in windows:
            if set(window) != {"id", "session", "row_ids"}:
                raise ValueError("Exact window identity/session/row_ids required")
            if (
                not isinstance(window["row_ids"], list)
                or not 1 <= len(window["row_ids"]) <= 64
            ):
                raise ValueError("Bounded explicit row IDs required")
            identifier(window["id"])
            identifier(window["session"])
            for row_id in window["row_ids"]:
                identifier(row_id)
                keys.append((window["session"], row_id))
        if len(set(keys)) != len(keys) or len({k[0] for k in keys}) != 1:
            raise ValueError("Distinct sources in one acquisition context required")
        if len(canonical(uncertainties)) > MAX_UNCERTAINTY:
            raise ValueError("Uncertainty declaration budget exceeded")
        uncertainties = json.loads(canonical(uncertainties))
        if set(uncertainties) != {k[1] for k in keys}:
            raise ValueError("Exact selected-row uncertainty declarations required")
        selected, receipts, total = {}, [], 0
        wanted = set(keys)
        for spec in packets:
            if set(spec) != {"path", "receipt_path", "session", "owner"}:
                raise ValueError("Explicit packet and receipt identity required")
            raw, ack, packet = read_packet(
                spec["path"],
                spec["receipt_path"],
                session=spec["session"],
                owner=spec["owner"],
            )
            total += len(raw) + len(ack)
            if total > MAX_PACKET_TOTAL:
                raise ValueError("Total receipt packet budget exceeded")
            receipt = {
                "packet_sha256": hashlib.sha256(raw).hexdigest(),
                "receipt_sha256": hashlib.sha256(ack).hexdigest(),
                "session": packet["session"],
                "owner": packet["owner"],
                "seq": packet["seq"],
                "selected_rows": [],
            }
            for row in packet["records"]:
                if row.get("session") != packet["session"]:
                    raise ValueError("Row and packet acquisition differ")
                key = (packet["session"], row["id"])
                if key not in wanted:
                    continue
                if key in selected and canonical(selected[key]) != canonical(row):
                    raise ValueError("Original receipt row identity changed")
                selected[key] = row
                receipt["selected_rows"].append(row["id"])
            if receipt["selected_rows"]:
                receipts.append(receipt)
        if set(selected) != wanted:
            raise ValueError("Selected rows are missing verified receipts")
        by_id = {}
        for record in inputs.observations:
            value = pb.Observation.FromString(record.data)
            if value.id in by_id:
                raise ValueError(
                    "Original observation identity has multiple log addresses"
                )
            by_id[value.id] = record
        bound, source_ids, shared = {}, set(), {}
        for key in keys:
            _, raw = observation(
                selected[key], uncertainties[key[1]], origin=author, scope=scope
            )
            expected = pb.Observation.FromString(raw)
            record = by_id.get(expected.id)
            if record is None:
                raise ValueError(
                    "Receipt observation has not arrived in current inputs"
                )
            # Attribution is the original authorized log origin.
            expected.origin = record.origin
            if validation.observation(expected) != record.data:
                raise ValueError(
                    "Receipt observation/model/context differs from current inputs"
                )
            for sample in expected.samples:
                for source in sample.provenance.source_ids:
                    if source in source_ids:
                        raise ValueError("Original sample used twice")
                    source_ids.add(source)
                for term in sample.shared_noise:
                    covariance = term.covariance.SerializeToString(deterministic=True)
                    if term.id in shared and shared[term.id] != covariance:
                        raise ValueError(
                            "Shared covariance identity changed across inputs"
                        )
                    shared[term.id] = covariance
            bound[key] = record
        placements = [
            {"id": w["id"], "rows": [selected[(w["session"], i)] for i in w["row_ids"]]}
            for w in windows
        ]
        report = self._gates.evaluate(placements)
        # A slow evaluation or concurrent reader change cannot turn retained input
        # into a current read. Preparation can be attempted after an explicit fresh read.
        if _current(reader, scope, author).content_sha256 != inputs.content_sha256:
            raise ValueError("Input snapshot changed during proposal preparation")
        evidence = [
            {
                "row_id": key[1],
                "origin": bound[key].origin,
                "sequence": bound[key].sequence,
                "sha256": hashlib.sha256(bound[key].data).hexdigest(),
            }
            for key in keys
        ]
        # Identity excludes unrelated current inputs and receipt filenames/copies.
        # Re-evaluating identical original evidence must not manufacture new claims.
        basis = {
            "domain": scope,
            "author": author,
            "binding": self._binding,
            "evidence": evidence,
            "gate_input": report["input_sha256"],
            "config": report["config_sha256"],
            "policy": report["policy_sha256"],
            "assignment_policy": report["assignment_policy"],
            "uncertainty_sha256": digest(uncertainties),
        }
        batch_id = digest(basis)
        selected_sites = (
            report["assignment"]["selected"]
            if report["assignment"]["status"] == "assigned"
            else {}
        )
        proposal_ids = {
            window["id"]: "site-proposal/"
            + digest([batch_id, window["id"], selected_sites[window["id"]]])
            for window in windows
            if window["id"] in selected_sites
        }
        claims = []
        for window in windows:
            site = selected_sites.get(window["id"])
            if site is None:
                continue
            claim = pb.CorrespondenceClaim(
                id=proposal_ids[window["id"]],
                author=author,
                role=pb.CorrespondenceClaim.PROPOSER,
                domain=scope,
                epoch_id=self._binding["epoch_id"],
                definition_sha256=self._binding["definition_sha256"],
                reason=canonical(
                    {
                        "basis_sha256": batch_id,
                        "assignment_proposal_ids": sorted(proposal_ids.values()),
                        "assignment_evidence_sha256": digest(evidence),
                        "placement": window["id"],
                        "site": site,
                        "meaning": "Correlated joint-assignment hypothesis; consistency unknown. "
                        "Proposal only, not selection or physical identity. The referenced proposals "
                        "collectively identify the assignment's complete observation set.",
                    }
                ).decode(),
            )
            for row_id in window["row_ids"]:
                record = bound[(window["session"], row_id)]
                claim.observations.add(
                    origin=record.origin,
                    first=record.sequence,
                    last=record.sequence,
                    group=pb.Observation.FromString(record.data).group,
                )
            for name in self._gates.names:
                claim.bindings.add(
                    slot=name,
                    residual=pb.ClaimBinding.POINT_IN_FRAME,
                    variables=[self._binding["landmarks"][site][name]],
                )
            claims.append(validation.claim(claim))
        events = [report["context_event"], *report["events"]]
        for event in events:
            event["id"] = "site-evidence/" + digest([batch_id, event["id"]])
            if event["kind"] == "claim":
                # Full correlated joint-assignment dependency.
                event["sources"] = sorted(source_ids)
        audit = {
            "format": "labspace-site-proposals-v1",
            "id": batch_id,
            "input_content_sha256": inputs.content_sha256,
            "basis": basis,
            "receipts": receipts,
            "report": report,
            "uncertainty_sha256": digest(uncertainties),
            "claims": [pb.CorrespondenceClaim.FromString(c).id for c in claims],
            "estimate_consistency": "unknown",
        }
        audit_raw, events_raw = canonical(audit), canonical(events)
        if (
            len(audit_raw)
            + len(events_raw)
            + sum(map(len, claims))
            + sum(len(record.data) for record in bound.values())
            > MAX_PREPARED_BYTES
        ):
            raise ValueError("Prepared proposal payload budget exceeded")
        return SiteProposals(
            scope,
            author,
            audit_raw,
            tuple(claims),
            events_raw,
            tuple(bound[key] for key in keys),
        )
