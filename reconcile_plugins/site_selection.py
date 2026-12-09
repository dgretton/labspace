"""Conservative selection of explicitly configured, locally prepared site batches.

The preparation catalog is trusted application material, not remote claim prose.
This selects provisional estimator inputs; it never supplies a consistency pass.
"""

import json
from dataclasses import dataclass

from nestbox.schema import model_pb2 as pb

from observation_ingest.receipts import canonical, digest
from reconcile_plugins.prepared import validate_prepared
from reconcile_plugins.proposals import DeclaredSiteProposer
from reconcile_plugins.selection import SelectionChoice

MAX_BATCHES = 128
MAX_BYTES = 64 * 1024 * 1024


@dataclass(frozen=True)
class _Batch:
    identity: str
    claims: tuple
    observations: tuple
    sources: frozenset
    ready: bool


class DeclaredSiteSelection:
    """An opt-in, site-only COMPLETE-domain policy for SelectionReconciler.step.

    Supply all competing local preparations, including incomplete deliveries and
    non-assigned reports. Unknown wire claims withhold the whole domain. Any source
    overlap with another catalog batch withholds both whole assignments, even if
    labels agree. No latest-wins/ranking/duplicate-evidence independence is assumed.
    Rebuild this immutable policy to change the catalog; original logs remain.
    """

    def __init__(self, config, gate_policy, binding, batches):
        # Reuse configuration validation, but never rerun fitting during selection.
        proposer = DeclaredSiteProposer(config, gate_policy, binding)
        self._scope = proposer._binding["domain"]
        if type(batches) is not tuple or len(batches) > MAX_BATCHES:
            raise ValueError("At most 128 explicit prepared batches required")
        total = 0
        catalog, identities, shared = [], {}, {}
        for batch in batches:
            audit, ids = validate_prepared(batch)
            total += sum(
                len(b)
                for b in (
                    batch.audit_json,
                    batch.events_json,
                    *batch.claims,
                    *(r.data for r in batch.observations),
                )
            )
            if total > MAX_BYTES:
                raise ValueError("Prepared catalog byte budget exceeded")
            basis, report = audit["basis"], audit.get("report", {})
            if (
                batch.scope != self._scope
                or basis.get("binding") != proposer._binding
                or basis.get("config") != proposer._gates.config_id
                or basis.get("policy") != proposer._gates.policy_id
                or report.get("config_sha256") != basis["config"]
                or report.get("policy_sha256") != basis["policy"]
                or report.get("input_sha256") != basis.get("gate_input")
                or report.get("assignment_policy") != basis.get("assignment_policy")
                or report.get("format") != "labspace-declared-site-gates-v1"
            ):
                raise ValueError("Prepared configuration/report binding differs")
            # Duplicate receipt copies/unrelated full-input hashes are not new work.
            stable = digest(
                {
                    k: v
                    for k, v in audit.items()
                    if k not in {"input_content_sha256", "receipts"}
                }
            )
            exact = (stable, batch.claims, batch.events_json, batch.observations)
            if audit["id"] in identities:
                if identities[audit["id"]] != exact:
                    raise ValueError("Prepared catalog identity changed")
                continue
            identities[audit["id"]] = exact
            sources = set()
            addressed = {}
            for record in batch.observations:
                value = pb.Observation.FromString(record.data)
                addressed[(record.origin, record.sequence)] = value
                for sample in value.samples:
                    support = set(sample.provenance.source_ids)
                    if not support or sources.intersection(support):
                        raise ValueError("Missing or repeated original sample support")
                    sources.update(support)
                    for term in sample.shared_noise:
                        covariance = term.covariance.SerializeToString(
                            deterministic=True
                        )
                        if term.id in shared and shared[term.id] != covariance:
                            raise ValueError("Shared covariance identity changed")
                        shared[term.id] = covariance
            assigned = report.get("assignment", {}).get("status") == "assigned"
            if bool(ids) != assigned:
                raise ValueError("Prepared claims and gate assignment disagree")
            if assigned:
                selected = report["assignment"]["selected"]
                placements = {p["id"]: p for p in report["placements"]}
                if (
                    len(placements) != len(ids)
                    or set(selected) != set(placements)
                    or len(set(selected.values())) != len(selected)
                    or any(
                        p["gates"] != {"shape": "pass", "stillness": "pass"}
                        for p in placements.values()
                    )
                ):
                    raise ValueError("Complete passing placement gates required")
                used, named = set(), set()
                row_addresses = {
                    e["row_id"]: (e["origin"], e["sequence"]) for e in basis["evidence"]
                }
                for raw in batch.claims:
                    claim = pb.CorrespondenceClaim.FromString(raw)
                    reason = json.loads(claim.reason)
                    placement, site = reason.get("placement"), reason.get("site")
                    if (
                        placement in named
                        or selected.get(placement) != site
                        or site not in proposer._binding["landmarks"]
                        or claim.epoch_id != binding["epoch_id"]
                        or claim.definition_sha256 != binding["definition_sha256"]
                        or reason.get("assignment_evidence_sha256")
                        != digest(basis["evidence"])
                        or claim.id
                        != "site-proposal/" + digest([audit["id"], placement, site])
                    ):
                        raise ValueError("Prepared placement/definition differs")
                    named.add(placement)
                    if {(r.origin, r.first) for r in claim.observations} != {
                        row_addresses[r] for r in placements[placement]["record_ids"]
                    }:
                        raise ValueError("Prepared placement evidence differs")
                    targets = proposer._binding["landmarks"][site]
                    if len(claim.bindings) != 25 or {
                        b.slot: (b.residual, tuple(b.variables)) for b in claim.bindings
                    } != {
                        n: (pb.ClaimBinding.POINT_IN_FRAME, (v,))
                        for n, v in targets.items()
                    }:
                        raise ValueError("Prepared site/joint targets differ")
                    for ref in claim.observations:
                        address = (ref.origin, ref.first)
                        if address in used or addressed[address].group != ref.group:
                            raise ValueError(
                                "Assignment repeats or changes observation groups"
                            )
                        used.add(address)
                if used != set(addressed):
                    raise ValueError("Assignment does not cover complete evidence")
                events = report["events"]
                if (
                    len(events) != len(ids)
                    or {e["entity"] for e in events} != set(selected)
                ) or any(
                    e["entity"] not in selected
                    or e["candidates"]
                    != {
                        site: {
                            "shape": "pass",
                            "stillness": "pass",
                            "assignment": "pass"
                            if site == selected[e["entity"]]
                            else "fail",
                            "consistency": "unknown",
                        }
                        for site in proposer._binding["landmarks"]
                    }
                    for e in events
                ):
                    raise ValueError("All competitors and unknown consistency required")
            catalog.append(
                _Batch(
                    audit["id"],
                    batch.claims,
                    batch.observations,
                    frozenset(sources),
                    assigned,
                )
            )
        self._batches = tuple(sorted(catalog, key=lambda b: b.identity))
        self._claims = {
            pb.CorrespondenceClaim.FromString(raw).id: raw
            for b in catalog
            for raw in b.claims
        }
        if len(self._claims) != sum(len(b.claims) for b in catalog):
            raise ValueError("Claim identity shared by distinct catalog batches")
        self._id = digest(
            {
                "profile": "labspace-site-selection-v1",
                "domain": self._scope,
                "binding": proposer._binding,
                "config": proposer._gates.config_id,
                "gates": proposer._gates.policy_id,
                "batches": [b.identity for b in self._batches],
            }
        )

    @property
    def scope(self):
        """The leased loop checks this even for an empty initial snapshot."""
        return self._scope

    def evaluate(self, inputs):
        """Pure detached decision; caller must supply a current authorized snapshot.

        The leased loop supplies freshness, a second read and renewal before write.
        Direct calls neither read the authority nor establish input freshness.
        """
        observations = {(r.origin, r.sequence): r.data for r in inputs.observations}
        proposals = {}
        for record in inputs.claims:
            claim = pb.CorrespondenceClaim.FromString(record.data)
            if claim.id in proposals or claim.domain != self._scope:
                raise ValueError("Duplicate or wrong-domain proposal")
            if claim.id in self._claims and record.data != self._claims[claim.id]:
                raise ValueError("Known proposal bytes changed")
            proposals[claim.id] = record.data
        unsupported = sorted(set(proposals) - set(self._claims))
        missing_selected = (
            sorted(
                set(pb.ClaimSelection.FromString(inputs.selection).claims)
                - set(proposals)
            )
            if inputs.selection
            else []
        )
        details, chosen = [], []
        for batch in self._batches:
            ids = sorted(pb.CorrespondenceClaim.FromString(b).id for b in batch.claims)
            reasons = []
            if unsupported:
                reasons.append("unsupported-domain-proposals")
            if missing_selected:
                reasons.append("missing-selected-proposals")
            if not batch.ready:
                reasons.append("geometry-not-assigned")
            if any(
                observations.get((r.origin, r.sequence)) != r.data
                for r in batch.observations
            ):
                reasons.append("missing-or-changed-evidence")
            if any(i not in proposals for i in ids):
                reasons.append("incomplete-siblings")
            if any(
                other.identity != batch.identity and batch.sources & other.sources
                for other in self._batches
            ):
                reasons.append("overlapping-original-sources")
            if not reasons:
                chosen.extend(ids)
            details.append(
                {
                    "batch": batch.identity,
                    "selected": not reasons,
                    "waiting_for": reasons,
                }
            )
        result = {
            "profile": "labspace-site-selection-v1",
            "policy_sha256": self._id,
            "domain": self._scope,
            "batches": details,
            "unsupported_count": len(unsupported),
            "unsupported_ids": unsupported[:32],
            "unsupported_sha256": digest(unsupported),
            "missing_selected_count": len(missing_selected),
            "missing_selected_ids": missing_selected[:32],
            "missing_selected_sha256": digest(missing_selected),
            "selected": sorted(chosen),
            "estimate_consistency": "unknown",
            "action": "hold" if missing_selected else "choose",
        }
        if missing_selected:
            # Keep the unresolved register reference visible. Writing an empty set
            # here would erase this blocker and permit a weaker choice next step.
            return None, result
        # No input hash here: the selection loop binds it separately. Including the
        # old register bytes in policy_reason would cause endless new revisions.
        reason = canonical(
            {
                "profile": result["profile"],
                "policy_sha256": self._id,
                "decision_sha256": digest(result),
                "meaning": "Provisional whole assignments only; consistency unknown",
            }
        ).decode()
        return SelectionChoice(tuple(result["selected"]), reason), result

    def __call__(self, inputs):
        return self.evaluate(inputs)[0]
