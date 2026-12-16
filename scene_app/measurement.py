"""Read-only original point uncertainty, bound to one displayed sample."""

import hashlib

from nestbox.schema import correspondence as validation
from nestbox.schema import model_pb2 as pb
from nestbox.schema.validation import matrix


def original_point(view, originals, selected):
    if not isinstance(selected, str) or not 0 < len(selected) <= 512:
        raise ValueError("Bounded original point identity required")
    visible = [
        (row, page["context"])
        for page in (view, view.get("overlay"))
        if page is not None
        for row in page["points"]
        if row["id"] == selected
    ]
    if len(visible) != 1:
        raise ValueError("Inspected original must be on the requested point pages")
    row, context = visible[0]
    matched, seen, size = [], {}, 0
    for raw in originals:
        observation = pb.Observation.FromString(raw)
        if validation.observation(observation) != raw:
            raise ValueError("Original observation encoding differs")
        old = seen.get(observation.id)
        if old is not None:
            if old != raw:
                raise ValueError("Original observation identity changed")
            continue
        seen[observation.id] = raw
        size += len(raw)
        if size > 64 * 1024 * 1024:
            raise ValueError("Original inspection exceeds 64 MiB")
        for sample in observation.samples:
            if validation.sample_identity(observation.id, sample.slot) == selected:
                matched.append((raw, observation, sample))
    if len(matched) != 1:
        raise ValueError("Exact original point is unavailable")
    raw, observation, sample = matched[0]
    actual = {
        "frame": observation.native_frame,
        "reference": observation.reference,
        "generation": observation.reference_generation,
        "origin": observation.origin,
        "acquisition": observation.session,
    }
    if (
        sample.kind != pb.ObservationSample.POINT
        or any(actual[k] != context[k] for k in actual if k in context)
        or row["acquisition"] != observation.session
        or row["point"] != list(sample.value)
        or row["entity"] != observation.group
        or row["slot"] != sample.slot
        or row["clock"] != observation.clock
        or row["time_ns"] != str(observation.native_time_ns)
        or row["sources"] != list(sample.provenance.source_ids)
    ):
        raise ValueError("Original point differs from the displayed evidence")
    return {
        "id": selected,
        "context_key": context["key"],
        "observation_id": observation.id,
        "observation_sha256": hashlib.sha256(raw).hexdigest(),
        "sample_sha256": hashlib.sha256(
            sample.SerializeToString(deterministic=True)
        ).hexdigest(),
        "origin": observation.origin,
        "acquisition": observation.session,
        "clock": observation.clock,
        "native_time_ns": str(observation.native_time_ns),
        "mapped_time": {
            "acquired_ns": str(observation.acquired_ns),
            "uncertainty_ns": str(observation.time_uncertainty_ns),
        }
        if observation.HasField("acquired_ns")
        else None,
        "noise": {
            "kernel": pb.NoiseModel.Kernel.Name(sample.noise.kernel),
            "kernel_scale": sample.noise.kernel_scale,
            "covariance_m2": matrix(sample.noise.covariance).tolist(),
        },
        "shared": [
            {
                "id": term.id,
                "covariance": matrix(term.covariance).tolist(),
                "loading": matrix(term.loading).tolist(),
            }
            for term in sample.shared_noise
        ],
        "provenance": {
            "source_ids": list(sample.provenance.source_ids),
            "model_id": sample.provenance.model_id,
            "noise_model_complete": sample.provenance.noise_model_complete,
            "origin": pb.Provenance.Origin.Name(sample.provenance.origin),
        },
    }
