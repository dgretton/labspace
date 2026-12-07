Non-binding exploration, archived 2026-12-07; not a gate or contract.

# Lost removal reply with independently readable retained output

2026-12-06, checkpoint 122. Paper trace for the narrow research-profile composition
in the [first-slice proposal](application-first-slice.md), following the
[local revision and intent contract](application-local-state.md). No call in this
trace ran. This advances A6/N5 and the initial A7 proposal without completing their
exits, accepting A5, validating the workflow with users or authorizing implementation.

## Finding and limits of the example

A successful retained-result read and an unsuccessful offer inspection are compatible
outcomes. They concern different operations and authorities. Keep the useful answer
within its reader's permitted context while the earlier removal request's outcome
and the unavailable removal observation remain unresolved. Do not turn answer access
into a control probe or require private offer context to read an answer.

The current reference profile adds an important constraint to the denied-read case.
An offer remains inspectable by its original source owner and recipient person after
closure/removal. Its inspection check uses those person identities, not a revocable
offer-read grant. Therefore, under the same authority, exact offer and actual person
P, removal itself does **not** explain a later inspection denial. This paper does
not invent an offer ACL change or person-session revocation mechanism.

For the main interrupted trace, P's inspection reply is unavailable. A distinct
actor branch addresses denial: an output reader V may have no right to inspect F_A.
If the original P nevertheless receives a denial, preserve that call's actual error
and uncertainty; re-establish the configured actor/authority/context through supported
means. Do not diagnose a hidden cause, switch identities or open the authority store.

V is an enrolled node whose own principal has neither decision-maker relationship
to F_A, and whose current grant permits A1. This is a genuine output-only case.
An enrolled node owned by either decision maker can inspect that person's offers
under the current profile. Naming its pane “output-only” does not attenuate those
rights. Local presentation can request less, but cannot claim a narrower service
identity merely by hiding controls. Reading an offer as a node still does not allow
the node to make the person-only borrowed-removal decision. These actual ownership
relationships are case prerequisites; `identity()` does not return the node's owner
or supply a new ownership-inspection API.

## Bindings and supported calls

D1 and L1 remain local and unshared. L1 names the exact D1 revision and known F_A
with its intended authority/profile and source/acquisition/scope/channel context.
P has the actual person authority for the intended removal. Attempt M denotes P's
particular local removal intention; M is a paper correlation label, not an accepted
server operation ID. V's A1 query has its own exact result context. N and offline H
have their own existing input duties; neither is a proxy for P or V.

This combines authorized perspectives for acceptance review, not a single report
that every participant may receive. V's view need not reveal that M, F_A, L1, N or H
exists. P's control rights do not by themselves permit delivery of V's result to P.
Any future personal view retains the [binding and onward-delivery gaps](../application-connections.md).

Use the deliberately configured trusted-lab reference authority. A connection uses
the existing explicit actor context; `RemoteResearchService.connect` already calls
`identity()`, and every operation rechecks identity/enrollment and authority. When
the composition needs to compare the returned actor kind/ID with its intended
context, it can explicitly use `identity()`. This is caller evidence, not a durable
service-authentication handshake, enrollment operation or continuing permission lease.

| Requested evidence | Existing public boundary | Exact binding and limitation |
|---|---|---|
| Caller identity for this context | `identity()` | Compare kind and ID with the deliberately chosen actor. `person/P` and `node/V` are distinct contexts. Do not log their assertion strings or copy worker identity/configuration. |
| Known offer terms and aggregate removal state | `inspect(F_A)`; installed `inspect-offer OFFER` | Match offer ID, terms revision/previous link where retained, source owner, recipient, scope/channel, source, acquisition/interval, borrowed disposition and relevant use/output policy to the review. There is no configured-scope argument or global offer search in this call. |
| The one intended cessation action | `remove_borrowed(F_A)`; installed `remove OFFER` | Person-only authority is enforced for the actual offer. No operation ID, expected prior state or request-decision lookup is supplied by this method. Existing idempotent removal semantics do not require the application to resend on reopen. |
| Exact retained A1 | `read_result(scope, channel, key, revision=...)`, through the existing accepted-survey reader where that type applies | Bind the output scope/channel/key/revision, original public receipt and named target/source/criteria. This is RP5 retained reading, not RP9 current fencing. No offer, support or private-input read is required. |
| N's own pending work, only if separately requested as N | `pending_inputs()` and `pending_removals()` | Node-scoped metadata, not the result reader's status and not a global custodian list. Neither empty list resolves M or establishes aggregate F_A completion. No cleanup/recovery call belongs in reconciliation. |

The installed `status` command is not a smaller offer-inspection API: for a node it
combines identity with its own pending-input/removal calls; for a person it emits
empty pending arrays. Those arrays are not evidence that all of that person's nodes
have no duties. Use the specific evidence needed instead of treating a generic
status reply as the result of every unfinished operation.

## One bounded trace

1. **Before M, bind the local review.** Establish permitted, complete D1/L1 and the
   actual configured person P. Check the supported local content semantics and the
   basis for retaining the minimum intent/evidence. If that basis, exact F_A handle,
   local write completion or actor binding is unavailable, refuse this new dispatch.
   Independently permitted A1 inspection need not wait. A prior unresolved attempt,
   if any, is not resolved by this local refusal.
2. **Inspect F_A as P.** Use the known handle, compare its returned terms with L1
   and the proposed borrowed-history removal, and report the actual scope. A mismatch
   cannot retarget L1 or the action. An already observed pending/complete removal
   needs no new removal call; it still does not identify M as its cause. A failed
   preflight supplies no new authority. Successful inspection does not reserve
   authority or guarantee a later mutation will succeed.
3. **Admit one explicit action.** Under 121's local exclusion and save requirements,
   complete the record that dispatch may occur for the exact intent before calling
   `remove_borrowed(F_A)` as P. The service rechecks its own person/offer rules. The
   local record cannot add a missing remote predecessor condition or operation ID.
   Suppose the reply is lost. M is unresolved; its local saved record is not a remote
   acknowledgment, and closing the request connection does not cancel server work.
4. **Read A1 independently as V.** Re-establish V's configured context and request
   the exact retained revision under supported criteria. The accepted-survey helper
   uses the target/source key and checks those frames; the composition must also
   verify the expected returned receipt/context. If A1 is returned and accepted,
   preserve its original C1, units/axes, Q1, time/coverage and quality meaning. Do not
   compare its original publication authority against today's publisher as if an
   authority change invalidated all retained results. This read neither confirms
   nor denies F_A removal and does not resolve M.
5. **Reconcile only by a permitted read.** Reopen P's permitted local context with
   no dispatch, establish the intended actor and inspect the same known F_A. Suppose
   this read times out or returns an unusable response. Current removal observation
   is unavailable; M remains unresolved. A prior retained observation may be shown
   only as historical and while its metadata may still be kept. V's successful read
   proves neither this control read succeeded nor P has current inspection evidence.
6. **Handle the distinct actor branch.** If only V's context is available, do not
   issue P's reconciliation under V or recover P's assertion from another file. V
   continues only its own permitted operations. A separately requested known-offer
   read that returns `NotGranted` establishes denial of that read, not failed M,
   completed removal, hidden holder identities or a reason to try other principals.
   No diagnostic offer probe is needed merely to render A1.
7. **Allow later evidence without replay.** A later authorized P inspection may show
   removal installed/pending or complete; update that scoped observation while M's
   historical outcome remains unknown. A genuinely correlated late M acknowledgment
   can establish its historical result within P's still-permitted context, but
   cannot overwrite a later observation or trigger another removal. If all such
   evidence stays unavailable, useful retained inspection plus unresolved control
   state is a valid end of this trace.

None of these steps creates a local queue of pending mutations. A newly intended
removal would need its own current review and explicit admission, not a renamed
recovery attempt. Output-grant editing, full participation leave, shared configuration
selection, new solves and external execution remain outside this slice.

## Interpret failures at the operation that failed

The public remote client validates framing/types and maps transport failures. A
timeout, malformed/truncated/oversized reply or unavailable connection may follow
commit. It does not automatically retry. The service can commit and then fail to
encode a bounded reply. The five-second default is socket inactivity, not a hard
operation deadline or cancellation fence. These are existing source/profile limits,
not new network or process tests.

| Evidence obtained | Report within that operation's permitted context | Do not infer |
|---|---|---|
| Local preflight refuses before this mutation is called | This new dispatch was not admitted, if that phase is actually known | That an earlier M never committed, or that a stale journal proves non-dispatch |
| `identity()` or connection setup fails | That context cannot be established for the requested next operation | Another actor's rights, a replacement authority or a global service-state snapshot |
| F_A inspection returns `NotGranted` | This read did not supply permitted offer state; retain only allowed error detail | A private inventory, a more specific cause than the supported response, that P lost an invented offer grant, or that M was rejected |
| A node operation returns `Revoked` | The current call is refused under the returned profile evidence | That the original person decision was reversed or that node duties disappeared |
| F_A inspection times out or returns invalid/unavailable framing | No usable current F_A observation from this read; M remains unresolved | That removal is not requested, complete or cancelled; that V's successful query repairs the missing read |
| A known-offer read succeeds with `not_requested` | Removal was not installed at that read boundary | Noncommit of M or cancellation of its possibly still in-flight work |
| A known-offer read succeeds with `pending` or `complete` | Removal is installed with the stated aggregate status at that boundary | M's causal identity, a private holder list or proof of physical stop |
| An authorized exact `read_result` returns `None` | No result matched that requested revision in that permitted read | That F_A was removed or a different/latest revision should be substituted |
| Typed retained interpretation rejects frames, criteria or required semantics | That requested A1 inspection is unavailable under those requirements | Permission to weaken freshness/quality criteria, fetch private inputs or manufacture an answer |
| Saving a reply/observation fails | Distinguish the evidence actually received from what was successfully retained | Remote rollback, authority to keep disallowed diagnostics, or automatic resend on restart |

Preserve error provenance and phase. The same error class on a read does not describe
an earlier mutation. A definite rejection of one attempt cannot resolve another
ambiguous attempt. Conversely, transport uncertainty must not be disguised as a
definite authorization rejection. Report only details supported by that boundary
and permitted for its recipient; do not relay P's private error context into V's view.

An offer's `revision` identifies its immutable terms revision, not an ordered counter
for every cutoff/removal/cleanup observation. RPC arrival time and the unchanged
terms revision cannot order all those responses. Keep late evidence historical; use
a fresh supported read when current observations cannot be compared. Even sequential
inspection does not fence an earlier mutation whose response is missing. Do not
invent an atomic snapshot across P's reads, V's answer and N's duty observations.

## Minimum application requirement and remaining question

The missing Labspace composition is a small operation-specific binding and evidence
boundary: retain the intended actor/profile/context, admit only the reviewed explicit
mutation, check exact returned bindings, preserve call phase and separate local
completion, request evidence, current observations and duties. It must support useful
partial outcomes and actor-separated late replies. It is not a second permission
database, service-health oracle, universal status endpoint or request-recovery API.

The metadata-retention prerequisite in 121 is still real. `inspect` returns terms
and state, not a general local archival license. Read access alone cannot establish
how long an application's association, intent or errors may persist. If their actual
policy requires removal, lose the recovery context honestly; do not fetch more data,
keep an indefinite tombstone or reconstruct the handle from private inventory.

The [node-wide work limits](application-scope-review.md) remain: N's own pending
duty can block B despite B's valid rights; after N clears its own duties, H's remaining
aggregate obligation alone does not block independent B admission. The inspector
does not run recovery, release selections or acknowledge caches. A1 may remain
readable under RP5 while RP9 rejects removed inputs; neither retained bytes nor a
successful read establishes liveness or current physical alignment. Missing Q1-to-Q2
relation still prevents dependent placement/guidance. C2/R remains unresolved,
observed C3 stays separate and A1 retains C1.
Existing public receipt identifiers and error disclosures keep their current profile
limits; this composition claims no new anonymity guarantee.

Focused plain-text source inspection at Nestbox
`a0d34f26d09549f579ba67c79abf2db644b9ee1f` covered the
[contribution types](../../../nestbox-ng/nestbox/net/contributions.py),
[offer authorization](../../../nestbox-ng/nestbox_substrate_reference/contributions.py),
[result authorization](../../../nestbox-ng/nestbox_substrate_reference/publications.py),
[public research interfaces](../../../nestbox-ng/nestbox/net/publications.py),
[remote client](../../../nestbox-ng/nestbox_substrate_reference/remote.py),
[service response boundary](../../../nestbox-ng/nestbox_substrate_reference/service.py),
[retained survey reader](../../../nestbox-ng/nestbox/net/survey_publication.py),
[error types](../../../nestbox-ng/nestbox/net/substrate.py) and
[installed composition](../../../nestbox-ng/nestbox/install/__main__.py).
The [service contract](../../../nestbox-ng/docs/design/reference-service.md),
[installation](../../../nestbox-ng/docs/design/reference-installation.md) and prior
control evidence supply their claim limits. No source module, service, database,
fixture or test ran. No new primary web source or platform mechanism was investigated.

Next: **what is the minimum explicit metadata-use/retention policy needed for this
research slice to persist L1 and M, or must those persistent paths be deferred?**
Propose the owning boundaries, permitted content, lifetime/end conditions and failure
obligations without treating a policy proposal as consent or an existing capability.
No framework/schema implementation follows. A5 acceptance, remaining A6/N5 review,
implementation authorization and user validation remain open. Fresh demo input stays first.
