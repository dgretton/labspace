# Declared lab geometry

[dock.json](resources/dock.json) is the single nominal dock resource, promoted from
the former `demo/lab-transfer` file. It retains the original CAD screenshot hashes,
bottom corners, rigid CAD/bottom transforms and lower/upper pickup configurations.
`declared_dock()` in [dock.py](dock.py) produces display primitives without importing
Nestbox, acquiring data or generating commands. Future reconciler models can consume
the declared resource explicitly; this adapter does not create observations/factors.

The placement chain is Vantage → carrier position/nest → dock bottom. Default:
**carrier position 23, nest 4**. Carrier positions 1–64 increase right (+X) by
22.5 mm; nests **0 rear … 4 front/door** increase +Z by 96 mm. These X/Z differences
match the existing 17-front, 17-rear and 4-second-from-front hand sites.

The anchor for carrier 17 / nest 4 is **[0.4800649143, 0.1831726010,
−0.1978490197] m**. It uses the four screw-divot centroid in X/Z, projected vertically
onto the **12-point stylus calibration plane** from the supplied Dec 7 three-site
fiducial run. The original source points are transferred through the inverse of
that run's retained 130 `T_quest_vantage` hand alignment. The source context matches;
the wire geometry/template matches after the documented `sentinel`→`hand_fiducial`
name change. No source coordinate is silently retagged and no alignment is rerun.

The plane normal in Vantage is **[0.004724116, 0.999637225, −0.026516065]**.
For `dx=(carrier−17)*.0225` and `dz=(nest−4)*.096`, the base center is
`anchor + [dx, −(nx*dx+nz*dz)/ny, dz]`. The entire bottom lies on that plane;
its door direction is +Z projected into the plane, with a proper orthonormal rotation.
Default carrier23/nest4 center is approximately **[0.615065, 0.182535, −0.197849] m**.
The optional seating correction shifts the entire dock in Vantage right/up/front,
within ±10 m per axis, without changing observations or the deck fit.

This is a calibration-derived **display model**, not new physical verification.
Same plate-footprint centered seating is declared by Dana; the exact seat center,
transferred plane and actual dock seating retain uncertainty. The 0.461 mm plane
scatter omits shared tip/SLAM/template/alignment errors; the original accepted
`needs_review` tip remains explicit. Original point IDs/coordinates, source run and
reference, saved transform, hashes and construction are retained in `carrier_grid`.
A mismatched wire/frame/template refuses placement before output creation. Nothing
reads historical calibration archives at runtime; the resource contains the derived
geometry and provenance. `dock-display.json` also retains this binding.

CAD +Y points toward the wings/door in the Onshape side view. Corner 1 minus corner
2 has +85.550 mm CAD Y and −7.484 mm CAD Z: the bottom falls by 4.9996° toward +Y.
After leveling that bottom, a CAD-horizontal reference rises by 4.9996° toward the
wings. The adapter maps bottom +Y toward Vantage +Z/front in the measured plane and bottom
+Z to its upward normal, using a proper rotation (bottom +X points approximately
Vantage −X; no reflection). The slope cue
therefore rises toward the door. The screenshots do **not** dimension the exact
coupling plane height/orientation; its **35 mm cue height is illustrative**. The
resource and viewer preserve this distinction. No dimensional wing mesh is invented.

The lower pickup lies about 17.6 mm below the declared bottom plane; this is the
original supplied assembly geometry, not clipped to the deck or a motion waypoint.
The upper pickup is about 173.1 mm above it. Original pickup and seating uncertainty
remain unavailable. `accepted_for_motion` remains false. Source hashes identify local
design materials; they do not establish physical calibration or current setup.

The [combined viewer](../demo/lab-view/README.md) exposes startup placement flags,
saves `dock-display.json` with exact resource/placement hashes, and draws these
primitives under the same displayed deck transform. There is no compatibility copy,
separate storage service, solver dependency or dock-targeted proposal path.

## Declared pickup/dropoff sequence (Dana, 2026-12-11)

`transfer_sequence` in [dock.json](resources/dock.json) declares the ball/plate sequence in the
`dock_bottom` frame (+Y front/door in the deck plane, +Z up). **Pickup** = the lower configuration
(bottom point); **dropoff** = the upper configuration (top point). Named points
(`transfer_points_dock_bottom()`):

- **waypoint**: same X as pickup, `forward_of_pickup_m` (15 mm, set by Dana after eyeballing) front-ward of the pickup, and
  `height_fraction_pickup_to_dropoff` (0.6, confirmed by Dana) of the pickup→dropoff rise (must be ≥ 0.5). It is intended to keep the
  ball clear of the plate edge. These values are Dana-confirmed declarations, not verified clearance.
- **plate_lift** = **approach_near**: 20 mm above dropoff. **approach_far**: 80 mm front and 20 mm above
  dropoff, giving a straight-line approach.

Steps: move pickup (gripper open) → grip → waypoint → dropoff → plate_lift (pick up plate) →
excursion (TBD, return) → approach_far → approach_near → dwell 20 s (intended settling time, not an observed stop) →
dropoff (hold) → waypoint → release (the ball falls back to the pickup by itself).

The combined viewer draws the waypoint and approach points (light-blue crosses) and the ball path
through the declared moves, with a gap at the undefined excursion and a 20 s dwell label. No straight route is invented across that gap. Like the rest of this resource, the sequence is **display and declaration
only**: `accepted_for_motion` is false, nothing generates arm commands from it, and neither seating accuracy nor collision clearance has been established.
