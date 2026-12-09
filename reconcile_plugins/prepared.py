"""Shared integrity validation of retained proposal transport material.

This checks byte and address bindings, not the truth of a numerical gate report.
"""

import hashlib

from nestbox.correspondence import InputRecord
from nestbox.schema import correspondence as validation
from nestbox.schema import model_pb2 as pb

from observation_ingest.receipts import decode, digest, text
from reconcile_plugins.proposals import MAX_PREPARED_BYTES, SiteProposals


def validate_prepared(batch):
    """Validate transport material; do not rerun or certify the numerical gates."""
    if not isinstance(batch, SiteProposals):
        raise TypeError("Prepared SiteProposals required")
    text(batch.scope)
    text(batch.author)
    if (
        type(batch.claims) is not tuple
        or len(batch.claims) > 3
        or type(batch.observations) is not tuple
        or not 1 <= len(batch.observations) <= 192
    ):
        raise ValueError("Bounded prepared claims and observations required")
    blobs = [batch.audit_json, batch.events_json, *batch.claims]
    for r in batch.observations:
        if (
            not isinstance(r, InputRecord)
            or type(r.sequence) is not int
            or not 1 <= r.sequence < 2**63
        ):
            raise ValueError("Original addressed observations required")
        text(r.origin)
        blobs.append(r.data)
    if (
        any(type(b) is not bytes for b in blobs)
        or sum(map(len, blobs)) > MAX_PREPARED_BYTES
    ):
        raise ValueError("Prepared payload budget/type refused")
    audit, events = decode(batch.audit_json), decode(batch.events_json)
    if (
        not isinstance(audit, dict)
        or audit.get("format") != "labspace-site-proposals-v1"
        or audit.get("estimate_consistency") != "unknown"
        or not isinstance(audit.get("basis"), dict)
        or audit.get("id") != digest(audit["basis"])
        or (audit["basis"].get("domain"), audit["basis"].get("author"))
        != (batch.scope, batch.author)
        or not isinstance(events, list)
        or not 1 <= len(events) <= 4
    ):
        raise ValueError("Prepared audit binding refused")
    addresses, ids, evidence = set(), set(), []
    for r in batch.observations:
        value = pb.Observation.FromString(r.data)
        if (
            validation.observation(value) != r.data
            or value.origin != r.origin
            or (r.origin, r.sequence) in addresses
            or value.id in ids
        ):
            raise ValueError("Prepared observation binding refused")
        addresses.add((r.origin, r.sequence))
        ids.add(value.id)
        evidence.append((r.origin, r.sequence, hashlib.sha256(r.data).hexdigest()))
    manifest = audit["basis"].get("evidence", [])
    if evidence != [(e["origin"], e["sequence"], e["sha256"]) for e in manifest]:
        raise ValueError("Prepared evidence manifest differs")
    claim_ids = []
    for raw in batch.claims:
        claim = pb.CorrespondenceClaim.FromString(raw)
        if (
            validation.claim(claim) != raw
            or (claim.author, claim.domain, claim.role)
            != (batch.author, batch.scope, pb.CorrespondenceClaim.PROPOSER)
            or any(
                r.first != r.last or (r.origin, r.first) not in addresses
                for r in claim.observations
            )
        ):
            raise ValueError("Prepared claim binding refused")
        reason = decode(claim.reason)
        if reason.get("basis_sha256") != audit["id"] or sorted(
            reason.get("assignment_proposal_ids", [])
        ) != sorted(audit["claims"]):
            raise ValueError("Prepared sibling binding refused")
        claim_ids.append(claim.id)
    if claim_ids != audit.get("claims") or len(set(claim_ids)) != len(claim_ids):
        raise ValueError("Prepared claim identities differ")
    return audit, claim_ids
