> December 7 direction supersedes the paper review sequence: implementation is authorized. Any A5/A6/N5 gates, user-validation-before-build requirements, separate implementation authorization or missing-declaration tables here are historical exploration, not prerequisites to building. Use the journeys and working code; actual service contracts retain their scope.

# Reconnect and scoped reads

2026-12-05, checkpoint 112. A5 paper requirements following the
[lifecycle review](application-lifecycle.md). This specifies behavior to require of
future application reads, not HTTP methods, a resource schema, an implemented
selection service or a new substrate contract. A5 remains open.

## Working decision

Use explicit, authorized reads of a named scope as the baseline for reconnecting.
Optional change notifications prompt another read; they do not replace the state
authority, recover an old request decision or make the client a complete replica.
Keep **current selection, actual-use evidence and a particular request's outcome**
separate even when their configuration IDs match.

An independently permitted result reader can reconnect without discovering workers,
reading setup decisions or obtaining private solve inputs. An authorized selector
needs additional scoped inspection, but its ability to select does not confer all
dependency, identity or custody information. The
[compatibility rules](application-compatibility.md) still govern each operation;
the [workspace rules](application-workspaces.md) govern what may be displayed.

## Bind the connection before combining evidence

A saved connection choice identifies the intended service authority, supported
application/transport profile, acting identity and permitted task scope. These are
different choices. An endpoint is a route to a service; a display name, URL, node
label or request handle alone is neither authenticated authority nor permission.

On reopen, the client must establish the selected identity and service/profile
binding through the chosen deployment's supported mechanism before treating new
replies as continuations of earlier state. Unsupported required semantics make the
affected operation unavailable. Do not silently select a fallback authority, change
identity, downgrade semantics, enroll a node or borrow another client's credentials.
Discovery, if later supplied, must itself be scoped and authorized. A fresh client
with no permitted handle or discovery path cannot manufacture an inventory.

The current reference profile deliberately uses configured endpoints and trusted-lab
actor assertions. Its `identity()` identifies the caller; it does **not** authenticate
the service's durable identity. There is no new binding handshake here. Secure service
identity, credential provisioning, browser access and replacement-authority approval
are deployment gaps, not guarantees created by this document.

Switching identity, authority or profile invalidates assumptions about the old read
context. Separate that context's cached evidence and local intentions; apply their
actual access/retention rules rather than copying them into the new session. An
authority restart may preserve durable state under its supported profile. A different
authority at the same address must not inherit that history merely because the URL
matches. Neither change implies a physical reference reset, and a headset reset does
not by itself change the service identity or grants.

## Minimum reads by role

The table states semantic requirements, not proposed field names or an allowlist.
Each reply must identify the request it answers and enough permitted context to
interpret its scope, version and limits. A current observation is current at its
documented read boundary, not a promise about later state.

| Reader and question | Minimum permitted context | What is unnecessary or must stay separate |
|---|---|---|
| Result reader: what answer is available for this requested relation/use? | Known authorized result scope, target/source, requested physical time or coverage and acceptance criteria; supported result/status and exact answer revision; frame, units, coverage and quality meaning needed for that operation; public receipt where that profile supplies it | Private observations, model definitions, support graph, selection history, worker inventory and administrative status are not prerequisites. A retained answer is not current consumer status. |
| Selector: what is selected for this named use? | Authorized observation of the exact coherent set or permitted review context, selection revision/predecessor evidence, consumer semantics and explicit scope of the observation | An opaque set ID alone is not understandable approval. Private dependencies can be checked by an authorized consumer/service without being disclosed to the selector. This read does not prove application by a consumer. |
| Authorized observer: what has this consumer actually used? | Permitted evidence binding the consumer's use/report to an exact set and relevant answer or execution interval/reference, with status, observation boundary and any known interruption | A report may be historical or absent. It is not a complete worker list, an ongoing lease, independent physical observation or proof of command arrival. Private worker identity/topology need not be disclosed merely to show permitted use evidence. |
| Actor recovering request R: what did R decide? | Supported operation-specific lookup/recovery of the original request binding, under current authority to inspect that evidence | Current selection and matching configuration bytes do not identify R. A local intent or handle is not access. Recovery is not re-submission with a fresh identity or predecessor. |

Geometry needed for rendering remains a separate authorized read with an exact
geometry-to-answer-frame relation. A missing mesh need not suppress an independently
permitted pose. A missing relation blocks dependent placement. For the G2/A1/Q1/Q2
case, reconnecting neither rewrites A1 nor supplies the missing Q1-to-Q2 relation.
Current-world placement stays unavailable until its own requirements are met.

Current-selection and actual-use reads need not be one global transaction. When they
come from different boundaries, retain each observation's version and context. Show
“selection C2 observed; consumer last reported C1” rather than pretending they were
simultaneous. A comparison claiming the same coherent use needs explicit bindings,
not independent latest pointers. No cross-lab snapshot or synchronized clock is
required for unrelated items.

## Version, ordering and completeness requirements

| Kind of evidence | Meaning and ordering limit |
|---|---|
| Immutable answer/configuration revision | Identifies the exact content or decision binding. Identity alone does not promise availability, permission or recency. An answer revision is not a selection revision. |
| Selection revision/predecessor for one use | Supports review against that use's state under its authority. Do not compare numbers across authorities/uses or use wall-clock last-writer order. Re-selecting identical content can still be a different selection decision. |
| Consumer use evidence | Identifies the reported use and its applicable context. If an ordered report stream is supplied, its generation/order must distinguish restart or replacement; otherwise preserve separately dated observations without inventing continuity. |
| Read result and optional update position | Bound to the permitted scope, identity/access context, authority and supported profile. If supplied, order applies only within that declared scope/generation. An opaque cursor is not an audit history, a global counter or proof of physical freshness. |
| Physical reference/time and format version | Describe different semantics from all the above. A new cursor does not mean a headset reset; a schema version does not order physical evidence. |

Within a supported ordering scope, a delayed older reply cannot replace a newer
observation. Where versions cannot be compared, do not guess from arrival order or
timestamps: keep the evidence distinct and obtain a fresh scoped observation before
claiming a current choice. A locally superseded read may be ignored for presentation;
that is not cancellation of remote work or erasure of its obligations.

A reply must distinguish a usable observation from unsupported semantics, unavailable
evidence and an incomplete read, to the extent disclosure permits. Rejection or lack
of visibility must not reveal hidden names, identities, endpoints, resource counts or
existence. A generic unavailable result may be the only permitted explanation; it
does not certify absence, withdrawal, deletion or lack of earlier decisions.

An empty enumeration can mean only “no items in this complete permitted projection
at this read boundary,” and only if that completeness is actually supplied. It does
not mean an empty lab. A bounded/truncated response, a failed page or partial set
cannot be presented as a complete empty result. If a future profile supports paging,
it must define projection/version consistency across pages or explicitly report
incompleteness; do not combine shifting pages into a claimed snapshot. The existing
reference profile rejects oversized frames and supplies no such pagination contract.

The authority rechecks access on a read. Unchanged content or an unchanged version
must not skip that check; even a future “unchanged” response needs current authorized
read semantics. A read is not an offline grace period or a new grant. Receipt age is
not remote freshness, and an answer's epoch does not imply continuous coverage.
Reconnecting successfully cannot make a retained pose physically current.

## Explicit reads and optional notifications

| Alternative | Useful behavior | Limit / decision |
|---|---|---|
| Explicit reads, with deliberate refresh or bounded polling | Can recover permitted present observations without retaining an event history | Baseline requirement. Shows the last successful observation and read limitations; no assertion that nothing changed between reads. Polling interval is not a freshness guarantee. |
| Reads plus scoped change notifications | Can prompt earlier refresh and indicate that a displayed observation may be out of date | Optional future capability. Notifications carry only permitted scope/context, with bounded buffering and explicit loss/reconnect handling. They do not confer access or prove any action succeeded. |
| Client reconstructs state solely from an event stream | Could support particular audit or offline workflows under a separate contract | Rejected as the minimum reconnect design: it requires initial state, retention, ordering, filtering and gap recovery beyond a current read. It cannot recover undisclosed/expired request decisions. No complete client replica is proposed. |

For optional notifications, the read/subscription handover needs an explicit contract.
Reading and then subscribing can miss a change between the two. A future service
could bind a snapshot to a resumable scoped update position, or establish a
subscription baseline followed by an ordered read/reconciliation. Merely reversing
the calls is insufficient without ordering semantics. Without a supported handover,
the client may use hints and fresh reads but must not claim gap-free coverage or
“caught up.” No transport, replay log or subscription API is selected here.

Duplicates and late notifications can prompt a bounded read; they must never dispatch
mutations or restore an older displayed state. Buffer overflow, reconnect, an expired
cursor or a changed access context makes continuity unknown. Re-read the permitted
scope and label any unresolved interval; a current snapshot does not reconstruct
all missed transitions. Distinguish this lost update continuity from the outcome of
an old request, which requires its own evidence.

Notification filtering also covers identifiers, cursor values, counts and timing:
the proposed surface must not expose otherwise hidden activity through global
sequence gaps or events naming inaccessible objects. It may invalidate a previously
permitted view without explaining private changes. An access-context change requires
reconciliation, not credential inheritance or an automatic broader subscription.
These are disclosure requirements to verify later, not a present privacy guarantee.

On learning that content is withdrawn, follow its actual policy for retained copies,
drafts and render caches. Do not wait for another event or let a delayed reply revive
it. Independently permitted historical results remain separate. A blank pane, lost
subscription or new client cannot certify cleanup of prior holders. There is no new
offline retention policy or automatic regrant on reconnect.

## Lost C2 request after history expires

1. Client P records selection intent R for C2 against S1, sends it and loses the
   reply. Its last consumer evidence names C1. P closes; none of those facts proves
   failure, cancellation or completion.
2. A later authorized decision selects C3. On reopen, P establishes its intended
   service/profile and actor context, then reads the permitted current selection.
   It can show C3 even if the consumer still last reported C1. It cannot infer who
   selected C3 or that C2 never took effect in between.
3. The operation-specific lookup for R is unavailable, unsupported, no longer
   retained or not disclosable. P reports that R's outcome cannot be determined
   from available evidence. It must not turn a missing record into “never received.”
   If history expiry itself is private, even that reason must remain undisclosed.
4. A saved valid receipt might still establish R's historical success under its
   contract; it does not establish current selection or restore access. If R's
   decision is later recovered as successful, C3 remains the current observation.
   If R remains unknown, a fresh read of C2 elsewhere still does not identify R.
5. Any further selection is a deliberate new decision against a newly reviewed
   predecessor and permitted exact set, with R's uncertainty visible. Reconnect
   does not resend R, fill a mutation queue or request C2 to force apparent agreement.
   Actual use and any new answer remain separate observations.

An expired update cursor concerns missed state changes. Expired request evidence
concerns causality for one action. Neither can answer the other question. Retention
must eventually specify what recovery evidence survives and for whom; this review
does not require indefinite retention of private request bodies or invent a
permanent “never committed” tombstone.

## Counterexamples to keep in review

| Tempting shortcut | Counterexample and required response |
|---|---|
| “It is the same URL, so reuse the selected actor and cursor” | A replacement authority occupies that address. Re-establish the supported binding; do not merge histories or pass prior credentials to an unverified destination. |
| “Version unchanged, so cached content is still allowed” | Rights changed without changing content bytes. Recheck authority and obey the content policy; version equality cannot grant access. |
| “No updates means C1 is still in use” | The connection lost events or the consumer stopped. Preserve last-use evidence as such, not a liveness claim. |
| “A late C2 success makes C2 current” | C3 has since been selected. Preserve both historical decision and newer current observation. |
| “Empty first page means no outstanding work” | The view is partial or the caller cannot inspect other holders. Show only the supported projection/completeness; no cleanup assertion. |
| “The new result arrived just now, so place it in Q2” | It is retained A1 in Q1 and the relation is missing. Keep permitted historical inspection, with dependent current placement unavailable. |
| “A result viewer can poll worker status for reassurance” | It may have result rights only. Do not require worker discovery, private inputs or impersonating the producer to render the permitted result. |

## Existing support and remaining gaps

The existing [Nestbox capability inventory](../../nestbox-ng/docs/design/gui-capability-inventory.md)
and [control evidence](../../nestbox-ng/docs/design/gui-control-evidence.md) remain
the bounded source inventory, not work repeated here. The
[reference service](../../nestbox-ng/docs/design/reference-service.md) and
[installation](../../nestbox-ng/docs/design/reference-installation.md) already provide
explicit endpoint/profile configuration, caller identity, authorization checks and
permitted retained queries. Status describes the caller and its node duties; it is
not a general work/configuration inventory. The installed query rejects age criteria
without durable shared-clock binding. The
[snapshot profile](../../nestbox-ng/docs/design/estimate-snapshot-wire.md) does not turn
local `inspect_current` into an installed HTTP operation.

There is no implemented Labspace current-selection/actual-use read, scoped discovery,
selection-decision lookup, authenticated service binding or notification handover
from this review. Existing operation-specific recovery remains exactly as documented;
the output-grant setter still lacks the decision inspector and predecessor semantics
needed for safe recovery across intervening changes. No generic retry wrapper, private
input fetch, direct database read or frontend permission store fills those gaps.

This paper settles the reconnect direction: scoped reads first, optional notifications
as hints, explicit incompleteness, and separate historical request evidence. It makes
no new browser/OS/runtime support claim and selects no framework, deployment, storage
or API encoding. No new platform investigation or runtime verification was needed.

Next address A5's **platform/role and trust-boundary matrix** before comparing shells:
for desktop, browser and headset presentation clients, which operations must be
local or delegated, how are a person and a managed worker provisioned without sharing
credentials, and what installation/update/recovery responsibilities follow? Compare
an explicitly trusted-lab deployment with requirements for a protected deployment;
use current primary evidence for actual platform capabilities. Leave unsupported
cells and secure-identity gaps explicit. A5 and the separate A6/N5 challenge review
remain open; this document is not an implementation approval.
