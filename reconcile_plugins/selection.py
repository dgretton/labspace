"""Caller-scheduled leased decisions through the existing Nestbox application API.

The configured policy owns interpretation. No policy, consistency gate, acquisition,
effect execution, authority configuration or private durable cache is invented here.
"""

import hashlib
import json
import math
import threading
import time
from dataclasses import dataclass

from nestbox.net.substrate import NoServer, NotGranted, Revoked, Timeout, Unreachable
from nestbox.schema import correspondence as validation
from nestbox.schema import model_pb2 as pb

from reconcile_plugins.inputs import InputReader


@dataclass(frozen=True)
class SelectionChoice:
    """A policy's COMPLETE selected set. None instead of a choice means hold."""

    claims: tuple[str, ...]
    reason: str


def _decision(inputs, choice, *, scope, author):
    if (
        not isinstance(choice, SelectionChoice)
        or type(choice.claims) is not tuple
        or len(choice.claims) > 10000
        or any(type(c) is not str for c in choice.claims)
        or len(set(choice.claims)) != len(choice.claims)
        or type(choice.reason) is not str
        or not choice.reason.strip()
        or len(choice.reason.encode()) > 2048
    ):
        raise ValueError(
            "Bounded complete selection and explicit policy reason required"
        )
    proposals = {
        value.id: value
        for record in inputs.claims
        for value in [pb.CorrespondenceClaim.FromString(record.data)]
    }
    if any(c not in proposals or proposals[c].domain != scope for c in choice.claims):
        raise ValueError("Selected proposal missing or belongs to another domain")
    claims = sorted(choice.claims)
    previous = (
        pb.ClaimSelection.FromString(inputs.selection) if inputs.selection else None
    )
    if previous and sorted(previous.claims) == claims:
        try:
            reason = json.loads(previous.reason)
        except ValueError:
            reason = None
        if (
            previous.reconciler == author
            and isinstance(reason, dict)
            and reason.get("policy_reason") == choice.reason
        ):
            return None  # Reading a retained value is not another write/endorsement.
    reason = json.dumps(
        {
            "domain": scope,
            "input_sha256": inputs.content_sha256,
            "policy_reason": choice.reason,
        },
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
    )
    selection = pb.ClaimSelection(
        reconciler=author,
        revision=previous.revision + 1 if previous else 1,
        previous=previous.id if previous else "",
        claims=claims,
        reason=reason,
    )
    selection.id = (
        "selection/"
        + hashlib.sha256(
            scope.encode() + b"\0" + selection.SerializeToString(deterministic=True)
        ).hexdigest()
    )
    validation.selection(selection)
    return selection


class SelectionReconciler:
    """One serialized writer per configured node/domain; no thread or sleep starts.

    Each step re-derives from the authority. Lost replies never queue a decision for
    replay. Local status reports the last operation, not a currently valid lease.
    The backend checks the exact lease again in the register write transaction.
    """

    def __init__(
        self,
        client,
        *,
        capabilities,
        standing,
        clock=time.monotonic,
        interval=1.0,
        maximum_age=5.0,
    ):
        if (
            type(interval) not in (int, float)
            or not math.isfinite(interval)
            or not 0.1 <= interval <= 10
            or standing not in ("always_on", "intermittent")
        ):
            raise ValueError("Explicit standing and interval in [0.1, 10] required")
        self._client, self._origin, self._scope = client, client.origin, client.scope
        self._reader = InputReader(client, clock=clock, maximum_age=maximum_age)
        self._caps, self._standing = capabilities, standing
        self._clock, self._interval, self._maximum_age = clock, interval, maximum_age
        self._lock = threading.RLock()
        self._lease = None
        self._next, self._delay = 0.0, 1.0
        self._blocked = False
        self._state, self._reason = "waiting", "No reconciliation step yet"
        self._attempt = None

    def status(self):
        with self._lock:
            # Called under the writer lock or independently; fields are detached scalars.
            return {
                "scope": self._scope,
                "origin": self._origin,
                "state": self._state,
                "reason": self._reason,
                "retry_after_seconds": max(0.0, self._next - self._clock()),
                "last_write": dict(self._attempt) if self._attempt else None,
                "input_delivery": self._reader.status()["delivery"],
                "estimate_consistency": "unknown",
                "meaning": "Last operation only; no current lease, acquisition freshness or numerical validity assertion",
            }

    def reconnect(self, client):
        with self._lock:
            self._reader.reconnect(client)  # Same node/domain; refusal is preserved.
            self._client, self._lease, self._next = client, None, 0.0

    def reopen(self):
        """Explicit recovery after inspecting/correcting a refused policy/history."""
        with self._lock:
            self._reader.reopen()
            self._lease = self._attempt = None
            self._blocked = False
            self._next, self._delay = 0.0, 1.0
            self._state, self._reason = (
                "waiting",
                "Explicit reopen; re-derivation required",
            )

    def step(self, policy):
        """policy(immutable_inputs) returns SelectionChoice or None (hold unchanged).

        Policy owns all competitors, correlated proposal groups and its numerical
        criteria. Selection chooses solve inputs; it never confirms a belief.
        """
        with self._lock:
            if self._blocked or self._clock() < self._next:
                return self.status()
            began = self._clock()
            self._next = began + self._interval
            try:
                if (self._client.origin, self._client.scope) != (
                    self._origin,
                    self._scope,
                ):
                    raise ValueError("Configured application binding changed")
                if getattr(policy, "scope", self._scope) != self._scope:
                    raise ValueError("Configured policy domain differs")
                if self._lease is None:
                    self._lease = self._client.claim_reconciler(
                        self._caps, self._standing
                    )
                    if self._lease is None:
                        self._delay = 1.0
                        self._state, self._reason = (
                            "not-holder",
                            "Responsibility unavailable",
                        )
                        return self.status()
                elif not self._client.renew_reconciler(self._lease):
                    self._lease = None
                    self._state, self._reason = (
                        "lease-lost",
                        "Renewal refused; no decision retained",
                    )
                    return self.status()
                read_status = self._reader.poll()
                inputs = self._reader.current_inputs()
                if inputs is None:
                    self._state, self._reason = "waiting-inputs", read_status["reason"]
                    if read_status["delivery"] in ("not-permitted", "refused"):
                        self._lease = self._attempt = None
                        self._blocked = read_status["delivery"] == "refused"
                        self._next = self._clock() + read_status["retry_after_seconds"]
                    return self.status()
                if (
                    self._attempt
                    and self._attempt["outcome"] == "unknown"
                    and inputs.selection
                    and pb.ClaimSelection.FromString(inputs.selection).id
                    == self._attempt["id"]
                ):
                    self._attempt = {**self._attempt, "outcome": "observed-in-register"}
                choice = policy(inputs)
                decision = (
                    _decision(inputs, choice, scope=self._scope, author=self._origin)
                    if choice is not None
                    else None
                )
                if not 0 <= self._clock() - began <= self._maximum_age:
                    raise Timeout("Policy exceeded age bound; no write attempted")
                if decision is None:
                    self._delay = 1.0
                    self._state = "held" if choice is None else "unchanged"
                    self._reason = "No register write; retained selection is historical"
                    return self.status()
                # A second actual authorized read detects inputs arriving during policy
                # evaluation. It is not an atomic snapshot or read/write transaction.
                latest = self._client.read_inputs(
                    max_records=10000, max_bytes=64 * 1024 * 1024
                )
                if latest.content_sha256 != inputs.content_sha256:
                    self._delay = 1.0
                    self._state, self._reason = (
                        "inputs-changed",
                        "Discarded decision; re-derive next step",
                    )
                    return self.status()
                if not 0 <= self._clock() - began <= self._maximum_age:
                    raise Timeout(
                        "Decision/read exceeded age bound; no write attempted"
                    )
                if not self._client.renew_reconciler(self._lease):
                    self._lease = None
                    self._state, self._reason = (
                        "lease-lost",
                        "Renewal refused before write",
                    )
                    return self.status()
                if not 0 <= self._clock() - began <= self._maximum_age:
                    raise Timeout(
                        "Renewal exceeded decision age bound; no write attempted"
                    )
                self._attempt = {
                    "id": decision.id,
                    "revision": decision.revision,
                    "outcome": "unknown",
                }
                self._client.select(decision, self._lease)
                self._attempt = {**self._attempt, "outcome": "acknowledged"}
                self._state, self._reason = (
                    "written",
                    "Complete selection acknowledged; not a belief confirmation",
                )
            except (NoServer, Unreachable, Timeout) as exc:
                self._lease = None
                self._state, self._reason = (
                    "disconnected",
                    f"{type(exc).__name__}: {exc}"[:512],
                )
                self._next = self._clock() + self._delay
                self._delay = min(30.0, self._delay * 2)
            except (NotGranted, Revoked) as exc:
                self._lease = self._attempt = None
                self._reader.reopen()  # Drop this component's owned input copies.
                self._state, self._reason = (
                    "not-permitted",
                    f"{type(exc).__name__}: {exc}"[:512],
                )
                self._next = self._clock() + 30.0
            except Exception as exc:  # noqa: BLE001 - explicit refusal, never queued replay
                self._lease = self._attempt = None
                self._blocked = True
                self._state, self._reason = (
                    "refused",
                    f"{type(exc).__name__}: {exc}"[:512],
                )
            else:
                self._delay = 1.0
            return self.status()
