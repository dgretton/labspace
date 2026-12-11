# Deck and arm in one XR page

Use the three deck sites first, then **Arm** on the same world panel. **Deck**
returns to deck hand mode without leaving XR. Deck hand/probe capture, site
inference, exact receipts, the real renderer and the arm's 25-joint Ready gate
reuse the existing modules. This page contains no kinematic model or arm driver.
Nestbox is unchanged.

Local operator launch, in the existing environment with current Nestbox:

```sh
python demo/lab-view/server.py \
  --config vantage/resources/vantage-20261207-conditional.json \
  --output NEW-RUN --port 18778
```

The [declared dock resource](../../lab_geometry/README.md) is drawn once a deck
estimate is available: gold bottom outline, cyan coupling-plane cue, orange
wings/door arrow, green upward slope cue and pink lower/upper pickup markers.
It follows the **same deck display drift** as the wireframe. The default is
**carrier position 23, nest 4**; nests run **0 at the rear through 4 at the door**.
Carrier positions use the same 22.5 mm X/right grid as the hand-fiducial sites;
nests use 96 mm Z/front spacing. Override explicitly at startup:

```sh
python demo/lab-view/server.py --config vantage/resources/vantage-20261207-conditional.json --output NEW-RUN --dock-carrier-position 23 --dock-nest 4 --dock-seat-offset-mm 0 0 0
```

The old `--dock-track` / `--dock-position` (1-based front-to-back) flags are replaced
by these names; old flags refuse instead of silently changing meaning. The three
optional corrections remain **RIGHT UP FRONT**, in millimetres.

The base lies on the 12-point stylus calibration plane from the supplied 3-site
fiducial run, transferred into Vantage using its **retained 130 hand alignment**.
No old alignment was rerun. The four-divot centroid supplies the nominal centered
carrier-17/nest-4 anchor. Same rectangular footprint/centered seating is the
operator's declared model, not a fresh seat survey. The resource preserves the
original points, reference, transform and hashes, including the accepted
`needs_review` tip. Plane scatter (0.461 mm) omits tip/SLAM/template/alignment
uncertainty and is not a physical accuracy bound. This replaces the old deck-height
placeholder, about 90 mm too low for this carrier plane. A different wire/frame/
template refuses startup before output creation; no reference identity is guessed.

CAD +Y points toward the wings/door; the approximately 5° upward coupling cue is
relative to the dock bottom, now oriented on that plane. Exact coupling height is
unknown; its 35 mm cue height is illustrative. Seating remains visibly UNVERIFIED.
See [lab geometry](../../lab_geometry/README.md) for arithmetic and limits.
`dock-display.json` records this run's parameters; numerical `resource-config.json`
is unchanged. Restored deck inputs do not import previous display settings.

With an arm estimate, a pink **Predicted grip (nominal; not measured)** marker uses
the conductor's current proposal, existing nominal kinematics and angled arm-mount
CAD grip point. It follows the arm display drift, retains the fit revision, and
has no claimed physical-accuracy covariance. The dock never enters a solve, move
or proposal ranking. Seeing these markers overlap does not authorize motion.

The arm base is a bold yellow 0.5 m square 5 cm below the solved origin. The reach
prism is no longer drawn; reach geometry still supports the uncertainty summary.
The supplied conductor change ranks future proposals against accumulated nominal
per-command centroid information, using the same model for prior and candidate
views. It no longer scores a candidate against the solver's fitted covariance.
This is a proposal heuristic, not a measured accuracy guarantee or motion approval.

The conductor now fits from the first admitted view. Finite, correctly bound
INITIALIZED/ITERATING/STOPPED/FAILED arm poses with nullity zero are displayed with
their actual status and a **provisional; optimization error unknown** label;
STATIONARY output retains its actual status and constraint note. Conditional
covariance does not include unknown optimization error. Underdetermined results
remain visible as status/nullity text but are not drawn as a unique arm pose.
Malformed transforms, wrong references and unavailable/stale replies remain hidden.

To offer deck measurements from a previous run after restarting the page server:

```sh
python demo/lab-view/server.py --config vantage/resources/vantage-20261207-conditional.json --output NEW-RUN --restore-from PREVIOUS-RUN --port 18778
```

`--restore-from` accepts **one** previous run directory. Use a stopped or copied
run and a new output directory. The source is read only. Missing, corrupt,
incomplete or incompatible sources stop startup with `Restore/start refused:` and
the reason, before creating the output or starting a worker/listener. There is no
silent partial restore or fresh-run fallback. Omit the option to start fresh.

The page opens with a previous-run warning naming that source. After **Enter and
Start**, choose **Restore deck** or **Keep fresh**. Nothing is restored automatically.
The latest nonempty deck context is offered, even if later contexts contain no
complete deck windows/touches. The source's declared/inferred site mode is selected
and retained so its labels keep their meaning. This restores deck windows/probes
only; restart the conductor against **NEW-RUN** as usual. No arm windows, commands,
command outcomes, ownership, sequence or recording deadline are resumed.

Verification checks every source acquisition packet's exact bytes against its
receipt hash, run/owner/sequence/count and context, with no packet/receipt gaps.
The resource-config bytes must match exactly. Deck windows/touches are reconstructed
using the existing collector, without solving or writing the source. Context snapshots
and explicit restore actions must agree with that history. Saved baseline estimates
are checked for resource/frame/source/clock binding and valid rigid transforms.
They remain trusted local historical calculations: receipt hashes are not signatures
and do not authenticate a forged archive or validate its numerical/physical accuracy.
The original run's arm policy may differ; it is checked against its own start binding
and no arm measurements are imported.

The existing restore audit records the source run path/session, verified-file digest,
selected observations, original run/frame lineage, new run/context and operator.
Only the explicitly derived selection adopts the new run/frame. Its estimate says
**restored from previous run / pre-reset frame (assumed same)** until fresh inputs
supersede it site by site (placement by placement in infer mode). The same frozen
baseline comparison below applies. No new storage system or process recovery service
is introduced; this is the demo's explicit import, separate from the continuous app.

A run that previously imported another run is verified through the source path
recorded in its restore audit. Keep those source directories accessible and unchanged;
missing/changed ancestry refuses. Cycles or more than eight runs refuse. Loading is
bounded to 256 MiB across that ancestry (plus one verification reread), 164 MiB and
30,000 inspected files per run, 10,000 packet/receipt pairs, the existing 64 MiB raw,
16 MiB contexts, 16 MiB actions and 64 MiB saved-estimate limits, and 1 MiB for the
offered selection. Individual packets/contexts/actions/estimates/config are at most
2 MiB, receipts 4 KiB, start 64 KiB. File/byte limits are not heap or latency guarantees.
Observed changes during loading refuse; there is no atomic filesystem snapshot.
The verified selection is held in memory and its audit is saved only in the new run.

Open `http://localhost:18778` on the headset using the operator's selected USB
HTTP routing. The conductor is separately operated at `http://localhost:18777`.
The operator supplies its HTTP routing too. This server never starts it, opens a
robot connection, selects live mode or sends a move. Only the wearer's explicit
**Move** posts the current proposal to that conductor.

Choose AR or VR and **Enter and Start**. In deck mode use **Start/Stop**, **Next site**,
**Mode** (deck hand/probe), **Positions** (hand) or **Capture** (probe), **Arm**, **Done**. Probe feature selection
advances after a touch; the desktop **Next probe point** also advances it. In arm
mode the same panel has **Ready**, **Move**, **Deck**, **Skip**, **Status**, **Done**.
Done first becomes **Confirm Done** for four seconds; a second deliberate selection
ends the run. Another action or tracking interruption cancels confirmation. Held
Bird/controller presses do not count twice.
Panel selection uses a **right-hand Sphere Fit Bird** cursor adapted from the
supplied Dana Gretton/Aubrey Simonson implementation. Its fitted sphere, nonlinear
range and scalar Kalman reach filter affect only the cursor. Direction and origin
follow the current hand immediately; filtering the world position previously made
the ray lag behind rotations/translations. Point through a button and curl the index
into the sphere to select: 7 mm penetration presses, below 5 mm releases, with
40 ms debounce and hysteresis. There is no Bird target dwell. Release can happen
away from the panel. **During deck collection, any Bird click anywhere stops
collection and consumes the entire action**, even if aimed at a different button.
Otherwise an off-panel press only consumes the edge, so dragging a held click
onto Move does not activate it. Reacquisition needs a fresh release. Touching
a button, a free pinch, head aiming, or a held curl does not click. **Move requires
the same deliberate button selection**; the left measurement hand never controls it.
A right controller uses its own ray with 250 ms dwell, then a fresh trigger press.
Missing/ambiguous sources, source changes, lost tracking and >250 ms hand gaps reset
intent. Unsupported/degenerate sphere fits and >8 m cursor range hide/refuse it.
These UI thresholds are not sensor uncertainty or a physical precision claim.
Actual wearer pointing/feel still needs local verification.

**Aim Bird at Start to collect deck positions; any Bird click stops.** Each
passing still pose is recorded automatically, then sampling begins for the next
position (about every two seconds at best). Move your head around while the print
stays seated. There is no operator-facing view step or per-position acceptance.
The click that starts collection cannot also stop it, and holding a click cannot
restart it. Stop before selecting the next site with Bird, then aim at Start again.
Desktop/controller buttons remain explicit; a desktop site change clears incomplete
samples and continues under the new label. Stop retains all recorded data.

**Positions** stops collection and opens the saved-position editor. Previous/Next
highlights one original 25-joint position in yellow; Target cycles the declared
sites (or placement IDs in infer mode). Relabel changes its interpretation; Exclude
removes it from the active fit. Back returns to collection controls. Both actions
save an attributed superseding context action before changing selection. Original
packets, labels, clocks, coordinates and earlier estimates remain in the archive.
A current owner/reference and exact position-selection hash are required; changed
state asks for refresh. Acknowledgement failure clears the stale display and reads
the current state, without automatically repeating the edit. There is no Undo
button; exclusion preserves evidence for deliberate later interpretation.

An edit invalidates the old fit and runs the existing worker on the revised selection.
Current positions are displayed independently of solver completion. Explicit new-run
restoration replays edits at their exact packet receipt boundaries; excluding all
positions cannot resurrect an older context. Old fits of a different interpretation
are not used as comparison baselines. A position's original row membership must stay
fixed once edited. Edits use existing action bounds (2048 actions, 2 MiB each,
16 MiB total; request 16 KiB), not a second persistence system. Existing source/run
bounds still apply. Operator labels are supplied text, not authenticated identities.

Infer mode still groups by **placement ID**, scores its latest window and requires
its existing heuristic assignment. It does not discover two nests hidden under one
placement label. Use Positions to split/reassign their placement IDs, or relabel in
declared mode. The independent [mixed-position posterior fixture](../../devtools/README.md#independent-mixed-position-fixture)
compares alternatives without that gate or any Nestbox fit; it is not silently
installed as the bounded demo's live interpretation model.

Each position contains a complete, non-overlapping stillness window of original
rows. The existing `view_id` wire field identifies that position; it is not an
operator action. No row is used in two positions. **Blue joint crosses appear as
soon as the position's exact archive receipt is acknowledged**, independently of
solver progress. These 25 arithmetic joint means stay in their original reference,
without display drift or model fitting. The selected site's receipt-backed positions
and current solve positions are shown together, deduplicated by ID; restored
positions remain orange. Stop retains the points. Reference reset clears the local
point display; it never retags them. Receipt loss never displays unacknowledged
positions as saved. This small in-memory display is bounded by the same 128-position
context limit, uses the existing receipt stream, and is not another archive or
server restart recovery mechanism.

Deck also requires an upright hand: wrist toward the floor, all four non-thumb
fingertips above it, and the wrist-to-mean-fingertip axis within **45° of native
local-floor +Y** (axis at least 30 mm). The live panel shows angle and stillness.
This coarse, explicit pose rule is not a calibrated print classifier. Each saved
row records its angle/threshold and the deck policy revision. **Arm has no upright
restriction**: its angled mount still uses one window per explicit Ready, followed
by Stop or a new Ready.

The combined page admits at most **128 new deck windows per reference context**
(previously 12); the UI stops visibly at that bound. Server exhaustion preserves
raw packets and prior selections, reports the reason, and never drops old windows
to make space. New context receipts record their admission limit; restoration of
older contexts keeps their original 12-window bound, so previously refused raw
windows are not silently admitted under the larger profile. The standalone Vantage page remains at 12. Existing byte/deadline,
restoration-selection and context limits can be reached earlier. This is bounded
collection, not unlimited recording. Repeated windows still share the existing
model's dependencies; the cadence itself makes no independence/accuracy claim.

Acceptance gives a short tone when Web Audio is available, optional controller
haptics, and a 1.2-second world-position marker near the measured wrist. The panel
stays world-anchored. Browser audio/haptics availability still needs wearer checking.
Desktop buttons perform the same actions.

**LIVE / DRY RUN** is the conductor's reported mode, prominently displayed with the
proposal explanation/xyz, command count, fit status/RMS/view count and fit error.
No poll happens from passive inspection pages: the active acquisition page sends
`client_ms=Date.now()` at about 3 Hz. Unreachable/stale state disables Move/Skip and
hides arm placement without ending XR. A successful poll is not proof of fresh
observations, arrival or physical accuracy. Estimates describe their last inputs.

Move/Skip clear admission before the request. After a successful move reply,
explicit **Ready** means the operator confirms completion/seating. Ready watches
rolling two-second windows until the **first** still one, with no wait timeout:
at least 15 distinct-position samples spanning 1.9 seconds, every joint's p90 and
latest displacement from its coordinatewise median <=4 mm. A failed stillness
window keeps waiting. The panel shows live shape and stillness values. The entire
passing window (up to 64 original rows) is uploaded once; later frames do not add
overlapping rows. Stop cancels waiting or closes the admitted pose without
deleting its rows.
Move, Skip, Deck, Done or tracking interruption clears it. A transport reply and
Ready are not measured arrival.

**Deck and arm reuse the same shape/stillness calculation.** Deck adds the
upright check and repeats fresh windows; arm remains one window per Ready. Shape is report-only
at 10 mm RMS: every saved row has `shape_status` and
`admission.shape` (RMS, maximum joint residual, worst joint, pass/threshold), plus
the window's worst RMS status. The only shape refusal is RMS >30 mm, which clears
the candidate window while Ready keeps waiting. This is Dana's provisional coarse
suggestion, **not a calibrated real-hand/print identity test**. The supplied run
contains no labelled negative-control distribution with which to choose such a
bound. The operator must check the joint crosses stay on the print; a still real
hand that resembles the template cannot be guaranteed to fail. Original measured
scatter remains in the rows; no covariance or kinematic model was retuned. Existing
standalone arm-view/dock and Vantage page policies are unchanged. A stationary
print at the wrong site can pass: this gate does not validate the selected label.

The selected site displays all current solve positions together with newly
acknowledged positions, as described above. The solve's own positions remain an
immutable snapshot of that calculation; the independent receipt-backed display
does not claim that a newer position has already entered a solve. No estimate,
including a late result, can erase a recorded position from this page's current
reference. Blue points are observed means, not fitted predictions.

Warnings appear in a separate amber world panel **above** the main controls/status
panel, rather than covering its text. Long warnings wrap, with a desktop continuation
notice when needed. Geometry and panels share a depth buffer: nearer hand points
and other geometry occlude the panel, and geometry behind it stays behind it.

The unresolved-request event must first receive its raw archive acknowledgement.
Then Move is sent once with `{proposal_id, requested_ms: Date.now()}`. No pre-poll,
stale, overlapping or already-used proposal is posted. Poll timeout is 1.5 s;
Move/Skip response timeout is 30 s. An unknown response or `send_ok=false` latches
an unresolved state; a later poll cannot clear it or replay the request. This latch survives explicit page continuation; reloading cannot erase an unknown
request. Inspect the outcome locally before a fresh run. Done ends recording/XR and records an
outstanding request's bounded outcome; **Done is not a physical stop**.

## Conductor handoff

Point `--arm-view-run` at **NEW-RUN itself**. `packets/NNNNNN.json` contains the
exact `{session,owner,seq,records}` body, with a separate matching `.receipt.json`.
Mixed packets contain deck records/events and arm rows; the latter retain
`format=labspace-arm-joints-v1`, `kind=hand`, `role=arm`, 25 full poses/radii,
original clocks, session/reference, and `admission.accepted/ready_at_ms`.
Optional `conductor_command` records the acknowledged `{id,proposal_id,requested_ms}`;
null means there was no acknowledged command from this page. It is attribution,
not arrival evidence. No observations are fabricated from a proposal or ghost.

The merged [conductor](../arm-conductor/README.md) preserves the solve's original
session/reference, covariance chart, input revision and source IDs. A wrong-frame
estimate is withheld; the current page's reference is never attached to an old fit.
Rows bind to acknowledged command IDs, which are unique across conductor restarts.
An old packet cannot become evidence for a new process's first command. The watcher
checks exact bytes, packet identity and record count against the saved receipt.
Partial or corrupt packets wait without entering the fit. Stale-context solves
cannot replace current delivery.

Its later observation / claim API migration is separate from this Thursday
raw-demo integration. Semai's
collection and one-off data adaptation remain his/Claude's work; no ingest adapter
or physical parameters were invented here.

## Display and lifetime

Both estimates use display-only quaternion SLERP and translation LERP over 1–4 s,
scaled by jump magnitude. New reference contexts never interpolate together.
Arm geometry is transformed from x-forward/y-left/z-up metres: a 0.5 m base square
at z=−0.05, 0.35 m arrow axes, and the bounded convex reach region from `A x <= b`
(up to 32 planes). No orientation restrictions apply, including a steep wedge.
Only the arm base has coordinate axes; the existing controller guides remain.
A faint proposed-hand ghost follows the same display drift. The marker at
`box_FBR + [0,0,0.4]` is labelled **arm base guess (display only)** and never enters
any measurement, fit, proposal or move.

Uncertainty uses `J=[-skew(q),I]` with the exact unsmoothed left-tangent covariance,
including rotation/translation cross terms. The panel reports the RMS of marginal
axis standard deviations across reach vertices (or arm origin if reach is absent).
This is a **conditional model prediction**, not calibrated physical accuracy or a
bound, and can be overconfident. Residual RMS is separately labelled. Smoothing
does not alter the solver, source archive, covariance, proposal or commands.

This new page permits an explicit 10-second–12-hour recording window (default
12 hours), so deck/arm switching does not require a second immersive page during
the lab day. Preparation remains 10–900 s/default 600. The shared 2 MiB packet,
64 MiB raw server archive, 64 MiB derived archive, 32 MiB serialized browser journal
and 2 MiB outstanding JSON bounds still apply; these are not heap guarantees.
Recording can reach its byte bound before the time limit. Use a new output directory
per run. Reload offers **Enter and Continue run**: explicit takeover compares the
current owner and context revision, starts a new acquisition/reference context,
and continues the packet sequence and original deadline. It cannot reclaim a
closed run. The old page loses write/stop authority. No command history is loaded
as acknowledged commands; a reloaded page's Ready rows are unpaired until a new
explicit command is acknowledged. No motion is replayed. Existing standalone
arm/Vantage/lab-transfer pages retain their original limits and reset behavior.

Tracking hidden/blurred pauses sampling, controls and world geometry, preserves
saved rows and interruption warnings/events, and keeps the deadline. An active deck
collection resumes with a fresh full window after tracking returns; left-hand loss,
source changes and frame gaps similarly discard only the partial deck window. Arm
still requires a fresh **Ready**. A reference reset stops deck collection until
explicit **Start**, so no window silently crosses a reference change. Conductor loss/stale fit never ends XR.
A reference reset now records a tracking interruption, drains the old context,
opens a fresh reference, re-anchors the panel and resumes after reference settling.
Reset during Start is handled too. Old raw packets and deck alignment/assignment
remain in the archive with their original binding. A persistent timestamped warning
appears on reset (including during Start) and after explicit reload continuation.
**Keep fresh** acknowledges it; **Restore deck** makes the explicit continuity
assumption described below. Late solver completion/failure cannot publish into a
new context.

The new `contexts/` archive permits 128 contexts, 64 KiB configuration, 2 MiB per
context snapshot and 16 MiB total context bytes; these are not heap/disk/latency
guarantees or server-process recovery. Context budget/receipt/network failure,
existing byte/deadline exhaustion and actual XR end remain terminal. This is the
Thursday shared viewer, not the completed continuous-domain application.

## Explicit restoration after reset

**Restore previous deck measurements** is available on the desktop and world panel.
It never runs automatically. It selects the latest nonempty preceding deck context's
hand windows and probe observations under an operator-asserted identity transform
between references. Original packets, IDs, clocks, coordinates and earlier estimates
stay unchanged. This implementation restores **deck only**: arm windows retain their
original command/frame binding, and no command is sent, recovered or replayed.

Each action records its source and destination contexts, exact selected derived
observations, original frame lineage, timestamp, reason and requesting page owner.
The optional operator label is recorded as supplied; it is not authenticated identity.
The server checks the current owner/context under its ingestion lock. An unresolved
Move/Skip refuses restore; the client also checks in-flight requests. Tracking quality
and residuals do not veto the operator's continuity decision. Ordinary ownership,
closed-run, malformed-request and archive bounds still apply.

The existing numerical worker solves the explicitly reinterpreted deck selection.
Its result and archive carry **restored from pre-reset frame (assumed same)** while
any selected source remains restored. The conditional covariance does not account
for this unmeasured frame-continuity assumption. A complete fresh window replaces
restored windows for its declared site (or explicit placement in infer mode); a fresh
probe touch replaces the corresponding restored feature. Fresh current inputs already
present at restore take precedence. Repeated clicks do not add copies. Repeated resets
retain original frame IDs and the preceding restore event in their lineage.

Each complete fresh window reports 25-joint RMS, maximum joint
residual and mean displacement against the **frozen last pre-reset calculated
alignment**, without refitting that baseline. Its original input revision and reference
are archived with the comparison. This may be the last completed calculation while
later old-frame rows were still being processed. Infer mode uses the previously
assigned site for that placement, never a closest-site choice for this comparison.
If no preceding fit exists, the initial restored-only calculation can supply the
baseline; if it was superseded before completion, comparison remains unavailable.
The panel and archive say so. A fresh fit is never substituted as its own comparison.
The residual includes placement, shape and tracking error; it is not pure reset motion,
independent validation or a confidence test. No manual nudge is implemented.

`contexts/` now includes selected derived deck inputs and the last calculated
alignment. `context-actions/` records explicit decisions and fresh comparisons:
at most 2,048 entries, 2 MiB per entry and 16 MiB total, in addition to the existing
context/raw/derived limits. `/context-action` accepts at most 16 KiB; its compact
receipt does not send old observations back into the browser journal. Audit writing
precedes selection. Exact retries require current ownership and an unchanged action;
an action ID reused with changed content refuses. These are ordinary research files,
not a server-restart recovery mechanism or heap/disk/latency guarantee.

Dana's December 10 clarification treats latched `Servo ID ... status: failed` text
as informational. The client retains it in the command reply and does not interpret
it as a failed command or stop. Transport/unknown-outcome handling is unchanged.

## Checks

`node --experimental-vm-modules demo/lab-view/client.test.mjs` exercises the actual
client and renderer, same-XR switching, Ready/Stop and command binding, intentional Bird/controller selection,
network/hidden/context failures, exact receipts and terminal boundaries.
`display.test.mjs` covers proper rigid interpolation, steep transforms, polyhedron
construction, display prior and covariance invariance under a distant origin.
`conductor-link.test.mjs` covers freshness/no replay and real global fetch against
an owned loopback server, plus a browser receiver check. `arm-window.test.mjs`
covers indefinite rolling wait, weak/coarse shape, interruptions and one window. Python storage and
loopback-route checks are in `test_lab_view_server.py`; they include reload/reset ownership, retained history, unresolved requests, budget
refusal and late solver publication (stubbed concurrency boundary). New restore checks
use generated synthetic deck windows and the actual numerical worker: a fresh 40 mm
shift stays about 40 mm against the frozen baseline, with original packets unchanged,
declared/inferred site handling and eventual fresh replacement of all restored inputs.
They run no conductor, kinematics or hardware. The actual client/shared renderer checks
explicit actions, persistent warning/labels, receipt failure and unresolved commands.

`python -m pytest demo/arm-conductor/test_integration.py` adds the shared archive →
simulated conductor → real generic Nestbox solve → `boundEstimate`/arm geometry
check, plus restart identity and stale-solve cases. This is synthetic software
verification; hardware, arrival and physical accuracy remain unverified.

Rolling-collection checks: `node demo/lab-view/deck-collection.test.mjs`,
`node demo/lab-view/bird.test.mjs`, and the actual client/shared renderer test cover
repeated distinct windows, upright refusal/recovery, unchanged arm orientation,
tracking pause/resume, Stop, site changes, reference changes, debounce/hysteresis
and immediate direction response. The client also checks off-panel Stop with no
left-hand tracking, consumed target actions, held-click refusal, repeated automatic
positions, receipt-delayed blue points, solver catch-up deduplication and reference
clearing. Python includes real HTTP mixed arm gate-event
plus admitted-row packets (the former 409), more than 12 windows and verified
restoration. `demo/arm-conductor/test_proposal_spread.py` imports only pure nominal
model logic, checks six distinct proposals and independence from covariance scale.


## XR continuity and current arm prediction

Ending XR (including **Exit XR**) drains the tab's original packets and any already
in-flight command reply, then leaves the run active. A successful drain reloads the
page into **Enter and Continue run**. Failed delivery keeps the tab available for
Export. Done confirmation, original recording deadline and receipt/network failure
remain terminal. A continuation opens a new reference and requires fresh Ready/Start;
commands are never replayed. An intentional deck restore retains its explicit
continuity assumption. The preparation window defaults to 12 hours for this page;
starting late does not extend the active recording duration.

A bright magenta **Expected now (last move)** ghost is bound to the latest successful
command and current estimate revision; the dim ghost is the next proposal if Move is
pressed. Neither ghost creates observations or correspondences. No current ghost is
shown during a move or after an unknown/refused latest attempt. Arm rows still bind
to the acknowledged command ID, never the next proposal. Firmware-reported XYZ, when
supplied, is a nominal prediction input under the requested RoArm profile, not proof
of arrival or a measurement at the later Ready window.
