"""Durable ordinary-research proposal delivery through the existing app client.

Only prepared historical hypotheses are retried. Selections, journal events and
effects are never replayed by this queue. The caller schedules synchronous steps.
"""

import base64
import fcntl
import hashlib
import os
import sqlite3
import time
from pathlib import Path

from nestbox.correspondence import InputRecord
from nestbox.net.substrate import NoServer, Timeout, Unreachable
from nestbox.schema import correspondence as validation
from nestbox.schema import model_pb2 as pb

from observation_ingest.receipts import canonical, decode, digest, text
from reconcile_plugins.proposals import MAX_PREPARED_BYTES, SiteProposals

MAX_BYTES = 64 * 1024 * 1024
MAX_BATCHES = 1000
MAX_ENCODED_BATCH = 24 * 1024 * 1024


def _validate(batch):
    """Validate transport material; do not rerun or certify the numerical gates."""
    if not isinstance(batch, SiteProposals):
        raise TypeError("Prepared SiteProposals required")
    text(batch.scope)
    text(batch.author)
    if (
        type(batch.claims) is not tuple
        or len(batch.claims) > 3
        or type(batch.observations) is not tuple
        or not 1 <= len(batch.observations) <= 192
    ):
        raise ValueError("Bounded prepared claims and observations required")
    blobs = [batch.audit_json, batch.events_json, *batch.claims]
    for r in batch.observations:
        if (
            not isinstance(r, InputRecord)
            or type(r.sequence) is not int
            or not 1 <= r.sequence < 2**63
        ):
            raise ValueError("Original addressed observations required")
        text(r.origin)
        blobs.append(r.data)
    if (
        any(type(b) is not bytes for b in blobs)
        or sum(map(len, blobs)) > MAX_PREPARED_BYTES
    ):
        raise ValueError("Prepared payload budget/type refused")
    audit, events = decode(batch.audit_json), decode(batch.events_json)
    if (
        not isinstance(audit, dict)
        or audit.get("format") != "labspace-site-proposals-v1"
        or audit.get("estimate_consistency") != "unknown"
        or not isinstance(audit.get("basis"), dict)
        or audit.get("id") != digest(audit["basis"])
        or (audit["basis"].get("domain"), audit["basis"].get("author"))
        != (batch.scope, batch.author)
        or not isinstance(events, list)
        or not 1 <= len(events) <= 4
    ):
        raise ValueError("Prepared audit binding refused")
    addresses, ids, evidence = set(), set(), []
    for r in batch.observations:
        value = pb.Observation.FromString(r.data)
        if (
            validation.observation(value) != r.data
            or value.origin != r.origin
            or (r.origin, r.sequence) in addresses
            or value.id in ids
        ):
            raise ValueError("Prepared observation binding refused")
        addresses.add((r.origin, r.sequence))
        ids.add(value.id)
        evidence.append((r.origin, r.sequence, hashlib.sha256(r.data).hexdigest()))
    manifest = audit["basis"].get("evidence", [])
    if evidence != [(e["origin"], e["sequence"], e["sha256"]) for e in manifest]:
        raise ValueError("Prepared evidence manifest differs")
    claim_ids = []
    for raw in batch.claims:
        claim = pb.CorrespondenceClaim.FromString(raw)
        if (
            validation.claim(claim) != raw
            or (claim.author, claim.domain, claim.role)
            != (batch.author, batch.scope, pb.CorrespondenceClaim.PROPOSER)
            or any(
                r.first != r.last or (r.origin, r.first) not in addresses
                for r in claim.observations
            )
        ):
            raise ValueError("Prepared claim binding refused")
        reason = decode(claim.reason)
        if reason.get("basis_sha256") != audit["id"] or sorted(
            reason.get("assignment_proposal_ids", [])
        ) != sorted(audit["claims"]):
            raise ValueError("Prepared sibling binding refused")
        claim_ids.append(claim.id)
    if claim_ids != audit.get("claims") or len(set(claim_ids)) != len(claim_ids):
        raise ValueError("Prepared claim identities differ")
    return audit, claim_ids


def _encode(batch):
    audit, ids = _validate(batch)
    b64 = lambda b: base64.b64encode(b).decode("ascii")
    value = {
        "scope": batch.scope,
        "author": batch.author,
        "audit": b64(batch.audit_json),
        "events": b64(batch.events_json),
        "claims": [b64(b) for b in batch.claims],
        "observations": [
            [r.origin, r.sequence, b64(r.data)] for r in batch.observations
        ],
    }
    raw = canonical(value)
    if len(raw) > MAX_ENCODED_BATCH:
        raise ValueError("Encoded batch budget exceeded")
    # Identical hypotheses can be prepared after unrelated input appends or with
    # duplicate receipt copies. Keep the FIRST audit; these differences add no fact.
    stable_audit = {
        k: v for k, v in audit.items() if k not in {"input_content_sha256", "receipts"}
    }
    stable = digest({**value, "audit": stable_audit})
    return audit["id"], ids, raw, stable


def _decode(raw):
    if type(raw) is not bytes or len(raw) > MAX_ENCODED_BATCH:
        raise ValueError("Stored batch exceeds byte/type bound")
    value = decode(raw)
    b64 = lambda s: base64.b64decode(s, validate=True)
    return SiteProposals(
        value["scope"],
        value["author"],
        b64(value["audit"]),
        tuple(b64(s) for s in value["claims"]),
        b64(value["events"]),
        tuple(InputRecord(o, n, b64(s)) for o, n, s in value["observations"]),
    )


class ProposalOutbox:
    """Single-thread/single-writer SQLite queue for the ordinary same-owner profile.

    This is retained application work, not managed private custody. Setup/caller
    owns the retention permission. Permission failure latches delivery, not erasure.
    Returned material belongs to the caller; it carries no fresh-read endorsement.
    """

    def __init__(
        self,
        path,
        *,
        origin,
        scope,
        max_bytes=MAX_BYTES,
        max_batches=MAX_BATCHES,
        clock=time.monotonic,
    ):
        self.origin, self.scope = text(origin), text(scope)
        if (
            type(max_bytes) is not int
            or not 1 <= max_bytes <= MAX_BYTES
            or type(max_batches) is not int
            or not 1 <= max_batches <= MAX_BATCHES
        ):
            raise ValueError("Bounded queue limits required")
        self._max_bytes, self._max_batches, self._clock = max_bytes, max_batches, clock
        self._path = Path(path).resolve()
        self._db = self._lock = None
        self._next, self._delay = 0.0, 1.0
        self._state, self._error = "not-contacted", None
        try:
            self._lock = self._path.with_suffix(self._path.suffix + ".lock").open("a+b")
            fcntl.flock(self._lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            exists = self._path.exists()
            if exists and self._path.stat().st_size == 0:
                raise ValueError("Existing empty queue refused")
            self._db = sqlite3.connect(self._path, timeout=0)
            self._db.execute("PRAGMA synchronous=FULL")
            binding = canonical(
                {
                    "format": "labspace-proposal-outbox-v1",
                    "origin": origin,
                    "scope": scope,
                    "max_bytes": max_bytes,
                    "max_batches": max_batches,
                }
            )
            if not exists:
                with self._db:
                    self._db.execute("BEGIN IMMEDIATE")
                    self._db.execute(
                        "CREATE TABLE metadata(binding BLOB NOT NULL, blocked TEXT)"
                    )
                    self._db.execute(
                        "INSERT INTO metadata VALUES (?, NULL)", (binding,)
                    )
                    self._db.execute(
                        "CREATE TABLE batches(local INTEGER PRIMARY KEY, id TEXT UNIQUE, payload BLOB, sha TEXT, stable TEXT)"
                    )
                    self._db.execute(
                        "CREATE TABLE claims(batch TEXT, position INTEGER, id TEXT UNIQUE, remote INTEGER UNIQUE, PRIMARY KEY(batch,position))"
                    )
                    self._db.execute("PRAGMA user_version=1")
                fd = os.open(self._path.parent, os.O_RDONLY)
                try:
                    os.fsync(fd)
                finally:
                    os.close(fd)
            if (
                self._db.execute("PRAGMA user_version").fetchone()[0] != 1
                or self._db.execute("SELECT binding FROM metadata").fetchall()
                != [(binding,)]
                or self._db.execute("PRAGMA quick_check").fetchall() != [("ok",)]
            ):
                raise ValueError(
                    "Queue version/binding/integrity differs; no migration"
                )
            stat = self._path.stat()
            self._identity = stat.st_dev, stat.st_ino
            self._budget()
        except BaseException:
            self.close()
            raise

    def _ready(self):
        if self._db is None:
            raise ValueError("Queue is closed")
        stat = self._path.stat()
        if (stat.st_dev, stat.st_ino) != self._identity:
            raise ValueError("Queue path was replaced")
        return self._db

    def _budget(self):
        size, count = self._db.execute(
            "SELECT COALESCE(SUM(length(payload)),0), COUNT(*) FROM batches"
        ).fetchone()
        if size > self._max_bytes or count > self._max_batches:
            raise ValueError("Queue payload/count budget exceeded; history retained")

    def enqueue(self, batch):
        """Commit exact prepared material before acceptance; identical repeats are no-ops."""
        db = self._ready()
        if (batch.author, batch.scope) != (self.origin, self.scope):
            raise ValueError("Queue/prepared binding differs")
        batch_id, ids, raw, stable = _encode(batch)
        with db:
            db.execute("BEGIN IMMEDIATE")
            found = db.execute(
                "SELECT stable FROM batches WHERE id=?", (batch_id,)
            ).fetchone()
            if found:
                # Validate the actual retained bytes too, not just a stored index.
                prior = self.load(batch_id)
                if found[0] != stable or _encode(prior)[3] != stable:
                    raise ValueError("Prepared identity changed")
                return False
            db.execute(
                "INSERT INTO batches(id,payload,sha,stable) VALUES (?,?,?,?)",
                (batch_id, raw, hashlib.sha256(raw).hexdigest(), stable),
            )
            db.executemany(
                "INSERT INTO claims VALUES (?,?,?,NULL)",
                [(batch_id, i, identity) for i, identity in enumerate(ids)],
            )
            self._budget()
        return True

    def load(self, batch_id):
        """Retained caller-owned material; never substitute it for authorized inputs."""
        db = self._ready()
        row = db.execute(
            "SELECT payload,sha,stable FROM batches WHERE id=?", (batch_id,)
        ).fetchone()
        if row is None:
            raise KeyError(batch_id)
        raw, sha, stable = row
        if hashlib.sha256(raw).hexdigest() != sha:
            raise ValueError("Stored proposal checksum differs")
        batch = _decode(raw)
        identity, ids, encoded, fingerprint = _encode(batch)
        index = db.execute(
            "SELECT position,id FROM claims WHERE batch=? ORDER BY position",
            (batch_id,),
        ).fetchall()
        if (
            identity != batch_id
            or fingerprint != stable
            or encoded != raw
            or (batch.author, batch.scope) != (self.origin, self.scope)
            or index != list(enumerate(ids))
        ):
            raise ValueError("Stored proposal binding/index differs")
        return batch

    def batch_ids(self):
        """List retained work in acceptance order for explicit application resume."""
        return tuple(
            row[0]
            for row in self._ready().execute("SELECT id FROM batches ORDER BY local")
        )

    def status(self):
        db = self._ready()
        blocked = db.execute("SELECT blocked FROM metadata").fetchone()[0]
        total, delivered = db.execute(
            "SELECT COUNT(*),COUNT(remote) FROM claims"
        ).fetchone()
        return {
            "state": "blocked" if blocked else self._state,
            "error": blocked or self._error,
            "origin": self.origin,
            "scope": self.scope,
            "batches": db.execute("SELECT COUNT(*) FROM batches").fetchone()[0],
            "queued": total,
            "delivered": delivered,
            "pending": total - delivered,
            "retry_after_seconds": max(0.0, self._next - self._clock()),
        }

    def resume(self):
        """Explicit resume after correction; reader refusal needs its own reopen."""
        db = self._ready()
        with db:
            db.execute("UPDATE metadata SET blocked=NULL")
        self._state, self._error = "not-contacted", None
        self._next, self._delay = 0.0, 1.0

    def _block(self, reason):
        with self._ready() as db:
            db.execute("UPDATE metadata SET blocked=?", (reason[:4096],))

    def pump(self, client, reader, *, limit=3):
        """At most 16 synchronous appends; current read required before EACH one.

        Lost replies leave exact pending append bytes. A later scheduled step may
        repeat them after read/write grants are checked, recovering the original
        sequence. This is historical delivery, never current belief endorsement.
        """
        db = self._ready()
        state = reader.status()
        if (client.origin, client.scope) != (self.origin, self.scope) or (
            state["reader_origin"],
            state["scope"],
        ) != (self.origin, self.scope):
            raise ValueError("Queue/client/reader binding differs")
        if type(limit) is not int or not 1 <= limit <= 16:
            raise ValueError("Delivery limit must be 1..16")
        if self.status()["state"] == "blocked" or self._clock() < self._next:
            return self.status()
        pending = db.execute(
            "SELECT c.batch,c.position FROM claims c JOIN batches b ON b.id=c.batch WHERE c.remote IS NULL ORDER BY b.local,c.position LIMIT ?",
            (limit,),
        ).fetchall()
        for batch_id, position in pending:
            try:
                batch = self.load(batch_id)
                read = reader.poll()
                if reader.current_inputs() is None:
                    if read["delivery"] in {"not-permitted", "refused"}:
                        self._block(
                            "Input read " + read["delivery"] + ": " + read["reason"]
                        )
                    else:
                        self._state, self._error = "waiting-inputs", read["reason"]
                        self._next = self._clock() + max(
                            1.0, read["retry_after_seconds"]
                        )
                    break
                sequence = batch.publish_one(position, client=client, reader=reader)
                if type(sequence) is not int or not 1 <= sequence < 2**63:
                    raise ValueError("Invalid proposal acknowledgement sequence")
                with self._ready():
                    db.execute(
                        "UPDATE claims SET remote=? WHERE batch=? AND position=?",
                        (sequence, batch_id, position),
                    )
            except (NoServer, Timeout, Unreachable) as exc:
                self._state, self._error = (
                    "disconnected",
                    f"{type(exc).__name__}: {exc}"[:4096],
                )
                self._next = self._clock() + self._delay
                self._delay = min(30.0, 2 * self._delay)
                break
            except Exception as exc:  # noqa: BLE001 - latch unexpected/schema/permission failures
                self._block(f"{type(exc).__name__}: {exc}")
                break
            else:
                self._state, self._error = "acknowledged", None
                self._next, self._delay = 0.0, 1.0
        return self.status()

    def delivered(self):
        return tuple(
            self._ready().execute(
                "SELECT id,remote FROM claims WHERE remote IS NOT NULL ORDER BY remote"
            )
        )

    def close(self):
        if self._db is not None:
            self._db.close()
            self._db = None
        if self._lock is not None:
            self._lock.close()
            self._lock = None

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.close()
