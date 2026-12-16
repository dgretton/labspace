"""Read-only calculation visibility, bound to the input reader's current basis."""

import hashlib
import time
from collections import Counter

from nestbox.net.spatial_aligner import StaleWork
from nestbox.net.substrate import NoServer, Timeout, Unreachable
from nestbox.schema import model_pb2 as pb


class EstimateInspection:
    def __init__(self, definition, *, max_iterations=100, clock=time.monotonic):
        if type(definition) is not bytes or not 0 < len(definition) <= 2 * 1024 * 1024:
            raise ValueError("Explicit nonempty definition, at most 2 MiB, required")
        if type(max_iterations) is not int or not 0 <= max_iterations <= 1000:
            raise ValueError("Iterations must be an integer from 0 to 1000")
        self._definition = definition
        self._hash = hashlib.sha256(definition).hexdigest()
        self._iterations, self._clock = max_iterations, clock
        self.clear()

    def discard_calculation(self):
        self._estimate = self._computed_at = None

    def replace_definition(self, definition):
        """Discard an incompatible calculation, preserving availability backoff."""
        if type(definition) is not bytes or not 0 < len(definition) <= 2 * 1024 * 1024:
            raise ValueError("Explicit nonempty definition, at most 2 MiB, required")
        self._definition = definition
        self._hash = hashlib.sha256(definition).hexdigest()
        self.discard_calculation()

    def clear(self):
        self.discard_calculation()
        self._next, self._delay = 0.0, 1.0

    def unavailable(self, delivery, reason):
        return {
            "configured": True,
            "definition_sha256": self._hash,
            "delivery": delivery,
            "reason": reason,
            "retry_after_seconds": max(0.0, self._next - self._clock()),
            "snapshot": None,
        }

    def poll(self, client, reader):
        inputs = reader.current_inputs()
        if inputs is None:
            self.discard_calculation()
            return self.unavailable(
                "waiting-inputs", "No current authorized input read"
            )
        if self._estimate is not None and not self._estimate.matches_basis(
            inputs, domain=client.scope, definition=self._definition
        ):
            self._estimate = self._computed_at = None
        if self._estimate is None:
            if self._clock() < self._next:
                return self.unavailable("disconnected", "Waiting for calculation retry")
            try:
                candidate = client.estimate_current(
                    self._definition,
                    max_iterations=self._iterations,
                    maximum_age_seconds=reader.status()["maximum_age_seconds"],
                )
                # The independent reader keeps its history checks. Never substitute
                # the estimate's inputs for that reader's current baseline.
                current = reader.current_inputs()
                if current is None or not candidate.matches_basis(
                    current, domain=client.scope, definition=self._definition
                ):
                    raise StaleWork("Calculation and current input read differ or aged")
            except (NoServer, Unreachable, Timeout, StaleWork) as error:
                self._next = self._clock() + self._delay
                self._delay = min(30.0, self._delay * 2)
                return self.unavailable("disconnected", str(error)[:512])
            self._estimate, self._computed_at = candidate, self._clock()
            self._next, self._delay = 0.0, 1.0
        estimate = self._estimate
        waiting = sorted({s for c in estimate.evidence.statuses for s in c.waiting_for})
        result = estimate.result
        return {
            "configured": True,
            "definition_sha256": self._hash,
            "delivery": "available",
            "reason": "Calculation matches the last authorized input read; beliefs are not checked",
            "retry_after_seconds": 0.0,
            "snapshot": {
                "state": estimate.state,
                "input_sha256": estimate.input_sha256,
                "computed_age_seconds": max(0.0, self._clock() - self._computed_at),
                "factor_count": len(estimate.evidence.factors),
                "claim_states": dict(
                    Counter(s.state for s in estimate.evidence.statuses)
                ),
                "waiting_for": waiting[:32],
                "waiting_count": len(waiting),
                "solver": None
                if result is None
                else {
                    "status": pb.EstimateSnapshot.Status.Name(result.status),
                    "iteration": result.iteration,
                    "stop_reason": result.stop_reason,
                    "nullity": result.nullity,
                },
            },
        }
