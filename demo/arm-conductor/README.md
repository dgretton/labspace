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
- Proposals: 5 fixed spread poses, then whichever candidate most reduces ROI uncertainty (currently the arm workspace), preferring short moves.
- Model: the nominal `arm-synthetic/example.json` kinematics plus the empirical template, until Semai's calibration replaces it.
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
multi-client clock service. ROI ranking uses a finite symmetric positive-definite
full-rank conditional covariance from STATIONARY/STOPPED output. The 25-joint ranking
approximation is not the solver's shared-error model or calibrated physical confidence.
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
