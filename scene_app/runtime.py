"""One caller-owned workflow; immutable measurements, revisable interpretations."""

import hashlib
import json
import math
import threading
import time
from pathlib import Path

from nestbox.net.correspondence import CorrespondenceInputs
from nestbox.net.substrate import NoServer, Timeout, Unreachable

from observation_ingest import ObservationOutbox
from reconcile import Journal
from reconcile.core import canonical
from reconcile_plugins.inputs import InputReader
from reconcile_plugins.known_point_selection import KnownPointSelection
from reconcile_plugins.known_points import FORMATS as KNOWN_FORMATS
from reconcile_plugins.known_points import KnownPoints
from reconcile_plugins.point_scene import PointSceneModel
from reconcile_plugins.point_scene_selection import PointSceneSelection
from reconcile_plugins.selection import SelectionReconciler
from reconcile_view.estimates import EstimateInspection
from scene_app import configuration
from scene_app.capture_setup import prepare as prepare_capture_scene
from scene_app.known_capture_setup import FORMAT as KNOWN_CAPTURE_FORMAT
from scene_app.known_capture_setup import prepare as prepare_known_capture
from scene_app.measurement import original_point
from scene_app.spatial import contexts, geometry_config, snapshot

EMPTY = CorrespondenceInputs((), (), None)


class SceneRuntime:
    """Explicit point-scene profile, independent of conservative SiteRuntime gates.

    One serialized owner. No scheduler, collection, grants or instrument actions.
    The application owns the complete selection in its configured domain. Its local
    measurement queue survives restarts; remote read copies and calculations do not.
    """

    def __init__(
        self,
        client,
        *,
        directory,
        scene,
        definition,
        capabilities,
        standing,
        geometry=None,
        observation_limit=16,
        proposal_limit=16,
        maximum_age=5.0,
        max_iterations=100,
        clock=time.monotonic,
    ):
        if (
            type(observation_limit) is not int
            or not 1 <= observation_limit <= 128
            or type(proposal_limit) is not int
            or not 1 <= proposal_limit <= 16
            or type(maximum_age) not in (float, int)
            or not math.isfinite(maximum_age)
            or not 0 < maximum_age <= 60
        ):
            raise ValueError("Bounded delivery and age settings required")
        self._model = (
            KnownPoints(scene)
            if scene.get("format") in KNOWN_FORMATS
            else PointSceneModel(scene)
        )
        self._max_iterations = max_iterations
        self._definition = definition
        self._geometry = geometry_config(geometry, scene, definition)
        self._spatial = None
        self._policy = (
            KnownPointSelection
            if isinstance(self._model, KnownPoints)
            else PointSceneSelection
        )(
            self._model,
            definition,
            domain=client.scope,
            author=client.origin,
            **(
                {"max_iterations": max_iterations}
                if isinstance(self._model, KnownPoints)
                else {}
            ),
        )
        self._estimate = EstimateInspection(
            definition, max_iterations=max_iterations, clock=clock
        )
        self._reader = InputReader(client, maximum_age=maximum_age, clock=clock)
        self._selection = SelectionReconciler(
            client,
            capabilities=capabilities,
            standing=standing,
            maximum_age=maximum_age,
            clock=clock,
        )
        self._client, self._origin, self._scope = client, client.origin, client.scope
        self._clock, self._observation_limit, self._proposal_limit = (
            clock,
            observation_limit,
            proposal_limit,
        )
        self._thread, self._busy, self._closed = threading.get_ident(), False, False
        self._blocked, self._next, self._delay = False, 0.0, 1.0
        self._state, self._reason = "waiting", "Waiting for the first application step"
        self._posterior = self._calculation = None
        self._spatial = None
        self._uses_remote = False
        self._journal = self._outbox = None
        self._binding = {
            "profile": "labspace-scene-application-v1",
            "origin": client.origin,
            "scope": client.scope,
            "scene_sha256": hashlib.sha256(canonical(scene)).hexdigest(),
            "definition_sha256": hashlib.sha256(definition).hexdigest(),
        }
        self._configuration = configuration.initial(self._binding)
        self._revision_receipts = {}
        self._revision_failed = False
        directory = Path(directory)
        directory.mkdir(exist_ok=True)  # Parent must already be explicitly selected.
        if any(directory.iterdir()) and not (directory / "binding.jsonl").exists():
            raise ValueError(
                "Existing application directory is missing its binding journal"
            )
        try:
            self._journal = Journal(
                directory / "binding.jsonl",
                max_events=configuration.MAX_REVISIONS + 1,
                max_bytes=configuration.JOURNAL_BYTES,
            )
            self._journal.bind(
                self._binding
            )  # Refuse changed setup before opening the queue.
            initialized = ({"initialized": True},)
            if self._journal.events and self._journal.events[:1] != initialized:
                raise ValueError("Unexpected binding journal events")
            if (
                self._journal.events
                and not (directory / "observations.sqlite").is_file()
            ):
                raise ValueError("Initialized application measurement queue is missing")
            self._outbox = ObservationOutbox(
                directory / "observations.sqlite",
                origin=client.origin,
                scope=client.scope,
                clock=clock,
            )
            self._outbox.observations()  # Validate ALL retained history, not only pending rows.
            if not self._journal.events:
                self._journal.append(initialized[0])
            for record in self._journal.events[1:]:
                value = configuration.request(record["request"])
                if record != configuration.event(value, self._configuration):
                    raise ValueError("Scene revision history changed")
                if value["operation_id"] in self._revision_receipts:
                    raise ValueError("Repeated revision operation in history")
                model, policy, geometry, definition = self._build_configuration(value)
                self._model, self._policy, self._geometry = model, policy, geometry
                self._definition = definition
                self._estimate.replace_definition(definition)
                self._remember_revision(record)
            # Reconstruct from the originals, never saved beliefs or old claims.
            self._policy.prepare(EMPTY, local_observations=self._outbox.observations())
        except BaseException:
            self.close()
            raise

    def _ready(self):
        if self._closed or self._busy or threading.get_ident() != self._thread:
            raise RuntimeError("Scene application requires its idle owning thread")

    def ingest(self, raw):
        """Durable explicit wire observation; no likelihood/estimate admission gate."""
        self._ready()
        self._busy = True
        try:
            return self._outbox.ingest_observation(raw)
        finally:
            self._busy = False

    def ingest_packet(self, *args, **kwargs):
        """Existing receipt-backed Vantage adapter with explicitly supplied uncertainty."""
        self._ready()
        self._busy = True
        try:
            return self._outbox.ingest_packet(*args, **kwargs)
        finally:
            self._busy = False

    def ingest_webxr(self, raw):
        """Explicit foreground capture through the existing owned durable queue."""
        from nestbox.schema import model_pb2 as pb
        from nestbox.schema import reference_frames

        from observation_ingest.webxr import observation

        self._ready()
        self._busy = True
        try:
            _, value = observation(
                raw, origin=self._outbox.origin, scope=self._outbox.scope
            )
            frames = {
                pb.Frame.FromString(bytes.fromhex(f["definition"])).id
                for f in json.loads(self._definition)["frames"]
            }
            if value.native_frame not in frames:
                raise ValueError(
                    "Collector frame must already exist in the numerical definition"
                )
            mapping = reference_frames.from_definition(self._definition)
            if mapping is None and any(
                sample.kind == pb.ObservationSample.UNIT_DIRECTION
                for sample in value.samples
            ):
                raise ValueError(
                    "Reference-axis capture requires explicit context registration"
                )
            if (
                mapping is not None
                and mapping.get(reference_frames.context(value)) != value.native_frame
            ):
                raise ValueError(
                    "Collector context must be registered before emitting originals"
                )
            added, value = self._outbox.ingest_webxr(raw)
            return {
                "accepted": True,
                "added": added,
                "sha256": hashlib.sha256(raw).hexdigest(),
                "id": value.id,
                "frame": value.native_frame,
                "reference": value.reference,
                "generation": value.reference_generation,
                "group": value.group,
                "native_time_ns": str(value.native_time_ns),
            }
        finally:
            self._busy = False

    def ingest_packet_bytes(self, *args, **kwargs):
        """Explicit collector bytes through the same durable receipt adapter."""
        self._ready()
        self._busy = True
        try:
            return self._outbox.ingest_packet_bytes(*args, **kwargs)
        finally:
            self._busy = False

    def _infer(self, inputs, local, prepared=None):
        began = self._clock()
        posterior, desired, unsupported = prepared or self._policy.prepare(
            inputs, local_observations=local
        )
        interpretation = self._model.interpretation(posterior)
        # Reuse a current ephemeral calculation only for exactly identical original
        # evidence/model/definition; never use it as a seed, prior or claim gate.
        if (
            self._spatial is None
            or self._spatial.basis_sha256 != posterior.basis_sha256
        ):
            self._spatial = posterior
        self._uses_remote = inputs is not EMPTY
        self._posterior = {
            "state": posterior.state,
            "basis_sha256": posterior.basis_sha256,
            "model_sha256": posterior.model_sha256,
            "best": posterior.best,
            "tied": list(posterior.tied),
            "probabilities": dict(posterior.probabilities),
            "interpretation": interpretation,
            "used_count": len(posterior.used),
            "waiting_count": len(posterior.waiting),
            "waiting": list(posterior.waiting[:32]),
            "unsupported_count": len(unsupported),
            "unsupported": list(unsupported[:32]),
            "desired_claims": len(desired),
            "local_observations": len(local),
            "evidence_scope": "local-and-authorized"
            if self._uses_remote
            else "local-only",
            "input_sha256": inputs.content_sha256 if self._uses_remote else None,
            "inference_seconds": max(0.0, self._clock() - began),
            "meaning": "Explicit declared correspondences; local nonlinear pose geometry is separate from selection, with no inferred alternative probabilities"
            if isinstance(self._model, KnownPoints)
            else "Provisional interpretation conditional on the declared model; not physical confidence",
        }

    def _build_configuration(self, value):
        definition = configuration.extend_definition(self._definition, value)
        model = (
            KnownPoints(value["scene"])
            if value["scene"].get("format") in KNOWN_FORMATS
            else PointSceneModel(value["scene"])
        )
        policy = (
            KnownPointSelection
            if isinstance(model, KnownPoints)
            else PointSceneSelection
        )(
            model,
            definition,
            domain=self._scope,
            author=self._origin,
            **(
                {"max_iterations": self._max_iterations}
                if isinstance(model, KnownPoints)
                else {}
            ),
        )
        geometry = geometry_config(value["geometry"], value["scene"], definition)
        return model, policy, geometry, definition

    def _remember_revision(self, record):
        ack = configuration.receipt(record)
        self._configuration = {k: v for k, v in ack.items() if k != "accepted"}
        self._revision_receipts[ack["operation_id"]] = (
            configuration.digest(record["request"]),
            ack,
        )

    def prepare_capture_scene(self, value):
        """Review a complete model for a collector reference without accepting it.

        Reuse current original evidence and normal model validation, never the fit.
        The result must still be explicitly submitted through revise_scene.
        """
        self._ready()
        if self._revision_failed:
            raise ValueError(
                "Reopen application to inspect an unresolved revision write"
            )
        self._busy = True
        try:
            if isinstance(value, dict) and value.get("format") == KNOWN_CAPTURE_FORMAT:
                revision, review = prepare_known_capture(
                    self._model.definition,
                    self._geometry,
                    self._definition,
                    self._configuration,
                    value,
                    origin=self._origin,
                )
            else:
                revision, review = prepare_capture_scene(
                    self._model.definition, self._geometry, self._configuration, value
                )
            _, policy, _, definition = self._build_configuration(revision)
            current = self._reader.current_inputs() if not self._blocked else None
            if not self._blocked and self._reader.status()["delivery"] == "stale":
                raise ValueError(
                    "Authorized inputs aged before preparing capture scene"
                )
            inputs = current if current is not None else EMPTY
            local = self._outbox.observations()
            configuration.reference_coverage(
                self._definition,
                definition,
                (*local, *(r.data for r in inputs.observations)),
            )
            policy.prepare(inputs, local_observations=local)
            if current is not None and self._reader.current_inputs() is None:
                raise ValueError("Authorized inputs aged while preparing capture scene")
            review.update(
                validation_scope="local-and-authorized"
                if current is not None
                else "local-only",
                application_refused=self._blocked,
            )
            result = {
                "format": "labspace-capture-scene-preview-v1",
                "configuration": dict(self._configuration),
                "request": revision,
                "review": review,
            }
            if len(canonical(result)) > 2 * 1024 * 1024:
                raise ValueError(
                    "Complete capture preview exceeds 2 MiB; no truncation"
                )
            return result
        finally:
            self._busy = False

    def revise_scene(self, value):
        """Durably accept an explicit model, then reinterpret all known originals.

        No network write, estimate-based gate, reference identity assumption or
        permission-latch reset. Exact explicit retries recover their original ack.
        """
        self._ready()
        if self._revision_failed:
            raise ValueError(
                "Reopen application to inspect an unresolved revision write"
            )
        self._busy = True
        try:
            value = configuration.request(value)
            old = self._revision_receipts.get(value["operation_id"])
            if old is not None:
                if old[0] != configuration.digest(value):
                    raise ValueError("Revision operation ID reused with changed data")
                return json.loads(canonical(old[1]))
            record = configuration.event(value, self._configuration)
            model, policy, geometry, definition = self._build_configuration(value)
            local = self._outbox.observations()
            current = self._reader.current_inputs() if not self._blocked else None
            inputs = current if current is not None else EMPTY
            configuration.reference_coverage(
                self._definition,
                definition,
                (*local, *(r.data for r in inputs.observations)),
            )
            prepared = policy.prepare(inputs, local_observations=local)
            if current is not None and self._reader.current_inputs() is None:
                raise ValueError("Authorized inputs aged while checking scene revision")
            try:
                self._journal.append(record)  # Durable before acknowledgement/use.
                self._model, self._policy, self._geometry = model, policy, geometry
                self._definition = definition
                self._estimate.replace_definition(definition)
                self._remember_revision(record)
                # Selection always re-derives using the supplied policy. Preserve
                # its input history, leases and failure backoff across revisions.
                self._estimate.discard_calculation()
                self._posterior = self._calculation = self._spatial = None
                if not self._blocked:
                    self._infer(inputs, local, prepared)
                    self._state, self._reason = (
                        "running" if current is not None else "local-only",
                        "Scene revision accepted; downstream selection will catch up",
                    )
            except Exception as error:
                self._revision_failed = True
                self._refuse(error)
                raise
            return json.loads(canonical(configuration.receipt(record)))
        finally:
            self._busy = False

    def step(self):
        self._ready()
        if self._blocked or self._clock() < self._next:
            return self._status()
        self._busy = True
        try:
            self._next = self._clock() + 1.0
            if (self._client.origin, self._client.scope) != (self._origin, self._scope):
                raise ValueError("Configured application binding changed")
            local = self._outbox.observations()
            # Local reasoning proceeds before (and without) downstream availability.
            self._infer(EMPTY, local)
            delivery = self._outbox.pump(self._client, limit=self._observation_limit)
            if delivery["state"] == "blocked":
                raise ValueError("Observation delivery refused: " + delivery["error"])
            read = self._reader.poll(refresh=True)
            if read["delivery"] in {"refused", "not-permitted"}:
                raise ValueError("Input read refused: " + read["reason"])
            inputs = self._reader.current_inputs()
            if inputs is None:
                self._calculation = None
                self._estimate.discard_calculation()
                self._state, self._reason = "local-only", read["reason"]
                return self._status()
            self._infer(inputs, local)
            self._policy.publish(
                self._client,
                inputs,
                limit=self._proposal_limit,
                local_observations=local,
            )
            selected = self._selection.step(
                lambda current: self._policy.choose(current, local_observations=local)
            )
            if selected["state"] in {"refused", "not-permitted"} or selected[
                "input_delivery"
            ] in {"refused", "not-permitted"}:
                raise ValueError("Selection refused: " + selected["reason"])
            # Catch up after our writes. Neither an unfinished outbox nor incomplete
            # proposal delivery is a barrier to a supported best-effort calculation.
            read = self._reader.poll(refresh=True)
            if read["delivery"] in {"refused", "not-permitted"}:
                raise ValueError("Input read refused: " + read["reason"])
            inputs = self._reader.current_inputs()
            if inputs is not None:
                self._infer(inputs, local)
            else:
                self._infer(EMPTY, local)
            self._calculation = self._estimate.poll(self._client, self._reader)
            self._state, self._reason = (
                "running",
                "Independent interpretation and downstream progress inspected",
            )
            self._delay = 1.0
        except (NoServer, Timeout, Unreachable) as error:
            # No retained remote evidence is made available after an outage.
            self._reader.reconnect(self._client)
            self._estimate.discard_calculation()
            self._calculation = None
            self._infer(EMPTY, self._outbox.observations())
            self._state, self._reason = "local-only", str(error)[:512]
            self._next = self._clock() + self._delay
            self._delay = min(30.0, self._delay * 2)
        except Exception as error:  # noqa: BLE001 - visible refusal and disposal across components
            self._refuse(error)
        finally:
            self._busy = False
        return self._status()

    def _refuse(self, error):
        self._reader.reopen()
        self._selection.reopen()
        self._estimate.clear()
        self._posterior = self._calculation = None
        self._spatial = None
        self._blocked = True
        self._state, self._reason = "refused", f"{type(error).__name__}: {error}"[:512]

    def _status(self):
        current = self._reader.current_inputs()
        posterior = (
            self._posterior if not self._uses_remote or current is not None else None
        )
        calculation = self._calculation if current is not None else None
        return json.loads(
            canonical(
                {
                    "format": "labspace-scene-state-v1",
                    "binding": dict(self._binding),
                    "configuration": dict(self._configuration),
                    "registered_references": json.loads(self._definition).get(
                        "reference_frames"
                    ),
                    "state": self._state,
                    "reason": self._reason,
                    "posterior": posterior,
                    "observations": self._outbox.status(),
                    "inputs": self._reader.status(),
                    "selection": self._selection.status(),
                    "calculation": calculation,
                    "retry_after_seconds": max(0.0, self._next - self._clock()),
                    "observation_recency": "unknown",
                    "spatial": self._spatial_summary(posterior),
                }
            )
        )

    def _spatial_summary(self, posterior):
        if posterior is None or self._spatial is None:
            return None
        try:
            frames = contexts(self._model, self._spatial)
        except ValueError as error:
            return {"state": "unavailable", "reason": str(error)}
        return {
            "state": "available",
            "basis_sha256": self._spatial.basis_sha256,
            "contexts": frames,
            "geometry_sha256": None
            if self._geometry is None
            else hashlib.sha256(canonical(self._geometry)).hexdigest(),
        }

    def spatial(
        self,
        *,
        basis,
        context,
        condition,
        offset=0,
        target=None,
        target_offset=None,
        inspect=None,
    ):
        self._ready()
        if (
            self._spatial is None
            or self._blocked
            or basis != self._spatial.basis_sha256
        ):
            raise ValueError("Spatial evidence basis changed or unavailable")
        current = None
        if self._uses_remote:
            current = self._reader.current_inputs()
            if (
                current is None
                or current.content_sha256 != self._posterior["input_sha256"]
            ):
                raise ValueError("Spatial evidence requires current authorized inputs")
        result = snapshot(
            self._model,
            self._spatial,
            context=context,
            condition=condition,
            offset=offset,
            target=target,
            target_offset=target_offset,
            geometry=self._geometry,
        )
        if inspect is not None:
            result["original_measurement"] = original_point(
                result,
                (*self._outbox.observations(), *(r.data for r in current.observations))
                if current is not None
                else self._outbox.observations(),
                inspect,
            )
        # Rendering work can age the authorized read just like a calculation.
        if self._uses_remote and self._reader.current_inputs() is None:
            raise ValueError("Spatial evidence read aged during projection")
        result["binding"] = dict(self._binding)
        return result

    def status(self):
        self._ready()
        # Detach all nested data. Status readers cannot mutate subsequent choices.
        return self._status()

    def resume(self):
        self._ready()
        if self._revision_failed:
            raise ValueError(
                "Reopen application to inspect an unresolved revision write"
            )
        self._outbox.observations()
        self._outbox.resume()
        self._reader.reopen()
        self._selection.reopen()
        self._estimate.clear()
        self._posterior = self._calculation = None
        self._spatial = None
        self._blocked, self._next, self._delay = False, 0.0, 1.0
        self._state, self._reason = (
            "waiting",
            "Explicit resume; recomputing from measurements",
        )

    def reconnect(self, client):
        self._ready()
        if (client.origin, client.scope) != (self._origin, self._scope):
            raise ValueError("Replacement application binding differs")
        self._reader.reconnect(client)
        self._selection.reconnect(client)
        self._client = client
        self._estimate.clear()
        self._posterior = self._calculation = None
        self._spatial = None
        self._next = 0.0
        # A connection replacement never clears a refusal latch.

    def close(self):
        if threading.get_ident() != self._thread or self._busy:
            raise RuntimeError("Only the idle owning thread may close")
        self._posterior = self._calculation = None
        self._spatial = None
        self._reader.reopen()
        self._selection.reopen()
        self._estimate.clear()
        if self._outbox is not None:
            self._outbox.close()
        if self._journal is not None:
            self._journal.close()
        self._closed = True

    def __enter__(self):
        self._ready()
        return self

    def __exit__(self, *_):
        self.close()
