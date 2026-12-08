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

Open `http://localhost:18778` on the headset using the operator's selected USB
HTTP routing. The conductor is separately operated at `http://localhost:18777`.
The operator supplies its HTTP routing too. This server never starts it, opens a
robot connection, selects live mode or sends a move. Only the wearer's explicit
**Move** posts the current proposal to that conductor.

Choose AR or VR and **Enter and Start**. In deck mode use **New view**, **Next site**,
**Mode** (deck hand/probe), **Capture**, **Arm**, **Done**. Probe feature selection
advances after a touch; the desktop **Next probe point** also advances it. In arm
mode the same panel has **Ready**, **Move**, **Deck**, **Skip**, **Status**, **Done**.
The right hand pinch or right controller trigger operates the panel; the left hand
is measured. Desktop buttons perform the same actions.

**LIVE / DRY RUN** is the conductor's reported mode, prominently displayed with the
proposal explanation/xyz, command count, fit status/RMS/view count and fit error.
No poll happens from passive inspection pages: the active acquisition page sends
`client_ms=Date.now()` at about 3 Hz. Unreachable/stale state disables Move/Skip and
hides arm placement without ending XR. A successful poll is not proof of fresh
observations, arrival or physical accuracy. Estimates describe their last inputs.

Move/Skip clear admission before the request. After a successful move reply,
explicit **Ready** means the operator confirms completion/seating; the unchanged
2-second timeout, 15 samples spanning 1.9 seconds, 4 mm stillness and full empirical
shape gates still apply. A transport reply and Ready are not measured arrival.
Missing joints clear the window; movement, shape/source changes and interruptions
require a fresh Ready. Refusals are diagnostic events, not measurements.

Move is sent once with `{proposal_id, requested_ms: Date.now()}`. No pre-poll,
stale, overlapping or already-used proposal is posted. Poll timeout is 1.5 s;
Move/Skip response timeout is 30 s. An unknown response or `send_ok=false` latches
an unresolved state; a later poll cannot clear it or replay the request. Inspect
the outcome locally before a fresh run. Done ends recording/XR and records an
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
per run; no rejoin, automatic retry or deadline renewal. Existing arm/Vantage/
lab-transfer pages retain their original limits and reset behavior.

Tracking hidden/blurred pauses sampling, controls and world geometry, preserves
rows and interruption warnings/events, and keeps the deadline. Resume needs
**New view** for deck or **Ready** for arm. Conductor loss/stale fit never ends XR.
An actual reference reset still ends this bounded combined recording, as do raw
receipt/network failure, byte/deadline exhaustion and actual XR end. This is the
Thursday shared viewer, not the completed continuous-domain application.

## Checks

`node --experimental-vm-modules demo/lab-view/client.test.mjs` exercises the actual
client and renderer, same-XR switching, Ready/command binding, right-trigger Move,
network/hidden/context failures, exact receipts and terminal boundaries.
`display.test.mjs` covers proper rigid interpolation, steep transforms, polyhedron
construction, display prior and covariance invariance under a distant origin.
`conductor-link.test.mjs` covers freshness and no queue/replay. Python storage and
loopback-route checks are in `test_lab_view_server.py`; they run no conductor,
kinematics, numerical solve or hardware.

`python -m pytest demo/arm-conductor/test_integration.py` adds the shared archive →
simulated conductor → real generic Nestbox solve → `boundEstimate`/arm geometry
check, plus restart identity and stale-solve cases. This is synthetic software
verification; hardware, arrival and physical accuracy remain unverified.
