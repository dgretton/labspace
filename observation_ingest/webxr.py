"""Explicit current-reference hand samples; no inferred noise or mapped time."""

from decimal import ROUND_HALF_EVEN, Decimal

from nestbox.schema import correspondence as validation
from nestbox.schema import model_pb2 as pb

from .receipts import PACKET_BYTES, add_hand_samples, decode, digest, number, text


def observation(raw, *, origin, scope):
    if type(raw) is not bytes or not 0 < len(raw) <= PACKET_BYTES:
        raise ValueError("WebXR observation request must be 1 byte..2 MiB")
    d = decode(raw)
    if d.get("format") == "labspace-reference-axis-v1":
        from .reference_axis import observation as axis_observation

        return axis_observation(d, origin=origin, scope=scope)
    if set(d) != {"format", "origin", "scope", "profile", "sample"} or (
        d["format"] != "labspace-current-xr-v1"
        or d["origin"] != origin
        or d["scope"] != scope
    ):
        raise ValueError("Exact current application binding required")
    profile, sample = d["profile"], d["sample"]
    if set(profile) != {
        "frame",
        "group",
        "interval_ms",
        "maximum_samples",
        "maximum_seconds",
        "uncertainty",
    }:
        raise ValueError("Complete explicit collector profile required")
    for key, lo, hi in (
        ("interval_ms", 500, 60000),
        ("maximum_samples", 1, 128),
        ("maximum_seconds", 1, 3600),
    ):
        if type(profile[key]) is not int or not lo <= profile[key] <= hi:
            raise ValueError("Bounded explicit collector settings required")
    if set(sample) != {
        "id",
        "session",
        "reference",
        "generation",
        "clock",
        "source",
        "callback_timestamp_ms",
        "performance_now_ms",
        "time_origin_ms",
        "wallclock_ms",
        "joints",
    }:
        raise ValueError("Complete original WebXR sample required")
    for key in ("id", "session", "reference", "clock"):
        text(sample[key])
    if type(sample["generation"]) is not int or not 0 <= sample["generation"] < 2**32:
        raise ValueError("Original reference generation required")
    source = sample["source"]
    if (
        set(source) != {"id", "handedness", "profiles"}
        or source["handedness"] != "left"
    ):
        raise ValueError("Explicit original left-hand source required")
    text(source["id"])
    if not isinstance(source["profiles"], list) or len(source["profiles"]) > 32:
        raise ValueError("Bounded original source profiles required")
    for value in source["profiles"]:
        text(value)
    for key in (
        "callback_timestamp_ms",
        "performance_now_ms",
        "time_origin_ms",
        "wallclock_ms",
    ):
        number(sample[key])
    if min(sample["callback_timestamp_ms"], sample["performance_now_ms"]) < 0:
        raise ValueError("Nonnegative original native times required")
    native = int(
        (Decimal(str(sample["callback_timestamp_ms"])) * 1_000_000).to_integral_value(
            rounding=ROUND_HALF_EVEN
        )
    )
    if not 0 <= native < 2**63:
        raise ValueError("Native timestamp exceeds int64")
    value = pb.Observation(
        id="xr-live-" + digest([sample["session"], sample["id"]]),
        origin=origin,
        group=text(profile["group"]),
        native_frame=text(profile["frame"]),
        session=sample["session"],
        reference=sample["reference"],
        reference_generation=sample["generation"],
        clock=sample["clock"],
        native_time_ns=native,
    )
    add_hand_samples(value, sample["joints"], profile["uncertainty"])
    return validation.observation(value), value
