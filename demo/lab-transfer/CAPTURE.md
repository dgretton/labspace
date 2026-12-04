# Four divots and a plane

Checkpoint 095 adds a small local WebXR collector for Dana's December 3 c request.
Checkpoint 096 follows his correction: start with four fingertip points and derive
the centre without measured rectangle dimensions; redo with the calibrated stylus later.
This is ready for a coordinated physical check; it has mock-browser, loopback HTTP
and synthetic geometry tests, **not a headset verification**. It does not connect
to the Pi or control either robot. Nestbox-ng and its camera solver are unchanged.

## Start on windflower locally

Use the existing labspace checkout and Python environment. Preserve its uncommitted
changes before updating. Commands below run locally under Dana/Claude control.

```sh
cd /path/to/labspace/demo/lab-transfer
python3 server.py --output /path/to/new-run --seconds 180
```

Output must name a new directory. The server binds loopback port **18773**, separate
from the optional camera demo's 18772. It waits up to 600 seconds for explicit Start;
only successful XR/reference/WebGL setup followed by Start begins the 180 seconds.
The limits can be configured within 10–900 preparation and 10–300 capture seconds.
Inspect the current USB transport/serial/model and reverse mappings locally first:

```sh
adb devices -l
adb -s SELECTED_QUEST2_SERIAL shell getprop ro.product.model
adb -s SELECTED_QUEST2_SERIAL reverse --list
adb -s SELECTED_QUEST2_SERIAL reverse tcp:18773 tcp:18773
```

Replace the serial with the inspected Quest 2. If authorization is missing, resolve
that prerequisite with the wearer; do not change persistent device settings. Do not
replace an unrelated existing mapping. Open `http://localhost:18773` in the Quest
browser. Choose the source mode, then **Enter VR and start**. Required features are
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
- **Right index, coarse visual:** point with the right index; pinch left thumb and
  index to capture it. This explicit alternate control keeps the measured finger
  extended. The source record retains all 25 selected hand joints. Malformed,
  emulated or exactly repeated hand poses are omitted. The amber crosses are
  visual markers, not uncertainty bounds. These points cannot qualify motion.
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

Return to the browser and **Save browser journal** after every attempt, successful
or failed. If automatic XR exit fails, use Exit VR or the headset menu. The journal
contains native times, reference, selected source metadata, raw poses/joints,
calibration, capture events and all queued/pending records. A received record is
stored as exact packet JSON with a SHA-256 receipt. Packet JSON is capped at 2 MiB,
browser retained packet JSON at 32 MiB and server received JSON at 64 MiB. These
are serialized-byte limits, not heap guarantees. Failures retain unsent rows in the
browser journal; deleting/reloading the page before export can lose them.

Keep the server directory, browser journal and terminal output together. For a
browser download on Quest, inspect its actual filename under Downloads and copy
that file locally without deleting the headset original. Clean up only this run's
process and its reverse mapping when finished.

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
python3 -m unittest -v test_points.py test_center.py
node --experimental-vm-modules client.test.mjs
```

These exercise new synthetic fixtures only. No old calibration, arm grid, live run,
fit or detector is repeated. Before using the collector physically, inspect the
first journal/receipts and confirm the controls, source mode, point labels and stop
behaviour on Quest 2. Any change of headset/reference/placement starts a fresh run.
