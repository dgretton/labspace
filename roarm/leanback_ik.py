"""RoArm-M2 inverse kinematics with the base restricted to |base| <= base_limit (default 90 deg).

Dana 2026-12-10: the arm is mounted with its base pitched forward ~30 deg, so the base must never turn
past +/-90 deg. Targets behind the base (x < 0) are reached by LEANING BACK (negative shoulder) with the
base facing the target's mirror direction, instead of the firmware's own IK, which turns the base to
atan2(y, x) (up to 180 deg) and whips the base around when a path crosses the plane behind it.

Joint conventions, link lengths and the planar solve are copied from the RoArm-M2 firmware
(RoArm-M2_config.h / RoArm-M2_module.h: simpleLinkageIkRad, RoArmM2_computePosbyJointRad, EEMode 0).
Coordinates are the firmware's: millimetres, origin on the shoulder axis, x forward, y left, z up
(along the base axis). The base-angle choice and refusal bounds are local policy. Forward targets use the firmware
planar IK convention; position reporting retains its distinct EEMode 0 FK convention.
"""

import json
import math
from pathlib import Path

DEFAULTS = {
    "l2A_mm": 236.82,
    "l2B_mm": 30.00,
    "l3A_mm": 280.15,
    "l3B_mm": 1.73,
    "base_limit_rad": math.pi / 2,
    # Lean-back limit: Dana's hand-placed easy poses reached -93 deg; the arm stops at about -90.7 deg (reported in run 2245k); Dana chose -90 deg.
    "shoulder_min_rad": math.radians(-90),
}


def load_config(path=None):
    cfg = dict(DEFAULTS)
    if path is not None:
        cfg.update(json.loads(Path(path).read_text()))
    validate_config(cfg)
    return cfg


def validate_config(cfg):
    for key in DEFAULTS:
        value = cfg[key]
        if (
            isinstance(value, bool)
            or not isinstance(value, (int, float))
            or not math.isfinite(value)
        ):
            raise ValueError(f"Nonfinite/invalid IK setting: {key}")
    if not (
        cfg["l2A_mm"] > 0
        and cfg["l3A_mm"] > 0
        and cfg["l2B_mm"] >= 0
        and cfg["l3B_mm"] >= 0
    ):
        raise ValueError("Invalid link dimensions")
    if not 0 < cfg["base_limit_rad"] <= math.pi / 2:
        raise ValueError("Base limit must be positive and at most pi/2")
    if not -math.pi <= cfg["shoulder_min_rad"] <= 0:
        raise ValueError("Invalid shoulder minimum")


def _links(cfg):
    validate_config(cfg)
    l2 = math.hypot(cfg["l2A_mm"], cfg["l2B_mm"])
    l3 = math.hypot(cfg["l3A_mm"], cfg["l3B_mm"])
    return (
        l2,
        l3,
        math.atan2(cfg["l2B_mm"], cfg["l2A_mm"]),
        math.atan2(cfg["l3B_mm"], cfg["l3A_mm"]),
    )


def inverse(x, y, z, cfg=DEFAULTS):
    """Return (base, shoulder, elbow) radians in firmware convention, or raise ValueError if unreachable.

    The base is chosen in [-limit, limit]; when atan2(y, x) is outside it, the base is turned by pi and
    the planar reach becomes negative (lean back). Exactly behind/beside singular cases follow the same rule.
    """
    if any(
        isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v)
        for v in (x, y, z)
    ):
        raise ValueError("XYZ must contain finite numbers")
    l2, l3, t2, t3 = _links(cfg)
    limit = cfg["base_limit_rad"]
    r = math.hypot(x, y)
    if r <= 1e-5:
        raise ValueError("Undefined base at the vertical axis")
    base = math.atan2(y, x)
    if base > limit:
        base -= math.pi
        r = -r
    elif base < -limit:
        base += math.pi
        r = -r
    if abs(base) > limit + 1e-9:
        raise ValueError(
            f"target needs base {math.degrees(base):.1f} deg beyond +/-{math.degrees(limit):.0f}"
        )
    # Firmware treats |z| < 1e-6 mm as zero in the forward half-space.
    # Preserve the signed-radius lean-back solve behind the base.
    planar_z = 0.0 if r > 0 and abs(z) < 1e-6 else z
    L2C = r * r + planar_z * planar_z
    LC = math.sqrt(L2C)
    if not abs(l2 - l3) + 1e-5 < LC < l2 + l3 - 1e-5:
        raise ValueError("Unreachable or singular target; not clamped")
    ca = (l2 * l2 + L2C - l3 * l3) / (2 * l2 * LC)
    cb = (l3 * l3 + L2C - l2 * l2) / (2 * LC * l3)
    if not (-1 <= ca <= 1 and -1 <= cb <= 1):
        raise ValueError(f"target out of reach (distance {LC:.0f} mm)")
    lam = math.atan2(planar_z, r)
    psi = math.acos(ca) + t2
    shoulder = math.pi / 2 - lam - psi
    # Identical to the firmware's own XYZ IK (simpleLinkageIkRad), including its t3 (0.35 deg) elbow
    # term, so a forward-half-space XYZ means exactly what it means to the stock firmware (Dana,
    # 2026-12-11). The firmware's position report (T:105, forward() below) omits t3, so a reported
    # position has a nominal ~1.73 mm offset for these stock constants, not a measured error.
    elbow = psi + math.acos(cb) - t3
    if shoulder < cfg.get("shoulder_min_rad", -math.inf):
        raise ValueError(
            f"needs shoulder {math.degrees(shoulder):.0f} deg, beyond the {math.degrees(cfg['shoulder_min_rad']):.0f} deg lean-back limit"
        )
    return base, shoulder, elbow


def forward(base, shoulder, elbow, cfg=DEFAULTS):
    """Firmware FK exactly as RoArmM2_computePosbyJointRad (EEMode 0) reports positions, millimetres."""
    l2, l3, t2, _ = _links(cfg)
    r = l2 * math.sin(shoulder + t2) + l3 * math.sin(shoulder + elbow)
    z = l2 * math.cos(shoulder + t2) + l3 * math.cos(shoulder + elbow)
    return r * math.cos(base), r * math.sin(base), z
