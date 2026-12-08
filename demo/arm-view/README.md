# Arm loop view

A viewing and measurement page for Dana's basket-transfer demo. It streams a single
operator-selected **left** hand fiducial and fits nominal CAD in the browser's native
WebXR `local-floor` reference (right-handed, Y-up, metres, xyzw). It never imports,
modifies or calls armloop, opens a robot connection, or sends a move.

Run locally on windflower with the existing Python environment:

```sh
python3 demo/arm-view/server.py --output /path/to/NEW-RUN --port 18775 --seconds 300
```

Use the already selected local Quest USB HTTP route, with port 18775 forwarded by
the local operator. Open `http://localhost:18775`. A port conflict needs local
inspection; do not stop another viewer blindly. This page replaces the other
immersive capture page: only one immersive session runs at a time. Select VR or,
where supported, passthrough AR explicitly. There is no silent session-mode fallback.
The Start button enters the headset and starts the bounded recording after XR,
reference and graphics setup. Defaults: 600 seconds preparation, 300 capture
(configurable 10–900 / 10–300). A fresh run directory is required; no rejoin.

Choose **Arm / Dock** to label the role of **one left hand fiducial**. Move your real
left hand behind the print until tracking snaps onto it, then withdraw your hand
tilted so your fingers leave view. Check the current joint crosses follow the print (amber before admission, green after the latest gate passes). Stay within
reach and repeat the handoff after loss. Your real left hand re-entering view can
reclaim tracking. Handles do not identify a physical print. A moving arm hand fiducial
is legitimate, but this version records arm and dock measurements only while stationary. Motion and shape are plausibility checks, not physical identity.

## Stationary admission

After each completed command or seating, press **Ready**. This is an operator
assertion; the viewer never infers command completion from a reply or moves log.
It waits two seconds and requires at least 15 candidate samples spanning 1.9
seconds. Maximum per-joint p90 distance from the window median and the newest
sample's maximum distance must both be ≤4 mm. The newest-sample guard rejects
movement immediately even when it has not yet affected the p90 statistic.

All 25 joints must also fit the supplied rigid empirical template with RMS ≤10 mm
and every joint residual ≤28 mm, with fixed scale and no dropped joints. A shape
refusal or detected movement requires another deliberate Ready after checking the
handoff/settling. Source replacement, reference reset, callback gap or visibility
interruption also clears admission. Brief missing tracking clears the window;
accepted rows resume only after a fresh full window. The deadline is unchanged.

`hand_fiducial-policy.json` records the template, exact source hash and threshold basis.
Across 973 rows in the 11 supplied complete training clips, maximum shape RMS was
8.459 mm and maximum joint residual 25.409 mm; the shape limits round these upward.
The existing 4 mm stillness heuristic is retained: median window spreads range
1.823–9.716 mm, with some windows reaching 15–31 mm and intentionally refusing.
The two-second timeout is an interaction choice, not measured servo settling time.
These are provisional, same-data thresholds. A plausible real hand can still pass,
subtle articulation can fall below the limits, and changed tracking viewpoints can
refuse. No calibrated false-acceptance probability or motion approval is claimed.

Rejected candidate poses stay out of measurement packets. `hand_fiducial-gate` events
record reason transitions, shape/spread diagnostics and cumulative attempt counts;
`hand_fiducial-ready` records the explicit operator action. No rejected joint positions
are serialized as measurements. Accepted raw rows add `admission`, including policy
hash, Ready time and window/shape diagnostics. The exact policy is copied to each
run and its hash saved at Start. Current validated joint crosses are display aids,
including before admission. They are never measurements merely because drawn.

The panel stays in the world and follows lazily. Look at a button for 0.7 seconds, then use a
**right** pinch with the control hand open in the front volume, or the right
controller trigger. The hand fiducial never drives the UI. The existing 103 dwell latch,
front-volume/open/closed guards are reused with the right hand as control hand.
Desktop buttons provide the same deliberate actions during setup/testing.

In Arm mode, the green sphere is the fitted grip point, **(-1, -30, 0) mm in the
arm-mount CAD frame**. In Dock mode, hold the selected dock hand fiducial still, then
press **Ready**, then choose **Measure** once accepted rows fill a further two-second window. **Next dock** cycles the names entered before Start. Measurement
uses the last two seconds (at least 15 samples spanning 1.9 seconds), coordinatewise
median joints, and maximum per-joint 90th-percentile displacement ≤4 mm. Missing
tracking, source changes and gaps over 250 ms clear the window. That threshold is
an interaction/stillness heuristic, not a noise estimate or accuracy guarantee.

The dock file and three labelled spheres contain lower `(1.112, 66.073, -84.045)` mm,
upper `(1.112, 26.005, 110.821)` mm, and standoff = lower +50 mm along CAD +Y,
transformed by the dock fit. These use Dana's December 7 requested Part Studio 3
interpretation, matching the supplied armloop geometry. **Target** cycles the point
used for the line and distance label. Fits use all 20 supplied proposed name
correspondences at fixed scale, without automatic outlier removal. The arm and
solo-rig JSONs remain unchanged; no 60-degree correction is applied. Per-joint
vectors, norms and RMS accompany each fit. RMS is a fit residual, not physical
accuracy; uncertainty remains unavailable and these records do not approve motion.

A reference reset increments the generation, clears live fits/windows/trails and
waits three seconds before Ready can begin a fresh admission window. Old dock names are grey and labelled
**STALE**; their old coordinates are not drawn in the new reference. Remeasure them.
A new server/session also makes prior targets stale. To inspect their names, use
`--docks-from /path/to/OLD-RUN`; their original context is retained. This view's
reset continuation is specific to the new joint stream; the lab-transfer point
collector's terminal-reset rule is unchanged. Deadline, server replacement or
failed upload ends this capture. Done ends sampling and XR, drains
already queued data within the original server deadline, and saves final status.

Hidden/blurred visibility **pauses sampling and controls without ending the run**.
Live fits, the dock sampling window and armed pinch/gaze actions clear; partial raw
rows are preserved. The run resumes when visible; press Ready again and collect fresh admitted rows before Measure. The original deadline keeps running, including when XR callbacks
stop. Done/Exit remains available from the desktop page during a pause.
The panel and page keep `TRACKING INTERRUPTION xN` with elapsed time and
`Done = abort and restart if thorough`. World overlays are withheld while paused.
Saved targets and trails retain their original reference; visibility returning
does not prove physical frame continuity. Inspect interruption boundaries afterward,
or abort and start a fresh run for a thorough check. Actual reset handling above
is unchanged.

## Records and handoff to armloop

`session.json` supplies the collector session and limits; `arm-view.json` identifies
this format. `start.json` records reference, model hashes, names, controls and any
trail assertion. Exact model JSON bytes are copied into the run.

`packets/000000.json` etc. contain **exact submitted JSON**:

```text
{session, owner, seq, records: [...]}  // up to 100 records
```

Each has `000000.receipt.json` with `session`, `owner`, `seq`, `sha256` of those exact
UTF-8 bytes, and `records` count. Duplicate exact packets return the same receipt;
conflicting bytes refuse. The client verifies all these fields. Adapt `hands.py` to
iterate these files in sequence, select `kind == "hand"`, and read:

```text
format: "labspace-arm-joints-v1"
id, session, reference: {id, type: "local-floor", generation}
role: "arm" | "dock"                 // explicit operator association
visibility, tracking_interruption_count
admission: {accepted, policy_sha256, ready_at_ms, shape, spread90_m, latest_displacement_m, frames}
monotonic_ms, t_ms                    // t_ms = time_origin + XR callback timestamp
clocks: {time_origin_ms, callback_timestamp_ms, performance_now_ms, wallclock_ms}
source: {runtime_id, handedness, profiles, target_ray_mode}
viewer: {position_m, quaternion_xyzw, emulated_position}
joints: [{name, position_m: [x,y,z], quaternion_xyzw: [x,y,z,w],
          radius_m, emulated_position}, ...]  // all 25 original joints
fit: {s: 1, R, t, names, used, excluded, residual_m, residual_vector_m,
      rms_m, model_sha256}           // separate derived interpretation, not raw joints
```

Sample rate is at most 10 Hz; all 25 joints are sent for every admitted sample.
Missing, ambiguous, malformed, emulated, collapsed or exactly repeated whole-hand
positions are omitted, with no placeholder measurements. Quaternion and radius
readings stay with the raw sample. The browser clocks are **not TAI or calibrated
sensor acquisition time**. Never combine different session/reference/generation
values as one coordinate system. The final partial batch is flushed at stop.

`kind == "dock"` is a separate derived record, never a raw hand measurement. It is
also materialized as `dock-<name>.json` with armloop's fields `dock`, `t_end_ms`,
`rms_m`, `scale`, `pickups` (lower/upper plus standoff), `door_dir`, and `run`.
Additional fields retain its `id`, session/reference, source record IDs, model hash,
stillness, full fit and packet receipt. Explicit remeasurement replaces this handy
file; earlier exact dock records remain in packets. An old replay cannot replace a
newer saved measurement. `kind == "event"` records UI/source/reference changes and
indexed `tracking-interruption-begin` / `tracking-interruption-end` events with
visibility state, wallclock, monotonic start/end times and duration. Start records
the `warn-and-continue-v1` policy. Raw rows carry the interruption count; no missing
measurement or tracking-failure cause is invented.
`events/000000.json` records final delivery/stop status using the existing event
receipt route. Raw hand packets are also the server-side per-joint residual log.

The existing server enforces 2 MiB/body, 64 MiB received data and a ten-second final
**diagnostic-only** grace. The client retains up to 32 MiB serialized packet JSON
and at most 2 MiB outstanding JSON; these are byte budgets, not heap guarantees.
No automatic retry. Errors preserve queued/pending data for **Export fallback
journal**; check packet counts/receipts and final status before consuming a run.

## Observed move trail

Optionally add `--moves /path/to/armloop/state/moves-ONE.jsonl`. The server serves
only that selected local file, read-only, up to 2 MiB; it does not watch hardware or
execute anything. The browser reads once per second, waits for a complete newline,
and draws the most recent 300 observed `grip` values as faint points. `command`,
`reply`, `rms_m`, `frames`, `still` and `wall` remain original log fields.

Rows with `session` and `reference` must match. Existing armloop rows lack those
fields: before Start, the operator must explicitly confirm that the chosen log
uses this new headset reference. Otherwise the trail is withheld. That assertion
is recorded at Start and is cleared on reset. Do not select an old run's log and
claim it belongs to a new reference. No coordinate conversion is guessed and no
command is replayed. Trail points are reported observations, not arrival proof.

## Verification

```sh
node demo/arm-view/geometry.test.mjs
node --experimental-vm-modules demo/arm-view/client.test.mjs
python3 demo/arm-view/test_server.py
node demo/lab-transfer/view.test.mjs
```

The fit fixtures transform both real CAD point sets with known rigid transforms
and deterministic added noise; target errors must be below 1 mm. The existing
VM/headless renderer harness exercises the actual page client, recording, dock,
reset, refusal and failure paths. The Python fixture uses a temporary local HTTP
server and directories only. These checks do not establish headset usability or
installed mechanical accuracy; Claude deploys locally and checks with Dana.
