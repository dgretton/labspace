Non-binding exploration, archived 2026-12-07; not a gate or contract.

# Ending one foreground retained-result read

2026-12-06 local time, checkpoint 126. One paper challenge to
[124's foreground D1/A1 candidate](application-reduced-acceptance.md), preserving
[125's public interpretation limits](application-result-context.md). No read ran.
This does not complete A5, A6/N5 or A7, establish a policy/deployment, validate the
workflow with a user or authorize implementation.

## Decision: ending useful delivery is not completion of the read's duties

The reduced composition needs a supported boundary that both **closes delivery to
the ended actor/recipient context** and **accounts for the outstanding call and its
actual copies through a finite, permitted end**. A flag that hides the eventual
answer can serve only the first purpose. Returning from a timed wait does not establish
that the underlying call stopped, and successful transport completion does not establish
that delivery to the application or person is still permitted.

The current research read supplies neither an application use deadline nor a
read-cancellation operation. Its socket timeout and message-size checks are useful
transport limits, not qualification of the complete foreground lifetime. Before a
concrete read is admitted, the actual policy and deployment must support the whole
handling obligation, including interruption. If that cannot be established, refuse
that admission. Independently permitted local D1 remains useful. This is a constraint
on a later implementation proposal, not a new timeout wrapper or background service.

Four endings must remain separate:

| Boundary | What it ends | What it does not establish |
|---|---|---|
| End of the admitted use | Eligibility to interpret/deliver the answer for that invocation and recipient | Remote cancellation, completed local teardown or disposal of received bytes |
| End of local waiting | The caller's willingness or ability to wait | That a blocked operation, decoder or callback has stopped or relinquished resources |
| Call/resource completion | Supported evidence that the owned call and its associated local work have settled | Permission to deliver a late answer, secure erasure, or completion of another component's duties |
| Content-policy end | The required end of retention/use for each affected actual copy | Permission to keep it until a request is resolved, a new grant, or deletion of the authority's original retained publication |

A policy may distinguish useful processing from a finite period allowed solely for
disposal. It must explicitly permit that content, actor and handling; the application
cannot invent a grace period. If all relevant copies must be gone at use end, later
draining cannot silently become an exception. A stopped application does not enforce
an absent owner's deadline. The policy and supported failure envelope must fit before
admission, as required by [123](application-metadata-policy.md).

## What the current boundary actually supplies

Focused source inspection at Nestbox
`a0d34f26d09549f579ba67c79abf2db644b9ee1f` gives the following narrower evidence.
No standard-library or operating-system mechanism was newly qualified.

- The [remote client](../../../nestbox-ng/nestbox_substrate_reference/remote.py) makes
  a synchronous request on a connection created inside `_request`. Its public result
  read accepts scope, channel, key and optional publication revision. It has no
  per-read cancellation handle, application recipient or overall deadline parameter.
  `RemoteResearchClient` exposes no general `close()` operation for cancelling reads.
  The method named `close_acquisition` is an unrelated contribution mutation.
- The request frame is built before connecting. The client checks response framing
  and length, reads the body, and closes that connection in `finally`. It then unpacks
  and decodes the response. Thus connection closure occurs before returned objects
  and later snapshot validation have completed their lifetime. It is not evidence
  that those copies have been disposed of.
- The [RT profile](../../../nestbox-ng/docs/design/reference-service.md) describes a
  five-second socket-inactivity timeout and 4 MiB complete-JSON-frame limit by default.
  Neither is an overall operation/cleanup deadline or a total application-memory
  budget. They are existing defaults, not selected limits for this candidate. The
  [wire encoder](../../../nestbox-ng/nestbox_substrate_reference/wire.py) checks the
  serialized size after constructing the JSON bytes; decoding also constructs objects.
  A frame bound alone does not account for simultaneous representations and other work.
- The [retained read](../../../nestbox-ng/nestbox_substrate_reference/publications.py)
  checks the node's rights within its read transaction. The
  [service handler](../../../nestbox-ng/nestbox_substrate_reference/service.py) then
  encodes and sends the returned value. That path supplies no application-context-end
  message, last-moment recipient check or acknowledgment of client-copy disposal.
  A permitted read at its service boundary is not a lease for later onward delivery.
- The server's private-delivery guard covers `read_inputs`, `replay`, `release_inputs`
  and `acknowledge_removal`; it does not turn `read_result` into a registered private
  input delivery. Server shutdown waits for its request threads before closing its
  store, but that is neither a per-read cancel operation nor proof of a bounded shutdown
  time. The result reader must not invoke input cleanup or shut down the shared service
  to end its own inspection.
- The [accepted-survey helper](../../../nestbox-ng/nestbox/net/survey_publication.py)
  creates a decoded snapshot and a selected copy after the public read. It carries no
  application lifetime/recipient gate. Original public bytes, decoded representations,
  request context and errors all need their own accounting under the actual policy.

The service suppresses ordinary request logging, but this does not qualify every
client, exception, terminal, host or diagnostic copy path. No general secure-erasure
claim follows from local variables leaving scope, closing a socket or process exit.
An asynchronous wrapper that merely stops waiting would still need an owner for the
underlying work; it is not selected or implemented by this paper.

## One interrupted read and its branches

Assume only for the paper case that an actual policy has admitted one exact A1 read
under V1 and its permitted recipient, with a finite handling envelope. Independently
authored D1 has completed its own permitted save. This is not a statement that those
permissions or implementation support currently exist.

1. **Admit the exact invocation.** Bind the deliberate authority/profile, actual V1,
   recipient/use, permitted exact query, criteria and public interpretation expectations.
   Its local invocation identity is correlation, not a new service operation ID or
   revocable grant. Reserve the resources and supported handling needed through its
   end; no automatic polling, retry or saved background continuation.
2. **The read is outstanding when the use ends.** Stop new work and close useful
   delivery under the old context. The future application must order this transition
   against delivery, rather than merely checking an actor label and later writing to
   whichever view is current. If end detection or ordering cannot meet the admitted
   policy, that deployment is not qualified. No particular lock, scheduler or API is
   chosen here.
3. **A reply arrives late.** It remains a response to V1's original exact request.
   It must not be relabelled for V2, a new recipient or a reopened invocation, even if
   they can independently read the same output. Once this use has ended, do not resume
   its interpretation/display merely because the bytes arrived. Only the actual policy
   can permit any remaining handling solely to dispose of them or preserve a bounded
   administrative observation. Such handling is not renewed useful inspection.
4. **End and delivery race.** If delivery was already admitted and performed before
   the end boundary, it cannot be undone by pretending the answer was never delivered;
   the recipient's actual copies still follow their policy. If end took effect first,
   the old delivery is ineligible. An unresolved ordering cannot be claimed as successful
   isolation. Initial admission alone is not a check at the delivery boundary, and
   no local ordering establishes a global atomic snapshot with the service's grants.
5. **The call fails or never supplies a usable reply.** Report only the permitted
   outcome of this read and the supported local handling state. A timeout, truncated
   frame or missed reply is not `None`, resource absence, input removal or cancellation.
   A valid exact `None` response concerns only that requested result at its read boundary.
   Late failures are also tied to the original context; do not expose private errors
   to V2 or a general debug log. The transport's generic “outcome may be committed”
   wording does not imply this read performed a mutation or settle an old M or C2/R.
6. **Finish or remain unresolved honestly.** Local work settled, copies disposed,
   read result accepted and useful delivery completed are separate facts. When
   supported disposal cannot complete, record only permitted evidence of the failure
   and refuse admissions that would compound it. No indefinite recovery archive or
   mandatory tombstone is created. A later explicit V2 read requires its own current
   context and independent permitted exact query; it is not replay or recovery of V1.

This trace does not require result-grant editing. A grant change elsewhere is enforced
at subsequent service operations according to RP5; it does not itself announce an
application use end or retract bytes already returned. Conversely, a local use end
does not revoke V1 or remove the authority's publication. Apply the actual result-copy
policy without inventing either perpetual access or a hidden revocation. A failed
validity check blocks affected use without supplying a reason the service did not give.

## Minimum admission envelope still needed

The smallest additional support is a **bounded invocation owner and delivery/end
contract** at the composition/deployment boundary. It must be backed by the chosen
mechanism and actual policy before implementation can claim the following properties:

| Obligation | Minimum question that the later proposal must answer |
|---|---|
| Useful delivery and end ordering | How are the original actor, recipient, exact request and criteria kept together, and how does an end transition exclude subsequent delivery under that invocation? What event-detection limits are supported? |
| Total lifetime and interruption | What finite bound covers request preparation, network waiting, response decoding/validation, handoff and teardown? Which time basis and interruption/suspension behavior make it meaningful? The A1 model's TAI epoch is not automatically this deadline. |
| Permitted disposal | Which bytes may remain after useful processing ends, solely for which handling and until what finite end? What owns them if the application is interrupted? No “until the call returns” or response-progress renewal as an unbounded substitute. |
| Actual capacity | What bounds simultaneous raw/encoded/decoded/snapshot/error copies and outstanding work, including failed calls? Do not free a capacity allowance merely because a caller stopped waiting, or accumulate detached calls on repeated explicit attempts. |
| Completion evidence | What establishes local work settlement and the actual scope of copy disposal, separately from transport return and useful delivery? How are unsupported/failed cleanup and unavailable evidence reported without leaking the old context? |

Finite values must come from the admitted task, content and deployment; none is
invented here. A single explicit call is not automatically bounded in wall time or
all-copy lifetime. If the actual policy requires a property at the remote send or
another holder's boundary, that owner must supply supported evidence too; a local
flag cannot promise it. The client's duties do not authorize deleting the authority's
original retained answer, unrelated host files or another component's copies.

No new background owner is implicit in “foreground.” A proposed later mechanism may
need different support to satisfy the chosen envelope, but this paper does not choose
a worker process, thread wrapper, daemon, cleaner, cancellation protocol or scheduler.
Missing finite handling support keeps that admission unavailable rather than silently
weakening policy. Actual deployment/copy qualification and runtime checks belong after
a concrete proposal and separately authorized implementation, not in this paper.

## Preserved scope and next disposition

D1 completion is independent of every read outcome. Reopen does not automatically
requery or resume anything; absent a permitted saved reference or independently
supplied exact query context, that earlier A1 cannot be reread. 125's numeric,
frame/reference, time and uncertainty limits remain unchanged. No current placement,
physical freshness or command execution follows from a late successful read.
Persistent L1/M and integrated removal remain deferred. N/H's private-input duties
stay with their own consumers and authority; result-copy disposal cannot acknowledge
those duties. Unknown C2/R, current C3 and last evidenced C1 remain distinct wherever
that history may be disclosed. Shutdown is not physical stop or cessation.

This paper reuses 121–125 and RT/RP evidence with five focused local source inspections:
remote client, service handler, wire framing, exact retained read and accepted-survey
helper. Wire framing is newly focused here. No new primary web source or platform
mechanism was investigated. No module, service/database call, test, fixture, fit,
capture, hardware, dependency installation or person/agent message ran. Generic
contracts, provider mappings and demo implementation are unchanged.

Next, if demo work remains idle, make a bounded **A6/N5 disposition for the reduced
D1/A1 candidate**: separate questions answered by these challenges, explicit scope
deferrals and missing actual use/policy/deployment declarations. Identify a concrete
remaining independently answerable question only if one exists. Consolidation is not
another independent challenge, user validation, full acceptance or implementation
authorization; do not invent further paper work to fill a heartbeat. Fresh demo input
remains first, and no user input is required by this checkpoint.
