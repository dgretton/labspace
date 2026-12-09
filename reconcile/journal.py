"""Bounded local POSIX journal. No network, recovery replay of effects or raw-data fetching."""

import fcntl
import json
import os
from pathlib import Path

from .core import canonical


def decode_journal(raw, *, max_bytes=8 * 1024 * 1024, max_events=10000):
    """Decode a complete bounded snapshot without acquiring ownership or writing."""
    if len(raw) > max_bytes:
        raise ValueError("Journal byte budget exceeded")
    if raw and not raw.endswith(b"\n"):
        raise ValueError("Incomplete journal tail; preserve and inspect it")
    lines = [json.loads(line) for line in raw.splitlines()]
    if len(lines) > max_events + 1:
        raise ValueError("Journal event budget exceeded")
    if not lines:
        return None, ()
    header = lines[0]
    if (
        not isinstance(header, dict)
        or set(header) != {"format", "declaration"}
        or header["format"] != "reconcile-journal-v1"
    ):
        raise ValueError("Unknown journal header")
    for sequence, line in enumerate(lines[1:], 1):
        if (
            not isinstance(line, dict)
            or set(line) != {"sequence", "event"}
            or type(line["sequence"]) is not int
            or line["sequence"] != sequence
        ):
            raise ValueError("Journal sequence is not complete")
    return header, tuple(line["event"] for line in lines[1:])


class Journal:
    """Hold one OS writer lock; refuse incomplete tails instead of repairing silently."""

    def __init__(self, path, *, max_bytes=8 * 1024 * 1024, max_events=10000):
        if (
            type(max_bytes) is not int
            or type(max_events) is not int
            or min(max_bytes, max_events) < 1
        ):
            raise ValueError("Positive journal budgets required")
        self.path = Path(path)
        self._file = self.path.open("a+b")
        self.max_bytes, self.max_events = max_bytes, max_events
        self._failed = False
        try:
            fcntl.flock(self._file, fcntl.LOCK_EX | fcntl.LOCK_NB)
            self._file.seek(0, 2)
            if self._file.tell() > max_bytes:
                raise ValueError("Journal byte budget exceeded")
            self._file.seek(0)
            raw = self._file.read()
            self._header, events = decode_journal(
                raw, max_bytes=max_bytes, max_events=max_events
            )
            self._events = list(events)
        except BaseException:
            self.close()
            raise

    @property
    def events(self):
        return tuple(json.loads(canonical(event)) for event in self._events)

    def _write(self, record):
        if self._failed or self._file.closed:
            raise ValueError("Journal is closed or has an unresolved write")
        raw = canonical(record) + b"\n"
        self._file.seek(0, 2)
        if self._file.tell() + len(raw) > self.max_bytes:
            raise ValueError("Journal byte budget exhausted")
        try:
            self._file.write(raw)
            self._file.flush()
            os.fsync(self._file.fileno())
        except BaseException:
            self._failed = True
            raise

    def bind(self, declaration):
        header = {"format": "reconcile-journal-v1", "declaration": declaration}
        if self._header is None:
            self._write(header)
            self._header = json.loads(canonical(header))
        elif self._header != header:
            raise ValueError("Journal declaration differs; no implicit migration")

    def append(self, event):
        if self._header is None:
            raise ValueError("Bind a declaration first")
        if len(self._events) >= self.max_events:
            raise ValueError("Journal event budget exhausted")
        self._write({"sequence": len(self._events) + 1, "event": event})
        self._events.append(json.loads(canonical(event)))

    def close(self):
        self._file.close()

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.close()
