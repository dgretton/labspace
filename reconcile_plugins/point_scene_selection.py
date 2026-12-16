"""One-way projection of independent scene inference onto existing Nestbox claims.

Use with the existing InputReader and SelectionReconciler. This adapter never asks
Nestbox for an estimate. It reconstructs from all currently authorized observations;
selected claims and previous posteriors are not inference inputs.
"""

import hashlib
import json

from nestbox.net.substrate import RecordContext
from nestbox.schema import correspondence as validation
from nestbox.schema import model_pb2 as pb
from nestbox.schema import reference_frames
from nestbox.schema.validation import matrix
from nestbox.solver.spatial import SpatialGraph

from reconcile import PosteriorReconciler
from reconcile.core import canonical, identifier
from reconcile_plugins.point_scene import MAX_POINTS
from reconcile_plugins.selection import SelectionChoice


class PointSceneSelection:
    """Explicit finite point-scene policy; owns the domain's complete selection.

    All POINT slots are interpreted with entity=observation.group and original
    native frame/clock/time. Unsupported modalities remain visible, unselected.
    Caller supplies a model that explains those groups/slots and all competitors.
    Existing external proposals are retained but do not become model evidence.
    """

    def __init__(self, model, definition, *, domain, author):
        if type(definition) is not bytes or not 0 < len(definition) <= 2 * 1024 * 1024:
            raise ValueError("Explicit bounded spatial definition required")
        identifier(domain)
        identifier(author)
        self._frame_map = reference_frames.from_definition(definition)
        if self._frame_map is not None and any(
            key[1] != target for key, target in self._frame_map.items()
        ):
            raise ValueError(
                "Finite scene requires native frame identities; remapped historical contexts need the continuous-pose profile"
            )
        graph = SpatialGraph.from_definition(definition)
        try:
            if graph.evidence.domain != domain:
                raise ValueError("Spatial definition domain differs")
            self._epoch = graph.evidence.epoch.id
            self._model_id = graph.evidence.model_id
            declared = json.loads(graph.definition_bytes())
            landmarks = {
                p.id: p
                for raw in declared["landmarks"]
                for p in [pb.Landmark.FromString(bytes.fromhex(raw))]
            }
            frames = {
                pb.Frame.FromString(bytes.fromhex(p["definition"])).id
                for p in declared["frames"]
            }
            for key, feature in model.definition["features"].items():
                landmark = landmarks.get(key)
                if (
                    landmark is None
                    or key not in declared.get("fixed_landmarks", [])
                    or landmark.kind != pb.Landmark.POINT
                    or landmark.parent_frame != declared["gauge"]
                    or list(landmark.parameters) != feature["point"]
                    or feature["motion"] is not None
                ):
                    raise ValueError(
                        "Projection requires matching static gauge-frame feature definitions"
                    )
            if any(
                set(c["frames"]) - frames
                for c in model.definition["conditions"].values()
            ):
                raise ValueError("Scene frame absent from spatial definition")
        finally:
            graph.seal_private_history()
        self.scope, self.author, self.model = domain, author, model
        self._definition = hashlib.sha256(definition).hexdigest()

    def prepare(self, inputs, *, local_observations=()):
        core = PosteriorReconciler(
            self.model, max_records=MAX_POINTS, max_bytes=64 * 1024 * 1024
        )
        observations, unsupported = [], []
        originals = {}
        for record in inputs.observations:
            observation = pb.Observation.FromString(record.data)
            if (
                validation.observation(observation) != record.data
                or observation.origin != record.origin
            ):
                raise ValueError("Observation bytes/origin differ")
            observations.append((record, observation))
            if observation.id in originals and originals[observation.id] != record.data:
                raise ValueError("Observation identity changed")
            originals[observation.id] = record.data
        # Owned unsent measurements can inform interpretation before delivery.
        # They have no fabricated remote address and cannot themselves form claims.
        for raw in local_observations:
            observation = pb.Observation.FromString(raw)
            if (
                validation.observation(observation) != raw
                or observation.origin != self.author
            ):
                raise ValueError("Invalid owned observation")
            if observation.id in originals and originals[observation.id] != raw:
                raise ValueError("Local and remote observation identity differ")
            originals[observation.id] = raw
        for raw in originals.values():
            observation = pb.Observation.FromString(raw)
            for sample in observation.samples:
                key = validation.sample_identity(observation.id, sample.slot)
                if sample.kind != pb.ObservationSample.POINT:
                    unsupported.append((key, "unsupported measurement modality"))
                    continue
                if (
                    not observation.group
                    or sample.provenance.model_id != self._model_id
                    or sample.noise.kernel != pb.NoiseModel.GAUSSIAN
                ):
                    unsupported.append((key, "unsupported group or measurement model"))
                    continue
                if (
                    not sample.HasField("noise")
                    or not sample.provenance.noise_model_complete
                ):
                    unsupported.append((key, "missing declared uncertainty"))
                    continue
                shared = {}
                declared = self.model.definition["shared"]
                for term in sample.shared_noise:
                    if term.id not in declared or canonical(
                        matrix(term.covariance).tolist()
                    ) != canonical(declared[term.id]):
                        raise ValueError(
                            "Scene and observation shared covariance differ"
                        )
                    if term.id in shared:
                        raise ValueError("Repeated shared error")
                    shared[term.id] = matrix(term.loading).tolist()
                if (
                    self._frame_map is not None
                    and reference_frames.context(observation) not in self._frame_map
                ):
                    unsupported.append((key, "unregistered original reference context"))
                    continue
                core.submit(
                    {
                        "id": key,
                        "sources": list(sample.provenance.source_ids),
                        "entity": observation.group,
                        "slot": sample.slot,
                        "frame": observation.native_frame,
                        "clock": observation.clock,
                        "time_ns": observation.native_time_ns,
                        "reference": observation.reference,
                        "generation": observation.reference_generation,
                        "acquisition": observation.session,
                        "point": list(sample.value),
                        "covariance": matrix(sample.noise.covariance).tolist(),
                        "shared": shared,
                    }
                )
        posterior = core.infer()
        interpretation = self.model.interpretation(posterior)
        used = set(posterior.used)
        claims = []
        for record, observation in sorted(observations, key=lambda item: item[1].id):
            slots = interpretation["bindings"].get(observation.group, {})
            bindings = {
                s.slot: slots[s.slot]
                for s in observation.samples
                if s.slot in slots
                and validation.sample_identity(observation.id, s.slot) in used
            }
            if not bindings:
                continue
            # No posterior score/current selection in claim identity: identical
            # physical interpretation retries exact bytes, including after restart.
            basis = {
                "profile": "point-scene-claim-v1",
                "domain": self.scope,
                "author": self.author,
                "definition": self._definition,
                "observation": observation.id,
                "bindings": bindings,
                "model": posterior.model_sha256,
                "address": [record.origin, record.sequence],
            }
            claim = pb.CorrespondenceClaim(
                id="scene/" + hashlib.sha256(canonical(basis)).hexdigest(),
                author=self.author,
                role=pb.CorrespondenceClaim.PROPOSER,
                domain=self.scope,
                epoch_id=self._epoch,
                definition_sha256=self._definition,
                reason=canonical(
                    {
                        "basis": basis,
                        "meaning": "Provisional scene interpretation; revisable, not a physical identity guarantee",
                    }
                ).decode(),
            )
            claim.observations.add(
                origin=record.origin,
                first=record.sequence,
                last=record.sequence,
                group=observation.group,
            )
            for slot, feature in sorted(bindings.items()):
                claim.bindings.add(
                    slot=slot,
                    residual=pb.ClaimBinding.POINT_IN_FRAME,
                    variables=[feature],
                )
            claims.append(validation.claim(claim))
        return posterior, tuple(claims), tuple(sorted(unsupported))

    def publish(self, client, inputs, *, limit=16, local_observations=()):
        """Bounded append through the existing client; no private retry/cache.

        Caller supplies a current authorized InputReader snapshot. The client
        checks current write grants. Next step re-infers rather than replaying a
        saved decision. Partial delivery is usable by the leased selector.
        """
        if (client.scope, client.origin) != (self.scope, self.author):
            raise ValueError("Client binding differs")
        if type(limit) is not int or not 1 <= limit <= 16:
            raise ValueError("Bounded proposal append limit required")
        _, claims, _ = self.prepare(inputs, local_observations=local_observations)
        known = {
            pb.CorrespondenceClaim.FromString(r.data).id: r.data for r in inputs.claims
        }
        count = 0
        for raw in claims:
            claim = pb.CorrespondenceClaim.FromString(raw)
            if claim.id in known:
                if known[claim.id] != raw:
                    raise ValueError("Claim ID changed")
                continue
            client.append_claim(claim, context=RecordContext())
            count += 1
            if count == limit:
                break
        return count

    def __call__(self, inputs):
        return self.choose(inputs)

    def choose(self, inputs, *, local_observations=()):
        posterior, desired, unsupported = self.prepare(
            inputs, local_observations=local_observations
        )
        known = {
            pb.CorrespondenceClaim.FromString(r.data).id: r.data for r in inputs.claims
        }
        selected = []
        for raw in desired:
            key = pb.CorrespondenceClaim.FromString(raw).id
            if key in known:
                if known[key] != raw:
                    raise ValueError("Claim ID changed")
                selected.append(key)
        # Neither ambiguity nor late siblings blocks already usable claims.
        return SelectionChoice(
            tuple(sorted(selected)),
            canonical(
                {
                    "profile": getattr(
                        self, "selection_profile", "point-scene-selection-v1"
                    ),
                    "model": posterior.model_sha256,
                    "basis": posterior.basis_sha256,
                    "best": posterior.best,
                    "tied": len(posterior.tied),
                    "waiting": len(posterior.waiting),
                    "unsupported": len(unsupported),
                    "undelivered": len(desired) - len(selected),
                    "meaning": getattr(
                        self,
                        "selection_meaning",
                        "Best-effort provisional joint interpretation",
                    ),
                }
            ).decode(),
        )
