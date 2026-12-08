# Four divots and a plane

Checkpoint 095 adds a small local WebXR collector for Dana's December 3 c request.
Checkpoint 096 follows his correction: start with four fingertip points and derive
the centre without measured rectangle dimensions; redo with the calibrated stylus later.
The 095 page had its first physical shakedown: Dana reported a stray pinch and
shifted divot labels. That run is retained as I/O evidence, not a nest datum.
Checkpoint 097 adds deliberate pinch arming, redo, a world-space panel, Done and
streamed events. Its first physical attempt captured one front-left point, then
stopped on a reference reset. Dana reported that the capture/next-label feedback
was easy to miss. Checkpoint 100 adds labelled persistent divot markers, a progress
row and a larger next-point cue. The revised feedback still needs a wearer check;
the first 097 attempt did not verify all controls. They do not connect to either robot.

A subsequent supplied 097 run contains all four divots and twelve plane points in
one reference. Its 16 packet and 85 event bodies/receipts match the browser journal;
it ended at the deadline with no pending records or reported transport/exit failure.
This verifies that capture/delivery path for that run, not every control or physical
accuracy. The supplied centre/plane results remain coarse visual interpretations.
No source rows were relabelled or fits rerun for this review.

Dana subsequently reported frequent disarming while closing a pinch. Checkpoint
101 fixes a state-machine error: crossing the 25–40 mm hysteresis band no longer
clears arming. Gradual-pinch and actual-client fixtures pass; this fix has not had
a physical wearer check. No new calibration session is needed to establish the
software bug.

For Dana's same-session datum-to-hand fiducial and multi-site direction, checkpoint
102 adds the optional [bridge workflow](BRIDGE.md). It keeps the current reference,
freezes the chosen datum, then records explicitly selected left-hand fiducial clips
using right-hand/controller controls. It is fixture-verified only. Ordinary point
and pivot runs remain available without a bridge plan.

The first supplied 102 bridge attempt selected Plane before its first point and
retained twelve plane-labelled samples, with no divots or hand fiducial clips. Dana
reported a soft-lock and failed panel selection. Checkpoint 103 separates panel
arming from measuring-tip capture, adds bounded gaze grace, confirmed early Plane
selection and Back to divots. New fixtures pass; hardware usability of these fixes
is still pending. The failed archive is preserved without relabelling or fitting.

## December 7 collector update (129)

The supplied three-site run has 88 matching packet receipts and 40 matching event
receipts: four stylus divots, twelve plane samples and 708 hand fiducial rows in eight
completed clips (three front, three rear, two track 4). Its final state reports
88/88 acknowledged, zero pending and no transport/exit failure; it stopped on
`visible-blurred` after the clips. The archive contains raw grip points without a
loaded tip. The reported pooled tip, fitted datum and site comparisons were not
supplied as files and were not recomputed here. They remain reported results,
not independent accuracy or proof of physical identity. Original files are preserved.

The collector now prefers passthrough (`immersive-ar`) with a VR fallback. Start
records the selected `xr_mode` and any fallback reason; both require local-floor
and hand tracking. Controller grip axes and the stylus guide are green for a usable
pose, red at that source's last usable pose when its current pose is unavailable
or emulated. The panel says **TRACKING LOST**; this is an API observation, not a
physical-cause diagnosis. Reset/source replacement/ambiguity clears that display
cache. Without a loaded calibration, the rounded guide supplied in the local patch
is labelled **Reported tip guide only; capture calibration missing**. It never
creates a measured point. A compatible loaded calibration supplies the guide instead.

Hidden or blurred visibility pauses measurements and clears armed captures and
panel actions, while keeping the original run deadline. Begin/end events retain
index, state, wallclock and monotonic times, duration and reference; each subsequent
raw row carries the interruption count. The persistent world-panel warning reads
**TRACKING INTERRUPTION xN** and **Done = abort and restart if thorough**. No absent
measurement is fabricated. An active hand fiducial clip ends as interrupted, preserving
its partial rows; another clip requires an explicit action. An interrupted pivot
cannot later pass as complete: retain it and use a fresh run for a complete sweep.
A reference reset after acquisition still ends the collector. Visibility return is
not evidence that physical alignment stayed unchanged; inspect views and interruption
events in post-analysis. The interpreters retain these events in their output.
This behavior is separate from Nestbox's bump detection and from arm-view's current
visibility-stop/reset-continuation policy.

`--seconds 900` is now supported for datum plus multiple sites; the default remains
180 seconds. Byte budgets, explicit Start, no rejoin/retry and the independent
deadline timer remain. The arm viewer keeps its own 300-second maximum.

For an explicitly accepted `needs_review` WebXR tip, offline interpretation accepts:

```sh
python3 fit.py nest RUN --tip SELECTED-TIP.json --accept-needs-review-tip --output NEW-CENTRE.json
```

The same flag is available to `bridge.py` for its datum interpretation. It records
the actual selected tip's hash/revision/status and explicit override; it does not
rewrite the tip or claim a repeatability pass. Type, handedness/profile, finite
geometry and reference checks remain. This is an offline override only: page-loaded
calibrations still require `repeatability_checked`; raw grip capture remains available.

## Start on windflower locally

Use the existing labspace checkout and Python environment. Preserve its uncommitted
changes before updating. Commands below run locally under Dana/Claude control.

```sh
cd /path/to/labspace/demo/lab-transfer
python3 server.py --output /path/to/new-run --seconds 180 --port 18774
```

Output must name a new directory. The server binds loopback. The example explicitly selects **18774** with `--port`:
18773 was occupied by an old viewer on windflower during the shakedown. The CLI
default remains 18773 for compatibility; inspect local use and select a free port
explicitly, without stopping an unrelated process. The optional camera demo uses 18772. It waits up to 600 seconds for explicit Start;
only successful XR/reference/WebGL setup followed by Start begins the 180 seconds.
The limits can be configured within 10–900 preparation and 10–900 capture seconds.
Inspect the current USB transport/serial/model and reverse mappings locally first:

```sh
adb devices -l
adb -s SELECTED_QUEST2_SERIAL shell getprop ro.product.model
adb -s SELECTED_QUEST2_SERIAL reverse --list
adb -s SELECTED_QUEST2_SERIAL reverse tcp:18774 tcp:18774
```

Replace the serial with the inspected Quest 2 transport. The supplied shakedown
started on USB, then used wireless ADB and keep-awake under local control; those
historical addresses/settings are not instructions to reconnect or reapply them. If authorization is missing, resolve
that prerequisite with the wearer; do not change persistent device settings. Do not
replace an unrelated existing mapping. Open `http://localhost:18774` in the Quest
browser. Choose the source mode, then **Enter VR and start**. Use the same chosen port in the server,
ADB reverse mapping and URL. Required features are
immersive-vr, local-floor and hand-tracking; there is no reference/source fallback.
A server already claimed by a page cannot be rejoined after reload.

## What the wearer does

- **Left controller stylus:** seat the stylus at front-left, front-right, back-right,
  back-left in that order, facing the Vantage with “front” toward the door. Press
  the **right controller trigger** once at each point. The in-headset panel names
  the next point and reports capture. Hold the probe steady while triggering.
  A missing/ambiguous/emulated source produces no measurement; an unsuccessful
  request expires after 500 ms and must be made again. After the fourth divot,
  subsequent captures are `plane-1`, `plane-2`, … . Spread optional plane samples
  over accessible identified surface regions. The optional plane-first checkbox
  starts there directly.
- **Right index, coarse visual:** hold the measuring right fingertip still. Keep
  the left hand in front of you with thumb and index open. A ring fills around the
  right tip; wait for “Armed”, then pinch once. A held pinch never repeats.
  Tracking/source transitions, missing hands and long frame gaps restart arming.
  The source record retains all 25 selected right-hand joints; malformed, emulated
  and exactly repeated hand poses remain omitted. The ring is an intent cue,
  not a precision or tracking-quality indicator.
- **Left controller pivot sweep:** keep the same stylus/attachment seated in a
  fixed cone/divot. After reference settling, the right controller trigger starts
  a 45-second sweep of varied orientations while the tip stays seated. The page
  stops automatically. A missing/replaced source interrupts it. Save the journal,
  then use a fresh run for a second independent, reseated sweep with the same
  controller/attachment. No existing old sweep is replayed.

The first three seconds after Start/reset are settling time. A reference reset
before any acquisition restarts settling. After an acquired record, a reset ends
this session. Hidden sessions and capture deadlines end it too. An independent
browser timer still stops acquisition if XR frames cease. Stop exits XR and tries
to drain queued records within the original server deadline. There is no automatic
retry, resumed session or retrospective delivery after closure.

## Redo, plane completion and Done in VR

The panel stays in world space during ordinary head movement. When you move away
or turn far from it, it follows smoothly to a new anchor in front of you. It is not
attached to the headset view. A reset clears its old anchor.

Look at a panel button for 0.7 seconds. In finger mode, keep the left hand open
in front, then pinch left thumb and index once. A right controller trigger can
also select panel buttons in any point mode. It does not change the selected
measurement source: in finger mode a trigger away from a button captures nothing.
Stylus/pivot trigger capture away from the panel remains available.

Panel selection has its own arming state. It needs no measuring-right-hand pose,
right-tip dwell or fresh right-hand measurement. The left-hand control gesture
still requires one second of source continuity, the front-volume hold and clean
open/closed edges. Once gaze dwell completes, readiness survives up to 1.5 seconds
outside the exact button while gaze stays within a 4 cm margin in the panel plane.
Looking at another button, farther away, a frame gap, missing viewer, source change,
reference reset or activation clears the latch. A rejected pinch does not restart
gaze dwell. Each action still requires a new open/close cycle; a held pinch cannot
repeat. The highlight reports gaze readiness; the instruction line explains the
left-hand requirement. The right controller does not need the left control hand.

- **Redo last** removes the last point from the active selection and restores its
  label. Repeat to step back farther. The original stays in the journal with an
  explicit discard decision. Replacement gets a new point ID.
- **Plane** switches to optional plane samples. If divots remain, the first
  activation only displays **Confirm plane**. Activate that button again within
  five seconds to switch. Capturing a point or choosing another action cancels
  confirmation. After four divots, plane sampling begins automatically.
- **Back to divots** appears in plane mode while any divot is missing. It returns
  to the first missing label and retains every plane sample. Plane-first runs
  offer the same return path. Mode changes never relabel earlier observations.
- **Bridge** is a separate button when a bridge plan is loaded and all four
  divots exist. It also requires at least three plane samples before entering the
  hand fiducial phase; the four-divot state alone does not bypass that requirement.
- **Done / Stop** exits XR and finishes delivery. If tracking/control or XR exit
  fails, use the headset menu; the independent capture deadline remains in force.

The plane goal of twelve samples and XYZ extent are completion aids, not claims
of adequate coverage or accuracy. There is no automatic plane fit or acceptance.
The 2D page provides the same Plane confirmation and Back to unfinished divots,
plus Redo, Bridge and Stop. These controls do not rely on hand-pinch inference.

Each positioned divot keeps a world-positioned cross and **FL / FR / BR / BL** label
with a check mark. The panel keeps the last capture message, shows which divots
are captured, and names **NEXT** in large text. A capture or Redo briefly highlights
the panel header for 2.5 seconds; the message/progress remains after the highlight.
Check marks mean a point is in the active local selection, not that transport is
acknowledged or geometry is accurate. Raw-grip-only captures have progress but no
invented position marker. Redo removes only the active marker; the original record
and its discard decision remain. The four divots stay displayed during plane
sampling; the most recent 100 positioned plane samples have crosses, with the latest
labelled. This display bound never drops raw records. Label centres stay at the
captured world positions with a small visual offset; text faces the viewer.

A terminal reset still stops sampling and clears the old spatial view immediately;
the 2D status retains its reason. No extra capture or XR-exit delay is introduced
to display a message in an invalidated reference. Exit VR is disabled once XR has
ended and shares an in-progress end request, preventing repeated end calls. A real
exit failure remains visible and retained; an explicit retry is available.

For reference, the UI policy uses 1 s continuous source availability after
transitions, a 0.45 s right-tip dwell within 6 mm, and a 0.5 s left-wrist front-volume
hold. Relative to the viewer, that generous box is ±0.5 m sideways, −0.65 to +0.35 m
vertically, and 0.1–0.8 m forward. Pinches need 0.2 s open and 0.1 s closed, with
40/25 mm open/closed thresholds. Between those boundaries the last state and its
timer persist. Crossing 25 mm begins the closed hold, which can finish inside the
band; returning to 40 mm aborts that hold and starts a new open timer. A held pinch
must reach 40 mm before another open/close cycle. Starting inside the band never
creates an open edge. The saved policy names `hold-state-in-band-v1`; older runs
retain their original policy and records. Point-capture timing and distance limits remain unchanged.
Frame gaps over 0.25 s restart arming. Panel controls use the separate
gaze latch described above, with `panel_policy` saved at Start. These are adjustable UI heuristics,
not measured noise or physical freshness guarantees; the actual policy is saved at Start.
The normal three-second reference settling still precedes acquisition.

## Saved data and fallback export

Raw point/selection packets and browser events stream independently with exact-byte
hash receipts. The server saves `packets/`, `events/`, session/Start configuration
and stop state. Redo decisions, rejected pinches, source/reference/visibility changes,
stop/errors and final delivery counts are retained. A healthy stop reports
**Data and events saved on server**; manual journal export is then optional.
The new interpreter can use that run directory directly:

```sh
python3 fit.py nest /path/to/completed-run --output NEW-CENTRE.json
```

It checks receipt identities and requires a complete final-state record before using
server-only data. Directory provenance uses a hash of the named protocol-file hashes;
it is labelled separately from a browser journal's byte hash. It never invents or
retrospectively submits unreceived rows. New redo decisions are applied explicitly;
old observations and earlier outputs remain intact.

If the page reports a link/budget/exit failure or incomplete delivery, **Save browser
journal** as the fallback before reload. It contains queued/pending records, events,
receipts, errors and raw poses. A failed connection cannot stream data it never
received. Event failure ends acquisition; there is no automatic retry or rejoin.
Startup failure before Start can also require the fallback export.

The selected measurement deadline never renews, including during a tracking interruption. Only diagnostics have a ten-second closing
grace; it cannot renew capture or admit late measurements. Packet JSON is capped at
2 MiB, browser retained packet JSON at 32 MiB and server received JSON at 64 MiB.
Events have a 256 KiB body / 2 MiB stream budget. These are serialized-byte limits,
not heap guarantees. Budget failure retains the triggering event locally and ends
capture; further diagnostics beyond that budget are counted as suppressed in the
fallback journal. Do not claim a complete run after such a failure.

Keep the entire server directory and terminal output, plus fallback journal when
needed. If pulling a Quest download, inspect its actual filename and preserve the
headset original. Clean up only this run's process and reverse mapping.

## Tip calibration uses the same pose source as acquisition

The supplied old calibration uses OVRPlugin/Unity controller-node poses; this page
uses **WebXR grip space**, native right-handed Y-up metres, quaternion xyzw. Axis
conversion alone does not establish that the two APIs have the same origin.
Therefore the old fit is deliberately rejected as a WebXR offset. Without a tip
calibration, stylus mode still saves raw grip poses for later interpretation; it
does not show the grip origin as a measured divot.

For two newly acquired WebXR pivot journals, use existing Python with NumPy:

```sh
python3 fit.py pivot FIRST-JOURNAL.json SECOND-JOURNAL.json --output NEW-TIP.json
```

The fit solves a fixed tip offset and pivot, screens rotation conditioning and
split-half agreement, then checks the first tip offset on the independent sweep.
The default 2 mm RMS screening threshold follows the supplied fitter's convention;
it is not an assumed sensor sigma or an accuracy guarantee. Results that fail are
saved as `needs_review`, exit code 2, and cannot be used by the page. A passing
`repeatability_checked` result still has uncertainty unavailable, covariance null.
Changing the attachment/controller requires a new calibration; profile strings do
not establish physical identity. For a ball tip, the result is its centre, not the
surface contact point or cone vertex.

Start a fresh named-point run with that file on windflower:

```sh
python3 server.py --output /path/to/new-point-run --tip NEW-TIP.json
```

The exact calibration file is copied into the run and served to the page. The
page checks handedness/profile compatibility when using it. Select the actual same
controller and unchanged mount. The page also supports choosing a calibration file
already available in the headset browser.

## Interpret the four divots

Start with **Right index, coarse visual** (the page default). Capture front-left,
front-right, back-right and back-left, then save the journal. No dimension file or
stylus calibration is needed for this first interpretation:

```sh
python3 fit.py nest POINT-JOURNAL.json --output NEW-CENTRE.json
```

The origin is the mean of all four measured points. +X follows the mean of the
left-to-right front/back edges, projected into their best-fit plane. +Y points
back, orthogonal to +X; +Z = +X cross +Y. Labels determine the normal sign, not
headset world-up. Source coordinates remain native WebXR Y-up; this constructed
local datum uses its own labelled axes. Degenerate or crossed labels are refused.
The output reports measured edge lengths, diagonals, corner angles, opposite-edge
differences and planarity. These are shape diagnostics, **not an independent check
or calibrated accuracy**. All four points contribute; none is withheld in this mode.

Optional `--plane` uses at least three same-session `plane-*` samples for the
normal. It leaves the four-point centroid unchanged and reports plane residuals
and disagreement with the divot normal. Omit that flag to use only the four divots;
plane records remain in the journal. The optional plane must be from the same
reference and source mode. Its parallel relation to the nest is an assumption.

`T_quest_datum` always locates the measured-point centroid. A separate
`T_quest_nest_assumed` applies declared offsets in the constructed local axes:

```text
nest = centroid + R @ (nest_offset - [0, 0, seating_height])
```

`--seating-height-m H` subtracts H along local +Z; `--nest-offset-m X Y Z` adds the
nest relation. Both default to zero, recorded explicitly as provisional assumptions.
No default establishes measured surface height, screw depth, finger contact or
ball-centre compensation. Dana's centred-rectangle statement supports the first
coarse centre; exact rectangle dimensions are **not a prerequisite**.

Redo the four captures in a fresh run with the same named points after the new
WebXR stylus calibration is available. For raw-grip acquisitions made before that
calibration was ready, add `--tip NEW-TIP.json` only if the physical controller/mount
was unchanged. Interpretation uses original poses and names that calibration;
it does not modify observations, earlier answers or delivery receipts.

Multiple observations of a named divot require explicit selection; the utility
refuses to silently choose one. Outputs name source/target/reference/time interval,
selected features, journal/calibration/code hashes and assumptions. Finger results
remain coarse visual-only; stylus results provisional. Uncertainty is unavailable,
covariance null, and no transform is accepted for motion. This is an offline
interpretation, not a Nestbox query or an arm map.

### Optional known-coordinate check

If independently specified coordinates become useful, the original mode remains:

```sh
python3 fit.py nest POINT-JOURNAL.json DATUM.json --output NEW-NEST.json
```

Fill a copy of [datum.template.json](datum.template.json) with the actual named
seated calibrated-point coordinates, frame and revision in metres. For a ball,
these are seated ball centres, not screw tops/divot bottoms. This mode fits the
first three correspondences and withholds the fourth. It requires those coordinates
and does not accept the measured-centre plane/offset flags. It is optional, not a
blocker for fingertip acquisition or centre interpretation.

## Checks

```sh
python3 -m unittest -v test_input.py test_center.py test_points.ProtocolTests
node interaction.test.mjs
node --experimental-vm-modules client.test.mjs
```

These exercise new synthetic fixtures only. No old calibration, arm grid, live run,
fit or detector is repeated. For the next physical shakedown, inspect the server records/receipts and confirm
arming, redo, source mode, point labels, panel comfort and Done on Quest 2. Any change of headset/reference/placement starts a fresh run.
