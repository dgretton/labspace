"""Finite posterior inference over an immutable evidence set, without an estimator.

The injected model owns meaning, likelihoods and dependence. Recompute from its
original prior, never from a previous posterior or committed interpretation.
"""

import hashlib
import json
import math
from dataclasses import dataclass

from .core import canonical, identifier


@dataclass(frozen=True)
class Posterior:
    basis_sha256: str
    model_sha256: str
    probabilities: tuple
    best: str | None
    tied: tuple
    used: tuple
    waiting: tuple
    evidence: tuple
    state: str


class PosteriorReconciler:
    """Caller-owned inference; no network, timer, device or Nestbox dependency.

    A model supplies JSON ``definition`` with finite ``conditions`` (each has an
    explicit nonnegative ``prior``), validates observations, and evaluates their
    JOINT likelihood. ``evaluate(records)`` returns (log_likelihoods, used, waiting).
    Every condition must use the same evidence. Conditions may include nuisance
    states; posterior marginalization/decisions belong to the model adapter.
    """

    def __init__(
        self, model, *, journal=None, max_records=1024, max_bytes=8 * 1024 * 1024
    ):
        if type(max_records) is not int or not 1 <= max_records <= 10000:
            raise ValueError("Bounded positive record count required")
        if type(max_bytes) is not int or not 1 <= max_bytes <= 64 * 1024 * 1024:
            raise ValueError("Bounded positive byte count required")
        definition = canonical(model.definition)
        if len(definition) > 2 * 1024 * 1024:
            raise ValueError("Model exceeds 2 MiB")
        conditions = json.loads(definition)["conditions"]
        if not isinstance(conditions, dict) or not 1 <= len(conditions) <= 4096:
            raise ValueError("Declare 1..4096 finite conditions")
        priors = {}
        for key, value in sorted(conditions.items()):
            identifier(key)
            prior = value["prior"]
            if type(prior) not in (int, float) or not math.isfinite(prior) or prior < 0:
                raise ValueError("Explicit finite nonnegative prior required")
            priors[key] = prior
        total = math.fsum(priors.values())
        if not math.isfinite(total) or total <= 0:
            raise ValueError("Positive finite prior mass required")
        self._priors = {k: v / total for k, v in priors.items()}
        self._model, self._definition = model, definition
        self._records, self._sources = {}, {}
        self._max_records, self._max_bytes, self._used = max_records, max_bytes, 0
        self._journal = None
        if journal is not None:
            journal.bind(
                {"profile": "finite-posterior-v1", "model": json.loads(definition)}
            )
            for record in journal.events:
                self.submit(record)
        self._journal = journal

    def submit(self, record):
        """Keep every valid observation, independent of current inferred labels.

        IDs are immutable. Repeated sources under different IDs refuse double
        counting; shared errors across distinct sources belong in the model.
        """
        raw = canonical(record)
        record = json.loads(raw)
        key = identifier(record["id"])
        if key in self._records:
            if raw != self._records[key]:
                raise ValueError("Observation ID changed")
            return False
        sources = record["sources"]
        if (
            not isinstance(sources, list)
            or not sources
            or len(sources) != len(set(sources))
        ):
            raise ValueError("Distinct original source IDs required")
        for source in sources:
            identifier(source)
            if source in self._sources:
                raise ValueError("Original source already represented")
        if (
            len(self._records) >= self._max_records
            or self._used + len(raw) > self._max_bytes
        ):
            raise ValueError("Evidence budget exhausted")
        self._model.validate(json.loads(raw))
        if self._journal is not None:
            self._journal.append(record)
        self._records[key] = raw
        self._sources.update((s, key) for s in sources)
        self._used += len(raw)
        return True

    def infer(self):
        """Return a provisional MAP immediately, retaining all posterior modes.

        Exact ties use stable condition IDs solely for the representative. They
        remain explicit ties. No confidence/convergence gate delays a decision.
        """
        if canonical(self._model.definition) != self._definition:
            raise ValueError("Model changed; reconstruct explicitly from evidence")
        records = tuple(self._records[k] for k in sorted(self._records))
        likelihoods, used, waiting = self._model.evaluate(
            tuple(json.loads(r) for r in records)
        )
        if set(likelihoods) != set(self._priors):
            raise ValueError("Evaluate every declared condition")
        used = tuple(sorted(used))
        waiting = tuple(sorted(waiting))
        if (
            len(set(used)) != len(used)
            or len({k for k, _ in waiting}) != len(waiting)
            or set(used) & {k for k, _ in waiting}
            or set(used) | {k for k, _ in waiting} != set(self._records)
        ):
            raise ValueError("Account for every observation exactly once")
        logs = {}
        for key, prior in self._priors.items():
            value = float(likelihoods[key])
            if math.isnan(value) or value == math.inf:
                raise ValueError("Invalid joint log likelihood")
            logs[key] = math.log(prior) + value if prior else -math.inf
        peak = max(logs.values())
        if peak == -math.inf:
            probabilities, best, tied, state = (), None, (), "model-mismatch"
        else:
            weights = {k: math.exp(v - peak) for k, v in logs.items()}
            total = math.fsum(weights.values())
            probabilities = tuple((k, v / total) for k, v in weights.items())
            tied = tuple(k for k, value in logs.items() if value == peak)
            best = tied[0]
            state = "updated" if used else "prior"
        model_hash = hashlib.sha256(self._definition).hexdigest()
        basis = hashlib.sha256(
            canonical([model_hash, [json.loads(r) for r in records]])
        ).hexdigest()
        return Posterior(
            basis, model_hash, probabilities, best, tied, used, waiting, records, state
        )
