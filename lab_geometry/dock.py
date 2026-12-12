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


def transfer_points_dock_bottom(d):
    """Named points of the declared pickup/dropoff sequence, in the dock_bottom frame (metres).

    +Y is toward the door (front) in the deck plane and +Z is up (deck-plane normal).
    Display/declaration only: nothing here is a motion command.
    """
    seq = d["transfer_sequence"]
    if seq["accepted_for_motion"] is not False:
        raise ValueError("Transfer declaration must remain display only")
    gripper = seq["gripper_rad"]
    if (
        not isinstance(gripper, dict)
        or any(
            type(gripper.get(k)) not in (int, float)
            or not math.isfinite(gripper[k])
            or not 0 <= gripper[k] <= 3.30
            for k in ("open", "closed")
        )
        or not isinstance(gripper.get("source"), str)
        or not gripper["source"].strip()
    ):
        raise ValueError("Explicit finite gripper targets and source required")
    pick = _vector(
        d["pickup_configurations"][seq["pickup_point"]]["point_dock_bottom_m"]
    )
    drop = _vector(
        d["pickup_configurations"][seq["dropoff_point"]]["point_dock_bottom_m"]
    )
    w, o = seq["waypoint"], seq["offsets_m"]
    f = w["height_fraction_pickup_to_dropoff"]
    values = [
        f,
        w["minimum_height_fraction"],
        w["forward_of_pickup_m"],
        *o.values(),
        *seq["dwell_s"].values(),
    ]
    if any(type(v) not in (int, float) or not math.isfinite(v) for v in values):
        raise ValueError("Finite transfer dimensions and dwell required")
    if (
        not 0.5 <= w["minimum_height_fraction"] <= f <= 1
        or w["forward_of_pickup_m"] <= 0
        or drop[2] <= pick[2]
        or any(v < 0 for v in o.values())
        or any(v <= 0 for v in seq["dwell_s"].values())
    ):
        raise ValueError(
            "Waypoint must be front-ward and at least the declared fraction of the rise"
        )
    waypoint = [
        pick[0],
        pick[1] + w["forward_of_pickup_m"],
        pick[2] + f * (drop[2] - pick[2]),
    ]
    up = lambda p, dz: [p[0], p[1], p[2] + dz]
    points = {
        "pickup": list(pick),
        "waypoint": waypoint,
        "dropoff": list(drop),
        "plate_lift": up(drop, o["plate_lift_up"]),
        "approach_far": [
            drop[0],
            drop[1] + o["approach_front"],
            drop[2] + o["approach_up"],
        ],
        "approach_near": up(drop, o["approach_up"]),
    }
    for p in points.values():
        _vector(p)
    steps = seq["steps"]
    if not isinstance(steps, list) or not 1 <= len(steps) <= 64:
        raise ValueError("Bounded transfer steps required")
    for n, step in enumerate(steps, 1):
        if step.get("n") != n or step.get("action") not in {
            "move",
            "grip",
            "release",
            "dwell",
            "excursion",
        }:
            raise ValueError("Invalid transfer step")
        if step["action"] == "move" and step.get("to") not in points:
            raise ValueError("Unknown transfer point")
        if step["action"] == "dwell" and step.get("seconds_key") not in seq["dwell_s"]:
            raise ValueError("Unknown transfer dwell")
    return points


def declared_dock(*, carrier_position=23, nest=4, seat_offset_m=(0, 0, 0), config=None):
    if type(carrier_position) is not int or not 1 <= carrier_position <= 64:
        raise ValueError("Dock carrier position must be an integer from 1 to 64")
    if type(nest) is not int or not 0 <= nest <= 4:
        raise ValueError("Dock nest must be an integer from 0 (rear) to 4 (front)")
    offset = _vector(seat_offset_m)
    raw = RESOURCE.read_bytes()
    d = json.loads(raw)
    grid = d["carrier_grid"]
    calibration = grid["calibration"]
    config_path = (
        Path(config)
        if config is not None
        else RESOURCE.parents[2] / "vantage/resources/vantage-20261207-conditional.json"
    )
    config_data = json.loads(config_path.read_bytes())
    wire_hash = hashlib.sha256(
        json.dumps(
            config_data["wire"], sort_keys=True, separators=(",", ":"), allow_nan=False
        ).encode()
    ).hexdigest()
    if wire_hash != calibration["wire_sha256"]:
        raise ValueError(
            "Dock calibration belongs to a different Vantage wire/frame/template"
        )
    anchor = grid["anchor_vantage_m"]
    dx = (carrier_position - grid["anchor_carrier_position"]) * grid["carrier_pitch_m"]
    dz = (nest - grid["anchor_nest"]) * grid["nest_pitch_m"]
    n = calibration["plane_normal_vantage"]
    # The supplied datum plane determines height and bottom orientation. Grid
    # spacing is defined in native deck X/Z, not in an unrelated source frame.
    seat = [anchor[0] + dx, anchor[1] - (n[0] * dx + n[2] * dz) / n[1], anchor[2] + dz]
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
    transfer = transfer_points_dock_bottom(d)
    T = [R[i] + [origin[i]] for i in range(3)] + [[0, 0, 0, 1]]
    result = {
        "format": "labspace-declared-dock-display-v2",
        "resource_sha256": hashlib.sha256(raw).hexdigest(),
        "carrier_position": carrier_position,
        "nest": nest,
        "wire_sha256": wire_hash,
        "calibration_plane": calibration,
        "seat_offset_vantage_m": offset,
        "carrier_seat_vantage_m": seat,
        "T_vantage_dock_bottom": T,
        "label": f"dock (declared, approximate; carrier {carrier_position} nest {nest})",
        "warning": "Calibration-derived plane; nominal centered seating UNVERIFIED; slope cue height illustrative; display only",
        "accepted_for_motion": False,
        "uncertainty_status": "unavailable",
        "outline_vantage_m": [point(p) for p in corners],
        "coupling_cue_vantage_m": [point(p) for p in cue],
        "wings_arrow_vantage_m": [point(p) for p in wings],
        "slope_arrow_vantage_m": [point(p) for p in rise],
        "pickup_points_vantage_m": pickups,
        "transfer_points_vantage_m": {k: point(v) for k, v in transfer.items()},
        "transfer_sequence": d["transfer_sequence"],
    }
    result["placement_sha256"] = hashlib.sha256(
        json.dumps(
            result, sort_keys=True, separators=(",", ":"), allow_nan=False
        ).encode()
    ).hexdigest()
    return result
