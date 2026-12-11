# Reconciliation application adapters

## Independent scene inference (December 10)

[PointSceneModel](point_scene.py) supplies a generative observation model for the
reusable `reconcile.PosteriorReconciler`, independent of Nestbox. Explicit finite
conditions retain a posterior; Gaussian translations and shared errors are jointly
marginalized. The current joint MAP is provisional and available even under ambiguity.
[PointSceneSelection](point_scene_selection.py) maps it through the existing client
and leased selector, with no estimate feedback. See [model, usage and limits](../reconcile/POSTERIOR.md).

This is the new B direction. The older site-gate/conservative SiteRuntime profile
below remains an explicit supported component, not a requirement that the new
reasoner wait for certainty or pass a current-Nestbox-estimate gate. No live model
is silently migrated or invented.

[RigidPositionsModel](rigid_positions.py) is a separate small full-hand model with
explicit finite rotations/site assignments, correlated empirical errors and shared
translation marginalization. The [mixed-position fixture and command](../devtools/README.md#independent-mixed-position-fixture)
exercise the supplied mislabeled 2120i observations and superseding interpretations.
It does not alter PointSceneModel, the continuous app's configured scene, or the
bounded demo's existing infer-mode policy.

## Numerical placement gates

`DeclaredSiteGates` connects Labspace's hand-fiducial calculations to the generic
[reconciler](../reconcile/README.md). It computes shape and stillness from explicitly
grouped raw windows and calls the existing [declared-site scorer](../vantage/README.md)
with the configured template, sites and shared-error model. It emits claim events
and numerical diagnostics. It does not capture, segment, select associations, write
Nestbox inputs or execute plans.

```python
from reconcile import Journal, Reconciler
from reconcile_plugins.declared_sites import GATES, DeclaredSiteGates

# config contains wire, sites and noise; policy is explicitly supplied by the app.
# placements = [{"id": "placement-1", "rows": [original_hand_row, ...]}, ...]
report = DeclaredSiteGates(config, policy).evaluate(placements)
declaration = {
    "entities": {
        p["id"]: {"options": list(config["sites"]), "required_gates": GATES}
        for p in placements
    },
    "unmatched_before_ask": 2,
    "max_prompts_per_context": 1,
}
with Journal("new-beliefs.jsonl") as journal:
    core = Reconciler(declaration, journal=journal)
    core.submit(report["context_event"])
    for event in report["events"]:
        core.submit(event)
    beliefs, proposals = core.snapshot(), core.plans()
```

The policy requires exactly `id`, `minimum_samples`, `minimum_span_ms`, `window_ms`,
`maximum_gap_ms`, `shape_rms_m`, `joint_residual_m`, `spread90_m` and
`latest_displacement_m`. Time thresholds are browser-monotonic milliseconds;
distances are metres. There is no default physical calibration. The existing
arm/dock Ready policy retains its scope; this adapter does not enable those
thresholds on the Vantage capture page or replace operator Ready.

All 25 joints enter each fixed-scale proper rigid shape fit. Stillness uses
coordinatewise medians, per-joint 90th-percentile displacement and latest
displacement, matching the browser calculation. Missing span/count or a gap yields
an unknown stillness gate. Failed shape/stillness prevents assignment scoring.
Supplied `site_id` and `admission` hints do not substitute for the calculations.
Covariance follows the explicit configured joint order, including its shared terms.
Within-window scatter is not divided by sample count to invent precision.

The scorer retains its existing six-candidate/80-evaluation bounds and provisional
residual/margin heuristics. Every competitor must converge. All configured sites
remain alternatives; ambiguity, a joint unmatched result or nonconvergence cannot
declare a particular placement absent or identify which placement is wrong. Site
configuration warnings and both policies accompany the report.

**This older gate adapter leaves estimator consistency unknown.** Its hypotheses
remain unconfirmed through the gate-event reducer. The new posterior path above
replaces the plan to require agreement with the current Nestbox estimate: independent
lab reasoning chooses provisional correspondences and may revise them. This module
does not supply a scripted pass or turn heuristic scores into posterior probabilities.

## Sources, bounds and current integration limit

Inputs are one to three caller-selected placement windows, at most 64 original
`labspace-vantage-acquisition-v1` hand-fiducial rows each and 2 MiB serialized in
total. Each window retains one source handle, browser clock origin, visible state,
interruption count, session and local-floor reference. All placements share that
reference context and have disjoint source IDs. Emulated, malformed, collapsed or
consecutively identical whole-hand poses refuse. Missing rows are not fabricated.
The caller is responsible for reading and verifying the original packet receipts
and selecting complete windows; this function is not an archive watcher.

Configuration and policy are copied and hashed. Reports retain input hashes,
original source IDs, context, metrics and candidate scores. Every placement claim
carries the **whole joint assignment's source set**, because its result depends on
the other placements. These events are correlated interpretations, not independent
observations. Deterministic IDs make an identical report idempotent in the journal;
the report's canonical input hash is not a hash of the original packet bytes.
Budgets are serialized-content limits, not heap or latency guarantees.

The source-session field is a boundary of this raw-window adapter and the current
local core, not the lifetime of the future application domain. Continuous reference
management and the bound-estimate connection remain integration work. The separate
[observation queue](../observation_ingest/README.md) now verifies receipts and
delivers explicitly modelled raw points through the real Nestbox API; it does not
yet connect this plugin's reports or supply a current-estimate consistency gate.
The [2D/VR belief viewer](../reconcile_view/README.md) now
shows the persisted hypotheses and unresolved gates without selecting claims or
placing objects. Existing acquisition pages are
unchanged. No Nestbox, provider, motion or hardware implementation is added here.

Run the focused checks from the repository root:

```sh
python -m pytest -q reconcile_plugins/test_declared_sites.py reconcile/test_core.py
```

Tests use new synthetic coordinates, including distant origins, and the real
browser gate for numerical parity. One empirical-model synthetic case refuses
because a competitor reaches its bound; a separate explicitly isotropic synthetic
model tests the supported path. Neither is physical validation or an old-data fit.

## Application input reader

`inputs.InputReader` schedules reads through the existing configured Nestbox
`CorrespondenceClient`. An independent reconciler gets original observation/proposal
addresses and exact bytes, without calling substrate channels or depending on the
publisher's append acknowledgement. Setup supplies the client and domain:

```python
from reconcile_plugins.inputs import InputReader

reader = InputReader(client)
status = reader.poll()  # caller schedules bounded steps; no thread or sleep starts
inputs = reader.current_inputs()  # None unless the last authorized read is current
if inputs is not None:
    for record in inputs.observations:
        original_address = (record.origin, record.sequence)
        exact_observation_bytes = record.data
```

Healthy steps are spaced one second apart. Availability failures back off 1–30
seconds, retaining a labelled last-readable summary. Reads taking more than the
configured reply-age bound (default five seconds, maximum 60) are unavailable;
elapsed read age also withholds `current_inputs()`. These bounds do not cancel a
blocking network call. Permission loss immediately clears copies owned by this
reader and permits another authorized attempt after 30 seconds. Schema, rewritten
history or unexpected failures clear copies and latch a visible refusal. After
inspection/correction, explicit `reopen()` discards the old baseline and reads anew.
Callers own any copies they retained and their applicable disposal duties.

While a baseline is retained, missing/changed historical records, selection
rollback, same-revision rewrites and a wrong immediate predecessor refuse. A fresh
authorized register read may skip intervening revisions. A restarted reader
reconstructs from the authority; there is no durable private cache or cross-process
rollback detector. `reconnect(client)` permits a replacement configured connection
only for the same reader/domain, preserves the baseline and does not clear a
latched refusal. Acquisition/reference changes remain separate contexts within that
domain, with no assumed transform between them.

`status()` is a detached programmatic projection: waiting, available, stale,
disconnected, not-permitted or refused; read age/backoff; exact input content hash;
observation/sample/proposal counts; reference contexts; and retained selection
attribution with missing-proposal counts. It exposes the first 32 contexts/missing
proposal IDs and their full counts. Reads are bounded to at most 10,000 records and
64 MiB of serialized inputs. These are count/payload limits, not heap or latency
guarantees. Bind the snapshot hash with `scope` when recording derived work. Input
logs and the register are not an atomic global snapshot.

A successful read reports permission/reachability checked during that read, not recent acquisition,
current-holder endorsement of a retained selection or numerical validity of its
claims. Observation recency and estimate consistency remain **unknown**. This
reader does not select claims, solve, supply passing gates, write a belief journal
or execute effects. The [2D/VR observer](../reconcile_view/README.md#nestbox-input-delivery)
now optionally displays this status through the actual application API. It stays
separate from recorded belief validity. Live uncertainty/time adapters, proposal
workflows and an exactly bound estimate remain work. `maximum_age_seconds` accompanies
read age so a display can withhold a read that ages after the response arrives.

```sh
python -m pytest -q reconcile_plugins/test_inputs.py
```

The real HTTP case starts the reader before inputs, derives a proposal using only
its read addresses, retains labelled history during an owned authority outage,
then catches up after restart with a new acquisition/reference in the same domain.
It verifies grant loss/restoration and fresh-reader reconstruction. Separate
scripted cases test stale reads and malformed history. No physical data, numerical
replay, current-estimate assertion or hardware action is involved.

## Receipt-bound site proposals

`proposals.DeclaredSiteProposer` connects verified saved windows, the numerical gates,
the application input reader and plain Nestbox proposals. Configuration explicitly
supplies the domain, epoch ID, exact feature definition hash and all site/joint targets.
These are proposed references; the aligner still checks its definition and supported
acquisition times. No live definition, clock mapping or noise is guessed.

```python
from reconcile_plugins.proposals import DeclaredSiteProposer

reader.poll()
batch = DeclaredSiteProposer(config, policy, binding).prepare(
    reader,
    packets=[{"path": packet_path, "receipt_path": receipt_path,
              "session": acquisition_id, "owner": acquisition_owner}],
    windows=[{"id": placement_id, "session": acquisition_id,
              "row_ids": explicitly_selected_original_row_ids}],
    uncertainties=exact_per_row_admission_uncertainties,
)
# Existing Reconciler/Journal, declaring all configured competitors and GATES.
batch.record_beliefs(core)
for index in range(len(batch.claims)):
    batch.publish_one(index, client=client, reader=reader)
```

`binding` has exactly `domain`, `epoch_id`, `definition_sha256` and
`landmarks: {site: {joint: variable_id}}`. Every configured competitor and all 25
joints need distinct explicit targets. The proposer may be a different enrolled
node from the observation source. Nestbox setup supplies its existing configured
`CorrespondenceClient`; application production code performs no channel/grant calls.

Preparation verifies exact packet/receipt hashes, identities and counts, then matches
each selected row's reconstructed observation **byte for byte** to a current authorized
input address. Positions, original native frame/clock/reference, provenance, covariance
and shared terms must match. Explicit raw-sensor uncertainty is separate from the gate
scorer's fit-conditioned model; neither is inferred from the other. Conflicting shared
covariance, missing observations/receipts, changed model/context, repeated sources and
stale reads refuse. Receipt equality is integrity, not authentication or physical identity.
The observation encoding binds numerical uncertainty and model ID; additional prose
conditions are caller declarations retained and hashed in the proposal audit.

Assigned geometry produces one PROPOSER claim per placement, with all 25 bindings and
exact singleton log ranges so intervening records cannot enter a range. Ambiguous,
unmatched, unavailable or incomplete geometry produces no wire claim. All competitor
outcomes remain in the audit and journal. Every local hypothesis carries the whole
assignment's original sample IDs: these are correlated interpretations. Each claim's
application reason names all sibling proposals and hashes their joint evidence. The
generic backend does not interpret that reason or enforce a joint selection policy.

`SiteProposals` contains immutable claim bytes, events, addressed observations and
`audit_json`: exact preparation input hash, configuration/policy/binding hashes,
packet/receipt hashes, address/byte hashes and complete gate report. That input hash
is not an atomic global revision or current estimate. Stable claim/event IDs depend
on selected evidence/configuration, not unrelated inputs, receipt filenames or copies.
A changed proposed site or feature binding makes a new proposal, never a withdrawal.

`publish_one` makes one append after checking selected bytes against a current reader
snapshot and matching writer/domain. Errors propagate; no automatic retry, worker,
lease or selection write is added. Explicit identical repeats recover the original
sequence on the real reference backend, which checks current write permission even
on retries. No atomic cross-channel read/write guarantee is implied. New unrelated
inputs or a changed selection do not rewrite a historical proposal. The leased
reconciler determines the complete selected set.

`record_beliefs` uses the existing journal and is idempotent on resume. Each event is
validated before writing; failure can leave a prefix, not an atomic cross-store
transaction. It never triggers delivery or effects. The existing view shows
**hypothesised, waiting for consistency**, without rechecking those historical beliefs
against live inputs. Native-clock-only observations remain pending in the generic
join. Proposal delivery cannot invent mapped time or confirm alignment. A batch is
caller-owned material; the optional [ordinary research queue](#durable-proposal-delivery)
below adds durable proposal delivery. Applicable retention/disposal duties remain
with the caller; neither component implements managed private custody.

Bounds: 1–3 windows, at most 64 rows each; 192 packets with existing 2 MiB/4 KiB
packet/receipt limits and 8 MiB combined; 8 MiB explicit uncertainty; 256 KiB binding;
16 MiB prepared audit/events/claims/selected observation bytes. Existing gate limits
(including 2 MiB selected rows) and reader limits remain. These are payload/count
limits, not heap or blocking-latency guarantees. No automatic archive scanning,
segmentation, acquisition, numerical policy retune or instrument control is added.

```sh
python -m pytest -q reconcile_plugins/test_proposals.py
```

New synthetic coordinates pass actual gates and receipt-backed outbox delivery through
real HTTP to an independent proposer, persisted hypotheses and the existing observer.
Checks cover lost reply, authority restart, identical repeat, read/write permission
loss, ambiguous assignment, changed evidence/model/shared terms, noncontiguous ranges
and stale preparation. No consistency pass is injected. Live uncertainty/time adapters,
automatic scheduling, current-estimate binding and the full continuous app remain work.

## Leased selection loop

`selection.SelectionReconciler` connects a configured application's decision policy
with the existing Nestbox application's renewable reconciler responsibility. It
serializes caller-scheduled `step(policy)` calls. No thread, sleep, service listener,
background worker or default interpretation policy starts:

```python
from reconcile_plugins.selection import SelectionChoice, SelectionReconciler

reconciler = SelectionReconciler(
    client, capabilities=configured_capabilities, standing=configured_standing,
)
# Called by the application's scheduler. The trusted policy is synchronous and
# read-only; it receives immutable addressed inputs and retained selection bytes.
status = reconciler.step(configured_policy)
# configured_policy(inputs) -> SelectionChoice(tuple_of_all_selected_ids, reason)
# Return None to hold the register unchanged; SelectionChoice((), reason) withdraws all.
```

Nestbox setup supplies the existing configured `CorrespondenceClient`, capability
advertisement and standing. Setup owns role eligibility and TTL. Run **one serialized
writer per configured node/domain**; multiple objects/processes sharing a node's lease
are not competing authorities with compare-and-set protection. Healthy steps default
to one second, configurable from 0.1 to 10 seconds. The existing input reader still
spaces healthy reads by one second. Configure the authority TTL and scheduling cadence
together, allowing time for reads/policy/network operations. No local expiry prediction
or automatic election/standby scheme is added.

Every active step claims or renews through that client, reads inputs, and invokes the
configured policy. A complete choice must name distinct delivered proposals in this
domain. Missing chosen IDs refuse the whole choice; no weaker partial set is written.
The policy owns all competitors, correlated sibling assignments, observation-source
overlap and numerical admission decisions. There is no built-in "geometry passed,
therefore select" rule. `None` holds, omission withdraws, a different chosen proposal
relabels, and a later choice can reselect an old proposal. Original logs remain intact.
Selection chooses inputs for estimation; it never confirms a journal belief or supplies
a consistency gate. Native-clock-only inputs still wait for supported mapped time.

Before a write the loop performs a **second actual authorized read** and compares the
entire input/selection hash with the decision basis, then renews again. Input changes
or lease loss discard the decision. A default five-second step age bound (configurable
through `maximum_age`, up to 60 seconds) refuses slow policy/read/renewal work before
writing; it does not interrupt blocking calls. Inputs can still arrive after this
check: logs/register/read/write are not one atomic transaction. The backend checks the
exact current lease/grant at the write. Only the single configured writer assumption
serializes writes from one node. Decision bytes retain predecessor/revision, a stable
ID and the exact domain-bound input hash plus policy reason. The reason is application
content, not a provider-enforced admission proof.

An unchanged set/reason by the same author produces no new register write, including
after restart. This reports a retained value, not renewed endorsement. Availability
failures back off 1–30 seconds; permission failures wait 30 seconds and discard owned
input/attempt copies. Refused input history or unexpected/policy failures latch until
explicit `reopen()` after inspection/correction. That operation discards the baseline;
it is not journal repair. `reconnect(client)` requires the same node/domain and preserves
a latched refusal. Losing the lease stops decision writes and retries claiming only
on a later caller step, using the existing authority's configured eligibility.

A lost write reply retains only a bounded last-attempt ID/revision marked `unknown`.
The next eligible step reconstructs from the authority and runs policy again. It does
not retry the saved decision. Seeing that exact ID in the register changes the marker
to `observed-in-register`, distinct from an acknowledged write. A superseding register
cannot resolve the old unknown outcome without history that this component does not
have. Restart similarly re-derives; no private durable cache, selection outbox or effect
replay exists. `status()` reports last-operation/reader delivery and unknown consistency,
not a live lease guarantee, acquisition recency or a confirmation. It is not yet wired
into the belief panel. Callers own retained copies and disposal duties.

Bounds: existing reader 10,000 records/64 MiB serialized inputs; at most 10,000 chosen
IDs, a 2,048-byte policy reason and the existing 2 MiB selection record bound. These do
not bound Python heap, blocking latency or server threads. A trusted policy is part of
application configuration, not a sandbox. Unsupported or exhausted input refuses and
preserves authority history rather than resetting the domain.

```sh
python -m pytest -q reconcile_plugins/test_selection.py
```

Tests cover explicit complete-set changes, hold, lost acknowledgement, changed inputs,
slow policy/renewal, concurrent calls, refusal/reopen and read/write permission loss.
The actual SQLite/HTTP authority verifies two eligible nodes, lease revocation/transfer,
restart and stale-handle refusal. A separate new temporary authority checks monotonic
TTL expiry. New synthetic inputs retain two references in one domain and remain pending
for mapped time after selection. The test policy supplies explicit choices, not injected
passing consistency gates or live perception. Exact estimate/input/frame binding, live
uncertainty/time adapters and the full continuous app remain work. The opt-in
[declared-site policy](#conservative-declared-site-selection) below now supplies a
bounded policy for complete receipt-bound assignments; mixed-domain interpretation
and estimate-based conflict resolution remain open.

## Durable proposal delivery

`proposal_outbox.ProposalOutbox` persists already prepared `SiteProposals` and
resumes their delivery through the existing configured `CorrespondenceClient`.
It stores exact claim/event/audit bytes and the original addressed observation
bytes in a single-writer SQLite application queue. `enqueue` commits with FULL
synchronous durability before returning acceptance. It neither calculates new
proposals nor changes their interpretation when delivery is delayed.

```python
from reconcile_plugins.proposal_outbox import ProposalOutbox

with ProposalOutbox("own-proposals.sqlite", origin=client.origin, scope=client.scope) as queue:
    queue.enqueue(batch)  # previously prepared by DeclaredSiteProposer
    status = queue.pump(client, reader, limit=3)  # caller schedules later steps

# On application restart, use the same configured origin/domain and own queue.
with ProposalOutbox("own-proposals.sqlite", origin=client.origin, scope=client.scope) as queue:
    for batch_id in queue.batch_ids():
        retained = queue.load(batch_id)
        # Explicit, separate Journal operation; idempotent, can leave a prefix.
        retained.record_beliefs(core)
    status = queue.pump(client, reader)
```

Before each append, the queue validates the retained checksum, wire records,
address/evidence and sibling/claim bindings, then polls the existing input reader.
`publish_one` checks all original observation bytes against that reader's current
authorized snapshot. A current read may be reused within the reader's healthy
one-second cadence and configured age bound. Read/write checks are not an atomic
transaction: the authority checks current write permission at each append, including
identical retries. A missing, changed, refused or unavailable input never causes a
fallback to queue copies. These checks do not rerun or certify the numerical gates.

If the server commits but its reply is lost, the exact claim stays pending locally.
A later caller-scheduled pump repeats those bytes and the real reference backend
returns the original sequence. Restart needs no original packet files or numerical
recalculation: the prepared receipt audit and evidence remain in the queue. A
pending count does not prove the server has not already appended a claim. An
acknowledged count/sequence reports historical delivery only, not live reachability,
recent observations, selected inputs, current-holder endorsement or consistency.

Identical batch IDs/semantic content are no-ops. A preparation with additional
unrelated inputs or duplicate receipt copies may have a different input hash/receipt
list; the queue retains the **first** exact preparation audit and does not add a
claim. Changed claim/event/evidence/other audit content under the same identity
refuses. A different hypothesis must use its new prepared identity. A batch with
no wire claims can still preserve its audit and journal events.

Transient append availability/timeouts back off 1–30 seconds; unavailable inputs
follow the reader's backoff, with at least one second before another queue step.
Read/write permission, schema, stored-byte/index mismatch and unexpected failures
latch delivery in `blocked`, including after reopening the queue. After correction,
explicit `resume()` clears that latch. A refused reader still requires its own
explicit `reopen()`; neither operation supplies permission or fixes corrupt data.
Reopening resets transient scheduling, but never removes accepted work. No worker,
listener, timer or sleep is started. One calling thread owns one POSIX writer lock;
concurrent callers/processes must not bypass that ownership.

This is the **ordinary same-owner research profile**, with continuing local
retention permission supplied by setup/caller. Permission failure stops delivery
and the reader clears its owned copies; the queue retains accepted work rather
than implementing private revocation/removal. It is not a managed custody service,
encrypted cache, second grant database or cross-owner/private delivery mechanism.
Callers own loaded copies and their disposal duties. Open only an explicitly owned
application queue; there is no default authority/database, schema migration or
repair. Path replacement and incompatible binding/schema refuse.

Limits: 1,000 batches (at most three claims each); existing 16 MiB prepared-content
limit, 24 MiB encoded envelope per batch and 64 MiB total stored envelope payload;
1–16 synchronous appends per pump (default three). Limits can be lowered at queue
creation and form part of its reopen binding. Exhaustion rolls back the new enqueue
and retains accepted history. These are payload/count limits, not SQLite metadata,
disk, heap, thread or blocking-latency guarantees. Loading a batch returns retained
history, never current authorized input or a passing gate.

Journal recording remains explicit and separate from delivery. A prefix of sibling
claims may arrive before an outage; this queue provides no atomic joint selection.
The configured decision policy must handle correlated siblings and all competitors.
The queue never writes observations, selections, leases, estimate state or effects.
It does not confirm beliefs, invent time/noise, scan receipts or drive acquisition.
Scheduling, live uncertainty/time adapters, exact estimate/input/frame binding and
the full continuous app remain integration work.

```sh
python -m pytest -q reconcile_plugins/test_proposal_outbox.py reconcile/test_core.py
```

The real HTTP integration generates new synthetic coordinates, passes 63 verified
rows through the actual gates and app API, and persists three sibling proposals.
An owned sender exits after the server commits and before local acknowledgement;
an owned authority also crashes. Reopening the queue and restarting the authority
recovers sequences 1, 2 and 3 without duplication or numerical re-evaluation.
Read/write grant loss stops delivery. The retained material resumes the actual
journal/observer as hypothesised, waiting for consistency. Separate labelled
transport fixtures cover bounds, changed identities/evidence, corrupt payload/index,
writer ownership, slow reads, backoff and explicit resume. No consistency pass,
selection, hardware action or old-data replay is used.

## Conservative declared-site selection

`site_selection.DeclaredSiteSelection` is an opt-in domain policy for the existing
`SelectionReconciler`. It selects provisional estimator inputs from complete,
receipt-bound joint assignments. It supplies **no consistency pass or confirmed
belief**. Native-clock-only observations still wait for supported time mapping in
the generic join; an exact feature binding is a proposed reference, not evidence
that a live definition or estimate exists.

```python
from reconcile_plugins.site_selection import DeclaredSiteSelection

# Trusted application setup supplies the same config, gate policy and binding used
# for preparation, and ALL competing SiteProposals (including pending delivery).
# These may be reconstructed from the explicitly owned ProposalOutbox.
policy = DeclaredSiteSelection(config, gate_policy, binding, tuple(preparations))
status = reconciler.step(policy)  # existing configured SelectionReconciler
# Optional detached diagnostics from a current authorized InputReader snapshot:
inputs = reader.current_inputs()
if inputs is not None:
    choice, explanation = policy.evaluate(inputs)
```

The catalog is trusted local application material produced by `DeclaredSiteProposer`,
not a report accepted from a remote claim's reason text. Shared prepared validation
checks exact bytes, addresses, manifests and sibling bindings. This policy also
checks configuration/policy/definition hashes, complete passing shape/stillness
reports, all declared competitor outcomes, placement-to-observation coverage and
every site/joint target. These are integrity checks on prepared work; they do not
rerun the numerical gates or authenticate a forged local report. Raw receipt
verification and numerical evaluation belong to preparation. Constructing the
policy performs no network read, solve or write.

Each decision requires the current addressed observation bytes and every sibling
claim to match the preparation exactly. Partial sibling delivery withholds the
whole joint assignment. Any original sample-source overlap between distinct catalog
batches withholds **both entire assignments**, including when one batch is
unpublished, partially delivered or geometrically ambiguous. Even agreeing labels
do not justify counting those sources twice. Identical batch copies collapse to one;
unrelated input hashes and copied receipt lists do not create new candidates.
Disjoint assignments can be selected together, across distinct references in one
domain. This does not imply independent noise: shared terms remain untouched and
conflicting covariance under one shared ID refuses catalog construction.

This profile owns the **complete selection of a site-only domain**. An unknown
wire proposal, including a SOURCE claim, withholds the whole domain with a complete
empty choice, withdrawing associations through the existing lease writer and
preserving all logs. A selected proposal missing from the authorized snapshot
instead returns `None` (hold): its unresolved register reference stays visible and
blocks weaker fallback on subsequent steps. Erasing that reference with an empty
write would incorrectly allow a weaker choice on the next step. Known changed
claim bytes, duplicate IDs or wrong domains refuse. Catalogs must include all
competing preparations; wire claims omitted from a catalog are never ignored.

No timestamp/latest-wins rule or preference between overlapping interpretations is
invented. The policy can wait indefinitely on such conflicts. Resolving those
conflicts using the exact current estimate remains future work, as do mixed-modality
domain policies and automatic catalog scheduling. Replacing this policy/catalog is
an explicit application configuration action, not a new human approval gate. It is
not the completed continuous app or a new default on the existing demo pages.

The existing leased loop checks freshness, rereads the complete decision basis and
renews before writing. It checks this policy's domain even on empty startup, before
claiming responsibility. This remains non-atomic across logs/register and is not a
global CAS. A direct `evaluate` call is pure and cannot establish current permission,
reachability or input age. Its detached explanation is caller-owned; no reader cache,
grant database, worker, journal write, acquisition or effect is added. Retained
catalog bytes require continuing ordinary research retention permission; this is
not managed private custody. No source payload appears in the selection reason.

Bounds: at most 128 supplied batches and 64 MiB total prepared content, with the
existing 16 MiB per-batch and three-claim limits. Diagnostics show all bounded batch
outcomes and the first 32 unsupported/missing-selected IDs, with full counts/hashes.
Existing reader and lease-loop bounds apply. These are serialized-content/count
limits, not heap or blocking-latency guarantees. Policy/decision hashes avoid the
retained selection bytes, so successful reads do not manufacture new revisions.

```sh
PYTHONPATH=. python -m pytest -q reconcile_plugins/test_site_selection.py
```

New synthetic tests exercise the actual numerical gates, receipt/outbox path, real
HTTP authority and leased selector: one delivered sibling selects nothing, all
three select together, restart reconstructs unchanged, and a second reference adds
three disjoint claims in the same domain. Unsupported interpretations withdraw the
whole set. The actual journal/observer remains hypothesised and the generic join
still waits for mapped time. No scripted consistency pass, physical validation,
hardware action or old-study replay is used.

## Site application runtime

`reconcile_plugins.runtime.SiteRuntime` connects the delivered components in one
explicitly configured, caller-scheduled application workflow. Setup supplies the
existing `CorrespondenceClient`, two distinct **owned application queue paths**, the
exact generic spatial definition, site configuration, gate policy, feature binding,
capabilities and standing. There is no default endpoint/database, provisioning,
second client or substrate access in this application code. The definition hash,
domain and epoch must match the proposed feature binding before any queue opens.
The same configured node publishes its own observations/proposals and participates
in the existing reconciler role; setup owns all grants, eligibility and TTL.

```python
from reconcile_plugins.runtime import SiteRuntime

with SiteRuntime(
    configured_client,
    observation_path=owned_observation_queue,
    proposal_path=owned_proposal_queue,
    config=config, gate_policy=gate_policy, binding=feature_binding,
    definition=exact_definition_bytes, capabilities=capabilities,
    standing="always_on",
) as app:
    # Explicit new receipt admission; uncertainty includes every selected row/joint.
    app.ingest_packet(packet_path, receipt_path, session=acquisition_id,
                      owner=browser_owner, uncertainties=uncertainties)
    status = app.step()  # Caller schedules subsequent bounded steps.
    # Once addressed observation delivery/read catch-up is available:
    app.prepare(packets=packet_specs, windows=explicit_windows,
                uncertainties=uncertainties)
    # Further steps deliver proposals, select complete assignments and inspect
    # the actual current selected inputs through CorrespondenceClient.estimate_current.
    status = app.step()
    estimate = app.current_estimate()  # May be None, empty, pending or invalid.
```

`prepare` verifies receipts/addresses and runs the actual existing numerical gates;
it is explicit, not scanning, segmentation or an offline recipe queue. Acceptance
persists the immutable preparation in `ProposalOutbox` before return. A crash before
that acceptance may require explicit preparation again. `enqueue` accepts an
already prepared batch under the same validation. Both return whether new work was
accepted; `batch_ids()` lists retained work. Duplicate semantic preparations keep
the first audit as before. No gate recomputation occurs merely to reopen a queue.

Every step validates **all** retained proposal batches as the complete site-only
catalog before delivering anything. Restart reconstructs that catalog from the
actual durable proposal queue, including partial and empty-claim preparations; no
subset is silently dropped. Changed configuration, checksum, evidence or catalog
binding refuses. All competing preparations must still be admitted by the caller.
The conservative policy's unknown-wire-claim, whole-sibling, source-overlap and
missing-selected HOLD rules remain. This is a site-only workflow; it does not
supply mixed-modality conflict resolution or invent a latest-wins preference.

Steps perform observation delivery, authorized input catch-up, proposal delivery,
leased selection and actual application estimation. Own delivery or a selection
transition withholds an estimate until a subsequent catch-up. Two independent input
readers retain their history checks. A new estimate must match the runtime reader's
exact domain, definition and addressed input/selection bytes. A cached calculation
can be exposed again after an identical fresh authorized read, without repeating
its solve. Changed or unavailable inputs withhold it; permission/history/schema or
other unexpected refusal clears both readers' copies and the calculation, and
latches the runtime. Current access is bounded by the configured read-age policy,
not continuous authorization or an atomic global snapshot. An estimate can be based
on retained selection when this node is not the role holder; it is never a statement
that the current holder endorses it or that this site's policy accepts the result.

`status()` returns detached component states, queue counts/backoff, the exact current
input/definition hashes, estimate state, computation age and bounded waiting reasons.
`available` means the selected-input calculation was inspected; queues can still
have pending work and the estimate itself can be empty/pending/invalid. A calculation
age is not an observation age. `current_estimate()` returns an immutable caller-owned
result only while its basis matches the reader's last permitted, age-limited read.
It is not an accepted transform, calibrated accuracy or a passing consistency gate.
Native-only observations from the current receipt adapter remain **pending for
mapped acquisition time**. Supported live time and raw-sensor uncertainty adapters
are still required; no default conversion from fitted template noise is supplied.

`record_beliefs(batch_id, core)` explicitly submits the retained hypotheses to an
existing journal. It is idempotent and may leave a prefix. Steps do not write journal
confirmation, couple the belief/input viewer, capture measurements, command hardware
or execute effects. Estimate consistency and observation recency remain unknown.

One calling thread owns the runtime and both queues; step/preparation/journal work
refuses reentry. One serialized writer per node/domain is still required outside
this object. Healthy steps are spaced at least one second; underlying delivery/read
backoff is respected. Estimation availability failures back off 1–30 seconds.
`reconnect(client)` requires the same node/domain and preserves refusal.
`resume()` is explicit after inspection/correction: validates the complete catalog,
resumes both queues, clears read/history baselines and re-derives the lease/decision.
There is no permission provisioning or retry of a saved selection. Durable queue
latches survive reopen; runtime/read baselines are process-local and reconstruct
from the authority on restart. Accepted queue history retains its ordinary-research
retention permission requirement, even when delivery permission is lost. Caller-held
copies retain disposal duties. This is not managed private custody.

Defaults: at most 16 observation and 3 proposal appends per step, configurable to
128 and 16; 5-second read/estimate age, positive up to 60; 100 solver iterations,
configurable 0–1000. The complete catalog has at most 128 batches/64 MiB prepared
content, and the proposal queue at most 64 MiB encoded content (encoding may reach
its bound first); each batch has the existing 16 MiB prepared/24 MiB encoded/three
claim bounds. Observation queue, receipt/window, input/selection and estimate/factor
limits remain as documented by their components. These are count/serialized-content
bounds, not heap, SQLite metadata/disk, thread or blocking-call latency guarantees.
No worker, listener, timer or sleep starts. Closing clears local read/result copies
and releases owned queue locks; it does not revoke a role, whose configured TTL
expires normally. Never open historical authority databases as application queues.

```sh
PYTHONPATH=. python -m pytest -q reconcile_plugins/test_runtime.py
```

New synthetic receipt-backed rows exercise actual gates, queues, HTTP authority,
lease selection, application estimate and journal inspection. Partial siblings,
lost reply after real commit, owned authority crash/restart, complete catalog
recovery, two acquisitions/references in one domain, unknown wire claims, permission
loss between components, corrupt/configuration-changed catalogs, age expiry and
reentry are covered. They remain hypothesised/waiting for consistency, with no solve
from unmapped times and no scripted passing gate. This delivered scheduler component
is not deployment, automatic collector/model migration or a unified continuous VR
app. The separate [development restart runner](../devtools/README.md) now exercises
owned application/authority process cuts and exact recovery. Existing demo pages
are unchanged.

The [read-only calculation panel](../reconcile_view/README.md#input-bound-calculation-inspection)
can now inspect the existing API's exact-input estimate with an explicit definition.
It shows pending/invalid reasons or actual solver status after current read/basis
checks. It does not execute SiteRuntime, select claims, confirm journal beliefs or
supply live sensor uncertainty/time bindings.

### Independent scene application

The [continuous scene application](../scene_app/README.md) uses `PointSceneSelection`
as an explicit alternative to the conservative site profile. It merges exact owned
pending observation bytes with current authorized originals for independent reasoning,
then projects only actually addressed observations. `prepare`, `publish` and `choose`
accept explicit `local_observations`; these have no fabricated remote addresses.
Selection/estimate output never becomes evidence. The application supplies durable
ingress, restart reconstruction, current state and desktop/WebXR presentation.
