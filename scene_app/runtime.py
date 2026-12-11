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
from reconcile_plugins.point_scene import PointSceneModel
from reconcile_plugins.point_scene_selection import PointSceneSelection
from reconcile_plugins.selection import SelectionReconciler
from reconcile_view.estimates import EstimateInspection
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
        self._model = PointSceneModel(scene)
        self._geometry = geometry_config(geometry, scene, definition)
        self._spatial = None
        self._policy = PointSceneSelection(
            self._model,
            definition,
            domain=client.scope,
            author=client.origin,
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
        directory = Path(directory)
        directory.mkdir(exist_ok=True)  # Parent must already be explicitly selected.
        if any(directory.iterdir()) and not (directory / "binding.jsonl").exists():
            raise ValueError(
                "Existing application directory is missing its binding journal"
            )
        try:
            self._journal = Journal(directory / "binding.jsonl", max_events=1)
            self._journal.bind(
                self._binding
            )  # Refuse changed setup before opening the queue.
            initialized = ({"initialized": True},)
            if self._journal.events not in ((), initialized):
                raise ValueError("Unexpected binding journal events")
            if (
                self._journal.events == initialized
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

    def ingest_packet_bytes(self, *args, **kwargs):
        """Explicit collector bytes through the same durable receipt adapter."""
        self._ready()
        self._busy = True
        try:
            return self._outbox.ingest_packet_bytes(*args, **kwargs)
        finally:
            self._busy = False

    def _infer(self, inputs, local):
        began = self._clock()
        posterior, desired, unsupported = self._policy.prepare(
            inputs, local_observations=local
        )
        interpretation = self._model.interpretation(posterior)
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
            "meaning": "Provisional interpretation conditional on the declared model; not physical confidence",
        }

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

    def spatial(self, *, basis, context, condition, offset=0):
        self._ready()
        if (
            self._spatial is None
            or self._blocked
            or basis != self._spatial.basis_sha256
        ):
            raise ValueError("Spatial evidence basis changed or unavailable")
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
            geometry=self._geometry,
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
