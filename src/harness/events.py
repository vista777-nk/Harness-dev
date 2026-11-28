"""Append-only JSONL event log, one file per run."""

from __future__ import annotations

import json
import os
import re
import threading
from pathlib import Path

from pydantic import ValidationError

from .config import utc_now
from .models import Event, EventIn

_RUN_ID_RE = re.compile(r"^[a-f0-9]{32}$")


class EventLogError(RuntimeError):
    """Raised when an event log cannot be trusted."""


class EventLog:
    """File-per-run event log.

    Writes are serialized per run and fsynced. The sequence number is the
    1-based line number, which keeps the file itself the only source of order.
    """

    def __init__(self, runs_dir: Path) -> None:
        self.runs_dir = runs_dir
        self.runs_dir.mkdir(parents=True, exist_ok=True)
        self._locks: dict[str, threading.Lock] = {}
        self._locks_guard = threading.Lock()
        self._seq_cache: dict[Path, int] = {}

    def _path(self, run_id: str) -> Path:
        if not _RUN_ID_RE.fullmatch(run_id):
            raise ValueError(f"invalid run id: {run_id!r}")
        return self.runs_dir / run_id / "events.jsonl"

    def _lock(self, run_id: str) -> threading.Lock:
        with self._locks_guard:
            return self._locks.setdefault(run_id, threading.Lock())

    def append(self, run_id: str, event: EventIn) -> Event:
        path = self._path(run_id)
        path.parent.mkdir(parents=True, exist_ok=True)
        timestamp = utc_now()
        record = {"ts": timestamp, "type": event.type, "payload": event.payload}
        line = json.dumps(record, ensure_ascii=False, separators=(",", ":")) + "\n"

        with self._lock(run_id):
            with path.open("a", encoding="utf-8", newline="\n") as handle:
                handle.write(line)
                handle.flush()
                os.fsync(handle.fileno())
            seq = self._next_seq(path)

        return Event(
            seq=seq,
            run_id=run_id,
            ts=timestamp,
            type=event.type,
            payload=event.payload,
        )

    def read(self, run_id: str, after: int = 0) -> list[Event]:
        path = self._path(run_id)
        if not path.exists():
            return []
        events: list[Event] = []
        with path.open("r", encoding="utf-8") as handle:
            for seq, line in enumerate(handle, start=1):
                if seq <= after:
                    continue
                if not line.strip():
                    raise EventLogError(f"{path}: blank line at {seq}")
                try:
                    record = json.loads(line)
                    event = Event(
                        seq=seq,
                        run_id=run_id,
                        ts=record["ts"],
                        type=record["type"],
                        payload=record.get("payload", {}),
                    )
                except (json.JSONDecodeError, KeyError, TypeError, ValidationError) as exc:
                    raise EventLogError(f"{path}: corrupt event at line {seq}: {exc}") from exc
                events.append(event)
        return events

    def _next_seq(self, path: Path) -> int:
        if path in self._seq_cache:
            self._seq_cache[path] += 1
        else:
            self._seq_cache[path] = self._count_lines(path)
        return self._seq_cache[path]

    @staticmethod
    def _count_lines(path: Path) -> int:
        with path.open("r", encoding="utf-8") as handle:
            return sum(1 for _ in handle)
