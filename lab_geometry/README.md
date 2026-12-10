# Declared lab geometry

[dock.json](resources/dock.json) is the single nominal dock resource, promoted from
the former `demo/lab-transfer` file. It retains the original CAD screenshot hashes,
bottom corners, rigid CAD/bottom transforms and lower/upper pickup configurations.
`declared_dock()` in [dock.py](dock.py) produces display primitives without importing
Nestbox, acquiring data or generating commands. Future reconciler models can consume
the declared resource explicitly; this adapter does not create observations/factors.

The placement chain is Vantage → carrier seat(track, position) → dock bottom.
Tracks increase along Vantage +X/right by 22.5 mm; positions increase toward the back
along −Z by 96 mm, matching the declared hand-site translation differences. Track
17/position 1 is anchored at **[0.640, 0.093, −0.235] m as an UNVERIFIED display
placeholder**, near the deck front centre. This is not a measured track origin or a
recovered carrier-seat calibration. Default **track 38, position 1** places the
bottom centre at **[1.1125, 0.093, −0.235] m**, on the right/front of the declared deck.
The explicit seating correction is **[0, 0, 0] m**, also an unverified placeholder.
Changing it shifts the entire dock in Vantage right/up/front axes. It is not applied
to the hand sites, observations or deck fit. Bounds are integer tracks 1–64,
positions 1–5, and finite seating corrections within ±10 m per axis.

CAD +Y points toward the wings/door in the Onshape side view. Corner 1 minus corner
2 has +85.550 mm CAD Y and −7.484 mm CAD Z: the bottom falls by 4.9996° toward +Y.
After leveling that bottom, a CAD-horizontal reference rises by 4.9996° toward the
wings. The adapter maps bottom +Y to Vantage +Z/front and bottom +Z to Vantage +Y/up,
using a proper rotation (bottom +X maps to Vantage −X; no reflection). The slope cue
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
