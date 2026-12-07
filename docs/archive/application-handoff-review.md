Non-binding exploration, archived 2026-12-07; not a gate or contract.

# Spatial-answer handoff: lost reply and reference change

2026-12-06, checkpoint 118. First **separate A6/N5 challenge pass**, following the
[provisional architecture record](application-architecture.md). This is one paper
integration case, not the complete challenge review, user validation or a command
adapter. It selects no external product and starts no controller, acquisition or
hardware action. A5 final acceptance and the wider A6/N5 review remain open.

## Finding

Keep the initial product boundary at integration and guidance. Labspace may supply
permitted, versioned spatial context and show appropriately scoped external evidence.
The existing execution owner must separately admit any action and own its command,
stop and recovery lifecycle. Data receipt, execution admission, transport reply and
physical outcome need different evidence; one success indicator cannot stand for all.

The challenge refines how reference invalidation crosses that boundary. A headset
reset removes dependent current placement and guidance. It does **not**, by itself,
establish that an external command failed, stopped, completed or became invalid in
every other frame. An execution owner using a separately established controller-frame
target must assess its own remaining dependencies and admitted lifetime. This is a
conditional distinction, not permission to continue the present lab demo.

## The bounded case

An authorized reader can inspect issued answer A1, bound to exact configuration C1, target
and source frames, physical time/coverage and quality meaning. A1 uses reference Q1.
Nominal G2 remains a separate draft. C2 request R may still be unresolved while a
later read observes C3 selected and the last consumer report names C1. None of that
updates A1 or identifies what an external controller used.

Labspace prepares spatial-context handoff H1 for a named use and intended external
execution owner E. The main paper trace assumes E receives H1 through a permitted
route. **Receiving H1 is not a command.** Independently, assume for this hypothetical
trace that E has its own authorized bounded action and records command intent K1
using H1. E dispatches K1; the command reply is lost. The headset later changes from
Q1 to Q2, with no admitted Q1-to-Q2 relation.

H1, K1 and R name three different events: context delivery, external command intent
and application selection. They are paper correlation labels, not existing wire
fields, idempotency keys or evidence that this stack has durable command recovery.
No actual action authorization, target coordinates, endpoint or stop procedure is
supplied here. The real demo remains short of motion admission under its existing
[plan](../../demo/lab-transfer/PLAN.md).

## What can cross the handoff

| Information | Required meaning and limit |
|---|---|
| Recipient and named use | Identify the intended receiver and permitted use under supported authority. A result-reader grant is not automatically onward-delivery permission, and neither grants actuation. If delivery authority is absent, refuse that transfer. |
| Exact spatial answer | Preserve answer identity and supported interpretation: target/source, units, axes, reference, physical time/coverage, status, uncertainty/observability and applicable quality limits. Retained or provisional data stays labelled as such. A finite transform is not a motion certificate. |
| Application composition | Bind the exact geometry, correspondence, attachment/tool relation and configuration needed for this use, when permitted. Do not silently substitute G2, C3 or independent latest pointers into A1. Missing required semantics or relation blocks that dependent composition. |
| Conversion to the execution owner's frame | Establish any required relation to the controller frame, its direction, units, revision and physical applicability. It belongs to an explicit composition. A matching frame name or nominal CAD type cannot supply an identity transform or installed tool calibration. |
| Applicability at execution | E needs its own supported admission criteria, including required temporal/reference/attachment context. A snapshot epoch is not continuous coverage; local receipt age cannot certify remote freshness. Unknown uncertainty or an unsupported quality requirement remains explicit. |
| Handoff and external evidence bindings | Preserve which permitted H1/context an external intent or report actually names, plus the reporting authority, scope and time/ordering semantics it supports. A local correlation label cannot make E deduplicate, retain history or report physical arrival. |

These are semantic requirements, not a public resource schema. If E obtains an
answer independently, it needs its own supported result-reader access; a brokered
delivery instead needs authority for that actual onward disclosure. Neither route
needs the solver's private input inventory merely to read an answer. Validation of
private dependencies belongs to a consumer with its own rights and duties, not an
unrestricted integration credential. Public receipts keep their existing disclosure
limits; this paper adds no anonymity guarantee.

H1 may be useful solely for inspection even when it is insufficient for execution.
The consumer must distinguish those uses. The current coarse/provisional demo
records, null covariance and missing installed relations do not acquire motion
acceptance by being copied into a handoff.

## Trace and truthful presentation

| Boundary/event | What Labspace may establish from permitted evidence | What remains separate or unknown |
|---|---|---|
| Prepare H1 locally | Exact proposed context and its limitations | Saving H1 does not prove delivery, E's acceptance or any command intent. |
| E acknowledges receiving H1 | Receipt of that context to the extent the receiving contract supports it | No execution admission or physical action follows. If this reply were lost instead, H1 delivery would remain unknown; no K1 may be inferred. |
| E separately records K1 intent | An external intent using H1, only if an authorized report actually binds them | Intent does not prove dispatch, device admission or arrival. Application selection R is not K1. |
| E reports dispatch; K1's reply is lost | E-reported dispatch and unresolved command outcome | Timeout is not rejection, cancellation or evidence that no physical action occurred. Labspace cannot issue a replacement K1, change coordinates or close the link to manufacture an answer. |
| Q1 changes to Q2 | Current Q2 placement/hit targets and guidance dependent on the missing relation are unavailable | K1's prior fate remains unknown. The reset supplies neither a physical stop nor evidence of a bump, changed grant or controller-frame change. |
| A late reply for K1 arrives | The original controller/transport report, with its actual semantics and binding | Do not label a transport or timed-wait success as independently observed arrival. It does not make A1 current in Q2 or replace C3 with C2. |
| A later observation is available | The observed quantity, source, time, frame/reference and known association, when permitted | A new Q2 pose without the required comparison relation cannot prove arrival at a Q1 target. Other evidence in a valid controller frame may support only the conclusion its own contract establishes. |
| A client/relay/controller process restarts | Supported scoped reads or operation-specific recovery, if E supplies them | Same address, missing logs or an unknown/expired lookup does not prove non-admission. A new operation ID is not recovery. |

In the ambiguous state a truthful summary is: “E reported dispatch of K1 using H1;
command outcome unknown; current Q2 placement unavailable.” Add physical outcome
evidence separately if it exists. If even E's report is unavailable or undisclosable,
show that narrower limitation rather than inventing dispatch, an empty queue or a
reason exposing hidden activity. A result-only viewer need not receive command history
or controller status at all; those are additional authorized observations.

An external completion report can be shown as an external completion report. Calling
the physical goal independently observed additionally needs suitable observation
evidence and a valid comparison. No status word repairs missing frame, time, identity,
attachment or quality context, and repeated dependent samples do not become independent
truth merely because they agree.

If a report cannot be bound to K1, retain only the permitted uncorrelated evidence;
matching coordinates, arrival order or the latest visible command cannot supply that
binding. A hand pose or controller-reported coordinate alone does not establish grasp,
transfer or release.

## Which use does the reset invalidate?

| Dependency of the external use | Consequence of the Q1-to-Q2 reset |
|---|---|
| New display/guidance needs Q1 coordinates placed in current Q2 | Remove dependent placement and hit targets. Keep permitted historical Q1/numeric inspection explicitly historical; never place it at the origin or fade it at assumed Q2 coordinates. |
| E continuously depends on the affected reference or subsequent live spatial updates | The existing execution contract must say who detects lost applicability, who can stop, and what the admitted response is. Labspace cannot promise that it caused a safe stop. Without such a contract, this continuous execution mode is not admitted by the proposed integration. |
| E already admitted a bounded target expressed in independently established controller frame B | The headset reset alone says nothing about whether B, the physical target or the tool relation changed. E evaluates its actual dependencies and lifetime under its own authority. Neither universal continuation nor universal cancellation is justified by the reset alone. |
| The frame conversion, attachment or required physical applicability is unknown | Refuse a new dependent execution composition. A later valid relation may support a new admitted use; it cannot rewrite H1/K1, explain the old command outcome or authorize replay. |

This rejects both “reset means the robot stopped” and “the numbers were converted,
so the robot can always continue.” Validity of a stored target depends on the actual
use, including any continuing dependency on the old reference. No controller frame
or relation is established for the present demo by this counterexample.

## Stop, recovery and data withdrawal

The execution owner and device/operator procedure own physical stopping. Cancelling
a read, ending a view, closing an SSH tunnel, releasing a worker guard or withdrawing
a data grant does not establish that the device stopped. Expose a stop control only
where there is an actual authorized operation with defined scope and evidence; even
a received stop request is distinct from a reported stop and observed physical state.
The integration must not invent a universal stop or retry capability to fill a UI row.

After an unknown K1, E must account for prior work using its supported recovery and
current physical/operator evidence before any separately authorized further action.
The first slice has no automatic command replay. A future command-recovery capability
would need E's exact binding and retention semantics; adding a local request ID alone
cannot provide it. Do not start another move merely because K1's history expired or
the connection returned. Do not demand a new calibration/capture to resolve this
paper contract question.

Withdrawal governs subsequent access/use and copies under their actual policies;
it does not reverse a movement already performed. Any execution response to loss of
required data belongs in the admitted execution contract. E's received content can
have custody duties even if no motion occurs. Scope cessation, physical stop, unknown
command outcome and cleanup remain separate. No offline grace, unlimited diagnostic
retention or cleanup proof from UI disappearance is introduced.

## Existing evidence and the smallest missing contract

The [journey's J7](../application-journeys.md#j7-work-alongside-an-existing-method-controller)
already keeps execution with the existing automation stack. The
[snapshot contract](../../../nestbox-ng/docs/design/estimate-snapshot-wire.md) preserves
query/answer/quality context without private solve support, and limits remote freshness
claims. The [N5 review scope](../../../nestbox-ng/docs/archive/gui-roadmap-before-20261207.md#n5-review-the-design-before-implementation)
requires a separate challenge of output-only reading, reset and failure behavior;
this case covers only a portion of it.

Bounded static evidence was checked at Labspace
`0f8baf430f1e3d70a3751cf10cdd5498a448dc70`: [bridge.py](../../roarm/bridge.py)'s `open()`
can start a remote server before opening a tunnel; `close()` tears down that tunnel.
The inspected [server](../../roarm/roarm_server.py)'s `process_command()` dispatches two
move forms. Its move methods send serial text, read text and wait an estimated time
before returning success. This wrapper supplies no durable command decision lookup
or explicit stop command, and that success path does not independently observe target
arrival. These are local code findings, not current endpoint/firmware/hardware evidence.
No module was imported or run, and no connection or server was started.

The smallest missing application capability is a **scoped handoff and evidence contract**
binding the permitted exact spatial context to what E actually received and, where
authorized, to E's separate intent, reply and observation. It must say which evidence
is supported, missing or unknown, who may inspect it and what survives interruption.
It cannot promise durable command lookup or stopping when the execution owner lacks
those capabilities. The enforcement of execution admission, command recovery and
physical stop belongs to E's boundary; protected delivery and personal-result binding
retain the [connection review's](../application-connections.md) separate gaps.

| Challenge finding | Owning boundary and first-slice consequence |
|---|---|
| Data handoff can be mistaken for command admission | Labspace/E integration: make the separate decisions and exact context binding observable. Keep the integration portion of the first slice at permitted context inspection/delivery; no execute-on-receipt behavior. |
| “Success” can exceed its evidence | E/report adapter: preserve source and supported meaning. Do not reinterpret the existing wrapper's success as measured arrival or safe state. |
| Reference invalidation can be mistaken for a global stop | Display and execution owners: identify actual dependencies. Suppress invalid guidance while leaving command outcome explicit and physical response with its owner. |
| Lost reply can invite an unsafe retry or invented recovery | E's command boundary: supported recovery or honest unknown. Missing recovery blocks claims of automatic command management, not independently permitted result inspection. |
| Integration can broaden disclosure or erase custody | Existing data authority and actual recipients: authorize onward delivery/status separately, preserve content duties, expose no private inventory as a prerequisite. |

Taking over execution would require evidence of a concrete unmet workflow and explicit
ownership of admission, device state, scope/lifetime, stopping, recovery and operator
coordination, including interruption behavior. None is supplied by choosing a shell or
passing this paper case. The working integration/guidance boundary therefore stands.
No general command engine, scheduler, idempotency protocol or new substrate API is
proposed. No new external mechanism/platform claim required a web-source investigation.

## Next bounded challenge

Review two independent uses sharing one managed node: leave/withdraw one scope while
the other remains authorized, with an output-only reader and one holder still owing
cleanup. Can the proposed view report each scope's decision, current observation and
pending duties without a global stop, private custodian inventory, identity cloning
or replay of a lost withdrawal? Locate the minimum missing capability using the
existing operation-specific control evidence; do not repeat N1 or run an experiment.

That is another separate paper challenge. A6 still needs its reviewed first-slice
specification, risk/dependency decisions and remaining A1–A5/N1–N4 challenges; N5 and
user validation are not complete. Fresh demo input remains first.
