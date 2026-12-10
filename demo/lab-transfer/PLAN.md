# Basket transfer: first lab session

December 3, 2026. Dana's goal is to pick the basket from the Vantage nest dock,
carry it to the second dock, place it, then optionally return it. Pickup and
drop-off are distinct features. This work belongs in labspace; nestbox-ng remains
the aligner/package. Laptop localization is an optional scene check, not a
dependency. The first named-point collector is now available in [CAPTURE.md](CAPTURE.md),
with a first physical I/O shakedown retained. The revised arming/redo/world-panel
controls have fixture checks and await a fresh wearer result. The optional
[same-session bridge](BRIDGE.md) now records datum plus hand fiducial views at declared
placements and exports grouped empirical observations. It has no arm controller,
joint deck/template solve or accepted hand fiducial pose.

December 5's supplied note relays Dana's priority for a demo sequence by Thursday
December 10. The [new arm-hand reference](nominal-arm-hand-20261205.json) supplies
nominal hand coordinates and a CAD grip point; it is not a tracked template or
motion acceptance. No session or visit date is implied by that target.

## First useful result

Use Quest 2 with windflower over USB in one reference session to identify the Vantage nest, the second dock
and the three hand fiducial mounting sites. Display their measured features and
the proposed basket route. Then learn the arm's local command-to-observation map
from short, supervised task movements, including the hand's orientation and the
fixed offset to the extended grip point. Do not begin with a whole-workspace scan
or reuse the old polynomial map for the new wedge placement.

Dana reports both headsets and all the mechanical pieces are in the lab. Quest 2
over USB to windflower is the proposed first route because it already worked at
the lab; Dana confirmed that selection in this chat. The host runs locally under Dana/Claude
control. No inbound access to windflower is required. A second headset is optional
later; it has its own reference and clock, not the first headset's coordinates.

## Sequence and exit criteria

1. **Declare the setup.** Label mounting sites `vantage-nest-17-front`, `dock-b`
   and `arm`, per Dana's interchangeable-print/kinematic-coupling direction.
   Record the occupying hand's known type/scale, glove, attachment and reseating;
   physical print identity can remain unknown. Select the actual carrier,
   nest and basket/dock configuration. Mounting the arm or moving a dock creates
   a fresh placement declaration. Record the headset/reference generation and
   native clock readings. No guessed identity transform joins resets.
2. **Capture points and show them.** Use the small labspace [WebXR page](CAPTURE.md) with explicit
   Start/Stop, current object/feature selection, journal export and right-hand UI.
   A right-index capture is marked coarse/visual-only. A controller stylus uses
   its explicitly selected grip pose and a particular tip calibration; it is a
   different source mode, never a silent hand/controller fallback. Reuse tested
   lifecycle/receipt ideas from the live preview; do not route 3D samples through
   its camera-specific solver. Preserve native records before deriving points. Deliberate dwell/front-volume
   arming prevents casual pinches from counting; redo appends a discard decision.
   The world-space panel provides Done and a plane-sample completion cue. Healthy
   runs stream records and events; export is a failure fallback.
3. **Locate the nest centre independently of its hand fiducial.** Following Dana's
   correction, capture four named screw-divot points with the right fingertip first.
   Use their centroid and measured edge axes, with zero seating/nest offsets explicitly
   marked as assumptions. No rectangle dimensions are needed. Report side lengths,
   diagonals and planarity as shape diagnostics; all four contribute to the centre.
   Redo with the calibrated stylus later. Optional same-session plane samples can
   supply the normal. Coarse finger points cannot qualify a mechanical target.
   Independently known-coordinate geometry and its withheld fourth-point check remain
   an optional separate mode; a whole-machine deck export is unnecessary for this step.
4. **Relate the hand fiducials.** Observe the nest hand fiducial while its physical pose is
   independently constrained. Keep raw named WebXR joints, not a fabricated CAD
   joint center. Estimate a tracked template relative to the fixture; repeat at
   independently known placements to check it. One rigid pose alone cannot
   separate an unknown nest pose from an unknown template alignment. Transfer
   the template only under a stated same-type/scale/attachment assumption and
   check each mounting/occupancy, especially a changed glove or reseating. Dana's
   reported coupling repeatability is not calibrated tracking uncertainty. Keep
   shared template errors shared. Capture the hand at one explicitly selected
   mounting site at a time. If multiple
   indistinguishable left hands appear, omit/refuse association rather than
   choose by runtime handle or average them. A stationary pose is not proof of
   tracking failure; repeated raw callbacks are not independent measurements.
   The [current solo-rig reference](nominal-solo-rig-20261203.json) has twenty CAD
   features with proposed joint names, separately from the tilted pickup frame.
   Use only explicit correspondences present in both sets and report per-joint
   residuals, missing/excluded points and reasons. Review the proposed thumb base
   first; preserve any alternative selection. The old right-human-hand pointing
   run is not a printed-left-hand fiducial calibration. No automatic template fit or
   cross-rig transform is implemented. The bridge collector can now retain the
   independently measured datum and selected hand fiducial views in the same reference,
   with separate empirical summaries per view/placement. See [BRIDGE.md](BRIDGE.md).
5. **Build an arm map during useful movements.** Keep each requested command,
   dispatch/reply times, raw reply, independently observed hand samples and the
   declared settle interval. Estimate the full hand pose at each command, including
   orientation, then apply the fixed hand-frame grip offset. A command is an input,
   not a measurement that the arm reached it. Log failed/interrupted attempts too, with their actual outcome.
   Start from locally supervised task waypoints with clearance; refine from
   those observations rather than requiring a separate exhaustive calibration.
   If no such waypoint/path can be specified yet, measurement/visualization can
   proceed without sending a command.
6. **Preview, approach, transfer.** Resolve the command candidate for the actual
   gripper/basket contact feature, not just the hand fiducial root. Show the approach,
   pickup, lift, transit, drop-off, release and retreat segments with their frame,
   placement, model revision, support domain and status. Approaches need directions
   and clearances in addition to two endpoints. Review one concrete initial move
   with Dana at the arm after its current mounting, limits, gripper convention
   and physical stop are known. Continue only within that agreed route/envelope.
   Observe the outcome before advancing to contact or the next segment. Return
   is a separately previewed reverse operation, not an assumed reversible path.

This sequence supports partial progress: points and visuals first, empty-gripper
approaches next, basket transfer last. No numerical uncertainty or clearance is
invented to advance a stage. Unknown uncertainty remains explicit; a provisional
transform alone is insufficient to justify unattended motion.

Dana's follow-up supplies four probeable screw divots in a rectangle centred on the
nest/platform, plus optional plane samples. His addendum explicitly removes rectangle
dimensions as a prerequisite: start with fingertip points and redo with the stylus.
The current page and offline centre interpretation implement that sequence. The
mounting-site labels are sufficient. Proceed with a local inverse when task data
arrives and check its result empirically; this is not an acquisition blocker.

## The arm model and what it can establish

Dana's addendum requires the forward map to predict the **full hand fiducial pose**,
not only its position or the arm base. For a command c (three command coordinates),
write that observed pose as `T_quest_hand(c) = [R(c), t(c)]`. A fixed offset
`o_hand_grip` in the physical hand frame gives:

```text
p_quest_grip(c) = t(c) + R(c) @ o_hand_grip
```

The extended grabber's offset rotates with the hand. Adding a fixed vector in Quest
coordinates would be wrong as arm orientation changes. The offset must name the
actual installed hand/gripper attachment; the CAD can propose it, or fresh data
can fit it. The [108 material review](MATERIALS.md#arm-hand-and-grip-reference-108)
now records the nominal grip point (-0.001, -0.030, 0) m in `arm_mount_cad`, with
Dana's seating confirmation relayed in the supplied file. Use it directly only
when the forward pose explicitly describes that frame. An empirical hand-template
frame H needs an established `T_H_arm_mount_cad` before transforming the grip
point. Do not substitute the WebXR wrist, solo-rig origin or a fixed Quest offset.
The CAD proposal does not calibrate the tracked joints or the installed grasp point.

To place the grip point at a target, solve the three command unknowns for
`p_quest_grip(c) - target = 0` within the observed local task region and declared
workspace. This is the small inverse Dana described, using the arm's own IK beneath
it. Start from the preceding supported command and inspect the predicted hand/tool
orientation and observed outcome. Check local inversion empirically as task data
arrives; preserve alternate branches or refuse unsupported extrapolation. No arm
map or inverse is implemented or fitted by the present point collector.

Begin with the simplest model supported by current task data, showing residuals
and unsupported directions. Do not copy the old degree-four fit or claim a
general warped-map factor already exists in nestbox-ng. Geometry alignment can
use existing point factors once the observation/noise model is specified; any
arm response model is an explicit application modeling task with its own tests.
Keep the map and physical arm-base pose distinct: a freely varying map can absorb
a rigid transform, so those two quantities are not separately identifiable
without mechanical constraints or a declared convention. A composite local map
may be enough for the first demo without claiming a measured base frame.

Three positional DOFs do not provide arbitrary grasp orientation. The linkage,
gripper and carried basket geometry must make the selected approach feasible at
the chosen positions. Direction of approach, load, backlash or gripper state may
matter; record them where known instead of assuming position is the complete
state. Timing/settling and source-clock uncertainty remain part of interpreting
command/observation pairs. Repeated samples sharing SLAM, template or tip
calibration are not made independent by more timestamps.

## Existing code: reuse and limits

- [bridge.py](../../roarm/bridge.py) and [send_coords.py](../../roarm/send_coords.py)
  provide a laptop-to-Pi route. Claude now reports a successful read-only
  `ssh roarm` check from windflower to `pi@sdna-hdb` (Tailscale 100.78.66.117,
  SSH port 2222), with the server already listening on 8659 and `/dev/ttyUSB0`
  present. This is relayed access evidence, not a current process lease or an
  execution here. Semai owns arm-side work. Opening the bridge can start a remote
  server; it is not a read-only probe. Dana says they are not ready to catch the
  arm. No device access or motion follows from this material review.
- [roarm_server.py](../../roarm/roarm_server.py) reports success after reading some
  serial text and waiting an estimated duration. That is not confirmed arrival.
  It exposes no explicit stop command in this wrapper. Define the actual stop
  procedure and inspect firmware/units before integrating movement. In particular,
  do not infer physical speed from the wait-time calculation or replay an ambiguous
  command after a timeout.
- [move_arm_to_dock.py](../move_arm_to_dock.py) contains the prior workflow, old
  19-point guesses, a legacy handedness flip, chosen covariance values and an
  unconstrained inverse minimization. Native WebXR is right-handed/Y-up; copying
  that old X flip is inappropriate without identifying the old source convention.
  The old files are preserved as references, not loaded as tonight's calibration.
- The previous grid and dock-point JSON are available in [data](../data/).
  The CAD, photos, probe-calibration sources and October arm demo have now arrived
  in the local materials package. See [MATERIALS.md](MATERIALS.md) for independent
  label corrections, units, the resolved nominal 5 mm update and remaining
  tracked-joint correspondence questions.

## Data for this first session

Use [session.template.json](session.template.json) as a **draft checklist**, not a
new service or authorization protocol. Nulls are unresolved values, never zeros.
Keep one writer per raw journal, preserve source bytes and stable record identity,
and save explicit configuration decisions alongside acquisitions. Derived point
interpretations cite source records and the calibration/model revision. A result
used for a query or action remains immutable, including its supporting record
selection and status. See [DATA.md](DATA.md) for the small file convention and
the requested critique.

Selected for measurement: Quest 2 with windflower USB, using existing environments.
The new local note selects track 17 and the frontmost site of a five-site carrier
in INSTINCT. The new photos identify PLT_CAR_L5_DWP_G, part 93522-01 G, label
SR114251. Its supplied definition has five sites at -96 mm pitch and equal height;
the numeric frontmost index, installed orientation and absolute coordinates remain
unresolved. The nominal track origin does not locate the nest or Quest reference.
Mounting sites carry the persistent labels; hand occupancy, glove and attachments
are configuration. The stylus source/fit remains pending when precision is needed.
Rectangle dimensions do not block the initial centre; seating/nest offsets remain
explicit assumptions until measured. Missing inputs for motion additionally include
current mount and the selected endpoint's current state,
tool/linkage geometry, gripper convention, both dock contact features, approach
directions, clearances, a supported workspace and stop procedure. The Vantage's
own motion is outside this transfer plan; it must be in the agreed stationary
state during RoArm operations. A whole-machine CAD model and synchronization
framework are not prerequisites for the first point-capture milestone.

The new [nominal geometry](../../lab_geometry/resources/dock.json) and
[material assessment](MATERIALS.md#december-3-late-additions-mounting-sites-and-pickup-geometry)
record the dock's bottom face and approximate lower/held ball configurations in
one CAD frame. The lower ball lies below and beyond the door-side edge; those
clearances require a physical check at each dock. The held point is not a release
pose or a complete route. Dana's reported +/-5 mm grab tolerance is not a sensor
uncertainty or collision margin. Collector datum +Y is back, while dock-bottom
+Y is toward the door: do not join those frames as identity. The seating/height
relation stays unresolved. These files are reference/configuration only; no arm
map, inverse, executor or automatic CAD-to-capture composition is implemented.
The later solo-rig material resolves the old hand file's 5 mm Z discrepancy and
supplies its own level bottom rectangle. It does not put the hand points in the
tilted pickup frame. Physical site assignment and the relation between these
designs remain explicit unknowns; neither shared filenames nor identical prints
establish that relation.
