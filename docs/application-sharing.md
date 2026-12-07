> December 7 direction supersedes the paper review sequence: implementation is authorized. Any A5/A6/N5 gates, user-validation-before-build requirements, separate implementation authorization or missing-declaration tables here are historical exploration, not prerequisites to building. Use the journeys and working code; actual service contracts retain their scope.

# Sharing, configuration authority and completion

2026-12-05, checkpoint 106. A2 paper decision record, following the
[application journeys](application-journeys.md). This specifies intended application
behavior and identifies missing support. It changes no API, permission policy or
runtime. Nestbox's companion design record, `docs/design/gui-control-evidence.md`,
documents the exact reference-profile limits in Nestbox's vocabulary.

## Decision and alternatives

Manage authority over named data and configuration actions. Describing an instrument
does not establish ownership of the instrument, its data, or its observers. A person
who may read geometry need not be able to publish a replacement, select it for a
shared setup, change source access, or command the apparatus.

Use a readable bundle of separate requests when a task needs several permissions.
Each item retains its authority, scope and outcome. Declining one item must leave
the others intelligible. A bundle is a convenience view, not an atomic transaction
or a new permission object. Stop at the requirements actually missing for the task;
do not request all lab data to make a status page easier to build.

Three alternatives were considered:

| Approach | Counterexample | Working choice |
|---|---|---|
| One “share instrument” toggle | Geometry is public to the collaborator, headset observations are private, and results are shared. One toggle hides who can authorize what. | Requests name the actual data/view and intended recipients/use; summarize partial outcomes. |
| A lab administrator can edit, inspect and grant everything | The administrator maintains a setup but does not own a visitor's source observations. | Administration, content access and configuration authority stay separate. Enforce each at its authoritative boundary. |
| The frontend records the desired permissions and reconciles them automatically | An offline window can overwrite a later withdrawal or regrant after reconnect. | The frontend retains intent and evidence; the service owns effective authority. Recovery inspects before any supported replay. |

This permits useful defaults and combined workflows later. It does not require a
matrix editor or repeated prompts when existing authority already covers an action.

## Actions and who may decide

The perspectives below are not new fixed security roles. Authority follows the
selected data scope and supported backend, not a title such as “operator.” A local
draft remains subject to the permissions/custody of any source data copied into it.

| User action | Authority and scope | Evidence for the stated outcome | What does not follow |
|---|---|---|---|
| Describe a resource locally | User's unshared workspace; no enrollment or physical ownership claim | Saved draft/revision in that workspace | Shared publication, connection, capture or measured pose |
| Publish geometry, properties or an attachment description | Writer authorized for that shared description; Labspace validates its meaning | Accepted immutable content revision and its publication evidence | Selecting it as active; authority to publish any referenced private bytes |
| Use a revision in this setup | Writer authorized to change that setup's configuration selection | Acknowledged selection bound to the reviewed prior selection and exact new references | Changing another setup, existing observations, previously issued answers or hardware state |
| Associate a stream with a resource/site | Writer authorized for that setup's association configuration | Acknowledged association revision, naming source context and its intended meaning | Source ownership, read permission, physical instance identity or a calibrated attachment |
| Request or decline input sharing | Actual source-data authority and destination decision makers under the selected profile | Their decisions on exact terms: source, recipient, data/use, acquisition interval, ownership/retention | Capture starting, output access, or acceptance of another item in the bundle |
| Share a result or description view | Authority for that output/view, separately from source-input authority | Acknowledged grant for the named recipient and operation, with current status shown separately | Private history/support access, edit rights or onward publication |
| Start or stop acquisition | Producer/controller responsible for that acquisition, using its own authorized operation | That producer's start/stop outcome | A grant change or a guarantee that previously acquired data cannot arrive later |
| Stop sharing this acquisition | Authority for the selected input authorization | Installed closure/cutoff for the exact scope and acquisition | Stopping local capture, deleting history, full departure or ending unrelated flows |
| Withdraw this result-reader's access | Authority for the selected output grant | Grant-change acknowledgment; subsequent access checked by the authority | Deleting the result, erasing delivered plaintext, or completing client cleanup |
| Leave this activity's data participation | Participant's sharing surface, with explicit affected scope | Installed participation controls and applicable cutoff | Revoking node enrollment everywhere or removing all past numerical influence |
| Remove borrowed history here | Persons allowed by the contribution policy, over the specified recipient history | Removal installed, then obligated custodians' completion | Removing deposits, source-owner archives, independent observations or separately permitted retained results |
| Retire a node enrollment | Node's enrollment authority | Enrollment revocation acknowledgment | A shortcut for routine departure or evidence that the node's cleanup is complete |

The first three shared configuration actions are design requirements, not functions
already provided by the demo or the installed Nestbox research service. The application
will own validation and which configuration is selected; authorization must be checked
through the chosen authoritative service. A frontend permission store or renderer
selection cannot implement that check. A3 must decide the record boundaries before
choosing how to express the grants. No generic “lab administrator” bypass is proposed.

Publication and activation are deliberately separate. A contributor may publish a
candidate hand geometry while another authorized person decides which revision a
setup uses. A stale editor must not silently replace a newer selection. Preserve the
draft, show the changed selection and require a newly reviewed application of it;
the eventual service must enforce the concurrency condition. This is not yet an
implemented compare-and-set operation or a decision to use a particular database.

## Request progress, current state and cleanup are separate

For each action retain its acting identity, selected authority/profile, scope, exact
intent and available request/receipt identity. This local record can contain sensitive
metadata and needs its own custody treatment; it is not permission truth. A local
request ID cannot manufacture server-side deduplication.

| Display state | Required evidence | Consequence |
|---|---|---|
| Draft / not sent | No dispatch attempted | Can revise or discard locally. Discarding a sent request is not cancellation. |
| Awaiting a sharing decision | Authority reports that exact offer pending | Show only the decision makers this caller may inspect. Delivery silence alone is not this state. |
| Sending / awaiting reply | Dispatch is in progress | Do not claim that the decision or effect exists yet. |
| Outcome unknown | Dispatch may have reached the service, but no authoritative outcome was obtained | Preserve the intent; inspect or recover only through that operation's supported path. No fresh automatic retry. |
| Rejected | A specific attempt returned a rejection | Explain that rejection; do not infer an earlier ambiguous attempt also failed. |
| Change acknowledged | Authority confirms the named change | Describe its scope and decision time. A later change may already supersede it. |
| Effect observed | Authorized read reports the relevant current state | Name when/where observed. This does not prove which earlier request caused it. |
| Cleanup pending / complete | The authority's scoped removal status and obligated acknowledgments | A stopped process, elapsed timeout or zero visible records cannot certify cleanup. |

These are dimensions, not one progress bar. “Access stopped; history cleanup pending”
is a valid outcome. “Change acknowledged; current state unavailable” is another.
Do not invent a universal revision number: bind each observation to the identities
and revisions its service actually supplies. A disconnected service leaves its
last observation dated and current state unknown. It does not create an empty lab,
a new authority, or permission to keep using a known-withdrawn flow.

An outcome may remain unknown in the present implementation. In particular, the
reference output-grant setter has no decision identity or grant-inspection method.
Repeating an old desired value can undo a newer decision. Until that gap has a
reviewed implementation, the GUI cannot promise automatic recovery for this action.
An access probe is not a substitute: denial can have multiple causes, a probe may
fetch data, and the UI cannot impersonate the grantee to inspect their access.

## Disclosure without downloading private inputs

Build each inspector from authorized control metadata and authorized content. Offer
terms, participant identities, device aliases, geometry, layout, thumbnails and
diagnostics can all disclose information. Possession of an opaque identifier is not
permission to inspect its object. A missing or denied object must not reveal whether
someone else's hidden source or relationship exists.

For a result-only reader, a useful minimum is the permitted result, its public
revision/reference/time/uncertainty meaning, and separately authorized descriptive
context. If a descriptive name or mesh is unavailable, show the usable permitted
result with limited context; do not fetch the full lab scene or private support.
Exact content classification is an A3/A4 task. Existing Nestbox public receipts
include publication authority identifiers; they are not anonymous results, and no
new metadata-redaction guarantee is claimed by this design.

For a decision maker, inspection can expose the authorized terms and decision state
without replaying measurement history. For a custodian, it can expose that node's
pending duties without exposing everyone's custody topology. Where the service
does not supply an authorized status projection, label the inspection unsupported.
Never replay inputs merely to count them or explain a spinner: doing so can create
additional custody obligations as well as disclose data.

Application copies count: previews, render resources, exports, local drafts derived
from shared data, logs and queued deliveries follow their actual content/retention
policy. A permitted retained result and a private source cache are different. Hiding
a row or closing a window does not settle a removal obligation. Read permission
alone does not authorize exporting someone else's private material onward.

## Paper counterexamples

1. **Partial sharing.** The collaborator receives a geometry view and a result-read
   grant; an observation offer is declined. The result inspector remains useful.
   A new solve needing those observations is unavailable for that reason. Accepted
   items are not silently rolled back, and decline does not repeatedly prompt.
2. **Two activities, one headset.** Close the accepted acquisition for activity A.
   B's independent authorization and local acquisition remain as they were. Eligible
   delayed A observations follow A's cutoff/clock policy. The narrower reference
   contribution profile rejects new submissions after borrowed removal; the broader
   participation contract's transient-late-input rule must not be claimed for it.
3. **Reply lost, then another decision.** A withdrawal commits but its reply is lost.
   Another authorized window later regrants access. Replaying the old setter would
   withdraw again, not merely recover evidence. Keep the first request unknown until
   a supported decision lookup resolves it; a later state observation is separate.
4. **Offline custodian.** Removal is installed; one registered recipient still owes
   cleanup. Show pending. Its disappearance or enrollment revocation does not waive
   the duty. Completed removal covers the declared managed copies, not remote erasure
   of every previously delivered byte.
5. **New laptop, old history.** Continuing grants follow their declared history
   coverage, ordinarily current plus retained history in the participation contract.
   Startup does not impose a fresh live-only frontier. Conversely, reconnecting or
   reusing an alias cannot restore removed history or withdrawn authorization.
6. **Shared configuration race.** Two users draft against selection S. One selects
   G2; the other attempts G3 against S. Preserve G3 as a candidate and expose the
   conflict. Reading or publishing G3 did not authorize overwriting G2, changing a
   measured pose, or issuing a move through the existing controller.

## Status and next question

A2's initial action/state/authority paper deliverable is recorded. Full participation
controls, configuration writes, authorized status projections and robust control
recovery are implementation gaps, not promises added by this document. Authentication
in the reviewed research profile remains explicit trusted-lab assertions; protected
production identity and provider parity remain open. N2/N3 still need a complete
status/update and lifecycle design, and A6 will challenge these decisions separately.

Next, A3 should answer: **what is the smallest versioned record and selection model
that lets someone publish a geometry candidate and another authorized person apply
it, while keeping attachment claims, observed placement and data access independent?**
Use the liquid handler, headset and printed-hand examples. Keep other target families
as extension questions; no implementation, detector or speculative demo is needed.
