"""One serialized application workflow over the existing Nestbox client.

Explicit receipt admission/preparation, durable delivery, complete catalog policy,
leased selection and exact-basis estimates. No capture, effects or gate confirmation.
"""

import hashlib
import json
import math
import threading
import time
from pathlib import Path

from nestbox.net.spatial_aligner import StaleWork
from nestbox.net.substrate import NoServer, Timeout, Unreachable
from nestbox.solver.spatial import SpatialGraph

from observation_ingest import ObservationOutbox
from observation_ingest.receipts import canonical
from reconcile_plugins.inputs import InputReader
from reconcile_plugins.prepared import validate_prepared
from reconcile_plugins.proposal_outbox import ProposalOutbox
from reconcile_plugins.proposals import DeclaredSiteProposer
from reconcile_plugins.selection import SelectionReconciler
from reconcile_plugins.site_selection import DeclaredSiteSelection


class SiteRuntime:
    """Single calling thread, one writer per node/domain, explicit owned queues.

    Setup supplies the existing client, complete site policy/definition and current
    ordinary-research retention permission. No grants or defaults are provisioned.
    Closing stops local work; the role expires under its configured authority TTL.
    """

    def __init__(
        self,
        client,
        *,
        observation_path,
        proposal_path,
        config,
        gate_policy,
        binding,
        definition,
        capabilities,
        standing,
        observation_limit=16,
        proposal_limit=3,
        maximum_age=5.0,
        max_iterations=100,
        clock=time.monotonic,
    ):
        if Path(observation_path).resolve() == Path(proposal_path).resolve():
            raise ValueError(
                "Separate explicitly owned application queue paths required"
            )
        if (
            type(observation_limit) is not int
            or not 1 <= observation_limit <= 128
            or type(proposal_limit) is not int
            or not 1 <= proposal_limit <= 16
            or type(max_iterations) is not int
            or not 0 <= max_iterations <= 1000
            or type(maximum_age) not in (int, float)
            or not math.isfinite(maximum_age)
            or not 0 < maximum_age <= 60
        ):
            raise ValueError("Bounded delivery/iteration/age settings required")
        if type(definition) is not bytes or not 0 < len(definition) <= 2 * 1024 * 1024:
            raise ValueError("At most 2 MiB exact definition required")
        self._config = json.loads(canonical(config))
        self._gate_policy = json.loads(canonical(gate_policy))
        self._binding = json.loads(canonical(binding))
        self._proposer = DeclaredSiteProposer(config, gate_policy, binding)
        if (
            client.scope != binding["domain"]
            or hashlib.sha256(definition).hexdigest() != binding["definition_sha256"]
        ):
            raise ValueError("Configured client/definition binding differs")
        # Validate the public generic model without reading an authority or solving.
        graph = SpatialGraph.from_definition(definition)
        try:
            if (graph.evidence.domain, graph.evidence.epoch.id) != (
                client.scope,
                binding["epoch_id"],
            ):
                raise ValueError("Definition domain/epoch differs from site binding")
        finally:
            graph.seal_private_history()
        self._client, self._origin, self._scope = client, client.origin, client.scope
        self._definition, self._clock = definition, clock
        self._maximum_age, self._iterations = maximum_age, max_iterations
        self._observation_limit, self._proposal_limit = (
            observation_limit,
            proposal_limit,
        )
        self._thread, self._busy, self._closed = threading.get_ident(), False, False
        self._blocked, self._next, self._delay = False, 0.0, 1.0
        self._state, self._reason = "waiting", "No application step yet"
        self._estimate, self._computed_at = None, None
        self._observations = self._proposals = None
        self._reader = InputReader(client, maximum_age=maximum_age, clock=clock)
        self._selection = SelectionReconciler(
            client,
            capabilities=capabilities,
            standing=standing,
            maximum_age=maximum_age,
            clock=clock,
        )
        try:
            self._observations = ObservationOutbox(
                observation_path,
                origin=self._origin,
                scope=self._scope,
            )
            self._proposals = ProposalOutbox(
                proposal_path,
                origin=self._origin,
                scope=self._scope,
                max_batches=128,
                clock=clock,
            )
            self._catalog()  # All retained preparations must validate before any write.
        except BaseException:
            self.close()
            raise

    def _ready(self):
        if self._closed or threading.get_ident() != self._thread or self._busy:
            raise RuntimeError(
                "Open runtime requires its one non-reentrant calling thread"
            )

    def _catalog(self, extra=()):
        batches = tuple(self._proposals.load(i) for i in self._proposals.batch_ids())
        return DeclaredSiteSelection(
            self._config,
            self._gate_policy,
            self._binding,
            batches + extra,
        )

    def ingest_packet(self, path, receipt_path, *, session, owner, uncertainties):
        """Explicit verified admission, durable before return; no delivery yet."""
        self._ready()
        return self._observations.ingest_packet(
            path,
            receipt_path,
            session=session,
            owner=owner,
            uncertainties=uncertainties,
        )

    def prepare(self, *, packets, windows, uncertainties):
        """Explicit numerical preparation after observation delivery/read catch-up.

        No recipe scan or offline gate recomputation. Accepted prepared work is
        durable; a crash before queue acceptance requires explicit preparation again.
        """
        self._ready()
        if self._blocked:
            raise ValueError(
                "Inspect/correct and explicitly resume the refused runtime"
            )
        self._busy = True
        try:
            self._reader.poll()
            batch = self._proposer.prepare(
                self._reader,
                packets=packets,
                windows=windows,
                uncertainties=uncertainties,
            )
            return self._enqueue(batch)
        finally:
            self._busy = False

    def enqueue(self, batch):
        """Accept only work matching the entire configured catalog policy."""
        self._ready()
        if self._blocked:
            raise ValueError("Runtime is refused; explicit resume required")
        return self._enqueue(batch)

    def _enqueue(self, batch):
        # A semantic repeat need not consume a second catalog slot/byte budget.
        # Validate both retained policy and candidate; the queue checks exact
        # semantic identity before preserving the first audit on a duplicate.
        audit, _ = validate_prepared(batch)
        if audit["id"] in self._proposals.batch_ids():
            self._catalog()
            DeclaredSiteSelection(
                self._config, self._gate_policy, self._binding, (batch,)
            )
        else:
            self._catalog((batch,))
        return self._proposals.enqueue(batch)

    def batch_ids(self):
        self._ready()
        return self._proposals.batch_ids()

    def record_beliefs(self, batch_id, core):
        """Explicit historical hypotheses only; may leave an idempotent prefix."""
        self._ready()
        self._busy = True
        try:
            return self._proposals.load(batch_id).record_beliefs(core)
        finally:
            self._busy = False

    def _current_estimate(self):
        inputs = self._reader.current_inputs()
        return (
            self._estimate
            if not self._blocked
            and inputs is not None
            and self._estimate is not None
            and self._estimate.matches_basis(
                inputs,
                domain=self._scope,
                definition=self._definition,
            )
            else None
        )

    def current_estimate(self):
        """Private immutable copy, bound to the reader's last age-limited read.

        No current-holder, acquisition recency, continuous permission or consistency
        promise. Identical rereads can revalidate the basis without rerunning a solve.
        """
        self._ready()
        return self._current_estimate()

    def status(self):
        self._ready()
        return self._status()

    def _status(self):
        estimate = self._current_estimate()
        return {
            "state": self._state,
            "reason": self._reason,
            "origin": self._origin,
            "scope": self._scope,
            "retry_after_seconds": max(0.0, self._next - self._clock()),
            "observations": self._observations.status(),
            "proposals": self._proposals.status(),
            "inputs": self._reader.status(),
            "selection": self._selection.status(),
            "estimate": None
            if estimate is None
            else {
                "state": estimate.state,
                "input_sha256": estimate.input_sha256,
                "definition_sha256": estimate.definition_sha256,
                "computed_age_seconds": max(0.0, self._clock() - self._computed_at),
                "solver_status": estimate.result.status if estimate.result else None,
                "waiting_for": sorted(
                    {
                        reason
                        for s in estimate.evidence.statuses
                        for reason in s.waiting_for
                    }
                )[:32],
                "meaning": "Calculation bound to last authorized input read; computation age is not observation age",
            },
            "estimate_consistency": "unknown",
            "observation_recency": "unknown",
        }

    def reconnect(self, client):
        self._ready()
        if (client.origin, client.scope) != (self._origin, self._scope):
            raise ValueError("Replacement node/domain differs")
        self._reader.reconnect(client)
        self._selection.reconnect(client)
        self._client, self._estimate, self._next = client, None, 0.0

    def resume(self):
        """Explicit recovery after correction; clears read baselines and latches."""
        self._ready()
        self._catalog()
        self._observations.resume()
        self._proposals.resume()
        self._reader.reopen()
        self._selection.reopen()
        self._estimate = None
        self._blocked, self._next, self._delay = False, 0.0, 1.0
        self._state, self._reason = "waiting", "Explicit resume; re-derivation required"

    def step(self):
        self._ready()
        if self._blocked or self._clock() < self._next:
            return self._status()
        self._busy = True
        try:
            self._next = self._clock() + 1.0
            if (self._client.origin, self._client.scope) != (self._origin, self._scope):
                raise ValueError("Configured application binding changed")
            policy = self._catalog()
            observations_before = self._observations.status()["delivered"]
            observed = self._observations.pump(
                self._client, limit=self._observation_limit
            )
            if observed["state"] == "blocked":
                raise ValueError("Observation queue blocked: " + observed["error"])
            read = self._reader.poll()
            if self._reader.current_inputs() is None:
                self._estimate = None
                if read["delivery"] in {"not-permitted", "refused"}:
                    raise ValueError(
                        "Input reader " + read["delivery"] + ": " + read["reason"]
                    )
                self._state, self._reason = "waiting-inputs", read["reason"]
                self._next = self._clock() + max(1.0, read["retry_after_seconds"])
                return self._status()
            before = self._proposals.status()["delivered"]
            delivered = self._proposals.pump(
                self._client, self._reader, limit=self._proposal_limit
            )
            if delivered["state"] == "blocked":
                raise ValueError("Proposal queue blocked: " + delivered["error"])
            selection = self._selection.step(policy)
            if selection["state"] in {"refused", "not-permitted"} or selection[
                "input_delivery"
            ] in {"refused", "not-permitted"}:
                raise ValueError(
                    "Selection " + selection["state"] + ": " + selection["reason"]
                )
            if (
                selection["state"] not in {"unchanged", "held", "not-holder"}
                or delivered["delivered"] != before
                or observed["delivered"] != observations_before
            ):
                self._estimate = None
                self._state, self._reason = "waiting-selection", selection["reason"]
                return self._status()
            if self._current_estimate() is None:
                self._estimate = None
                estimate = self._client.estimate_current(
                    self._definition,
                    max_iterations=self._iterations,
                    maximum_age_seconds=self._maximum_age,
                )
                # The independent reader also checks history. Do not replace its
                # baseline with result bytes, or silently bypass a refused history.
                if not estimate.matches_basis(
                    self._reader.current_inputs(),
                    domain=self._scope,
                    definition=self._definition,
                ):
                    raise StaleWork(
                        "Estimate and application reader need another catch-up"
                    )
                self._estimate, self._computed_at = estimate, self._clock()
            self._state, self._reason = (
                "available",
                "Delivery/selection/estimate basis inspected; consistency unknown",
            )
            self._delay = 1.0
        except (NoServer, Unreachable, Timeout, StaleWork) as exc:
            self._estimate = None
            self._state, self._reason = (
                "disconnected",
                f"{type(exc).__name__}: {exc}"[:512],
            )
            self._next = self._clock() + self._delay
            self._delay = min(30.0, self._delay * 2)
        except Exception as exc:  # noqa: BLE001 - visible latch, no saved decision retry
            self._estimate = None
            self._blocked = True
            self._state, self._reason = "refused", f"{type(exc).__name__}: {exc}"[:512]
            # The aggregate latch remains until explicit resume. Drop both readers'
            # copies even when a later component learned of permission/history loss.
            self._reader.reopen()
            self._selection.reopen()
        finally:
            self._busy = False
        return self._status()

    def close(self):
        if threading.get_ident() != self._thread or self._busy:
            raise RuntimeError("Only the idle owning thread may close this runtime")
        self._estimate = None
        self._reader.reopen()
        self._selection.reopen()
        for queue in (self._proposals, self._observations):
            if queue is not None:
                queue.close()
        self._closed = True

    def __enter__(self):
        self._ready()
        return self

    def __exit__(self, *_):
        self.close()
