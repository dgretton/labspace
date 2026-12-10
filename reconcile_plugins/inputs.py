"""Application read lifecycle over Nestbox's existing correspondence API.

No backend/channel operations, durable private cache, gate decisions or effects.
"""

import copy
import math
import threading
import time
from collections import Counter

from nestbox.net.substrate import (
    NoServer,
    NotGranted,
    Revoked,
    SchemaRejected,
    Timeout,
    Unreachable,
)
from nestbox.schema import model_pb2 as pb


class InputReader:
    """Serialize bounded reads and keep availability distinct from evidence age.

    Transient outages retain labelled history. Permission errors discard owned
    copies immediately. Rollback/rewrites require explicit reopen, never repair.
    """

    def __init__(
        self,
        client,
        *,
        clock=time.monotonic,
        maximum_age=5.0,
        max_records=10000,
        max_bytes=64 * 1024 * 1024,
    ):
        if (
            type(maximum_age) not in (int, float)
            or not math.isfinite(maximum_age)
            or not 0 < maximum_age <= 60
        ):
            raise ValueError("Positive read freshness bound up to 60 seconds required")
        if (
            type(max_records) is not int
            or not 1 <= max_records <= 10000
            or type(max_bytes) is not int
            or not 1 <= max_bytes <= 64 * 1024 * 1024
        ):
            raise ValueError("Bounded input record/byte limits required")
        self._client = client
        self._origin, self._scope = client.origin, client.scope
        self._clock, self._maximum_age = clock, maximum_age
        self._budgets = {"max_records": max_records, "max_bytes": max_bytes}
        self._lock = threading.RLock()
        self._last = self._summary = self._read_at = None
        self._next, self._delay = 0.0, 1.0
        self._state, self._reason = "waiting", "No permitted input read yet"
        self._blocked = False

    def _current(self):
        return (
            self._state == "available"
            and self._read_at is not None
            and 0 <= self._clock() - self._read_at <= self._maximum_age
        )

    def current_inputs(self):
        """Immutable addressed inputs only while this reader's last read is current.

        This says nothing about acquisition age, selected-claim validity or a solve.
        The caller owns any returned copies and their applicable disposal duties.
        """
        with self._lock:
            return self._last if self._current() else None

    def status(self):
        with self._lock:
            current = self._current()
            age = (
                None
                if self._read_at is None
                else max(0.0, self._clock() - self._read_at)
            )
            # The projection is detached: UI callers cannot mutate reader history.
            return {
                "scope": self._scope,
                "reader_origin": self._origin,
                "delivery": "stale"
                if self._state == "available" and not current
                else self._state,
                "reason": self._reason,
                "read_age_seconds": age,
                "maximum_age_seconds": self._maximum_age,
                "retry_after_seconds": max(0.0, self._next - self._clock()),
                "snapshot": copy.deepcopy(self._summary),
                "snapshot_current": current,
                "observation_recency": "unknown",
                "estimate_consistency": "unknown",
            }

    def reopen(self):
        """Explicitly forget a refused history baseline; grants are checked again."""
        with self._lock:
            self._clear()
            self._blocked = False
            self._state, self._reason = (
                "waiting",
                "Explicit reopen; waiting for a permitted read",
            )
            self._next, self._delay = 0.0, 1.0

    def reconnect(self, client):
        """Setup may replace a connection, but never the reader's origin/domain."""
        with self._lock:
            if client.origin != self._origin or client.scope != self._scope:
                raise ValueError("Replacement application client binding differs")
            self._client = client
            self._next = 0.0
            if not self._blocked:
                self._state, self._reason = (
                    "waiting",
                    "Replacement connection awaits a permitted read",
                )

    def _clear(self):
        self._last = self._summary = self._read_at = None

    def _progress(self, inputs):
        if self._last is None:
            return
        for channel in ("observations", "claims"):
            current = {(r.origin, r.sequence): r.data for r in getattr(inputs, channel)}
            if any(
                current.get((r.origin, r.sequence)) != r.data
                for r in getattr(self._last, channel)
            ):
                raise ValueError(
                    "Input history shrank or changed; explicit reopen required"
                )
        old_raw, new_raw = self._last.selection, inputs.selection
        if old_raw is None or old_raw == new_raw:
            return
        if new_raw is None:
            raise ValueError("Selection disappeared; explicit reopen required")
        old, new = (
            pb.ClaimSelection.FromString(old_raw),
            pb.ClaimSelection.FromString(new_raw),
        )
        if (
            new.revision <= old.revision
            or new.id == old.id
            or (new.revision == old.revision + 1 and new.previous != old.id)
        ):
            raise ValueError(
                "Selection rolled back or changed at its revision; explicit reopen required"
            )
        # A fresh authorized register read may legitimately skip intervening revisions.

    def poll(self, *, refresh=False):
        """One scheduled synchronous read; no thread, sleep or effects are started."""
        with self._lock:
            if self._blocked or (
                self._clock() < self._next
                and not (refresh and self._state == "available")
            ):
                return self.status()
            began = self._clock()
            try:
                if (
                    self._client.origin != self._origin
                    or self._client.scope != self._scope
                ):
                    raise ValueError("Configured application client binding changed")
                inputs = self._client.read_inputs(**self._budgets)
                if not 0 <= self._clock() - began <= self._maximum_age:
                    raise Timeout("Input read exceeded the reply-age bound")
                self._progress(inputs)
                summary = project(inputs)
            except (NoServer, Unreachable, Timeout) as exc:
                self._state, self._reason = (
                    "disconnected",
                    f"{type(exc).__name__}: {exc}"[:512],
                )
                self._next = self._clock() + self._delay
                self._delay = min(30.0, 2 * self._delay)
            except (NotGranted, Revoked) as exc:
                self._clear()
                self._state, self._reason = (
                    "not-permitted",
                    f"{type(exc).__name__}: {exc}"[:512],
                )
                self._next = self._clock() + 30.0
            except (SchemaRejected, ValueError) as exc:
                self._clear()
                self._state, self._reason = (
                    "refused",
                    f"{type(exc).__name__}: {exc}"[:512],
                )
                self._blocked = True
            except Exception as exc:  # noqa: BLE001 - visible refusal, no silent partial snapshot
                self._clear()
                self._state, self._reason = (
                    "refused",
                    f"{type(exc).__name__}: {exc}"[:512],
                )
                self._blocked = True
            else:
                self._last, self._summary, self._read_at = (
                    inputs,
                    summary,
                    self._clock(),
                )
                self._state = "available"
                self._reason = "Permitted input read; acquisition age and estimate consistency remain unknown"
                self._next, self._delay = self._clock() + 1.0, 1.0
            return self.status()


def project(inputs):
    """Bounded delivery projection; never interpret known inputs as valid claims."""
    contexts = Counter()
    mapped, points = 0, 0
    for record in inputs.observations:
        value = pb.Observation.FromString(record.data)
        contexts[
            (
                record.origin,
                value.native_frame,
                value.reference,
                value.clock,
                value.session,
            )
        ] += 1
        mapped += value.HasField("acquired_ns")
        points += len(value.samples)
    claims = {pb.CorrespondenceClaim.FromString(r.data).id for r in inputs.claims}
    selection = None
    if inputs.selection is not None:
        value = pb.ClaimSelection.FromString(inputs.selection)
        missing = sorted(set(value.claims) - claims)
        selection = {
            "id": value.id,
            "revision": value.revision,
            "origin": value.reconciler,
            "selected_count": len(value.claims),
            "missing_claim_count": len(missing),
            "missing_claim_ids": missing[:32],
            "meaning": "Retained authorized register; current-holder endorsement and numerical validity not established",
        }
    return {
        "content_sha256": inputs.content_sha256,
        "observations": len(inputs.observations),
        "samples": points,
        "claims": len(inputs.claims),
        "mapped_observations": mapped,
        "native_clock_only_observations": len(inputs.observations) - mapped,
        "reference_context_count": len(contexts),
        "detail_limit": 32,
        "reference_contexts": [
            {
                "origin": key[0],
                "native_frame": key[1],
                "reference": key[2],
                "clock": key[3],
                "acquisition_session": key[4],
                "observations": count,
            }
            for key, count in sorted(contexts.items())[:32]
        ],
        "selection": selection,
    }
