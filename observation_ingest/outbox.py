"""Single-writer application queue; only observation delivery is retryable here."""

import fcntl
import os
import sqlite3
import time
from pathlib import Path

from nestbox.net.substrate import NoServer, RecordContext, Timeout, Unreachable
from nestbox.schema import correspondence as validation
from nestbox.schema import model_pb2 as pb

from .receipts import (
    PACKET_BYTES,
    RECEIPT_BYTES,
    bounded_read,
    canonical,
    decode,
    decode_packet,
    digest,
    observation,
    text,
)

MAX_BYTES = 64 * 1024 * 1024
MAX_RECORDS = 10000


class ObservationOutbox:
    """Persist before delivery. Setup injects the existing Nestbox application client.

    A queue belongs to one origin/domain; acquisition sessions and XR references
    are data within it. No grants, claims, selections, commands or estimate cache.
    """

    def __init__(
        self,
        path,
        *,
        origin,
        scope,
        max_bytes=MAX_BYTES,
        max_records=MAX_RECORDS,
        clock=time.monotonic,
    ):
        text(origin)
        text(scope)
        if (
            type(max_bytes) is not int
            or type(max_records) is not int
            or not 1 <= max_bytes <= MAX_BYTES
            or not 1 <= max_records <= MAX_RECORDS
        ):
            raise ValueError("Bounded positive queue limits required")
        self.path = Path(path).resolve()
        self._origin, self._scope = origin, scope
        self._clock = clock
        self.max_bytes, self.max_records = max_bytes, max_records
        self._lock = self.path.with_suffix(self.path.suffix + ".lock").open("a+b")
        self._db = None
        self._status, self._error = "not-contacted", None
        self._next, self._delay = 0.0, 1.0
        try:
            fcntl.flock(self._lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            existed = self.path.exists()
            if existed and self.path.stat().st_size == 0:
                raise ValueError("Existing empty file is not an initialized queue")
            self._db = sqlite3.connect(self.path, timeout=0)
            self._db.execute("PRAGMA synchronous=FULL")
            binding = canonical(
                {
                    "format": "labspace-observation-outbox-v1",
                    "origin": origin,
                    "scope": scope,
                    "max_bytes": max_bytes,
                    "max_records": max_records,
                }
            )
            if not existed:
                with self._db:
                    self._db.execute("BEGIN IMMEDIATE")
                    self._db.execute(
                        "CREATE TABLE metadata (binding BLOB NOT NULL, blocked TEXT)"
                    )
                    self._db.execute(
                        "INSERT INTO metadata VALUES (?, NULL)", (binding,)
                    )
                    self._db.execute(
                        "CREATE TABLE packets (id TEXT PRIMARY KEY, raw BLOB NOT NULL, receipt BLOB NOT NULL)"
                    )
                    self._db.execute(
                        "CREATE TABLE observations (local INTEGER PRIMARY KEY, source TEXT UNIQUE NOT NULL, id TEXT UNIQUE NOT NULL, raw BLOB NOT NULL, audit BLOB NOT NULL, sha TEXT NOT NULL, remote INTEGER UNIQUE)"
                    )
                    self._db.execute(
                        "CREATE TABLE shared (id TEXT PRIMARY KEY, covariance BLOB NOT NULL)"
                    )
                    self._db.execute(
                        "CREATE TABLE sources (source TEXT NOT NULL, packet TEXT NOT NULL, PRIMARY KEY(source,packet))"
                    )
                    self._db.execute("PRAGMA user_version=1")
                directory = os.open(self.path.parent, os.O_RDONLY)
                try:
                    os.fsync(directory)
                finally:
                    os.close(directory)
            if self._db.execute("PRAGMA user_version").fetchone()[
                0
            ] != 1 or self._db.execute("SELECT binding FROM metadata").fetchall() != [
                (binding,)
            ]:
                raise ValueError("Queue binding/schema changed; no implicit migration")
            if self._db.execute("PRAGMA quick_check").fetchall() != [("ok",)]:
                raise ValueError("Queue integrity check failed")
            self._identity = (self.path.stat().st_dev, self.path.stat().st_ino)
            self._check_budget()
        except BaseException:
            self.close()
            raise

    @property
    def origin(self):
        return self._origin

    @property
    def scope(self):
        return self._scope

    def _ready(self):
        if self._db is None:
            raise ValueError("Queue is closed")
        st = self.path.stat()
        if (st.st_dev, st.st_ino) != self._identity:
            raise ValueError("Queue file replaced; explicit inspection required")

    def _check_budget(self):
        total = self._db.execute(
            "SELECT (SELECT COALESCE(SUM(length(raw)+length(receipt)),0) FROM packets) + "
            "(SELECT COALESCE(SUM(length(raw)+length(audit)),0) FROM observations) + "
            "(SELECT COALESCE(SUM(length(covariance)),0) FROM shared)"
        ).fetchone()[0]
        counts = [
            self._db.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]
            for table in ("packets", "observations", "shared")
        ]
        if total > self.max_bytes or max(counts) > self.max_records:
            raise ValueError(
                "Queue payload/count budget exhausted; accepted history retained"
            )

    def ingest_packet(self, path, receipt_path, *, session, owner, uncertainties):
        """Explicit local files; same byte/receipt/atomic checks as collector ingress."""
        self._ready()
        return self.ingest_packet_bytes(
            bounded_read(path, PACKET_BYTES),
            bounded_read(receipt_path, RECEIPT_BYTES),
            session=session,
            owner=owner,
            uncertainties=uncertainties,
        )

    def ingest_packet_bytes(self, raw, receipt, *, session, owner, uncertainties):
        """Explicit row-id -> uncertainty selection, atomically accepted or refused.

        Exact packets/receipts and original selected rows are retained. Selecting
        an event, arm row or incomplete hand refuses; unrelated rows are not inputs.
        """
        self._ready()
        if (
            not isinstance(uncertainties, dict)
            or not 1 <= len(uncertainties) <= 100
            or len(canonical(uncertainties)) > PACKET_BYTES
        ):
            raise ValueError("Bounded explicit row uncertainty selection required")
        # Detach caller-owned structures before deriving anything.
        uncertainties = decode(canonical(uncertainties))
        raw, ack, packet = decode_packet(raw, receipt, session=session, owner=owner)
        packet_id = digest([self.origin, session, owner, packet["seq"]])
        rows = {r["id"]: r for r in packet["records"] if "id" in r}
        if not set(uncertainties) <= set(rows):
            raise ValueError("Selected row missing from receipted packet")
        source_owners = {}
        for previous in self.observations():
            value = pb.Observation.FromString(previous)
            for sample in value.samples:
                for original in sample.provenance.source_ids:
                    source_owners[original] = value.id
        records = []
        for row in packet["records"]:  # stable original acquisition order
            if row.get("id") not in uncertainties:
                continue
            if row.get("session") != session:
                raise ValueError("Selected row differs from packet session")
            noise = uncertainties[row["id"]]
            source, encoded = observation(
                row, noise, origin=self.origin, scope=self.scope
            )
            value = pb.Observation.FromString(encoded)
            for sample in value.samples:
                for original in sample.provenance.source_ids:
                    if source_owners.get(original, value.id) != value.id:
                        raise ValueError(
                            "Original source repeated under a different observation"
                        )
                    source_owners[original] = value.id
            audit = canonical({"row": row, "uncertainty": noise})
            records.append((source, encoded, audit))
        added = 0
        with self._db:
            self._db.execute("BEGIN IMMEDIATE")
            old = self._db.execute(
                "SELECT raw,receipt FROM packets WHERE id=?", (packet_id,)
            ).fetchone()
            if old is not None and old != (raw, ack):
                raise ValueError("Previously accepted packet identity changed")
            self._db.execute(
                "INSERT OR IGNORE INTO packets VALUES (?,?,?)", (packet_id, raw, ack)
            )
            for source, encoded, audit in records:
                self._db.execute(
                    "INSERT OR IGNORE INTO sources VALUES (?,?)", (source, packet_id)
                )
                value = pb.Observation.FromString(encoded)
                old = self._db.execute(
                    "SELECT local,raw,audit,sha FROM observations WHERE source=? OR id=?",
                    (source, value.id),
                ).fetchone()
                if old is not None:
                    local, previous, previous_audit, checksum = old
                    if digest([previous.hex(), previous_audit.hex()]) != checksum:
                        raise ValueError("Stored observation checksum changed")
                    previous_details = decode(previous_audit)
                    wire_audit = {
                        "format": "explicit-observation-v1",
                        "origin": self.origin,
                    }
                    if previous != encoded or (
                        previous_details != wire_audit
                        and {
                            k: v
                            for k, v in previous_details.items()
                            if k != "prior_ingress"
                        }
                        != decode(audit)
                    ):
                        raise ValueError(
                            "Original observation identity reused with changed data/model"
                        )
                    if previous_details == wire_audit:
                        # Explicitly attaching a matching receipt adds audit only.
                        # Keep the earlier wire audit, bytes, delivery sequence and ID.
                        audit = canonical(
                            {**decode(audit), "prior_ingress": wire_audit}
                        )
                        self._db.execute(
                            "UPDATE observations SET source=?,audit=?,sha=? WHERE local=?",
                            (
                                source,
                                audit,
                                digest([encoded.hex(), audit.hex()]),
                                local,
                            ),
                        )
                    continue
                for sample in value.samples:
                    for shared in sample.shared_noise:
                        cov = shared.covariance.SerializeToString(deterministic=True)
                        prior = self._db.execute(
                            "SELECT covariance FROM shared WHERE id=?", (shared.id,)
                        ).fetchone()
                        if prior is not None and prior[0] != cov:
                            raise ValueError(
                                "Shared error identity reused with changed covariance"
                            )
                        self._db.execute(
                            "INSERT OR IGNORE INTO shared VALUES (?,?)",
                            (shared.id, cov),
                        )
                self._db.execute(
                    "INSERT INTO observations(source,id,raw,audit,sha) VALUES (?,?,?,?,?)",
                    (
                        source,
                        value.id,
                        encoded,
                        audit,
                        digest([encoded.hex(), audit.hex()]),
                    ),
                )
                added += 1
            self._check_budget()
        return added

    def status(self):
        self._ready()
        total, delivered = self._db.execute(
            "SELECT COUNT(*),COUNT(remote) FROM observations"
        ).fetchone()
        blocked = self._db.execute("SELECT blocked FROM metadata").fetchone()[0]
        return {
            "state": "blocked" if blocked else self._status,
            "error": blocked or self._error,
            "queued": total,
            "delivered": delivered,
            "pending": total - delivered,
            "retry_after_seconds": max(0.0, self._next - self._clock()),
        }

    def observations(self):
        """Exact owned measurement bytes, including pending delivery, after validation.

        This is application-owned research history, not a cache of remote reads.
        No frame, time or uncertainty conversion is performed.
        """
        self._ready()
        self._check_budget()
        rows = self._db.execute(
            "SELECT id,raw,audit,sha FROM observations ORDER BY local"
        ).fetchall()
        for key, raw, audit, sha in rows:
            value = pb.Observation.FromString(raw)
            if (
                value.id != key
                or value.origin != self.origin
                or validation.observation(value) != raw
                or digest([raw.hex(), audit.hex()]) != sha
            ):
                raise ValueError("Stored observation identity/checksum changed")
        return tuple(raw for _, raw, _, _ in rows)

    def ingest_observation(self, raw):
        """Accept an explicit existing wire observation, with no inferred sensor model.

        Trusted collectors supply original identities, coordinates, clocks and full
        uncertainty. This does not claim a packet receipt or sensor authentication.
        Exact duplicates deduplicate across ingress methods; changed reuse refuses.
        """
        return self._ingest_observation(raw)

    def ingest_webxr(self, raw):
        """Retain exact original browser request and wire observation atomically."""
        from .webxr import observation as webxr_observation

        encoded, value = webxr_observation(raw, origin=self.origin, scope=self.scope)
        audit = {"format": "current-webxr-v1", "request_hex": raw.hex()}
        added = self._ingest_observation(encoded, audit=audit)
        return added, value

    def _ingest_observation(self, raw, *, audit=None):
        self._ready()
        if type(raw) is not bytes or not 0 < len(raw) <= PACKET_BYTES:
            raise ValueError("Explicit observation bytes, at most 2 MiB, required")
        value = pb.Observation.FromString(raw)
        if validation.observation(value) != raw or value.origin != self.origin:
            raise ValueError("Canonical observation and configured origin required")
        sources = [s for sample in value.samples for s in sample.provenance.source_ids]
        if len(sources) != len(set(sources)):
            raise ValueError("Repeated original source within observation")
        for previous in self.observations():
            old = pb.Observation.FromString(previous)
            if old.id == value.id:
                if previous != raw:
                    raise ValueError("Original observation identity changed")
                if audit is not None:
                    row = self._db.execute(
                        "SELECT audit FROM observations WHERE id=?", (value.id,)
                    ).fetchone()
                    old_audit = decode(row[0])
                    wire_audit = {
                        "format": "explicit-observation-v1",
                        "origin": self.origin,
                    }
                    if old_audit == wire_audit:
                        enriched = canonical({**audit, "prior_ingress": wire_audit})
                        with self._db:
                            self._db.execute(
                                "UPDATE observations SET audit=?,sha=? WHERE id=?",
                                (
                                    enriched,
                                    digest([raw.hex(), enriched.hex()]),
                                    value.id,
                                ),
                            )
                            self._check_budget()
                    elif {
                        k: v for k, v in old_audit.items() if k != "prior_ingress"
                    } != audit:
                        raise ValueError("Original capture audit changed")
                return False
            if set(sources).intersection(
                s for sample in old.samples for s in sample.provenance.source_ids
            ):
                raise ValueError(
                    "Original source repeated under a different observation"
                )
        audit = canonical(
            audit
            if audit is not None
            else {"format": "explicit-observation-v1", "origin": self.origin}
        )
        with self._db:
            self._db.execute("BEGIN IMMEDIATE")
            for sample in value.samples:
                for shared in sample.shared_noise:
                    cov = shared.covariance.SerializeToString(deterministic=True)
                    previous = self._db.execute(
                        "SELECT covariance FROM shared WHERE id=?", (shared.id,)
                    ).fetchone()
                    if previous is not None and previous[0] != cov:
                        raise ValueError("Shared error covariance changed")
                    self._db.execute(
                        "INSERT OR IGNORE INTO shared VALUES (?,?)", (shared.id, cov)
                    )
            self._db.execute(
                "INSERT INTO observations(source,id,raw,audit,sha) VALUES (?,?,?,?,?)",
                (
                    "explicit/" + value.id,
                    value.id,
                    raw,
                    audit,
                    digest([raw.hex(), audit.hex()]),
                ),
            )
            self._check_budget()
        return True

    def resume(self):
        """Explicitly retry after a corrected binding/permission/schema problem."""
        self._ready()
        with self._db:
            self._db.execute("UPDATE metadata SET blocked=NULL")
        self._next, self._delay = 0.0, 1.0
        self._status, self._error = "not-contacted", None

    def pump(self, client, *, limit=16):
        """One bounded delivery step; caller schedules future steps, no worker/sleep.

        Only transient service errors back off automatically. Exact observation
        bytes repeat after an unknown acknowledgement, relying on the configured
        backend's stable append identity. No command or selection replay exists.
        """
        self._ready()
        if client.origin != self.origin or client.scope != self.scope:
            raise ValueError(
                "Configured Nestbox client differs from durable queue binding"
            )
        if type(limit) is not int or not 1 <= limit <= 128:
            raise ValueError("Delivery step needs a limit in 1..128")
        if self.status()["state"] == "blocked" or self._clock() < self._next:
            return self.status()
        rows = self._db.execute(
            "SELECT local,raw,audit,sha FROM observations WHERE remote IS NULL ORDER BY local LIMIT ?",
            (limit,),
        ).fetchall()
        for local, raw, audit, sha in rows:
            try:
                if digest([raw.hex(), audit.hex()]) != sha:
                    raise ValueError("Stored observation checksum changed")
                value = pb.Observation.FromString(raw)
                sequence = client.append_observation(
                    value,
                    context=RecordContext(
                        acquired_ns=value.acquired_ns
                        if value.HasField("acquired_ns")
                        else None
                    ),
                )
                if type(sequence) is not int or not 1 <= sequence < 2**63:
                    raise ValueError("Invalid Nestbox acknowledgement sequence")
                self._ready()
                with self._db:
                    self._db.execute(
                        "UPDATE observations SET remote=? WHERE local=? AND remote IS NULL",
                        (sequence, local),
                    )
            except (NoServer, Unreachable, Timeout) as exc:
                self._status, self._error = (
                    "disconnected",
                    f"{type(exc).__name__}: {exc}",
                )
                self._next = self._clock() + self._delay
                self._delay = min(30.0, self._delay * 2)
                break
            except Exception as exc:  # noqa: BLE001 - unexpected delivery failures latch visibly; never retry silently
                message = f"{type(exc).__name__}: {exc}"[:4096]
                with self._db:
                    self._db.execute("UPDATE metadata SET blocked=?", (message,))
                break
            else:
                self._status, self._error = "acknowledged", None
                self._delay, self._next = 1.0, 0.0
        return self.status()

    def delivered(self):
        """Original observation IDs and acknowledged sequences, not current claims."""
        self._ready()
        return tuple(
            self._db.execute(
                "SELECT id,remote FROM observations WHERE remote IS NOT NULL ORDER BY local"
            )
        )

    def close(self):
        if self._db is not None:
            self._db.close()
            self._db = None
        self._lock.close()

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.close()
