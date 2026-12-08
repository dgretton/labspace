# Same-session nest and hand fiducial bridge

Capture the four divots and plane, then seat the printed left hand on that same
nest coupling and record it from several viewpoints **without ending XR or
recentering**. This records the empirical relation Dana requested in d-note
addenda 10/11. The same session can include additional explicitly named placements.
No scene model, robot controller or deck/template joint solver runs during capture.

Checkpoint 103 fixes recovery from early Plane selection. Plane before all divots
needs a second confirmation; Back to divots restores the first missing label while
retaining plane samples. Bridge is a separate button once all four divots exist,
and still requires at least three plane samples. Panel selection uses a bounded
gaze latch independent of the measuring fingertip; a right controller can operate
panel UI in finger mode without substituting its grip as a measurement. See
[CAPTURE.md](CAPTURE.md) for the controls and their saved policy. The December 7 supplied archive now contains eight completed clips at three sites;
its source/receipt accounting and the new interruption behavior are in
[CAPTURE.md](CAPTURE.md#december-7-collector-update-129). This does not verify
every control or establish physical accuracy.

## Prepare locally on windflower

Copy [bridge-plan.template.json](bridge-plan.template.json) to a new file. Declare
the actual print/glove/coupling and seating orientation, including unknowns. The
first placement must be the nest whose divots/plane you will capture. Give every
new seating a distinct `id`; keep the mounting `site_id` separate. For several
sites, add them in the order you will visit, with short readable labels. Track and
grid index may be null while unverified; do not infer front/rear from a filename.

Use the existing environment and selected Quest 2/windflower USB route from
[CAPTURE.md](CAPTURE.md). Preserve local changes and existing runs when updating.

```sh
cd /path/to/labspace/demo/lab-transfer
python3 server.py --output /path/to/new-run --port 18774 --seconds 900 \
  --bridge-plan /path/to/declared-placements.json
```

The exact plan bytes/hash are retained in the server directory and the parsed
declaration is saved at Start. The 900-second example is the maximum
session budget, not a renewable timer. Preparation and explicit Start are unchanged.
Use finger or compatible WebXR stylus datum mode; pivot mode is a separate run.
Neither an old measured pose nor the synthetic leveled pose is loaded as this
session's datum. No physical capture starts until the wearer explicitly starts.

## In the headset

1. Capture front-left, front-right, back-right and back-left. Capture at least
   three non-collinear plane points; the existing 12-point goal is still just a cue.
   Redo remains available during this phase. The separate **Bridge** panel button appears
   alongside Plane after the four divots. Look at it, dwell, then use the existing left-pinch
   or right-controller control. The 2D Begin hand fiducial bridge button is also available.
2. Bridge freezes the selected datum point IDs. Seat the hand fiducial at the first
   declared site. Move your real left hand behind it until tracking snaps onto the
   print, then withdraw your hand tilted so your fingers leave view. Check the joint
   crosses remain on the print before starting a view. Stay within reach; repeat
   the handoff after loss. Your real left hand re-entering view can reclaim tracking.
   Explicit operator selection is essential: one left runtime handle cannot
   distinguish a printed hand from your own hand, and two left inputs are refused. No automatic physical identity
   recognition is claimed. Motion or stillness alone cannot establish physical
   identity; no new automatic motion classifier is applied.
3. The panel now says **10 s view / Next site / Done**. Look at 10 s view for
   0.7 seconds, then pinch your **right** hand using WebXR's select action, or press
   the right controller trigger. The left hand fiducial is never the UI trigger in this
   phase. Keep the hand fiducial seated and change viewing direction within reach between
   clips. Take at least two views at the first site; more viewpoints can expose
   view-dependent disagreement. The 2D Capture button also starts a clip.
4. Each clip has a fixed ten-second budget, with one second of continuous source
   settling inside it. At most ten original 25-joint rows per second are submitted;
   unchanged, malformed/emulated and ambiguous poses are omitted. Raw orientations,
   radii, named joints, viewer pose, clocks and source metadata are retained. Viewer
   absence, source replacement/ambiguity, input-source changes or a frame gap over
   0.25 seconds interrupts the clip. Partial rows and the reason remain. Start a new
   clip explicitly; no retry or automatic resume occurs.
5. Finish the current view before **Next site**. The panel names the next placement;
   physically reseat the selected hand fiducial there before starting another view.
   It never advances or starts measuring automatically. Use a separate placement
   entry for a reseating at the same site. At the last site, Next site only reports
   that the plan is complete; extra views remain possible. **Done** ends the session.

Hidden/blurred visibility now interrupts only the current clip and pauses acquisition;
the run and original deadline remain. After return, start a new view explicitly.
The warning and timed interruption events remain for post-analysis; visibility
return does not prove reference continuity. A reference reset after any datum
acquisition ends the entire session. No datum
or hand fiducial observations are joined across it. Session deadlines, exact-byte
receipts, byte budgets and fallback export remain as in CAPTURE.md. A clip timer
cannot extend capture. A dead XR callback is still bounded by the independent
session timer. Diagnostic clip begin/end and placement records stream with the
events. Healthy server directories suffice; retain the browser journal on failure.

The amber crosses in this phase show current reported joint positions, not a fitted
template, verified physical visibility or deck alignment. The point phase's datum
selection cannot be edited after Bridge; an incorrect datum requires a fresh run.

## Inspect the empirical bridge offline

List retained clips, including interrupted ones:

```sh
python3 bridge.py /path/to/completed-run
```

Explicitly select complete viewpoint clips (at least two at the independently
measured first placement). With existing NumPy available:

```sh
python3 bridge.py /path/to/completed-run --clip FIRST-ID --clip SECOND-ID \
  --output NEW-BRIDGE.json
```

A preserved browser journal is also accepted, including locally retained records;
that does not assert hub delivery. Add `--tip NEW-TIP.json` for compatible raw-grip
datum interpretation only if the physical controller/attachment stayed unchanged.
An explicitly accepted `needs_review` tip additionally requires
`--accept-needs-review-tip`; its original status and the actual override are recorded
in the nested datum result. Output is create-only. The interpreter checks explicit bridge/clip declarations,
source/reference/time boundaries, counts, raw event consistency and available
receipts. Incomplete/corrupt server directories and selected interrupted clips are
refused. It derives the datum from **this journal's** four divots and plane samples,
then expresses each selected joint/viewer observation in that datum frame.

Each placement/view stays separate, with source record IDs, time interval, original
source context, joint names, positions and descriptive mean/range/RMS about its own
mean. These summaries are not calibrated covariance, independent samples or an
automatically accepted hand template. They preserve disagreement for review; no
across-view, across-site or flipped-orientation average is emitted. Raw joint
orientations/radii remain in the cited original records. No claimed 2–3 cm sensor
noise is assigned from Claude's estimate. Datum, tip, SLAM, glove and template
errors remain shared. Uncertainty is unavailable; motion acceptance remains false.

## Relative grid geometry and the next solve

[nominal-carrier-grid-20261204.json](nominal-carrier-grid-20261204.json) records the
inspected carrier label and supplied XML. Grid coordinates are
`(0, 187 - 96*i, 35.9099998474)` mm, `i=0..4`, with identity grid rotation in the
definition. With verified common axes and unchanged seating orientation, relative
displacements are `[22.5*delta_track, -96*delta_index, 0]` mm. The 384 mm span of
one carrier complements measurements across tracks. This is nominal geometry;
the exported coordinates do not locate the deck in Quest.

The definition explicitly permits both 0 and approximately pi radians about local
Z when aligning labware to a site. Actual printed-dock seating may constrain that
choice, but the supplied photos do not establish it at every planned placement.
Frontmost grid index, physical axis signs and carrier-to-deck orientation remain
unverified. A site translation alone cannot move the expected joint template
correctly if the installed orientation flips. Retain alternate hypotheses or
refuse composition until the physical selection is known; do not average them.

The proposed later model is `joint_quest(s,v,j) = T_quest_deck * T_deck_site(s) *
template_site(j)` with explicit seating/glove and view effects. A freely learned
template translation trades off against deck origin; the independently captured
datum supplies an anchor rather than letting both drift arbitrarily. Translation
baselines along only one line leave rotation about that line unresolved unless
other evidence constrains it. Non-collinear site displacements add orientation
information. Reserve additional placements/reseatings as checks rather than calling
every fitted seating independent validation. Shared grid/template errors and
unverified same-type transfer remain explicit. Joint deck fitting and hand fiducial-only
localization await fresh bridge data and reviewed associations; no tight priors,
arm inverse or control executor is introduced here.
