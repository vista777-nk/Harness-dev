"""SQLite index for runs. The event log and artifacts remain files."""

from __future__ import annotations

import json
import sqlite3
import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

from .config import utc_now
from .models import Run, RunCreate, RunStatus


class RunStore:
    """A small, explicit run index.

    SQLite is an index, not the source of truth: every run also has an
    append-only JSONL event log under ``data/runs/<id>/``.
    """

    def __init__(self, db_path: Path) -> None:
        self.db_path = db_path
        db_path.parent.mkdir(parents=True, exist_ok=True)
        self._init_schema()

    @contextmanager
    def _connect(self) -> Iterator[sqlite3.Connection]:
        connection = sqlite3.connect(self.db_path, timeout=10)
        connection.row_factory = sqlite3.Row
        try:
            connection.execute("PRAGMA busy_timeout = 5000")
            yield connection
            connection.commit()
        finally:
            connection.close()

    def _init_schema(self) -> None:
        with self._connect() as connection:
            connection.execute("PRAGMA journal_mode=WAL")
            connection.execute(
                """
                CREATE TABLE IF NOT EXISTS runs (
                    id TEXT PRIMARY KEY,
                    title TEXT NOT NULL,
                    project TEXT,
                    model TEXT,
                    workspace_id TEXT NOT NULL DEFAULT '',
                    status TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    metadata TEXT NOT NULL DEFAULT '{}'
                )
                """
            )
            columns = {
                row["name"]
                for row in connection.execute("PRAGMA table_info(runs)").fetchall()
            }
            if "workspace_id" not in columns:
                connection.execute(
                    "ALTER TABLE runs ADD COLUMN workspace_id TEXT NOT NULL DEFAULT ''"
                )
            connection.execute(
                "CREATE INDEX IF NOT EXISTS idx_runs_created_at ON runs(created_at DESC)"
            )
            connection.execute("CREATE INDEX IF NOT EXISTS idx_runs_status ON runs(status)")
            connection.execute(
                "CREATE INDEX IF NOT EXISTS idx_runs_workspace ON runs(workspace_id)"
            )

    def create_run(self, data: RunCreate) -> Run:
        run_id = uuid.uuid4().hex
        now = utc_now()
        with self._connect() as connection:
            connection.execute(
                """
                INSERT INTO runs (
                    id, title, project, model, workspace_id, status,
                    created_at, updated_at, metadata
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    run_id,
                    data.title,
                    data.project,
                    data.model,
                    data.workspace_id,
                    "created",
                    now,
                    now,
                    json.dumps(data.metadata, ensure_ascii=False, sort_keys=True),
                ),
            )
        run = self.get_run(run_id)
        if run is None:  # pragma: no cover - defensive
            raise RuntimeError("run disappeared after insert")
        return run

    def get_run(self, run_id: str) -> Run | None:
        with self._connect() as connection:
            row = connection.execute("SELECT * FROM runs WHERE id = ?", (run_id,)).fetchone()
        return self._to_run(row) if row is not None else None

    def list_runs(self, limit: int = 100) -> list[Run]:
        with self._connect() as connection:
            rows = connection.execute(
                "SELECT * FROM runs ORDER BY rowid DESC LIMIT ?",
                (limit,),
            ).fetchall()
        return [self._to_run(row) for row in rows]

    def count_runs(self) -> int:
        with self._connect() as connection:
            row = connection.execute("SELECT COUNT(*) AS total FROM runs").fetchone()
        return int(row["total"]) if row is not None else 0

    def list_runs_by_status(self, status: RunStatus) -> list[Run]:
        """Return runs in one state, oldest first, for startup recovery."""
        with self._connect() as connection:
            rows = connection.execute(
                "SELECT * FROM runs WHERE status = ? ORDER BY rowid ASC",
                (status,),
            ).fetchall()
        return [self._to_run(row) for row in rows]

    def update_status(self, run_id: str, status: RunStatus) -> Run | None:
        now = utc_now()
        with self._connect() as connection:
            cursor = connection.execute(
                "UPDATE runs SET status = ?, updated_at = ? WHERE id = ?",
                (status, now, run_id),
            )
            if cursor.rowcount == 0:
                return None
        return self.get_run(run_id)

    @staticmethod
    def _to_run(row: sqlite3.Row) -> Run:
        payload = dict(row)
        payload["metadata"] = json.loads(payload.get("metadata") or "{}")
        return Run.model_validate(payload)
