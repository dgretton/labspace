"""Read exact saved acquisitions; preserve native charts and explicit uncertainty."""

import hashlib
import json
from decimal import ROUND_HALF_EVEN, Decimal
from pathlib import Path

import numpy as np
from nestbox.schema import correspondence as validation
from nestbox.schema import model_pb2 as pb
from nestbox.schema.validation import matrix_message

PACKET_BYTES = 2 * 1024 * 1024
RECEIPT_BYTES = 4096
JOINTS = ("wrist",) + tuple(
    f"{finger}-{part}"
    for finger in (
        "thumb",
        "index-finger",
        "middle-finger",
        "ring-finger",
        "pinky-finger",
    )
    for part in (
        ("metacarpal", "phalanx-proximal", "phalanx-distal", "tip")
        if finger == "thumb"
        else (
            "metacarpal",
            "phalanx-proximal",
            "phalanx-intermediate",
            "phalanx-distal",
            "tip",
        )
    )
)


def canonical(value):
    return json.dumps(
        value, sort_keys=True, separators=(",", ":"), allow_nan=False
    ).encode()


def digest(value):
    return hashlib.sha256(canonical(value)).hexdigest()


def decode(raw):
    def pairs(items):
        result = {}
        for k, v in items:
            if k in result:
                raise ValueError("Duplicate JSON key")
            result[k] = v
        return result

    def invalid(value):
        raise ValueError(f"Non-finite JSON: {value}")

    return json.loads(raw, object_pairs_hook=pairs, parse_constant=invalid)


def bounded_read(path, limit):
    with Path(path).open("rb") as stream:
        raw = stream.read(limit + 1)
    if len(raw) > limit:
        raise ValueError("Receipt/packet exceeds byte limit")
    return raw


def text(value):
    if not isinstance(value, str) or not value or len(value.encode()) > 1024:
        raise ValueError("Bounded nonempty identity required")
    return value


def number(value):
    if type(value) not in (float, int) or not np.isfinite(value):
        raise ValueError("Finite numeric value required")
    return value


def array(value, shape):
    a = np.asarray(value)
    if a.dtype.kind not in "fiu" or a.shape != shape or not np.isfinite(a).all():
        raise ValueError("Finite matching numeric array required")
    return a.astype(float)


def read_packet(path, receipt_path, *, session, owner):
    """Receipt equality verifies stored bytes, not physical identity or authentication."""
    raw = bounded_read(path, PACKET_BYTES)
    ack_raw = bounded_read(receipt_path, RECEIPT_BYTES)
    return decode_packet(raw, ack_raw, session=session, owner=owner)


def decode_packet(raw, ack_raw, *, session, owner):
    """The same exact receipt check for local files and explicit collector bytes."""
    text(session)
    text(owner)
    if (
        type(raw) is not bytes
        or type(ack_raw) is not bytes
        or not 0 < len(raw) <= PACKET_BYTES
        or not 0 < len(ack_raw) <= RECEIPT_BYTES
    ):
        raise ValueError("Bounded original packet and receipt bytes required")
    packet, ack = decode(raw), decode(ack_raw)
    if not isinstance(packet, dict) or not isinstance(ack, dict):
        raise TypeError("Packet and receipt objects required")
    seq = packet.get("seq")
    if (
        type(seq) is not int
        or seq < 0
        or packet.get("session") != session
        or packet.get("owner") != owner
        or set(ack) != {"session", "owner", "seq", "sha256", "records"}
        or type(ack["seq"]) is not int
        or type(ack["records"]) is not int
        or any(ack[k] != packet[k] for k in ("session", "owner", "seq"))
        or ack["sha256"] != hashlib.sha256(raw).hexdigest()
    ):
        raise ValueError("Packet/receipt identity or hash mismatch")
    rows = packet.get("records")
    if (
        not isinstance(rows, list)
        or not 1 <= len(rows) <= 100
        or len(rows) != ack["records"]
        or any(not isinstance(r, dict) for r in rows)
    ):
        raise ValueError("Packet record count mismatch")
    # Actual collector packets also contain events without measurement IDs.
    # Preserve them in the raw audit; they can never be selected as observations.
    ids = [text(r["id"]) for r in rows if "id" in r]
    if any("id" not in r and r.get("kind") != "event" for r in rows):
        raise ValueError("Measurement row identity required")
    if len(set(ids)) != len(ids):
        raise ValueError("Duplicate packet row identity")
    return raw, ack_raw, packet


def observation(row, uncertainty, *, origin, scope):
    """One raw 25-point row. No averaging, feature/site binding or guessed noise."""
    if (
        row.get("format") != "labspace-vantage-acquisition-v1"
        or row.get("kind") != "hand"
        or row.get("mode") != "hand_fiducial"
        or row.get("role") == "arm"
        or row.get("visibility") != "visible"
    ):
        raise ValueError("Usable Vantage hand acquisition required")
    session, row_id = text(row["session"]), text(row["id"])
    ref, source = row["reference"], row["source"]
    if (
        set(ref) != {"id", "type", "generation"}
        or ref["type"] != "local-floor"
        or type(ref["generation"]) is not int
        or ref["generation"] < 0
        or source["handedness"] != "left"
        or type(source["runtime_id"]) is not int
        or source["runtime_id"] < 1
        or type(row["tracking_interruption_count"]) is not int
        or row["tracking_interruption_count"] < 0
    ):
        raise ValueError("Original reference/source/interruption context required")
    text(ref["id"])
    view = text(row["view_id"])
    clocks = row["clocks"]
    for key in (
        "performance_now_ms",
        "callback_timestamp_ms",
        "time_origin_ms",
        "wallclock_ms",
    ):
        number(clocks[key])
    if clocks["performance_now_ms"] < 0:
        raise ValueError("Negative monotonic clock")
    native_ns = int(
        (Decimal(str(clocks["performance_now_ms"])) * 1_000_000).to_integral_value(
            rounding=ROUND_HALF_EVEN
        )
    )
    if not 0 <= native_ns < 2**63:
        raise ValueError("Native clock exceeds int64")
    source_key = digest(["labspace-vantage-acquisition-v1", session, row_id])
    reference = "xr-" + digest([session, ref])
    result = pb.Observation(
        id="webxr-" + source_key,
        origin=origin,
        group="view-"
        + digest([session, ref, source, view, row["tracking_interruption_count"]]),
        native_frame="labspace/xr/" + digest([scope, reference]),
        session=session,
        reference=reference,
        reference_generation=ref["generation"],
        clock="browser-" + digest([session, clocks["time_origin_ms"]]),
        native_time_ns=native_ns,
    )
    add_hand_samples(result, row["joints"], uncertainty)
    return source_key, validation.observation(result)


def add_hand_samples(result, joints, uncertainty):
    """Shared original-joint and explicit-noise validation for hand collectors."""
    if (
        set(uncertainty) != {"model_id", "complete", "conditions", "joints"}
        or uncertainty["complete"] is not True
        or not isinstance(uncertainty["conditions"], str)
        or not uncertainty["conditions"].strip()
        or len(uncertainty["conditions"].encode()) > 4096
        or set(uncertainty["joints"]) != set(JOINTS)
    ):
        raise ValueError(
            "Explicit complete 25-joint uncertainty and conditions required"
        )
    text(uncertainty["model_id"])
    by_name = {j["name"]: j for j in joints}
    if len(joints) != 25 or set(by_name) != set(JOINTS):
        raise ValueError("25 distinct WebXR joints required")
    points = []
    for name in JOINTS:
        joint, noise = by_name[name], uncertainty["joints"][name]
        if (
            joint["emulated_position"] is not False
            or not 0 < number(joint["radius_m"]) < 1
        ):
            raise ValueError("Unusable original joint")
        if abs(np.linalg.norm(array(joint["quaternion_xyzw"], (4,))) - 1) > 1e-3:
            raise ValueError("Unit original quaternion required")
        point = array(joint["position_m"], (3,))
        points.append(point)
        if set(noise) != {"covariance_m2", "shared"} or not isinstance(
            noise["shared"], list
        ):
            raise ValueError(
                "Residual covariance and explicit shared dependency list required"
            )
        sample = result.samples.add(
            slot=name,
            kind=pb.ObservationSample.POINT,
            value=point,
            noise=pb.NoiseModel(
                covariance=matrix_message(array(noise["covariance_m2"], (3, 3)))
            ),
            provenance=pb.Provenance(
                source_ids=[validation.sample_identity(result.id, name)],
                model_id=uncertainty["model_id"],
                noise_model_complete=True,
                origin=pb.Provenance.RAW_OBSERVATION,
            ),
        )
        if len(noise["shared"]) > 16:
            raise ValueError("At most 16 declared shared terms per joint")
        for shared in noise["shared"]:
            if set(shared) != {"id", "covariance", "loading"}:
                raise ValueError("Exact shared uncertainty fields required")
            cov = np.asarray(shared["covariance"])
            if cov.ndim != 2 or not 1 <= len(cov) <= 64:
                raise ValueError("Bounded shared covariance required")
            sample.shared_noise.append(
                pb.SharedNoise(
                    id=text(shared["id"]),
                    covariance=matrix_message(
                        array(shared["covariance"], (len(cov), len(cov)))
                    ),
                    loading=matrix_message(array(shared["loading"], (3, len(cov)))),
                )
            )
    if np.all(np.asarray(points) == points[0]):
        raise ValueError("Collapsed hand")
