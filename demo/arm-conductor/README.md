# Arm conductor: alignment refinement loop (Claude, 2026-12-08)

Dana's back-and-forth: propose an arm pose → the wearer presses **Move** in the headset → the arm goes
there once → the wearer presses **Ready** in the arm view → admitted hand-fiducial rows arrive → Nestbox
re-solves `T_quest_armbase`. Refitting is implicit: `GET /state` always returns the latest fit.

```sh
# dry run (the arm never moves); point it at the arm-view run directory being written
python3 demo/arm-conductor/server.py --arm-view-run /path/to/arm-view-run --port 18777
# live: only with Dana present to catch the arm
python3 demo/arm-conductor/server.py --arm-view-run /path/to/arm-view-run --live
adb reverse tcp:18777 tcp:18777
```

- `GET /state?client_ms=<headset Date.now()>` returns the proposal (+ predicted hand joints once fitted), the latest estimate, commands, the reach region and the LIVE/DRY flag. Polls double as the headset clock-offset estimate.
- `POST /move {"proposal_id", "requested_ms"}` sends one attempt, never queued or replayed. Stale (> 5 s), mismatched, overlapping or pre-poll presses are ignored.
- `POST /skip {"proposal_id"}` discards a proposal and proposes another.
- Proposals: 5 fixed spread poses, then whichever candidate most reduces ROI uncertainty (currently the arm workspace), preferring short moves.
- Model: the nominal `arm-synthetic/example.json` kinematics plus the empirical template, until Semai's calibration replaces it.
- No session: it keeps running through restarts, missing files, a dead arm link and solver errors, in any start order. No orientation sanity checks (the arm is on a steep wedge).

`python3 test_conductor.py` runs the closed loop against `sim.py`: synthetic truth with view bias, a 3.456 s headset clock offset, stale and mismatched presses.
