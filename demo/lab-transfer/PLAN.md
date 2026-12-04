# Basket transfer: first lab session

December 3, 2026. Dana's goal is to pick the basket from the Vantage nest dock,
carry it to the second dock, place it, then optionally return it. Pickup and
drop-off are distinct features. This work belongs in labspace; nestbox-ng remains
the aligner/package. Laptop localization is an optional scene check, not a
dependency. The first named-point collector is now available in [CAPTURE.md](CAPTURE.md),
with mock/loopback verification and a physical Quest check pending. It has no arm
controller or integrated sentinel/arm solve.

## First useful result

Use Quest 2 with windflower over USB in one reference session to identify the Vantage nest, the second dock
and the three physical left-hand sentinels. Display their measured features and
the proposed basket route. Then learn the arm's local command-to-observation map
from short, supervised task movements. Do not begin with a whole-workspace scan
or reuse the old polynomial map for the new wedge placement.

Dana reports both headsets and all the mechanical pieces are in the lab. Quest 2
over USB to windflower is the proposed first route because it already worked at
the lab; Dana confirmed that selection in this chat. The host runs locally under Dana/Claude
control. No inbound access to windflower is required. A second headset is optional
later; it has its own reference and clock, not the first headset's coordinates.

## Sequence and exit criteria

1. **Declare the setup.** Label the physical hands `nest`, `dock-b` and `arm`, and
   record print version/scale, glove and attachments. Select the actual carrier,
   nest and basket/dock configuration. Mounting the arm or moving a dock creates
   a fresh placement declaration. Record the headset/reference generation and
   native clock readings. No guessed identity transform joins resets.
2. **Capture points and show them.** Use the small labspace [WebXR page](CAPTURE.md) with explicit
   Start/Stop, current object/feature selection, journal export and right-hand UI.
   A right-index capture is marked coarse/visual-only. A controller stylus uses
   its explicitly selected grip pose and a particular tip calibration; it is a
   different source mode, never a silent hand/controller fallback. Reuse tested
   lifecycle/receipt ideas from the live preview; do not route 3D samples through
   its camera-specific solver. Preserve native records before deriving points.
3. **Locate one nest independently.** Probe at least three identified,
   non-collinear datum points with matching local geometry; spread them over the
   nest, and include another point for checking. Additional depth variation is
   useful where accessible. A deck layout locates the nest in the machine, but
   does not locate that machine in the headset. Coarse pointing can show a box
   while stylus calibration or exact datum geometry is pending; it cannot qualify
   a mechanical target. Whole-machine dimensions and a complete deck export are
   optional if the one nest's datum geometry is available.
4. **Relate the sentinels.** Observe the nest sentinel while its physical pose is
   independently constrained. Keep raw named WebXR joints, not a fabricated CAD
   joint center. Estimate a tracked template relative to the fixture; repeat at
   independently known placements to check it. One rigid pose alone cannot
   separate an unknown nest pose from an unknown template alignment. Transfer
   the template only under a stated same-type/scale/attachment assumption and
   check each instance, especially the glove. Keep shared template errors shared.
   Capture one explicitly selected physical left hand at a time. If multiple
   indistinguishable left hands appear, omit/refuse association rather than
   choose by runtime handle or average them. A stationary pose is not proof of
   tracking failure; repeated raw callbacks are not independent measurements.
5. **Build an arm map during useful movements.** Keep each requested command,
   dispatch/reply times, raw reply, independently observed hand samples and the
   declared settle interval. A command is an input, not a measurement that the
   arm reached it. Log failed/interrupted attempts too, with their actual outcome.
   Start from locally supervised task waypoints with clearance; refine from
   those observations rather than requiring a separate exhaustive calibration.
   If no such waypoint/path can be specified yet, measurement/visualization can
   proceed without sending a command.
6. **Preview, approach, transfer.** Resolve the command candidate for the actual
   gripper/basket contact feature, not just the sentinel root. Show the approach,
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
nest/platform, plus optional plane samples. The next page should capture those named
points. Rectangle dimensions, orientation and height relation remain explicit inputs.
The present hand labels are sufficient. Proceed with a local inverse when task data
arrives and check its result empirically; this is not an acquisition blocker.

## The arm model and what it can establish

Use a forward model from command coordinates and the selected configuration to
observed sentinel features. Smoothness does not imply invertibility: a smooth map
may fold or collapse a direction. A local inverse needs supported rank and one
identified branch; a global inverse needs more. Invert only within observed local
support and the separately declared mechanical workspace. Preserve multiple
solutions or refuse. A numerical minimizer returning a vector is not that proof.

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
  provide a laptop-to-Pi route. Their default `pi@sdna-hdb` is a historical candidate,
  not a selected endpoint. Opening the bridge can start a remote server; it is
  not a read-only connectivity probe. No bridge command was executed for this plan.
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
  label corrections, units and the unresolved hand-point discrepancy.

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
The current nest label is provisionally center/frontmost toward the door, per Dana;
its carrier/slot and coordinates remain unresolved. Missing inputs are physical
sentinel identity, nest datum geometry, and the stylus source/fit if precision is
needed. Missing inputs for motion additionally include current mount, Pi endpoint,
tool/linkage geometry, gripper convention, both dock contact features, approach
directions, clearances, a supported workspace and stop procedure. The Vantage's
own motion is outside this transfer plan; it must be in the agreed stationary
state during RoArm operations. A whole-machine CAD model and synchronization
framework are not prerequisites for the first point-capture milestone.
