# Arm conductor: alignment refinement loop (Claude, 2026-12-08)

Dana's back-and-forth: propose an arm pose → the wearer presses **Move** in the headset → one
move request is sent → the wearer confirms completion and presses **Ready** → admitted hand-fiducial rows arrive → Nestbox
re-solves `T_quest_armbase`. Refitting is implicit: `GET /state` always returns the latest fit.

The first admitted view now yields a best-effort fit in its own reference. Each
estimate reports a plain-language `constraint`, actual solver status, iteration,
stop reason and unknown optimization-error bound. A small view count is labelled
poorly/weakly constrained; more views still leave an uncalibrated model. The
consumer decides how to use it; no three-command admission barrier remains.

The current proposal optionally includes `predicted_grip_quest_m`, computed from
the existing angled-mount CAD grip point through the same nominal kinematic pose
as the predicted hand joints. `grip_prediction` binds the CAD hash and estimate
revision and declares uncertainty unavailable. This is a display prediction, not
an observed gripper position. No dock geometry is imported into the conductor,
and its candidate generation, ranking and command policy are unchanged.

```sh
# dry run (the arm never moves); point it at the arm-view run directory being written
python3 demo/arm-conductor/server.py --arm-view-run /path/to/arm-view-run --port 18777
# live: only with Dana present and the reviewed setup, clearances and stop procedure
python3 demo/arm-conductor/server.py --arm-view-run /path/to/arm-view-run --live
adb reverse tcp:18777 tcp:18777
```

- `GET /state?client_ms=<headset Date.now()>` returns the proposal (+ predicted hand joints once fitted), the latest estimate, commands, the reach region and the LIVE/DRY flag. Polls double as the headset clock-offset estimate.
- `POST /move {"proposal_id", "requested_ms"}` sends one attempt, never queued or replayed. Stale (> 5 s), mismatched, overlapping or pre-poll presses are ignored.
- `POST /skip {"proposal_id"}` discards a proposal and proposes another.
- Proposals: 5 fixed spread poses, then the existing nominal centroid-information score over unvisited grid locations, preferring short moves. Once every remaining grid location has been visited, the same heuristic can revisit a location. This is a software acquisition heuristic, not a motion plan or physical uncertainty guarantee.
- Model: the declared [stock-tip profile](models/dana-endpoint-stock-tip-20261210.json) with stock links and CAD-oriented mount, plus the existing empirical template. It remains uncalibrated; Semai's data may replace it.
- No session: it keeps running through restarts, missing files, a dead arm link and solver errors, in any start order. No orientation sanity checks (the arm is on a steep wedge).
- Estimates carry their own `session`/`reference` (the XR frame of their input rows). Only rows from the current frame are fitted, and a solve that is stale when it completes never replaces a newer delivery. Rows bind to commands via lab-view's `conductor_command.id` (time pairing is only a fallback for older pages); commands with an unknown send outcome are never used. Point `--arm-view-run` at the lab-view run directory.

The returned `9b5f227` branch is integrated with the [shared deck/arm page](../lab-view/README.md).
The watcher reads its actual `{session,owner,seq,records}` packet bodies and verifies
matching `.receipt.json` identity, count and SHA256 before ingest. Missing or corrupt
receipts are retried on a later scan without admitting rows. It retains at most
16,384 file fingerprints, 200,000 admitted rows and 2,000 commands; packets are at
most 2 MiB and receipts 4 KiB. These are serialized/count bounds, not heap guarantees.
Command/proposal IDs include a fresh process identity, so restart cannot reinterpret
old acknowledged packets or replay an old proposal as a new one. This is no command
persistence or recovery protocol. Explicitly unbound rows remain unpaired. Exhausted
reach proposals remain pollable with `id: null` even after a fit exists.

The minimum poll offset includes unknown one-way latency and is only a freshness
heuristic. Only the active acquisition page supplies clock samples; this is not a
multi-client clock service. The information heuristic uses a finite symmetric positive-definite full-rank
STATIONARY/STOPPED covariance only to choose between information scoring and spread.
Its scores use accumulated nominal one-centroid-per-command geometry, not fitted
covariance magnitude. This approximation is separate from the solver's shared-error
model and is not calibrated physical confidence.
No arm orientation restriction applies. A successful send is not arrival evidence.

`python -m pytest demo/arm-conductor/test_integration.py` checks real shared-viewer
storage/receipts, explicit binding, one new bounded synthetic fit through generic
Nestbox, and the actual browser `boundEstimate` plus arm geometry functions. It also
checks restart identity, stale-context publication and exhausted proposals. No live
server/driver is started by these tests. The live event-loop correction was reviewed
as source only; Dana/Claude's local verification remains pending.

`python3 test_conductor.py` runs the closed loop against `sim.py`: synthetic truth with view bias, a 3.456 s headset clock offset, stale and mismatched presses.

## December 9 bridge host and combined-view admission

The live wrapper accepts `--roarm-ssh-host`, default `roarm`, and passes it to
`RoArmBridge(ssh_host=...)`. This is a configured alias, not endpoint discovery or
motion authorization. The host wiring was verified as source only; no bridge or
robot connection was made during this change.

The [combined page](../lab-view/README.md) now saves one whole rolling still window
per Ready, preserving raw scatter and per-row shape diagnostics. Its 10 mm shape
threshold is report-only, with a provisional 30 mm coarse refusal, not identity
proof. The conductor's numerical model and admission consumer are unchanged.
Reload/reset opens a distinct reference in the same archive; existing context
selection prevents mixing the old and new frames. A reload does not restore
acknowledged command attribution or replay commands.

## Declared stock-tip model and explicit configuration

The default is now `models/dana-endpoint-stock-tip-20261210.json`. The synthetic
example remains unchanged for explicit simulation inputs. `--model-config FILE`
selects an explicit replacement through `conductor.nominal(config=...)`; unreadable,
invalid rigid transforms or a declared CAD hash mismatch refuse before workers or
the listener start. No silent fallback or live reload is performed.

Dana confirmed a stock forearm. Her best estimate for command XYZ is the midpoint
between the small stock gripper tip faces, while the firmware endpoint remains
undocumented. In the supplied revision-b STEP, the two face centres are `[1,0,0]`
and `[-3,0,0]` mm; their midpoint is `[-1,0,0]` mm. The ball centre is
`[-1,-30,0]` mm. Thus the CAD supports the estimated 30 mm forward extension.
This verifies their **CAD relationship**, not the firmware endpoint assignment or
installed physical accuracy. The profile preserves both qualifications and STEP hashes.

The proper rotation is `[[0,-1,0],[-1,0,0],[0,0,-1]]`; the translation is
`[0,-1,0]` mm. The CAD already contains the 17.5-degree hand pitch: no extra 17.5
or 72.5 degrees is applied. Physical and firmware nominal link lengths agree;
the synthetic example's arbitrary 80 mm extension is absent from this default.
Expected hand joints and the optional predicted grip use this same transform.
Original uncertainty/shared-error policy and command bounds remain unchanged.
`accepted_for_motion: false` remains a model declaration, not a control interlock
or motion authorization. No residual-fitted correction has been installed.


## Lean-back XYZ profile and easy zone

The stock-tip profile shares the reach policy of [RoArm lean-back IK](../../roarm/leanback_ik.py):
base within ±90°, shoulder at least −90°, stock link lengths and the declared stock
endpoint. XYZ remains the consumer interface; firmware joint commands stay inside
[RoArm's server](../../roarm/roarm_server.py). The 17.5° mount pitch remains in CAD.
The opt-in `--reach models/easy-zone-20261210.json` supplies Dana's three hand-placed
XYZ positions and derived zone/starting poses; it is a declared tracking workspace,
not collision clearance or hardware approval. Infeasible candidates are excluded.

Only an explicit `refused-before-dispatch` reply establishes no dispatch. Other
errors/transport loss retain unknown-outcome behavior, with no retry. The plugin
serializes complete asynchronous requests, checks finite inputs/configuration and
base/shoulder reach before serial access, and sends one T:102 command. Speed is a
nominal joint-rate mapping from requested speed; it is not Cartesian interpolation
or a checked collision-free path. The timed wait and subsequent T:105 report do not
prove arrival, stop, grasp or release. No deployment/hardware verification was done
by these integration tests.

Command history retains both requested XYZ and any finite firmware-reported XYZ.
Pairing remains by acknowledged command ID; the requested profile uses the report
at command reply for nominal expected geometry when present. This is not a
synchronized gate-time encoder observation or a new calibrated uncertainty model.
The current magenta prediction carries command ID, endpoint basis and fit revision;
next-proposal geometry is never measurement evidence. Original measured joints and
all original command/reply history remain available.

The Pi's December 11 pickup update uses the stock firmware's EEMode 0 XYZ IK
elbow term, subtracting `atan2(l3B,l3A)` (about 0.354°). The pinned
[firmware source](https://github.com/waveshareteam/roarm_m2/blob/c6ccc5bda2eb92df2f0850d3e63cc42b81557f4f/RoArm-M2_example/RoArm-M2_module.h)
uses that term in IK but omits it in position reporting. Thus ideal reported XYZ
has a nominal 1.730008 mm offset from requested XYZ with stock constants. This is
an algebraic convention difference, not a measured error or correction. Forward
half-space tests include the firmware's `abs(z)<1e-6 mm` branch. Behind the base,
our signed-radius lean-back policy and existing bounds remain. New replies/logs
identify the firmware-t3 convention; old originals are not rewritten. The
conductor's geometric model remains unchanged: reported XYZ is used when supplied,
while an absent report leaves a nominal requested-XYZ prediction. Commanded servo
angles and geometric model angles must not be combined as interchangeable data.

Dana's declared hand targets are **closed 3.2114 rad** and **open 2.7838 rad**;
the Pi accepts explicit hand targets in `[0,3.30]`. The dock declaration retains
these values and their source. Existing caller defaults are unchanged.
`type: "gripper", angle: ...` sends one T:102 using the last reported base,
shoulder and elbow alongside the new hand target. It therefore reissues arm
joints too: feedback lag or an already moving arm can produce arm movement.
Missing/nonfinite feedback or reported base/shoulder outside configured command
bounds refuses before this T:102. A random move ID pairs exact serial bytes with
after feedback or an unknown outcome; exceptions and cancellation never retry.
The reply explicitly leaves arrival, grasp and release unverified. No new
hardware action, deployment, physical stop or clearance follows from these tests.

The default serial candidates are `/dev/ttyUSB0` through `/dev/ttyUSB7`, then
`/dev/tty.usbserial-10`; explicit `--usb` still replaces that list. The −90°
shoulder limit and raised second easy pose follow Dana’s powered-stop report;
these settings do not verify clearance or arrival. Only the explicit
`refused-before-dispatch` outcome permits a known no-dispatch message. Other
failed replies remain unknown and are never automatically retried.

## December 11 diagnostic logs and elbow bracket

The server writes best-effort command JSONL beside the acquisition tree at
`RUN.parent.parent/conductor-logs/RUN.name-commands.jsonl`. Startup records the
process instance, selected model and policy. Each attempted conductor command
records its original command ID, XYZ, reply and separately named angle conventions.
`conductor_model_joints_rad` means **yaw, upper-link elevation, elbow bend**;
`pi_joints_cmd_rad` means **base, shoulder, elbow, hand** servo commands. They are
not interchangeable measurements. Ignored stale/busy requests never become commands.

The Pi server's diagnostic directory is `~/roarm-command-log`, with one daily JSONL
file. A random `move_id` joins dispatch-attempt and after/unknown records and is
included in successful replies. A dispatch record precedes the serial attempt;
it is not proof of acceptance. An exception or cancellation after that record
leaves an unknown outcome and is re-raised without retry. Before/after feedback
retains reported angles and XYZ, but does not establish arrival, a stopped arm,
or a synchronized encoder observation at a hand Ready window. Host wall clocks
are diagnostic timestamps, not a cross-device clock map. File failures do not
change command results; synchronous logging can delay them. These files are
unbounded temporary diagnostics, not a durable command/recovery protocol, and
are never read back to replay motion or automatically fit geometry. The proposed
startup `restore_commands` reader was excluded from integration: it skipped
malformed lines and duplicate conflicts, had no run/model/context binding or
history bound, and could not detect an unlogged in-flight command. A matching
filename cannot establish complete recovery history. A restart still does not
restore a live arm fit from these diagnostics; no restart is a physical-continuity
assertion or permission to repeat an unknown command.

Dana's elbow photo is consistent with a lateral bracket, but supplies no dimensional
calibration. The existing stock `l2A=236.82 mm`, `l2B=30 mm` components already give
`upper=hypot(l2A,l2B)=238.7126 mm` and `offset=atan2(l2B,l2A)=0.1260073 rad`.
In the shoulder plane the elbow is
`r=l2A*sin(s)+l2B*cos(s)`, `z=l2A*cos(s)-l2B*sin(s)`.
At shoulder zero this puts it 30 mm forward, without an added translation.
The effective-link model is equivalent when its angles are
`upper_elevation=pi/2-s-offset`, `bend=e-offset` (base yaw unchanged).
Adding another 30 mm to its prediction would double-count the bracket.
The conductor uses geometric IK from commanded/reported XYZ; its offset setting
converts the shoulder-limit check. It does not fit the physical bracket dimensions.

A later calibration may use original joint readings and hand poses to distinguish
upper-link length and bracket angle, with explicit command/reference/time bindings
and shared tracking uncertainty. XYZ produced by the same nominal FK is not an
independent link-length measurement. Without actual encoder constraints, XYZ-only
IK absorbs the offset angle. Forearm length and endpoint/mount displacement along
that same axis remain a gauge; shoulder height/base translation and joint-zero/
link-angle conventions also need explicit gauges. Retain originals and test
withheld poses/repeated conditions before adopting a physical model. No new live
parameters, noise, limits, endpoint correction or acquisition-time mapping were
installed in this review; the stock numbers remain declared and uncalibrated.

## Explicit dock sequence (December 12 review)

`POST /sequence {"on": true}` prepares proposals against the configured
`--arm-view-run`; it sends nothing. Each subsequent Move accepts one current
proposal. `{"on": false}` returns to acquisition proposals; it does not stop
physical equipment. Skip cancels the remaining sequence instead of marking a
physical step complete. Mode changes are refused while a send is in flight or
its outcome is unknown. No sequence/history is restored on process restart.

The source chain is `inverse(T_quest_arm) @ T_quest_vantage` applied to the
resource's declared Vantage-coordinate targets. Both fits must name the exact
session/reference/generation. The saved resource, dock declaration, active
context and selection actions are checked; deck estimates are chosen by input
revision, not a solver revision that may restart. The fit worker snapshots
context/action metadata with its inputs before solving. Old estimates lacking
this binding require a new solve; no historical archive is rewritten.

Proposals expose their complete source binding and provisional fit status. A
proper provisional transform can propose the next target without a nullity or
certainty gate. Updates within the same context produce a new proposal ID;
a press for the former proposal is refused. Sources are checked again after
preparation, and press age is tested after validation. Changing the acquisition
context, resource or model requires an explicit stop and fresh sequence start;
completed steps do not silently transfer across references. These bounded local
file checks are not an atomic snapshot, authentication or physical-continuity proof.

Sequence preparation requires `--sequence-start-command X Y Z`: an explicit
pre-approach **command endpoint in arm coordinates**, in metres. There is no
default dock-relative offset or automatically selected kneeling pose. A point
outside the nominal command limits refuses at startup. This declares a target;
neither that check nor the fit establishes clearance for the move to it. In the
reported q2b run, the first move to the start was large, before the small transit
increments began. The new point must be selected with the current physical setup.

The transit from that declared start to pickup offers
5, 20, 45, … mm command-space increments, at most eight increments before the
pickup target. A 60-point nominal IK sample check reports known infeasibility;
it neither clamps targets nor proves continuous clearance. The stock −90°
shoulder limit can make a lean-back-to-front straight transit infeasible. The
actual Pi move remains joint-rate interpolation, not a measured Cartesian line.
After pickup/open, close, waypoint, dropoff/hold and lift, **undefined step 6
stops the sequence**. There is no invented excursion or skip to the return leg.

The declared return-leg dwell is represented as an explicit acknowledgement
once 20 monotonic seconds have elapsed after the approach reply. It sends no
extra motion command and does not assert arrival. Production cannot reach this
return leg until the excursion is explicitly defined in future work. Gripper
angles come from the exact dock resource. Successful replies advance the software
proposal only; they do not prove arrival, grasp or release. Exceptions and
cancellation retain an unknown outcome and never retry. A newly opened browser
also respects the server's unknown latch for Move, Ready and deck restore.

Optional `--sequence-after N` prepares sequence proposals once after N successful
current-process commands. It sends nothing automatically; every command still
needs a fresh Move. Failed preparation remains visible until an explicit sequence
start or stop; it does not silently continue acquisition or retry preparation.
Stopping the sequence does not rearm the threshold. Counts and progress are not
restored from diagnostic logs. The supplied restart/resume shortcut is excluded:
those logs cannot establish physical continuity or account for an unlogged send.

Failure while opening the bridge or connecting the API is a known non-dispatch
because the move method has not been invoked. Owned bridge cleanup is attempted;
another attempt needs a fresh press. Exceptions after invoking Move, including
acknowledgement or connection-close failure, remain unknown and never retry.
No bridge or device was opened in the review tests.

Reported endpoints can be predicted and fitted even just past the shoulder
command limit. This removes that command constraint only from the observation
prediction model; the signed-radius/base branch convention and command limits
remain. These are still nominal expectations from reply-time reports, not
synchronized Ready-time encoders or proof of the physical hand position.

`--mount-correction FILE` is an explicit optional model assumption. The complete
file contains finite `mount_rotvec` and `mount_offset_m` three-vectors. Composition
is `T_tool_hand_nominal @ M`: the offset is in **hand-template coordinates**.
The original nominal tool-to-ball geometry is retained separately, so changing
the hand model does not move the ball. The supplied q3a candidate is not loaded
by default and is not a physical calibration. Its hash/composition are recorded
in the selected model and startup diagnostic. Native observations remain original.

Sequence sources are bounded to 2 MiB per file, 128 contexts, 2,048 context
actions and 1,024 estimates, with 64 MiB per archive read. HTTP action bodies are
at most 8 KiB. Repeated validation can block the owner and delay HTTP; there is
no heap, latency, power-loss or complete-history guarantee. These are local
software checks, not a hardware approval or unattended procedure.

The later supplied `--noise-override FILE` is also opt-in. It accepts a nonempty
subset of the existing five scalar noise keys and an optional text `_note`.
Unknown keys, booleans, nonfinite/negative scales, zero independent jitter,
covariance-square overflow or shared fraction outside `[0,1]` refuse before
workers/listener startup. The full resulting profile and source hash/overrides
are retained in startup diagnostics and `/state`; the browser labels an override
as uncalibrated. No file is automatically selected or reloaded.

`models/view-error-off-20261211.json` declares view translation RMS and rotation
scale of `1e-6`. This nearly removes those view-error terms while leaving the
existing shared shape and independent jitter terms. It is an experimental model
choice, not a measured Quest 3 uncertainty profile. Matching an ordinary fit on
the fitting data does not validate that choice or its covariance. The numerical
pairing/likelihood is unchanged; originals are retained. No live conductor was launched
with these settings during review and no uncertainty was inferred from residuals.

Dana's reported lateral play suggests direction/load dependence; it does not
justify a constant base-angle correction or a numeric backlash likelihood. The
report retains that observation separately from the existing refit results.
