"""One explicit reference-axis-derived up direction per recorded context/model.

The browser convention is an input source, not raw IMU, calibrated gravity, or
sensor acquisition time. Full angular uncertainty and dependencies are supplied.
The deterministic observation identity prevents independently resampling a
constant axis in this context/model, including after client/server reconstruction.
"""

from decimal import ROUND_HALF_EVEN, Decimal

import numpy as np
from nestbox.schema import correspondence as validation
from nestbox.schema import model_pb2 as pb
from nestbox.schema.validation import matrix_message

from .receipts import array, digest, number, text


def observation(d, *, origin, scope):
    if set(d) != {"format", "origin", "scope", "profile", "sample"} or (
        d["format"] != "labspace-reference-axis-v1"
        or d["origin"] != origin
        or d["scope"] != scope
    ):
        raise ValueError("Exact axis application binding required")
    profile, sample = d["profile"], d["sample"]
    if (
        set(profile) != {"format", "frame", "group", "slot", "uncertainty"}
        or profile["format"] != "labspace-reference-axis-profile-v1"
    ):
        raise ValueError("Complete explicit reference-axis profile required")
    if (
        set(sample)
        != {
            "session",
            "reference",
            "generation",
            "clock",
            "reference_type",
            "callback_timestamp_ms",
            "performance_now_ms",
            "time_origin_ms",
            "wallclock_ms",
        }
        or sample["reference_type"] != "local-floor"
    ):
        raise ValueError("Original local-floor context and browser clocks required")
    for k in ("session", "reference", "clock"):
        text(sample[k])
    if type(sample["generation"]) is not int or not 0 <= sample["generation"] < 2**32:
        raise ValueError("Original generation required")
    for k in (
        "callback_timestamp_ms",
        "performance_now_ms",
        "time_origin_ms",
        "wallclock_ms",
    ):
        number(sample[k])
    if min(sample["callback_timestamp_ms"], sample["performance_now_ms"]) < 0:
        raise ValueError("Nonnegative native display times required")
    native = int(
        (Decimal(str(sample["callback_timestamp_ms"])) * 1_000_000).to_integral_value(
            rounding=ROUND_HALF_EVEN
        )
    )
    if not 0 <= native < 2**63:
        raise ValueError("Native time exceeds int64")
    uncertainty = profile["uncertainty"]
    if (
        set(uncertainty)
        != {
            "model_id",
            "complete",
            "conditions",
            "tangent_basis",
            "covariance_rad2",
            "shared",
        }
        or uncertainty["complete"] is not True
    ):
        raise ValueError("Explicit complete angular uncertainty required")
    text(uncertainty["model_id"])
    if (
        not isinstance(uncertainty["conditions"], str)
        or not uncertainty["conditions"].strip()
        or len(uncertainty["conditions"].encode()) > 4096
    ):
        raise ValueError(
            "Explicit uncertainty and cross-context dependency conditions required"
        )
    text(profile["frame"])
    # Renaming the numerical/native frame or placement cannot resample this axis.
    context = [origin, sample["session"], sample["reference"], sample["generation"]]
    value = pb.Observation(
        id="xr-axis-" + digest([context, uncertainty["model_id"]]),
        origin=origin,
        group=text(profile["group"]),
        native_frame=profile["frame"],
        session=sample["session"],
        reference=sample["reference"],
        reference_generation=sample["generation"],
        clock=sample["clock"],
        native_time_ns=native,
    )
    slot = value.samples.add(
        slot=text(profile["slot"]),
        kind=pb.ObservationSample.UNIT_DIRECTION,
        value=[0, 1, 0],
        tangent_basis=matrix_message(array(uncertainty["tangent_basis"], (3, 2))),
        noise=pb.NoiseModel(
            covariance=matrix_message(array(uncertainty["covariance_rad2"], (2, 2)))
        ),
        provenance=pb.Provenance(
            source_ids=["reference-axis/" + digest(context)],
            model_id=uncertainty["model_id"],
            noise_model_complete=True,
            origin=pb.Provenance.CURATED,
        ),
    )
    if not isinstance(uncertainty["shared"], list) or len(uncertainty["shared"]) > 16:
        raise ValueError("Explicit bounded shared dependencies required")
    for term in uncertainty["shared"]:
        if set(term) != {"id", "covariance", "loading"}:
            raise ValueError("Exact shared dependency fields required")
        c = np.asarray(term["covariance"])
        if c.ndim != 2 or not 1 <= len(c) <= 64:
            raise ValueError("Bounded shared covariance required")
        slot.shared_noise.add(
            id=text(term["id"]),
            covariance=matrix_message(array(term["covariance"], (len(c), len(c)))),
            loading=matrix_message(array(term["loading"], (2, len(c)))),
        )
    return validation.observation(value), value
