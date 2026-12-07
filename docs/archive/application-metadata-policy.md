Non-binding exploration, archived 2026-12-07; not a gate or contract.

# Metadata retention for the first research slice

2026-12-06, checkpoint 123. Paper policy requirement for the
[candidate first slice](application-first-slice.md), its
[local revision contract](application-local-state.md) and
[interrupted removal trace](application-reconciliation.md). This is bounded A6/N5
and initial A7 specification. It supplies neither actual permission nor an implemented
retention mechanism, and does not accept A5 or authorize implementation.

## Decision: defer persistence until both policy and handling are established

Persistent L1 associations and removal intent M remain **deferred**. To admit them,
the selected research profile must explicitly permit the necessary metadata for the
named actor, local workspace, purpose and bounded lifetime, and Labspace must be able
to meet that policy for its actual copies. Neither prerequisite is established here.
Inspection access, a local save flag or a statement in this paper supplies neither.

This also defers the integrated borrowed-removal path proposed in 120. Under 121,
the exact record that dispatch may occur must complete durably before the explicit
remote call. Omitting that record or keeping it only in memory would change the
contract, not solve the missing retention permission. This decision does not alter
the reference service's existing person/offer permissions or its public operations.

An independently authored, permitted D1 description and a separately permitted,
bounded transient read of exact A1 remain possible useful outcomes for a later slice.
They are a reduced scope, not completion of 120's cessation trace or the full A7 exit.
Transient processing still creates copies with content duties; it is not an exemption.
No schema, storage engine, service, grant editor, mock or prototype is selected.

## Minimum policy at the owning boundary

The smallest missing policy is an explicit allowance for the **necessary association
and decision metadata**, including the possibility of retaining unresolved intent
after input removal, together with enforceable limits on that allowance. It must
come from authority competent to permit that content/use under the selected profile.
P's right to inspect or remove F_A does not establish that P can unilaterally authorize
archiving every returned fact about other actors. An application operator choosing a
folder or an expiration value cannot supply missing content authority.

The profile-to-application mapping must resolve the following before a persistent
path is admitted. These are semantic obligations, not proposed protocol fields:

- **Content and purpose:** the exact categories/required bindings below, for local
  association review, one explicitly reviewed removal and read-only reconciliation.
  Specify whether the identity and existence of those records may themselves remain.
  No numerical input use, shared publication, onward delivery or unrelated analytics
  follows from this allowance.
- **Actor and location:** the actual permitted actor and deliberately configured
  authority/profile, plus the local workspace and readers allowed to handle its
  copies. Local writer exclusion is still required. This does not grant the actor
  remote rights, enroll a node or solve protected personal-session binding.
- **Lifetime:** a finite retention horizon for L1/M and associated evidence, anchored
  to an explicit initial admission, with earlier applicable policy-end and removal
  conditions. Specify whether post-removal metadata use is permitted and for how
  long. A time bound needs a supported time basis and interruption behavior before
  implementation; an unqualified local clock is not evidence that it was met.
- **End handling:** permitted use after a policy change, how applicable changes are
  established, and what must happen to all affected copies, including unfinished
  writes and late replies. If the required validity evidence or handling is unavailable,
  refuse the affected use/admission instead of inventing an offline grace period.
- **Capacity and completion:** finite per-record/workspace budgets, the supported
  local write/cleanup completion claims and treatment of failure. These bounds must
  be chosen before implementation from the actual content and deployment; this paper
  supplies no universal byte count, expiry period or secure-erasure guarantee.

Labspace owns implementing this mapping and accounting for its copies. The reference
authority continues to decide enrollment, offer/removal state and result access.
Actual consumers continue to own their work and registered cleanup duties. A saved
policy reference can explain the basis of a local decision only while it may itself
be retained; it is not a new authoritative grant, permanent audit entitlement or
substitute for current permission. No new consent endpoint or metadata-grant service
is assumed. An actual agreed research policy and its implementation evidence are
still missing, rather than silently supplied by the trusted-lab assumption.

## Different content needs different permission

| Content | Candidate minimum retained meaning and use | Required limit |
|---|---|---|
| Independently authored D1 | Exact local revision of supported name, resource kind and properties/unknowns, for local description and inspection | Its author's actual local policy may permit retention until removal or policy end within a finite workspace budget. It need not inherit L1's lifetime merely because L1 refers to it. Copied offer facts, private source identities or pasted diagnostics remain subject to their own policy even when retyped. |
| Service-returned association metadata in L1 | Exact D1 dependency and deliberate authority/profile; known F_A, its immutable terms revision/predecessor where required, source owner/recipient, scope/channel/source/acquisition/interval and borrowed/use/output terms needed for the exact review | Permit only the supported necessary projection. Names, handles, actor identifiers, endpoints, terms and record existence can be private. No observations, private model, full response archive or custodian topology. If a required binding cannot be retained, do not save a weaker L1 and call it complete. |
| P's local intent M | Exact acting context, borrowed-history removal meaning, reviewed F_A/terms and association; local attempt correlation and evidence of the possible-dispatch phase | Locally authored intent does not make its embedded foreign metadata independently owned. Retention needs its own permitted purpose/lifetime, including unknown outcome. The correlation label is not a server operation identity, deduplication key or retry instruction. |
| Response, state and failure evidence | Only permitted evidence needed to distinguish M's acknowledgment/rejection/unknown outcome from a particular authorized F_A observation and local save outcome | Preserve operation and phase. A compact projection must identify its limits; it cannot masquerade as a full original response. No private error detail in another actor's pane, and no general debug archive of response bodies. The evidence expires under its actual policy even if it is useful for recovery. |
| A1 reference, if separately permitted | Exact output scope/channel/key/revision and supported named query context needed for a later explicit read | Optional persistence, with its own reader/use/lifetime basis. An output grant permits the supported read; it is not a general license to archive identifiers. A saved reference never guarantees future access. Omit persistent A1 payload caching in this candidate slice. |
| Transient A1 and its interpretation | Bounded returned content and original public receipt, preserving C1/Q1, target/source, units/axes, time/coverage and quality while in permitted use | Apply the actual result-copy policy to buffers and render/inspection resources. End handling must be supported even though no payload file is intended. No latest substitution, private dependency fetch or weakening of unsupported criteria. |

This is an allowance proposal with explicit exclusions, not evidence that any actual
metadata may now be saved. Different facts in one record can have different governing
terms; the record's intended use needs all required permissions together. A blanket
“metadata” label cannot resolve conflicting requirements. Splitting permitted content
may leave D1 useful, but missing exact dependencies still make L1/M use unavailable.
An allowed redacted description is a new revision, never a rewrite of D1 or a silent
replacement of L1's dependency. Hashing or renaming private facts does not escape them.

## An unresolved attempt cannot extend retention forever

For L1/M, the proposed horizon must cover only a finite admitted period. Reopening,
reading, failing to receive a reply, observing pending cleanup or declaring a request
unknown must not renew it. “Until the request is resolved” is not a sufficient upper
bound: M may never be resolved. Any later allowance needs its own actual authority;
it cannot revive expired copies, restore remote permission or rewrite M's history.

Input removal and metadata-policy end are distinct events. The profile must say
whether this minimal administrative context may remain after borrowed history is
removed, otherwise the application cannot assume a reconciliation archive is allowed.
Conversely, expiry of local metadata does not undo an installed remote removal. The
current reference profile still allows the original source-owner/recipient person
to inspect the offer after removal; that service right does not settle local archival
policy. A failed read is not evidence of a more specific policy change than the
supported response discloses.

If retention ends while M is unresolved, remove affected copies under the actual
policy even if that loses F_A's handle or the ability to correlate a late reply.
Keep a reduced marker only when its remaining content **and existence** are permitted.
There is no mandatory tombstone, recovery archive or permanent policy-evidence chain.
If no marker may remain, a later view cannot claim there were no previous attempts.
It also cannot invent a specific hidden attempt to explain missing information.

Deleting L1/M does not dispatch, cancel, retry or acknowledge anything. A late reply
keeps its original actor/authority/request meaning; deliver or retain it only in a
still-permitted context, otherwise handle its actual buffers under policy. Do not
redirect it into V's answer view. A genuinely new action needs separately reviewed
current context; it cannot be disguised as recovery or reconstructed from private
inventory. All saved intents stay inert on reopen.

## Actual copies, interruptions and cleanup claims

The application must identify the copies it actually creates and controls: complete
records, partial/staging files, previous revisions, in-memory objects, response/error
buffers and diagnostics. If backup, synchronization, export, crash reporting or a
host-managed copy path can receive the content, it must fit the admitted policy too.
The proposed minimum has no application export, sync, content-bearing general log or
payload cache. A setting or intention to exclude copies is not evidence that the
deployment prevents them. Where unavoidable copies cannot meet the policy, the
affected persistent path remains unavailable. This specifies no platform mechanism
and authorizes no deletion of unrelated host files or backups.

A partial write is actual retained content even when the revision is unavailable as
complete. Cleanup must account for it without loading unsupported content into a new
actor's view or copying it to an unlimited error log. Renaming a directory “quarantine”
does not permit bytes whose retention has ended. Logical unlinking is not evidence
of secure erasure, removal from backups or completion of another holder's work.
The later implementation must state its actual completion boundary and failure limits.

Application-process interruption is especially important. An inert saved intent may
survive a crash under 121's proposed durability domain, but a stopped application does
not thereby execute an expiry rule. A policy requiring deletion by a deadline while
the application is absent needs supported handling at the responsible deployment
boundary before admission. “Delete on next open” is sufficient only if the actual
policy permits that delay. This paper does not install a background cleaner, daemon
or scheduler, and does not promise deadline enforcement on an offline or failed host.

An inability to establish current validity blocks affected use; it does not itself
establish revocation or permit keeping copies longer than their actual terms. Failed
cleanup remains unresolved and cannot be reported complete. Prevent new admissions
that would compound the unsupported retention obligation. Capacity exhaustion likewise
rejects the save/dispatch prerequisite without dropping prior evidence, shortening
other duties or creating an emergency archive. The policy must be satisfiable under
the declared failure model; permission alone is not implementation evidence.

## Bounded challenge and surviving useful outcome

Suppose, only for this paper case, a later admitted policy permits the minimal L1/M
context through a finite end condition after removal, and the implementation can meet
its copy duties. D1 and L1 complete; the possible-dispatch record completes; P explicitly
submits removal, but no usable reply is retained. Later F_A inspection is unavailable.
M remains unknown. A1 can still be read as V under V's own current right and result
policy, without exposing L1/M or their existence to V.

When the admitted metadata period ends, L1/M and affected evidence are disposed of
under that policy. Independently permitted D1 can survive. A separately permitted A1
reference may survive, or a later exact query may use independently supplied permitted
context; no private handle is reconstructed merely to preserve convenience. If neither
is available, that exact reread is unavailable. No substitute result is selected.

Loss of M's context is a recovery limitation, not noncommit or completed cleanup.
N/H's registered duties continue under their authority, not this local record. Offer
inspection is not borrowed-input delivery and supplies no new registered metadata-
holder/acknowledgment mechanism. The inspector cannot acknowledge local metadata
deletion as N's or H's private-input cleanup. N's own node-wide duty can still block
B; H's aggregate pending alone does not block B once N is clear. No automatic work
resumption or physical stop follows from local deletion or process exit.

A1 retains C1/Q1 and its original receipt and interpretation. D1/L1 never prove the
solver used L1. Missing Q1-to-Q2 relation still blocks dependent current placement
and guidance. C2/R remains unresolved, observed C3 and last evidenced C1 remain
distinct, and no output-grant editing or selection recovery is introduced.

## Evidence and next decision

This proposal reuses the [record](../application-records.md),
[sharing](../application-sharing.md), [update/restore](application-updates.md) and
[connection](../application-connections.md) boundaries, with the
[RC](../../../nestbox-ng/docs/design/reference-contributions.md),
[RI](../../../nestbox-ng/docs/design/reference-input-custody.md) and
[RP](../../../nestbox-ng/docs/design/reference-publications.md) contracts and 122's
focused source findings. No new implementation source, primary web source or platform
mechanism was investigated. No service call, database operation or runtime test ran.
Generic contracts, provider mappings and demo implementation are unchanged.

The smallest unresolved policy requirement is now explicit; its actual authorization
and enforcement are absent, so the persistent paths remain deferred. Next: **which
A5 operation/deployment decisions can be accepted or explicitly deferred for a reduced
D1 plus transient exact-A1 path, with L1/M and removal still excluded?** Assess that
specific acceptance boundary and remaining evidence, without repeating the capability
inventory or claiming the larger slice complete. Remaining A6/N5 challenges, full A7,
user validation and implementation authorization remain open. Fresh demo input stays first.
