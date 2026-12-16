"""Known-point claims and an ephemeral joint static solve from original evidence.

Claim eligibility never depends on a solve. Native timestamps stay in originals;
the local static calculation uses one algebraic slot, not a sensor clock mapping.
"""

import hashlib
import json
from dataclasses import dataclass, field

from nestbox.schema import correspondence as validation
from nestbox.schema import model_pb2 as pb
from nestbox.schema import reference_frames
from nestbox.schema.validation import matrix
from nestbox.solver.spatial import SpatialGraph

from reconcile.core import canonical, identifier
from reconcile_plugins.known_points import SPATIAL_FORMAT
from reconcile_plugins.point_scene_selection import PointSceneSelection


@dataclass
class KnownSolution:
    basis_sha256: str
    model_sha256: str
    used: tuple
    waiting: tuple
    evidence: tuple
    definition: bytes
    factors: tuple
    registrations: tuple
    max_iterations: int = 100
    best: str = "declared"
    tied: tuple = ()
    probabilities: tuple = ()
    state: str = "declared"
    result: object = field(default=None, repr=False)

    def solve(self):
        if self.result is None:
            graph = SpatialGraph.from_definition(self.definition)
            try:
                for raw in self.factors:
                    graph.evidence.admit(pb.Factor.FromString(raw))
                self.result = graph.solve(
                    max_iterations=self.max_iterations,
                    direction_queries=True,
                    point_queries=True,
                )
            finally:
                graph.seal_private_history()
        return self.result


class KnownPointSelection(PointSceneSelection):
    """Reuses ordinary bounded publication/leased selection, not finite inference."""

    selection_profile = "known-point-selection-v1"
    selection_meaning = (
        "Available explicitly declared correspondences; independent of any pose solve"
    )

    def __init__(self, model, definition, *, domain, author, max_iterations=100):
        if type(max_iterations) is not int or not 0 <= max_iterations <= 1000:
            raise ValueError("Iterations must be an integer from 0 to 1000")
        self._iterations = max_iterations
        identifier(domain)
        identifier(author)
        if type(definition) is not bytes or not 0 < len(definition) <= 2 * 1024 * 1024:
            raise ValueError("Bounded complete numerical definition required")
        mapping = reference_frames.from_definition(definition)
        if mapping is None or len(mapping) > 16:
            raise ValueError("Known poses require 1..16 explicit recorded contexts")
        graph = SpatialGraph.from_definition(definition)
        try:
            declared = json.loads(graph.definition_bytes())
            if graph.evidence.domain != domain or graph.has_temporal_processes:
                raise ValueError("Known-point profile requires the same static domain")
            landmarks = {
                p.id: p
                for raw in declared["landmarks"]
                for p in [pb.Landmark.FromString(bytes.fromhex(raw))]
            }
            mixed = model.definition["format"] == SPATIAL_FORMAT
            if mixed:
                self.selection_profile = "known-spatial-selection-v1"
            allowed = (
                (pb.Landmark.POINT, pb.Landmark.UNIT_DIRECTION)
                if mixed
                else (pb.Landmark.POINT,)
            )
            self._feature_kinds = {k: p.kind for k, p in landmarks.items()}
            for slots in model.definition["bindings"].values():
                for feature in slots.values():
                    p = landmarks.get(feature)
                    if (
                        p is None
                        or p.kind not in allowed
                        or p.parent_frame != declared["gauge"]
                    ):
                        raise ValueError(
                            "Known correspondence requires a supported declared gauge-frame feature"
                        )
            frames = [
                pb.Frame.FromString(bytes.fromhex(f["definition"]))
                for f in declared["frames"]
            ]
            if len(landmarks) > 128 or any(
                f.motion != pb.Frame.STATIC or f.visibility != pb.ENVIRONMENT
                for f in frames
            ):
                raise ValueError(
                    "Static environment poses and at most 128 points required"
                )
            self._epoch = graph.evidence.epoch.id
            self._slot = graph.evidence.epoch.start_ns
            self._model_id = graph.evidence.model_id
        finally:
            graph.seal_private_history()
        self.model, self.scope, self.author = model, domain, author
        self._raw_definition = definition
        self._definition = hashlib.sha256(definition).hexdigest()
        self._frame_map = mapping
        self._registrations = tuple(declared["reference_frames"])

    def prepare(self, inputs, *, local_observations=()):
        originals, addressed = {}, {}
        for record in inputs.observations:
            observation = pb.Observation.FromString(record.data)
            if (
                validation.observation(observation) != record.data
                or observation.origin != record.origin
            ):
                raise ValueError("Observation bytes/origin differ")
            if observation.id in originals and originals[observation.id] != record.data:
                raise ValueError("Observation identity changed")
            originals[observation.id] = record.data
            addressed[observation.id] = record
        for raw in local_observations:
            observation = pb.Observation.FromString(raw)
            if (
                validation.observation(observation) != raw
                or observation.origin != self.author
            ):
                raise ValueError("Invalid owned original")
            if observation.id in originals and originals[observation.id] != raw:
                raise ValueError("Local and remote observation identity differ")
            originals[observation.id] = raw
        if sum(map(len, originals.values())) > 64 * 1024 * 1024:
            raise ValueError("Known-point evidence exceeds 64 MiB")
        model_hash = hashlib.sha256(canonical(self.model.definition)).hexdigest()
        rows, used, waiting, unsupported, factors, claims = [], [], [], [], [], []
        sources, shared = set(), {}
        bindings = self.model.definition["bindings"]
        for key, raw in sorted(originals.items()):
            observation = pb.Observation.FromString(raw)
            target = self._frame_map.get(reference_frames.context(observation))
            chosen = {}
            for sample in observation.samples:
                direction = sample.kind == pb.ObservationSample.UNIT_DIRECTION
                sample_id = validation.sample_identity(key, sample.slot)
                if (
                    (
                        sample.kind != pb.ObservationSample.POINT
                        and not (
                            direction
                            and self.model.definition["format"] == SPATIAL_FORMAT
                        )
                    )
                    or sample.noise.kernel != pb.NoiseModel.GAUSSIAN
                    or not sample.provenance.noise_model_complete
                    or sample.provenance.model_id != self._model_id
                ):
                    unsupported.append(
                        (sample_id, "unsupported measurement uncertainty/model")
                    )
                    continue
                if direction and len(sample.shared_noise) > 16:
                    raise ValueError("At most 16 shared terms per displayed direction")
                provenance = set(sample.provenance.source_ids)
                if sources & provenance:
                    raise ValueError("Original source already represented")
                sources.update(provenance)
                for term in sample.shared_noise:
                    covariance = term.covariance.SerializeToString(deterministic=True)
                    if term.id in shared and shared[term.id] != covariance:
                        raise ValueError("Shared covariance changed")
                    shared[term.id] = covariance
                row = {
                    "id": sample_id,
                    "sources": list(sample.provenance.source_ids),
                    "entity": observation.group,
                    "slot": sample.slot,
                    "frame": observation.native_frame,
                    "origin": observation.origin,
                    "acquisition": observation.session,
                    "reference": observation.reference,
                    "generation": observation.reference_generation,
                    "clock": observation.clock,
                    "time_ns": observation.native_time_ns,
                    "point": list(sample.value),
                }
                if direction:
                    row.pop("point")
                    row.update(
                        kind="unit-direction",
                        direction=list(sample.value),
                        tangent_basis=matrix(sample.tangent_basis).tolist(),
                        covariance_rad2=matrix(sample.noise.covariance).tolist(),
                        shared=[
                            {
                                "id": t.id,
                                "covariance": matrix(t.covariance).tolist(),
                                "loading": matrix(t.loading).tolist(),
                            }
                            for t in sample.shared_noise
                        ],
                        model_id=sample.provenance.model_id,
                    )
                rows.append(canonical(row))
                feature = bindings.get(observation.group, {}).get(sample.slot)
                expected_kind = (
                    pb.Landmark.UNIT_DIRECTION if direction else pb.Landmark.POINT
                )
                if (
                    feature is not None
                    and self._feature_kinds[feature] != expected_kind
                ):
                    raise ValueError(
                        "Declared correspondence disagrees with original measurement kind"
                    )
                if target is None or feature is None:
                    waiting.append(
                        (
                            sample_id,
                            "unregistered context"
                            if target is None
                            else "undeclared correspondence",
                        )
                    )
                    continue
                used.append(sample_id)
                chosen[sample.slot] = feature
                factor = pb.Factor(
                    id=sample_id,
                    revision=1,
                    domain=self.scope,
                    epoch_id=self._epoch,
                    acquired_ns=self._slot,
                    provenance=sample.provenance,
                    noise=sample.noise,
                    shared_noise=sample.shared_noise,
                    point_in_frame=pb.PointInFrame(
                        frame=target, landmark=feature, point=sample.value
                    ),
                )
                if direction:
                    factor.direction_in_frame.CopyFrom(
                        pb.DirectionInFrame(
                            frame=target,
                            landmark=feature,
                            direction=sample.value,
                            tangent_basis=sample.tangent_basis,
                        )
                    )
                factors.append(factor.SerializeToString(deterministic=True))
            if chosen and key in addressed:
                record = addressed[key]
                basis = {
                    "profile": "known-spatial-claim-v1"
                    if self.model.definition["format"] == SPATIAL_FORMAT
                    else "known-point-claim-v1",
                    "domain": self.scope,
                    "author": self.author,
                    "definition": self._definition,
                    "observation": key,
                    "bindings": chosen,
                    "model": model_hash,
                    "address": [record.origin, record.sequence],
                }
                claim = pb.CorrespondenceClaim(
                    id="known/" + hashlib.sha256(canonical(basis)).hexdigest(),
                    author=self.author,
                    role=pb.CorrespondenceClaim.PROPOSER,
                    domain=self.scope,
                    epoch_id=self._epoch,
                    definition_sha256=self._definition,
                    reason=canonical(
                        {
                            "basis": basis,
                            "meaning": "Explicit declared correspondence; no fit eligibility or inferred probability",
                        }
                    ).decode(),
                )
                claim.observations.add(
                    origin=record.origin,
                    first=record.sequence,
                    last=record.sequence,
                    group=observation.group,
                )
                for slot, feature in sorted(chosen.items()):
                    claim.bindings.add(
                        slot=slot,
                        residual=pb.ClaimBinding.DIRECTION_IN_FRAME
                        if self._feature_kinds[feature] == pb.Landmark.UNIT_DIRECTION
                        else pb.ClaimBinding.POINT_IN_FRAME,
                        variables=[feature],
                    )
                claims.append(validation.claim(claim))
        if (
            sum(json.loads(r).get("kind") == "unit-direction" for r in rows) > 128
            or len(rows) > 10000
            or sum(
                matrix(pb.Matrix.FromString(raw)).shape[0] for raw in shared.values()
            )
            > 128
        ):
            raise ValueError(
                "Known profile exceeds 10000 slots, 128 directions or 128 shared dimensions"
            )
        basis = hashlib.sha256(
            canonical(
                [
                    model_hash,
                    self._definition,
                    [raw.hex() for _, raw in sorted(originals.items())],
                ]
            )
        ).hexdigest()
        solution = KnownSolution(
            basis,
            model_hash,
            tuple(used),
            tuple(waiting),
            tuple(rows),
            self._raw_definition,
            tuple(factors),
            self._registrations,
            self._iterations,
        )
        return solution, tuple(claims), tuple(unsupported)
