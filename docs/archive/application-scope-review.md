Non-binding exploration, archived 2026-12-07; not a gate or contract.

# Two uses on one node: cessation, retained access and pending cleanup

2026-12-06, checkpoint 119. Second bounded **separate A6/N5 challenge case**, after
the [external handoff review](application-handoff-review.md). This is a paper review
of the existing profile, not a new control API, worker implementation or completed
A6/N5 review. A5 final acceptance and user validation remain open.

## Finding

Keep authority, work admission and cleanup separate for each actual scope. Ending
one use does not revoke another independent use merely because they share a node.
However, separate rights do **not** promise independently available computation:
the present managed survey worker has one job at a time and conservative node-wide
pending-duty checks. A pending removal in A can interrupt or block work for B even
when B's grants and inputs remain valid. Report that runtime limitation without
calling B withdrawn or declaring A's cleanup complete.

Conversely, once this node has discharged its own duties, another holder's pending
cleanup does not itself block this node's independently authorized work. An offer's
aggregate removal state and this node's own obligations answer different questions.
Neither requires disclosing a private custodian inventory to an output reader.

## Bounded setup and actual scopes

Use A and use B have distinct, independently authorized reference scopes, accepted
borrowed offers F_A and F_B, and output channels O_A and O_B. Their private inputs
and work in this example are independent. N is one enrolled consumer node with its
one stable runtime directory. It previously received F_A and still has holder duties;
it may subsequently work on B under the same managed profile. This is not a claim
that two simultaneous managed workers can share N.

Another enrolled holder H received F_A and is now offline. An enrolled result reader
V has only the permitted output-read grants; it has no input, offer-inspection or
custodian-inventory entitlement merely from those grants. The relevant persons can
decide on F_A and separately manage O_A's grants under their actual authority. These
roles need not belong to one person. Labels here are paper names, not new wire fields
or permission objects. A personal application view still needs the supported binding
and delivery authority identified in the [connection review](../application-connections.md).

Independence must be true at the enforced boundary. Two tabs or application labels
over the same offer, input selection or grant do not create separately withdrawable
scopes. If B actually depends on A's withdrawn private input, it is not the independent
case above. A shared buffer, identical bytes or a second local reference cannot
relabel F_A's authorization instance or excuse its cleanup. An independent permission
in B covers only its own admitted use and copies; it cannot restore A. Where actual
dependencies/copies cannot be separated, leave affected work unavailable until the
owning consumer can account for them. No reference-counting policy is invented here.

## Trace: requested decision, observation and duty

The table combines different authorized perspectives for review. It is **not** a
single dashboard projection that every actor may read. Each observation is scoped
to its caller and read boundary; the rows do not form a global atomic snapshot.

| Event | Request/decision evidence | Current authorized observation | Duties and unaffected use |
|---|---|---|---|
| A's authorized party closes acquisition on F_A | Acknowledgment concerns that exact offer and cutoff. A lost reply permits only F_A's supported inspection/recovery. | A permitted offer inspector can observe the immutable cutoff and state. Closure may have another cause; it need not identify which request installed it. | Existing borrowed history remains under its terms. Eligible earlier acquisitions can arrive under the reference closure rule. F_B and B's grants are unchanged; closing F_A is neither physical capture stop nor full participation leave. |
| A's authorized person requests borrowed-history removal | Acknowledgment or supported F_A inspection establishes installation; if neither is available, keep the request unresolved. | F_A is closed and removal is pending while obligated holders remain. New submissions/replay are denied by this narrower profile. | N and H must account for their actual F_A copies/work. Source-owner archives and deposits are separate. F_B is not removed. No generic transient-late-input exception is imported into this profile. |
| N observes its own pending F_A duty while a B job is active | This is a duty observation, not a B withdrawal decision. | N's metadata can name its own pending offers/selections. The present managed worker may cancel the active job when it polls any pending removal. | B remains authorized, but independent execution is not promised. Cooperative cancellation may wait for native work; a valid already committed B result is not rolled back. |
| N drains local work and acknowledges its own F_A duty | Release asserts delivery/solve/retry/cache copies for the selection have drained; acknowledgment belongs to N alone. | N's pending list can become empty while permitted inspection of F_A still reports aggregate removal pending because H remains obligated. | B may be admitted again after N's relevant managed prerequisites and B's own rights pass. N need not wait for every other holder to finish A. An empty N list is not global cleanup. |
| H stays offline or is revoked | Neither event acknowledges H's duty. | An authorized offer inspector may still see aggregate pending; it does not receive H's identity from that aggregate. | H remains obligated. N, a GUI or an administrator cannot acknowledge for H. B's independent authority is unchanged. |
| V reads retained O_A or O_B through its own current grant | A successful read establishes that read, not an input-removal decision or a live worker. | V receives the permitted retained result and public receipt/context. Missing private status stays unavailable. | F_A removal need not erase an independently permitted retained environmental result. V acquires no private input-holder duty by reading only the result. Its actual result/render copies still follow their content policy. |

The broader participation profile distinguishes leaving, history removal and named
obligated custodians. Those controls are not installed reference HTTP endpoints.
For this slice, label the actual offer closure/removal; do not name it “leave all of
A” when that operation would cover additional grants, devices or acquisitions.
Ordinary participation sharing still includes retained history unless explicitly
narrowed by its supported policy. No new live-only default or offline grace is added.

Retained reads and a current response fence also differ. RP5 permits an authorized
retained answer after removal; RP9 requires current eligibility of its original inputs
and rejects removed borrowed inputs. The installed retained query must not be relabelled
current because it returned bytes. V need not fetch private inputs to establish this
distinction, and no fresh result is fabricated from withdrawn work.

## The current worker does not isolate execution by scope

Focused plain-text inspection at Nestbox
`a0d34f26d09549f579ba67c79abf2db644b9ee1f` confirms a narrower behavior than the logical
scope boundary alone might suggest. This is source evidence, not a new runtime test:

- [ManagedSurveyPublisher](../../../nestbox-ng/nestbox/net/managed_survey.py) admits one
  explicit job. `_execute` refuses when this node has pending input selections or
  removals. `_is_cancelled` and `complete_removals` react to any of this node's pending
  removals, without filtering them to the configured solve scope. Thus F_A can affect
  B's availability even when B's own input/publication checks remain satisfied.
- `complete_removals` does not release other durable selections as abandoned work.
  It waits for active local work and refuses to acknowledge while pending selections
  remain. It processes this node's pending offers, not every holder of F_A.
- `recover_after_restart` iterates all of this node's pending input selections.
  Configuring scope B does not turn it into an A-only or B-only recovery command.
  It requires the prior process stopped and all its private caches removed; it cannot
  truthfully recover A while unaccounted private B work is still alive.
- [SurveyRuntime](../../../nestbox-ng/nestbox/net/survey_runtime.py) binds the process
  guard to the authenticated node and stable local runtime directory and drains its
  active calls before exit. [Installation cleanup/recovery](../../../nestbox-ng/docs/design/reference-installation.md#failure-and-recovery)
  uses that guard. A second managed process cannot bypass it for B by choosing another
  configuration, runtime directory or copied node identity.

The [typed selection interface](../../../nestbox-ng/nestbox/net/input_custody.py) exposes
node-owned pending selections and an exact selection release assertion. The reference
[selection store](../../../nestbox-ng/nestbox_substrate_reference/input_custody.py) and
[contribution store](../../../nestbox-ng/nestbox_substrate_reference/contributions.py)
filter pending work by caller node, not by configured application scope. Low-level
release capability does not prove that a replacement runtime has actually separated
and drained private work. Do not bypass the managed profile to advertise concurrency.

This conservative behavior is a declared first-slice limit, not a request to implement
a scheduler or immediately weaken cleanup. It also explains why “A still pending”
must not be a universal ban on B: H's obligation appears in the offer aggregate,
whereas the worker gates on N's own duties. No GUI may infer this distinction by
inventing a peer list. A result-only view can remain useful while numerical admission
is unavailable, subject to its own current read permission and interpretation limits.

## A separate lost output-withdrawal reply

Removing F_A does not withdraw V's O_A read grant. Now suppose the output owner also
sends withdrawal X for that exact grant. X commits, but its reply is lost. Another
authorized window subsequently commits regrant G. X and G are explanatory labels;
the existing `set_output_grant` protocol does not accept those operation identities.

| Evidence available to a particular actor | Truthful conclusion | Unsupported conclusion/action |
|---|---|---|
| X was sent; no conclusive reply | X's outcome is unknown to that window. | Timeout means no withdrawal, or the window should repeat `allowed=false`. |
| G's acknowledgment is available and permitted | G completed at its decision boundary. | X never committed, G remains current forever, or F_A's removed copies were restored. |
| V later obtains an O_A result in its own authorized session | That read passed then, if V is permitted to disclose the evidence. | The management view may impersonate V, use it as a probe, or infer X's history from successful access. |
| A late X acknowledgment arrives | Historical evidence of X's decision. | Override G in the view, withdraw again, or mark input cleanup complete. |
| No supported current grant/decision inspection exists | Explicitly unsupported/unknown inspection. | Query publication authority as a substitute grant snapshot, assume absence, or fetch private content for status. |

Repeating the old setter after G withdraws access again. Its identical value is not
an exact historical recovery mechanism. A read-grant change need not alter publication
authority epoch. Offer inspection/removal and RP8's exact handoff recovery cannot be
borrowed to repair this different operation. A newly intended withdrawal would be
a separate authorized decision about current context, not a disguised retry.

This is the existing [control-evidence counterexample](../../../nestbox-ng/docs/design/gui-control-evidence.md#the-output-grant-counterexample)
applied alongside independent input cleanup. The owning profile still needs authorized
control-state and exact decision inspection, bounded retention/unknown semantics and
protection against stale replacement before reliable control recovery can be promised.
No method signature, grant mirror, permanent tombstone or private recovery archive
is selected here. Withdrawal also does not remotely erase every already delivered
result copy; the actual content policy and supported cleanup evidence govern those.

## Boundaries challenged and first-slice consequence

| Tempting shortcut | Required boundary and consequence |
|---|---|
| One global stop/leave switch for N | Labspace must identify the requested use and actual authority operation. Scope closure, borrowed removal, result-grant withdrawal, process exit and physical stop are different. Existing controller/acquisition owners retain physical stop and recovery; a data decision does not prove either. |
| “B still has permission, so it keeps computing” | Nestbox's managed consumer owns admission/draining. Keep the current one-job, node-wide duty gate explicit. Per-scope execution continuity would require a bounded consumer contract for affected dependencies, work/copy ownership, cancellation and truthful release; it is not supplied by the UI. |
| “A removal pending, so nothing on N may work” | Read N's own permitted duties separately from the offer aggregate. Another holder's pending duty does not itself revoke B or block N after N's obligations settle. Do not disclose H to justify that distinction. |
| “Restart only A” or create another N directory | Runtime/operator boundary: retain the same node binding and obey recovery's full work-stopped/private-cache prerequisites. Process death and guard release leave durable duties pending. Another device needs its own enrollment and supported handoff; it cannot discharge N or H by cloning identity. |
| A private inventory is needed for V's status | Existing authority: V needs only permitted output/context. Offer actors inspect known offers; N inspects its own duties. Unknown/undisclosed status must not leak hidden identifiers, counts or existence. No input replay, grantee impersonation, global discovery or pagination is added. |
| Reconcile the old desired grant on reconnect | Output-control authority: recover the exact decision only when supported; otherwise preserve unknown. Never replay X across G or turn a local request record into permission truth. |

The smallest additional runtime capability needed **only if uninterrupted independent
B computation is required** is scoped work/duty admission and drainage at the managed
consumer, with evidence that it can settle A without falsely releasing B. The current
profile does not provide that guarantee. That design must respect the service's
existing private-delivery fences; any narrower public guarantee belongs at the
service boundary too. The first vertical slice can instead state
its serialized-work limitation and preserve independently permitted retained reading.
It need not build a general scheduler or runtime isolation system to review this case.

For reliable output-withdrawal recovery, the minimum missing boundary remains the
operation-specific control outcome/state capability at the substrate/reference profile.
Labspace supplies understandable action scope and separate decision/observation/duty
presentation; it must not implement either gap with its own grant database. If the
first slice includes that control, it must provide the capability at its owner or
explicitly retain the unresolved-outcome limitation. No broad participation departure
or named-custodian view can be claimed from offer-specific aggregate removal.

This qualifies the [architecture record's](application-architecture.md) independent
logical roles: independent authorization and compatible replacement do not establish
per-scope execution availability in the current managed worker. The responsibilities
stand; concrete first-slice admission and recovery limits must accompany them.
No generic contract, provider mapping or existing demo behavior changed.

## Evidence and next question

This paper uses [RC closure/removal](../../../nestbox-ng/docs/design/reference-contributions.md),
[RI selection custody](../../../nestbox-ng/docs/design/reference-input-custody.md),
[RP retained and fenced reads](../../../nestbox-ng/docs/design/reference-publications.md),
[RT process/service ownership](../../../nestbox-ng/docs/design/reference-service.md),
the focused local source above, and the existing [sharing decision](../application-sharing.md).
The broader [participation contract](../../../nestbox-ng/docs/SUBSTRATE.md#103-participation-profile-lc2)
retains its distinct scope. No new primary web mechanism claim, import, test, process,
database operation, capture or device connection was needed. The trusted-lab profile
still does not qualify protected production identity or provider parity.

Next bounded question: **which exact operations and evidence make the smallest
headless first slice useful under these limits?** Write one paper acceptance trace
from resource description and existing-stream association through permitted retained
inspection and one scoped sharing/cessation decision. Assign each step to an existing
capability, a specifically required owning-layer gap, or an explicit deferral; decide
whether the first slice includes the ambiguous output-grant control or excludes it.
Keep one-job admission, output-only disclosure and pending cleanup visible. Do not
simulate missing services, implement a prototype or require new hardware evidence.

That trace contributes to A6's first-slice specification; it does not by itself finish
the remaining A1–A5/N1–N4 challenges, A5 acceptance or user validation. Fresh demo
notes/results remain first.
