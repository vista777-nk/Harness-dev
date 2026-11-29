"""Append-only JSONL audit trail shared by credentials and data egress."""

from __future__ import annotations

import json
import os
import threading
from pathlib import Path

from .config import utc_now


class AuditLog:
    """Append-only audit trail; callers must pass only non-secret fields."""

    def __init__(self, path: Path) -> None:
        self.path = path
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.Lock()

    def append(self, action: str, **fields: object) -> None:
        if not action:
            raise ValueError("audit action must not be empty")
        if "ts" in fields or "action" in fields:
            raise ValueError("audit fields must not override ts or action")
        record = {"ts": utc_now(), "action": action, **fields}
        line = json.dumps(record, ensure_ascii=False, separators=(",", ":")) + "\n"
        with self._lock, self.path.open("a", encoding="utf-8", newline="\n") as handle:
            handle.write(line)
            handle.flush()
            os.fsync(handle.fileno())
