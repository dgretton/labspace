> December 7 direction supersedes the paper review sequence: implementation is authorized. Any A5/A6/N5 gates, user-validation-before-build requirements, separate implementation authorization or missing-declaration tables here are historical exploration, not prerequisites to building. Use the journeys and working code; actual service contracts retain their scope.

# Client and service lifecycle ownership

2026-12-05, checkpoint 111. First bounded A5 review, following the
[workspace design](application-workspaces.md). The question is what survives when
both panes close while selection of C2 is unresolved and a consumer last reported
using C1. This records logical roles and lifecycle requirements, not a daemon,
deployment topology, public API, storage choice or completed platform architecture.

## Decision: clients can disappear without becoming the authority

Keep presentation clients replaceable. Shared record decisions belong to their
explicitly configured application authority; running work and private input duties
belong to the actual consumer. Substrate identity, grants and custody remain
authoritative at that boundary. These roles can be colocated, but cohosting must
not merge their permissions or let UI state substitute for a durable decision.

| Placement alternative | Useful property | Failure case and choice |
|---|---|---|
| Everything in the UI process | Simple local authoring and explicitly bounded foreground work | Closing or losing the process can destroy the only record of an unresolved request. Another client cannot treat a saved pane as authority. Retain for local drafts/preview; reject as the sole shared-decision owner. |
| Separately managed local service | Can serve successive clients and own records independently of their windows | Host/process failure still interrupts it; installation, identity and lifecycle need design. A loopback address does not grant authority. Candidate for a modest installation, not a selected supervisor or supported-platform claim. |
| Separately hosted service | Several clients can use one configured authority without depending on one UI host | Network loss leaves outcomes unknown; hosting changes privacy, operational ownership and authentication needs. It does not authorize uploading private solve inputs. Keep as a placement candidate, not a mandated cloud account or remote deployment. |

Choose the **service boundary**, while leaving local versus separate hosting open
until the role/platform and security review. A packaging decision can colocate
application and Nestbox roles without exposing internal stores. Do not create a
second writable authority by copying cached state or failing over to a new endpoint.
No replication, election, generic job queue or background solver is required by
this decision. A local-only authoring session can remain useful with no service;
it must not claim that its drafts have been shared or applied.

## Owners of records and work

“Owner” in this table means responsibility for state and lifecycle, not ownership
of the physical apparatus or a new permission role. The actor's actual rights still
control every operation and disclosure.

| Item | Responsible component | What a closed or restarted UI can establish |
|---|---|---|
| Pane focus, camera and pinned display intent | Presentation client | May restore permitted view preferences; must resolve current access and context before use |
| Unpublished draft and copied source material | Authoring client or explicitly chosen draft custodian | Only saved content actually retained under its policy; unsaved loss is possible. “Draft” does not remove borrowed-content duties |
| Published resource/configuration revisions | Application record authority for that scope, with custody enforced through the applicable boundary | Exact permitted revisions and publication evidence; no automatic activation or permanent-retention promise |
| Selection decision and operation-specific outcome | Selection authority for the named use | A supported authorized decision lookup, when available; not an inferred result from the current selection alone |
| Actual selected-set use and work progress | Consumer that performed or is performing the work | Last permitted evidence tied to that consumer/context; stale evidence is not proof it is still running C1 |
| Original inputs, retained outputs and pending cleanup | Their established record/custody authorities plus the consumer holding private state | Applicable receipts and scoped duties; no assertion that caches drained merely because a window vanished |
| Source acquisition and device session | Explicit acquisition owner under its run policy | Its stop/start/context evidence; no new acquisition or device access on reconnect |
| LIMS/custom controller execution | Existing execution owner | Only supported external status. No command retry, stop or actuation inferred from a data/UI event |

The application service owns application records, not a mirrored grant database.
Its selection mutation must use the authorized actor and must not treat a worker's
node identity as personal consent. A private dependency validator is a consumer
with explicit access, not a privileged service identity that can inspect everything.
Placement of that validator follows its permitted data access and custody; the
frontend need not acquire its inputs.

A result-only reader need not see selection history, worker topology or private
configuration content to inspect a permitted answer. Reopening a result view must
not require an administrative status read. The selector walkthrough below concerns
an actor authorized for that named use; request handles themselves confer no access.

Logical frontend roles can be shared across desktop and browser clients: inspection,
authoring and authorized configuration decisions. A headset adds a spatial display
role and, only when explicitly started, a separate acquisition role. A worker host
owns admitted computation, publication and its private-state duties. This is a
role allocation, not a promise that every browser, desktop OS or headset supports
each role, can run the solver, or has the required device APIs.

## Close, cancel, stop and leave are different actions

Closing either workspace ends its presentation interest. It neither withdraws C2
nor asserts that a consumer stopped. A successfully admitted operation may finish
after the client disappears. Conversely, an embedded foreground consumer may be
interrupted by process loss; its durable duties cannot be declared complete from
that loss. There is no universal “keep everything running” policy.

For any future operation allowed to outlive its initiating client, the accepting
component must identify the work owner, exact scope/configuration, permitted lifetime
and termination conditions before admission. The client cannot silently hand off
open-ended work during shutdown. A short configuration decision does not imply
admission of a solve, acquisition or external command. Consumer continuation must
remain within existing authorization and physical/reference applicability; this
paper review starts no work and changes no demo run policy.

| Event/action | Required meaning | Not established by it |
|---|---|---|
| Close view / stop following updates | Release that client's display interest and bounded render resources under their policy | Cancel a server operation, stop sampling, leave a scope or finish cleanup |
| Cancel an outstanding request | Separate operation only if that operation supports cancellation; retain its outcome | Undo an already committed selection or prove an in-flight delivery never arrived |
| Stop consumer work | A scoped request to the actual work owner, with acknowledgment and remaining duties distinguished | Stop an external instrument or erase all results |
| Stop acquisition | Follow the source run's supported termination/cutoff rules | Full participation leave or removal of retained history |
| Leave / withdraw / remove history | Use the relevant authoritative participation/custody operations | Implicit physical stop, instantaneous remote erasure or cancellation of unrelated work |

A timeout, lost connection or process death does not fill any of those gaps.
“Stop” must name its object. Cancellation can race completion; show the supported
decision rather than inventing a rollback. A stopped consumer may still owe cleanup;
a cleanup acknowledgment is not proof an instrument reached a safe physical state.

## Reopen without replay: the C1/C2 walkthrough

1. The client prepares exact C2 against reviewed selection S1. Saving this intent
   does not prove submission. If it sends the operation and disappears before a
   reply, retain uncertainty rather than resending on startup.
2. The authority may have accepted C2, rejected it, or never received it. The
   consumer may still use C1, have used C2, be stopped, or have no current report.
   These are separate facts. Merely observing C2 selected does not identify which
   earlier request selected it; another authorized actor could have made that choice.
3. A reopened client first uses the deliberately configured authority and acting
   identity/profile. It obtains permitted current selection and consumer evidence
   through supported reads. If either surface is absent, report that limitation;
   do not reconstruct it from private inputs or a database connection.
4. Resolve the earlier request only through its supported operation-specific lookup
   or exact recovery mechanism, with the original identity/content. For a future
   Labspace selection service, require decision recovery bound to the authority,
   actor, named use, exact set, predecessor and operation identity. Reusing an identity
   with different content must not become a new decision. This is a proposed
   requirement, not a generic retry wrapper for existing setters.
5. The new client needs an authorized request handle or a permitted scoped discovery
   path to locate that decision. A fresh installation with neither cannot infer the
   missing request history. Expired/removed decision history also cannot turn “not
   found” into “never committed.” Retention and disclosure of recovery evidence need
   explicit rules; do not retain private operation payloads forever for convenience.
6. Present the recovered historical decision, current selection and last evidenced
   consumer use separately. A later selection C3 can supersede C2 before the first
   reply is recovered. Recovering C2's success cannot overwrite C3 or request C2 again.
   Actual use of any newly selected set still requires authority, compatibility and
   applicable source/reference/attachment context.

Restoring view intent is not restoring permission. A new client does not enroll
itself from a saved node label, assert that an old process/caches are gone, resume
capture, or copy the previous runtime directory to impersonate a second managed
worker. Local intent can aid explanation but is neither authority nor deduplication.

## Interruptions that constrain the next API design

| Case | Required behavior | Missing design/support to keep explicit |
|---|---|---|
| UI closes during C2 selection | Recover the exact decision if supported; otherwise leave unknown while inspecting permitted current state | Labspace selection decision/recovery API and evidence retention |
| Another client selects C3 | Preserve the stale predecessor conflict or old C2 decision; show current C3 independently | Scoped ordering/version semantics, not wall-clock last-writer truth |
| Consumer dies holding inputs | Pending duties survive UI/service reconnection; authorized recovery must establish prior work/private caches are gone | GUI/process lifecycle evidence; no inference from reachability or lock release alone |
| Authority restarts or cannot be reached | Keep retained evidence labelled with its context; do not manufacture a replacement authority or grant | Reconnect identity/version checks; exact restart guarantees of the chosen deployment |
| Client misses updates | Obtain permitted current state again; treat an incomplete event stream as incomplete | Snapshot/update ordering and gap detection, not a universal global sequence |
| Access withdrawn while disconnected | On learning withdrawal, apply each content policy; reconnect cannot renew rights | Offline custody and cache/provider design remain open; no new grace period |
| Application/consumer versions differ | Unsupported operations/required semantics remain unavailable; no silent downgrade or migration on connect | Version negotiation, installation/update and migration design |

Notifications are prompts to inspect authoritative state, not proof of a command's
success or a complete private inventory. A future subscription must bound retained
buffers, disclose only permitted events and specify missed-update recovery. The
client must not turn a disconnected event stream into an unbounded replay queue of
mutations. No subscription protocol is selected here.

## Existing support and current primary evidence

The existing Nestbox `docs/design/reference-service.md` RT2–RT5 and
`docs/design/reference-installation.md` already separate an explicitly started
authority from command clients. The service alone opens its database. The documented
profile preserves grants, receipts, outputs and duties across restart, while a
managed node uses one stable runtime directory and a process guard. Guard release
does not discharge durable duties; recovery requires the explicit work-stopped
assertion after the old process/private caches are gone. These are existing documented
boundaries, not new verification of restart or crash behavior in this review.

That installation is a foreground research service with explicit configuration,
not a packaged GUI supervisor. Actor assertions plus HTTP assume a trusted lab;
they do not establish production authentication, protected transport or safe browser
management. Neither loopback binding nor moving to another host fixes that. Current
status is caller identity/node duties, not a work/configuration inventory. The
grant setter's lost-reply gap and operation-specific offer/handoff semantics remain
as recorded in the [sharing review](application-sharing.md). No new API is claimed.

Two primary web sources were checked on December 5, 2026, only to constrain the
browser role:

- Chrome's lifecycle guidance describes freezing/discarding pages and unreliable
  unload callbacks. Therefore the design cannot make its last page callback the
  sole record of a decision or the sole proof of stop/cleanup. This is a design
  inference, not a test of the supplied headset browser.
  [Chrome Page Lifecycle API](https://developer.chrome.com/docs/web-platform/page-lifecycle-api).
- The W3C Service Workers Candidate Recommendation Draft of November 23, 2026 ties
  worker lifetime to events and permits termination with no event or abnormal
  operation. A registration is not an always-running application worker. Moving
  lifecycle ownership into a service worker therefore does not by itself satisfy
  the proposed duties. No service worker or background API is selected.
  [Service Workers lifetime](https://www.w3.org/TR/2026/CRD-service-workers-20261123/#service-worker-lifetime).

These narrow findings do not rank browser, packaged-web or native shells and do not
certify OS supervision, device access, background availability or platform support.
Those claims need their own current evidence and bounded verification.

## Status and next question

The initial decision is an independently inspectable service boundary with explicit
work ownership and operation-specific recovery. Local versus separate hosting,
service supervision, schemas, secure identity, storage, update mechanisms, numerical
runtime support, renderer and application shell remain unresolved. A5 is still open;
this is not its full architecture decision or A6/N5's separate challenge review.

Next define the **minimum reconnect/read contract** for a result-only client and an
authorized selector: how do they bind the intended service/profile and their identity,
read permitted current selection and actual-use evidence, and distinguish a missed
update from an unknown old request after decision history expires? Compare explicit
snapshot reads with change notifications; specify required disclosure and version
semantics without inventing a global inventory, private-input access or mutation retry.
Keep production identity and platform packaging gaps visible before choosing a shell.
