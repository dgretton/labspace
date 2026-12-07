Non-binding exploration, archived 2026-12-07; not a gate or contract.

# Local revisions, retained metadata and interrupted intent

2026-12-06, checkpoint 121. Paper contract for the local portion of the
[candidate first slice](application-first-slice.md). This advances A6/N5 and the
initial A7 proposal; it does not complete either exit, accept A5, validate the
workflow with users or authorize implementation. No storage engine, framework,
public schema, API, service mock or prototype is selected.

## Decision and owning boundaries

Treat a completed local save as a promise about one exact, permitted local revision
under a declared failure model. Treat a saved remote intention as information for
review and reconciliation, never an instruction to execute on reopening. Local
durability, a remote request's outcome, observed remote state and pending duties
remain separate facts. None can stand in for the others.

Labspace owns local typed meaning, exact references, actor separation, local write
completion and its actual copies. The configured reference authority owns current
enrollment, offer/removal state and result access. Actual managed consumers own
their private work and cleanup assertions. Content authorities supply the applicable
retention/use terms; Labspace must implement them for what it retains. A local
“allowed” flag, saved inspection or content hash cannot create that permission.

The first slice has local D1 resource-description and L1 metadata-association
revisions. Selecting them for inspection changes only that inspection's context.
It neither publishes them nor creates a shared configuration decision. A1 keeps its
original C1/reference/time/quality bindings. D2/L2 edits cannot rewrite A1, prove the
solver used L1, select C2 or resolve an earlier C2 request R. Current C3 and last
evidenced consumer C1 remain distinct where that context is available and permitted.

## Smallest retainable content

These are semantic requirements, not proposed field names or a wire format. Each
record must have bounded size and a supported type/version. Unknown required
semantics prevent its operational use. A human-readable label does not replace an
exact reference or establish physical identity.

| Local content | Minimum useful meaning | Retention boundary |
|---|---|---|
| D1 description | Operator-authored name, supported resource kind and explicitly typed properties/unknowns, with exact local revision identity | Retain independently authored content under its actual local policy until that policy ends or the owner removes it, within the workspace's finite budget. Copied private facts do not become independently owned merely by typing them into D1. No mandatory physical owner, endpoint, pose or invented occupant identity. |
| L1 inspection association | Exact D1 revision; deliberately configured authority/profile; known F_A and its scope/channel/source/acquisition bindings needed for this metadata-review use | Persist only the minimum permitted association context, with the basis and limits of its retention. Offer identities, endpoints, source identities and even names can be private. Do not copy observation payloads, private models or custodian topology. |
| Reviewed removal intent | Exact authority/profile and acting person P; operation meaning “remove borrowed recipient history”; exact F_A and the reviewed terms/context needed to prevent retargeting | Retain only if those details may be kept for this purpose and lifetime. A local attempt label can correlate local evidence but is not a server operation ID or deduplication key. No credentials or node-identity material belongs in it. |
| Request and observation evidence | The permitted acknowledgment, rejection or uncertainty for that attempt, separately from a permitted F_A state observation at its read boundary | Keep original meaning and available attribution. A compact projection must say what it omits; it cannot claim to be the original full receipt. Neither an old reply nor a saved observation certifies current authority. |
| A1 inspection reference | Exact output scope/channel/key/revision and the named query context needed to request that answer again | A reference can itself be private. A reread needs V's current rights. The first slice need not persist result payloads; bounded transient reading preserves the original public receipt and supported interpretation while in use. |
| Diagnostics and temporary copies | Only what the permitted operation needs to explain its own failure or progress | Apply the same content rules to error details, buffers, partial writes and logs. Do not retain full responses, assertions, private handles or hidden counts in a general debug log. |

An authorized inspection is not a universal grant to archive every returned detail.
The reference offer's `use` and `retained_output` labels do not themselves specify
an arbitrary local administrative-metadata retention policy. Before implementing
persistent L1 or intent storage, establish which exact metadata the selected profile
permits this application to retain, for which actor/use and until which condition.
This is a required application/profile mapping, not a new claim about RC or RP.
If it cannot be established, the affected persistent association or removal path
is unavailable. Independently permitted local description and transient result
inspection may still be useful. Do not save sensitive metadata first and resolve
its retention later.

Define finite per-record and workspace limits before implementation; this paper
does not invent representative byte counts or a universal expiration period.
Capacity exhaustion rejects a new save before reporting success. It does not
silently discard old evidence, shorten someone else's required duty or create an
unbounded emergency log. The operator can explicitly remove content where its
policy permits, or use independently available operations.

Known removal/expiry applies to the actual affected content and copies. Discard
disallowed metadata even if that loses the handle needed to explain an old request.
A scrubbed marker is retained only if its remaining existence/content is permitted;
there is no mandatory permanent tombstone. Loss of evidence leaves a recovery
limitation, not proof of noncommit. Independently authored D1 may survive loss of
L1; do not retain L1's private facts inside a renamed description or digest.

Immutable revision identity means that an identity never names different content,
not that all historical bytes must be kept forever. An allowed redacted description
is a new revision with its permitted basis; it does not rewrite the removed revision
or silently replace references to it. A missing exact dependency makes that use
unavailable. Names, hashes, identical bytes and a later grant cannot revive an old
authorization instance.

## What a completed local write means

The minimum proposed durability domain is the same configured local workspace
across normal close/reopen and application-process interruption. This is a requirement
for a later implementation to demonstrate, not evidence that any current file writer
already provides it. Host power loss, filesystem/media loss, another device, backup
restore and migration need their own declared behavior and evidence; they are not
silently covered by the word “saved.” A storage choice cannot be qualified solely
because a read immediately after writing returns the expected bytes.

One complete D1 revision is a save unit; L1, an intent and each evidence update have
their own save outcomes. A revision is visible as complete with its exact validated
content and bindings, or is unavailable as a complete revision. Torn content cannot
be repaired by defaulting missing fields, merging another revision or choosing
“latest.” Preserve an earlier complete revision only while it is still permitted;
do not make that earlier revision masquerade as the requested new one.

Report completion only after the persistence boundary has established its promised
completion condition. A save with a lost completion response is **local outcome
unknown**, not definitely failed. A supported read of the exact expected revision
can reconcile that local content save. Absence or unreadability does not prove it
never completed, and exact local bytes never settle a remote request. No remote
call is a side effect of saving, validating or reading a local revision.

L1 pins D1 rather than a mutable display label. The initial path requires D1's
complete permitted revision before completing L1. D1 can therefore save while L1
fails; D1 stays usable on its own. After later deletion or loss of D1, L1 must not
bind D2 automatically. If policy permits retaining L1's remaining content, report
the missing dependency only to its authorized local reader. There is no transaction
or rollback spanning D1, L1, F_A removal and cleanup.

Keep the initial workspace to one active local writer/control-dispatch owner, with
supported exclusion before any mutation. Other clients may inspect only through
their permitted local read boundary; they cannot silently become a second dispatcher.
This is a small admission requirement, not a selected lock mechanism, shared service,
scheduler or cross-device sync design. An implementation unable to establish the
exclusion must refuse the affected write/dispatch. Local exclusion grants no remote
authority and does not replace N's managed runtime guard.

## Saved intent must not become an unattended command

Preparing and saving an intent does not dispatch it. An explicit current action
may submit only after checking the configured authority, actual acting person,
exact reviewed F_A and required terms. `remove_borrowed` accepts the offer identity;
an application's scope alias is not an argument that constrains the service call.
The composition must reject a mismatched association instead of retargeting it.
The service still enforces its own current person/offer authority.

Before that explicit dispatch, the local boundary must durably record that dispatch
**may occur** for this exact intent. If this write is failed or uncertain, do not
dispatch. If it completes and the process dies before sending, reopening may
conservatively show an unresolved attempt even though nothing was sent. That is an
acceptable loss of precision; declaring “not sent” after a request might have left
is not. This requirement supplies no exactly-once transport, remote cancellation,
server decision lookup or automatic retry queue.

Once dispatch may have occurred, a received response and its successful local save
are separate events. A valid reply can be shown to its still-authorized initiating
context even if saving it fails, with that persistence failure explicit. On reopening,
the durable evidence may still say unknown. Recover only what the supported remote
inspection can establish. F_A removal installed/pending can be observed without
identifying whether this particular attempt installed it.

“Prepared, not sent” requires continuity evidence that this intent never reached a
dispatch boundary. It cannot be inferred from a missing marker in an older backup,
an incomplete record set or a journal whose continuity is unknown. Even an intact
prepared intent is inert on reopen. A fresh intentional removal, if still needed,
requires a separately reviewed current decision; it must not be disguised as
recovery of the previous attempt. Output-grant editing remains excluded entirely.

Deleting an intent or losing its local evidence does not cancel a request, undo
removal or settle holder duties. The local marker is about possible dispatch, not
permission to retain its metadata indefinitely. Content obligations can require
removing it while the historical request outcome remains unknown.

## Reopen, actor change and observable partial outcomes

Reopening first establishes the intended local workspace/actor context and checks
the permitted exact content. Local access, retention of an existing copy and current
remote read permission are separate questions; a cached grant cannot answer them.
No new offline grace is introduced. Without a supported basis for an affected use,
leave it unavailable. A missing workspace is not a newly initialized empty lab.

An actor change detaches the previous actor's content and in-flight responses from
the new view. A late response belongs to its original authority, actor and request,
even if the new person uses the same device or label. Deliver or retain it only
where still permitted; otherwise account for and dispose of its actual buffers
under policy. Do not redirect it to the new actor or fetch private context to make
it fit. A local workspace label is not authenticated identity or an access-control
implementation. Protected personal sessions and onward delivery retain the
[connection review's](../application-connections.md) separate gaps.

| Interruption or changed context | Observable result after permitted inspection | What remains separate |
|---|---|---|
| D1 completes; L1 is rejected or only partially written | Exact D1 remains saved; L1 is unavailable as a complete association | No rollback of D1, no inferred stream connection and no remote operation |
| L1 completed but its local completion reply was lost | An authorized exact revision read may establish L1 now exists with the expected content | Local write history need not be reconstructed; this says nothing about F_A removal |
| The record of possible dispatch completes; the process stops before any reply is saved | The attempt remains unresolved; permitted fresh inspection may show F_A unchanged or removal installed/pending | An unchanged observation at one read boundary does not fence a still in-flight request or prove noncommit |
| Removal commits; reply or evidence save is lost | F_A inspection can report installed removal and aggregate pending, while the attempt's outcome remains unknown | No resend on reopen, invented request identity or fictional rollback |
| P changes to a result-only V before a reply arrives | V sees only its permitted answer context; P's response is handled within P's permitted boundary | No private association, offer terms or custodian information follows from V's result grant |
| L1 or intent metadata can no longer be retained | Remove the affected content/copies according to policy; report only a permitted recovery limitation | Missing details do not mean the remote request failed or cleanup completed; no automatic handle reconstruction |
| A stored revision is corrupt, unsupported or from continuity-unknown restoration | Affected local use is unavailable; independently permitted exact reads may remain possible | No fallback authority, restored grants, “latest” substitution or resumed dispatch |
| N's own duties clear while H remains pending | Separate authorized observations can show N clear and aggregate F_A pending | V needs neither observation; N cannot acknowledge H and the local workspace does not certify either cleanup |

These outcomes need separate reporting rather than one saved/success/ready bit.
An old F_A observation stays historical until another authorized read; timestamps
or receipt arrival order do not create a global snapshot or current permission.
If current inspection is unavailable, preserve the last permitted observation with
its limits. Unknown C2/R is not resolved by any of these local records.

The [shared-node limits](application-scope-review.md) still apply: one managed job,
node-wide pending-duty admission/cancellation and actual drainage by N. N's pending
duty can block independent B work; H's aggregate pending duty alone does not block
B once N is clear. No automatic resumption or instantaneous stop is promised.
Neither deleting this workspace nor exiting its process releases selections,
acknowledges private caches or physically stops acquisition/controller execution.

## Acceptance boundary and next question

A later implementation must demonstrate complete-or-unavailable local revisions,
truthful completion/unknown outcomes under its declared interruption model, exact
reference checks, no dispatch without the completed record of possible dispatch, no
dispatch on reopen, actor-safe late responses and actual policy handling for partial
files/buffers/logs. This paper performs none of those runtime checks. A failed local
cleanup must remain unresolved; logical deletion is not proof of secure erasure,
backup deletion or discharge of another holder's registered obligations.

The proposal reuses [record semantics](../application-records.md),
[sharing evidence distinctions](../application-sharing.md),
[lifecycle](../application-lifecycle.md) and [restore limits](application-updates.md),
plus existing [RC](../../../nestbox-ng/docs/design/reference-contributions.md),
[RI](../../../nestbox-ng/docs/design/reference-input-custody.md) and
[RP](../../../nestbox-ng/docs/design/reference-publications.md) boundaries. No generic
contract change or new metadata-retention entitlement is inferred. No new primary
web source, platform mechanism or source implementation was investigated.

Next: **for one lost F_A removal reply, what exact preflight and reconciliation
reads can the narrow research-profile composition use when A1 remains readable but
F_A inspection is denied or unavailable?** Specify the actor/action bindings,
retainable evidence prerequisites and refusal/unknown reporting at each public
boundary. This is the next adapter paper trace, not a new service or a repeat of
the capability inventory. A5 acceptance, remaining A6/N5 review, implementation
authorization and user validation remain open. Fresh demo input stays first.
