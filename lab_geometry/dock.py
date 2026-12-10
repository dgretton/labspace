"""Explicit approximate dock placement and display primitives in Vantage axes.

No observations, solver imports, command generation or implicit measured seating.
The resource is the only geometry copy; applications choose how to consume it.
"""

import hashlib
import json
import math
from pathlib import Path

RESOURCE = Path(__file__).parent / "resources/dock.json"


def _vector(value):
    if (
        not isinstance(value, (list, tuple))
        or len(value) != 3
        or any(type(v) not in (int, float) or not math.isfinite(v) for v in value)
        or any(abs(v) > 10 for v in value)
    ):
        raise ValueError("Finite three-vector in metres, within 10 m, required")
    return list(value)


def declared_dock(*, track=38, position=1, seat_offset_m=(0, 0, 0)):
    if type(track) is not int or not 1 <= track <= 64:
        raise ValueError("Dock track must be an integer from 1 to 64")
    if type(position) is not int or not 1 <= position <= 5:
        raise ValueError("Dock position must be an integer from 1 to 5 (front to back)")
    offset = _vector(seat_offset_m)
    raw = RESOURCE.read_bytes()
    d = json.loads(raw)
    grid = d["carrier_grid"]
    anchor = grid["anchor_vantage_m"]
    seat = [
        anchor[0] + (track - grid["anchor_track"]) * grid["track_pitch_m"],
        anchor[1],
        anchor[2] - (position - grid["anchor_position"]) * grid["position_pitch_m"],
    ]
    origin = [a + b for a, b in zip(seat, offset, strict=True)]
    R = d["T_carrier_dock_bottom_rotation"]

    def point(p):
        return [origin[i] + sum(R[i][j] * p[j] for j in range(3)) for i in range(3)]

    corners = [c["point_dock_bottom_m"] for c in d["bottom_corners"]]
    height = d["coupling_slope"]["cue_height_m"]
    slope = math.tan(
        math.radians(d["coupling_slope"]["rise_toward_positive_dock_y_deg"])
    )
    # An illustrative plane outline and arrows, not a dimensional wing/mesh model.
    cue = [[p[0], p[1], height + p[1] * slope] for p in corners]
    half = d["nominal_bottom_size_m"][1] / 2
    wings = [[0, 0, height], [0, half + 0.05, height]]
    rise = [[0.045, -half, height - half * slope], [0.045, half, height + half * slope]]
    pickups = {
        k: point(v["point_dock_bottom_m"])
        for k, v in d["pickup_configurations"].items()
    }
    T = [R[i] + [origin[i]] for i in range(3)] + [[0, 0, 0, 1]]
    result = {
        "format": "labspace-declared-dock-display-v1",
        "resource_sha256": hashlib.sha256(raw).hexdigest(),
        "track": track,
        "position": position,
        "seat_offset_vantage_m": offset,
        "carrier_seat_vantage_m": seat,
        "T_vantage_dock_bottom": T,
        "label": f"dock (declared, approximate; track {track} position {position})",
        "warning": "UNVERIFIED grid anchor and seating offset; slope cue height illustrative; display only",
        "accepted_for_motion": False,
        "uncertainty_status": "unavailable",
        "outline_vantage_m": [point(p) for p in corners],
        "coupling_cue_vantage_m": [point(p) for p in cue],
        "wings_arrow_vantage_m": [point(p) for p in wings],
        "slope_arrow_vantage_m": [point(p) for p in rise],
        "pickup_points_vantage_m": pickups,
    }
    result["placement_sha256"] = hashlib.sha256(
        json.dumps(
            result, sort_keys=True, separators=(",", ":"), allow_nan=False
        ).encode()
    ).hexdigest()
    return result
