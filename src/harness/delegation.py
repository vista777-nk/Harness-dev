"""Single-subagent delegation ledger and lifecycle (T-021 D2).

D2 is deliberately serial: one active delegation per parent run and exactly
one child member. The ledger is the SQLite index; per-run JSONL events remain
the source of truth. Tree budgets are recorded but enforced in D3.
"""

from __future__ import annotations

import sqlite3
import threading
import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path
from typing import Any

from .agent import AgentError, AgentRuntime
from .audit import AuditLog
from .config import utc_now
from .events import EventLog
from .models import (
    DELEGATION_ACTIVE_STATUSES,
    Delegation,
    DelegationBudget,
    DelegationCreate,
    DelegationMember,
    DelegationView,
    EventIn,
    RunCreate,
)
from .store import RunStore

_AGENT_TERMINAL = {
    "completed",
    "failed",
    "limit_reached",
    "cancelled",
    "interrupted",
}


class DelegationError(RuntimeError):
    """A safe, user-facing delegation error with an HTTP status hint."""

    def __init__(
        self,
        message: str,
        *,
        http_status: int = 409,
        error_type: str = "delegation_state",
    ) -> None:
        super().__init__(message)
        self.message = message
        self.http_status = http_status
        self.error_type = error_type


class DelegationStore:
    """SQLite index for delegation ledgers."""

    def __init__(self, db_path: Path) -> None:
        self.db_path = db_path
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._write_lock = threading.Lock()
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
                CREATE TABLE IF NOT EXISTS delegations (
                    id TEXT PRIMARY KEY,
                    parent_run_id TEXT NOT NULL,
                    child_run_id TEXT NOT NULL,
                    status TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    payload TEXT NOT NULL
                )
                """
            )
            connection.execute(
                "CREATE INDEX IF NOT EXISTS idx_delegations_parent "
                "ON delegations(parent_run_id, created_at)"
            )
            connection.execute(
                "CREATE INDEX IF NOT EXISTS idx_delegations_child "
                "ON delegations(child_run_id)"
            )
            connection.execute(
                "CREATE INDEX IF NOT EXISTS idx_delegations_status "
                "ON delegations(status)"
            )

    def save(self, delegation: Delegation) -> None:
        with self._write_lock, self._connect() as connection:
            connection.execute(
                """
                INSERT INTO delegations (
                    id, parent_run_id, child_run_id, status,
                    created_at, updated_at, payload
                )
                VALUES (?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(id) DO UPDATE SET
                    status = excluded.status,
                    updated_at = excluded.updated_at,
                    payload = excluded.payload
                """,
                (
                    delegation.id,
                    delegation.parent_run_id,
                    delegation.child_run_id,
                    delegation.status,
                    delegation.created_at,
                    delegation.updated_at,
                    delegation.model_dump_json(),
                ),
            )

    def get(self, delegation_id: str) -> Delegation | None:
        with self._connect() as connection:
            row = connection.execute(
                "SELECT payload FROM delegations WHERE id = ?",
                (delegation_id,),
            ).fetchone()
        return self._load_row(row)

    def active_for_parent(self, parent_run_id: str) -> Delegation | None:
        placeholders = ",".join("?" for _ in DELEGATION_ACTIVE_STATUSES)
        with self._connect() as connection:
            row = connection.execute(
                f"SELECT payload FROM delegations WHERE parent_run_id = ? "
                f"AND status IN ({placeholders}) ORDER BY rowid DESC LIMIT 1",
                (parent_run_id, *sorted(DELEGATION_ACTIVE_STATUSES)),
            ).fetchone()
        return self._load_row(row)

    def list_active(self) -> list[Delegation]:
        placeholders = ",".join("?" for _ in DELEGATION_ACTIVE_STATUSES)
        with self._connect() as connection:
            rows = connection.execute(
                f"SELECT payload FROM delegations WHERE status IN ({placeholders}) "
                "ORDER BY rowid ASC",
                (*sorted(DELEGATION_ACTIVE_STATUSES),),
            ).fetchall()
        return [Delegation.model_validate_json(str(row["payload"])) for row in rows]

    def list_for_parent(self, parent_run_id: str) -> list[Delegation]:
        with self._connect() as connection:
            rows = connection.execute(
                "SELECT payload FROM delegations WHERE parent_run_id = ? "
                "ORDER BY rowid ASC",
                (parent_run_id,),
            ).fetchall()
        return [Delegation.model_validate_json(str(row["payload"])) for row in rows]

    @staticmethod
    def _load_row(row: sqlite3.Row | None) -> Delegation | None:
        if row is None:
            return None
        return Delegation.model_validate_json(str(row["payload"]))


class DelegationRuntime:
    """Create, project, and interrupt serial single-member delegations."""

    def __init__(
        self,
        runs: RunStore,
        agents: AgentRuntime,
        store: DelegationStore,
        events: EventLog,
        audit: AuditLog | None = None,
    ) -> None:
        self.runs = runs
        self.agents = agents
        self.store = store
        self.events = events
        self.audit = audit
        self._locks: dict[str, threading.RLock] = {}
        self._locks_guard = threading.Lock()
        self._watchdog_stop = threading.Event()
        self._watchdog_thread: threading.Thread | None = None

    def _lock(self, delegation_id: str) -> threading.RLock:
        with self._locks_guard:
            return self._locks.setdefault(delegation_id, threading.RLock())

    def _audit(self, action: str, **fields: object) -> str:
        if self.audit is None:
            return ""
        try:
            self.audit.append(action, **fields)
        except OSError as exc:
            return f"审计写入失败：{exc}"
        return ""

    @staticmethod
    def _reserved() -> dict[str, object]:
        return {
            "task_id": "",
            "owner": "",
            "depends_on": [],
            "ready": None,
        }

    def _append(
        self,
        delegation: Delegation,
        event_type: str,
        payload: dict[str, Any],
    ) -> None:
        self.events.append(
            delegation.parent_run_id,
            EventIn(
                type=event_type,
                payload={**payload, **self._reserved()},
            ),
        )

    @staticmethod
    def _duration_ms(started_at: str, ended_at: str) -> int:
        try:
            start = datetime.fromisoformat(started_at)
            end = datetime.fromisoformat(ended_at)
        except ValueError:
            return 0
        return max(0, int((end - start).total_seconds() * 1000))

    @staticmethod
    def _outcome(loop: Any) -> tuple[str, str, str]:
        status = str(loop.status)
        error_type = str(loop.error_type or "")
        if status == "completed":
            return "completed", "completed", ""
        if status == "limit_reached":
            return "limit_reached", "limit", error_type
        if status == "failed":
            return "failed", "error", error_type
        if status == "cancelled":
            if error_type == "grant_expired":
                return "limit_reached", "limit", error_type
            return "cancelled", "cancelled", error_type
        return "interrupted", "interrupted", error_type

    def view(self, delegation: Delegation) -> DelegationView:
        return DelegationView(
            **delegation.model_dump(),
            child_run=self.runs.get_run(delegation.child_run_id),
            child_loop=self.agents.latest(delegation.child_run_id),
        )

    def get(self, delegation_id: str) -> DelegationView | None:
        delegation = self.store.get(delegation_id)
        if delegation is None:
            return None
        if delegation.status in DELEGATION_ACTIVE_STATUSES:
            delegation = self._sync_one(delegation)
        return self.view(delegation)

    def list_for_parent(self, parent_run_id: str) -> list[DelegationView]:
        self.sync()
        return [
            self.view(item)
            for item in self.store.list_for_parent(parent_run_id)
        ]

    # ---------- lifecycle ----------

    def create(
        self,
        parent_run_id: str,
        data: DelegationCreate,
    ) -> DelegationView:
        self.sync()
        parent = self.runs.get_run(parent_run_id)
        if parent is None:
            raise DelegationError(
                "父任务不存在。",
                http_status=404,
                error_type="run_not_found",
            )
        if parent.status != "running":
            raise DelegationError(
                "父任务必须处于运行中才能发起委派。",
                http_status=409,
                error_type="run_not_running",
            )
        if (parent.metadata or {}).get("parent_run_id"):
            raise DelegationError(
                "v1 只允许父任务向子代理委派一层；子代理不能再委派。",
                http_status=422,
                error_type="delegation_depth_exceeded",
            )
        if not (parent.project or "").strip():
            raise DelegationError(
                "父任务未设置项目，无法发起委派。",
                http_status=422,
                error_type="project_missing",
            )
        active = self.store.active_for_parent(parent_run_id)
        if active is not None:
            raise DelegationError(
                "该任务已有进行中的委派；D2 仅支持串行单子代理。",
                http_status=409,
                error_type="delegation_active",
            )

        now = utc_now()
        delegation_id = uuid.uuid4().hex
        child = self.runs.create_run(
            RunCreate(
                title=data.name,
                project=parent.project,
                model=data.model,
                workspace_id=parent.workspace_id,
                metadata={
                    "parent_run_id": parent.id,
                    "delegation_id": delegation_id,
                    "delegation_role": "subagent",
                    "delegation_member_seq": 1,
                    "task_id": "",
                    "owner": "",
                    "depends_on": [],
                    "ready": None,
                },
            )
        )
        self.runs.update_status(child.id, "running")
        member = DelegationMember(
            seq=1,
            label=data.name,
            phase=data.phase,
            child_run_id=child.id,
            started_at=now,
        )
        delegation = Delegation(
            id=delegation_id,
            parent_run_id=parent.id,
            child_run_id=child.id,
            name=data.name,
            project=parent.project or "",
            workspace_id=parent.workspace_id,
            provider=data.provider,
            profile=data.profile,
            model=data.model,
            status="starting",
            phase=data.phase,
            budget=DelegationBudget(),
            members=[member],
            created_at=now,
            updated_at=now,
        )
        self.store.save(delegation)

        requested_tools = list(data.grant.tools) if data.grant is not None else []
        requested_wall = (
            data.grant.max_wall_clock_seconds
            if data.grant is not None
            else 0
        )
        self._append(
            delegation,
            "delegation.started",
            {
                "delegation_id": delegation.id,
                "parent_run_id": parent.id,
                "name": delegation.name,
                "project": delegation.project,
                "workspace_id": delegation.workspace_id,
                "provider": delegation.provider,
                "profile": delegation.profile,
                "model": delegation.model,
                "budget": delegation.budget.model_dump(),
                "grant_tools": requested_tools,
                "grant_wall_clock_seconds": requested_wall,
            },
        )
        self._append(
            delegation,
            "delegation.member_started",
            {
                "delegation_id": delegation.id,
                "seq": 1,
                "label": data.name,
                "phase": data.phase,
                "child_run_id": child.id,
                "model": data.model,
                "workspace_id": parent.workspace_id,
            },
        )
        audit_error = self._audit(
            "delegation.started",
            delegation_id=delegation.id,
            parent_run_id=parent.id,
            child_run_id=child.id,
            project=delegation.project,
            workspace_id=delegation.workspace_id,
            provider=delegation.provider,
            profile=delegation.profile,
            model=delegation.model,
            grant_tools=requested_tools,
            grant_wall_clock_seconds=requested_wall,
            budget=delegation.budget.model_dump(),
        )
        if audit_error:
            delegation = self._finalize_failure(
                delegation,
                error_type="audit_write_failed",
                detail=audit_error,
            )
            raise DelegationError(
                "委派无法写入审计日志，已拒绝发起。",
                http_status=503,
                error_type="audit_write_failed",
            )

        delegation = delegation.model_copy(
            update={"status": "running", "updated_at": utc_now()}
        )
        self.store.save(delegation)
        try:
            loop = self.agents.start(child.id, data.to_loop())
        except AgentError as exc:
            self._finalize_failure(
                delegation,
                error_type=exc.error_type,
                detail=exc.message,
            )
            raise DelegationError(
                exc.message,
                http_status=exc.http_status,
                error_type=exc.error_type,
            ) from exc
        except Exception:
            self._finalize_failure(
                delegation,
                error_type="internal",
                detail="委派启动内部错误；详情未写入事件。",
            )
            raise

        delegation = self._attach_loop(delegation, loop)
        return self.view(self._sync_one(delegation))

    def _attach_loop(self, delegation: Delegation, loop: Any) -> Delegation:
        member = delegation.members[0].model_copy(
            update={
                "loop_id": str(loop.id),
                "grant_id": (
                    str(loop.grant.id) if loop.grant is not None else ""
                ),
                "status": "running",
            }
        )
        delegation = delegation.model_copy(
            update={
                "members": [member],
                "updated_at": utc_now(),
            }
        )
        self.store.save(delegation)
        return delegation

    def _finalize_failure(
        self,
        delegation: Delegation,
        *,
        error_type: str,
        detail: str,
    ) -> Delegation:
        now = utc_now()
        member = delegation.members[0]
        duration = self._duration_ms(member.started_at, now)
        member = member.model_copy(
            update={
                "status": "failed",
                "outcome": "failed",
                "ended_at": now,
                "duration_ms": duration,
                "failure_position": error_type,
            }
        )
        delegation = delegation.model_copy(
            update={
                "status": "failed",
                "members": [member],
                "stop_reason": "error",
                "error_type": error_type,
                "error_detail": detail[:500],
                "ended_at": now,
                "updated_at": now,
            }
        )
        self.store.save(delegation)
        self._append(
            delegation,
            "delegation.member_ended",
            {
                "delegation_id": delegation.id,
                "seq": 1,
                "outcome": "failed",
                "usage_unknown": False,
                "tokens": 0,
                "duration_ms": duration,
                "failure_position": error_type,
            },
        )
        self._append(
            delegation,
            "delegation.ended",
            {
                "delegation_id": delegation.id,
                "parent_run_id": delegation.parent_run_id,
                "child_run_id": delegation.child_run_id,
                "stop_reason": "error",
                "error_type": error_type,
                "tokens": 0,
                "usage_unknown": False,
                "duration_ms": duration,
                "failure_position": error_type,
            },
        )
        self._audit(
            "delegation.ended",
            delegation_id=delegation.id,
            parent_run_id=delegation.parent_run_id,
            child_run_id=delegation.child_run_id,
            stop_reason="error",
            error_type=error_type,
        )
        return delegation

    def _sync_one(self, delegation: Delegation) -> Delegation:
        with self._lock(delegation.id):
            current = self.store.get(delegation.id)
            if current is None:
                return delegation
            if current.status not in DELEGATION_ACTIVE_STATUSES:
                return current
            loop = self.agents.latest(current.child_run_id)
            if loop is None or loop.status not in _AGENT_TERMINAL:
                return current
            return self._finalize_from_loop(current, loop)

    def _finalize_from_loop(self, delegation: Delegation, loop: Any) -> Delegation:
        outcome, stop_reason, failure_position = self._outcome(loop)
        now = utc_now()
        member = delegation.members[0]
        duration = self._duration_ms(member.started_at, now)
        member_status = {
            "completed": "completed",
            "failed": "failed",
            "cancelled": "cancelled",
            "interrupted": "interrupted",
            "limit_reached": "failed",
        }[outcome]
        member = member.model_copy(
            update={
                "status": member_status,
                "outcome": outcome,
                "ended_at": now,
                "duration_ms": duration,
                "steps": int(loop.steps),
                "tokens": int(loop.tokens_used),
                "usage_unknown": bool(loop.usage_unknown),
                "failure_position": failure_position,
            }
        )
        delegation = delegation.model_copy(
            update={
                "status": member_status,
                "members": [member],
                "stop_reason": stop_reason,
                "error_type": failure_position,
                "error_detail": str(loop.error_detail or "")[:500],
                "ended_at": now,
                "updated_at": now,
            }
        )
        self.store.save(delegation)
        self._append(
            delegation,
            "delegation.member_ended",
            {
                "delegation_id": delegation.id,
                "seq": 1,
                "outcome": outcome,
                "steps": int(loop.steps),
                "tokens": int(loop.tokens_used),
                "usage_unknown": bool(loop.usage_unknown),
                "duration_ms": duration,
                "failure_position": failure_position,
            },
        )
        if outcome == "interrupted":
            self._append(
                delegation,
                "delegation.interrupted",
                {
                    "delegation_id": delegation.id,
                    "parent_run_id": delegation.parent_run_id,
                    "child_run_id": delegation.child_run_id,
                    "reason": failure_position or "interrupted",
                    "status": "interrupted",
                },
            )
        else:
            self._append(
                delegation,
                "delegation.ended",
                {
                    "delegation_id": delegation.id,
                    "parent_run_id": delegation.parent_run_id,
                    "child_run_id": delegation.child_run_id,
                    "stop_reason": stop_reason,
                    "tokens": int(loop.tokens_used),
                    "usage_unknown": bool(loop.usage_unknown),
                    "duration_ms": duration,
                    "failure_position": failure_position,
                },
            )
        audit_error = self._audit(
            "delegation.interrupted" if outcome == "interrupted"
            else "delegation.ended",
            delegation_id=delegation.id,
            parent_run_id=delegation.parent_run_id,
            child_run_id=delegation.child_run_id,
            stop_reason=stop_reason,
            outcome=outcome,
            failure_position=failure_position,
        )
        if audit_error:
            self._append(
                delegation,
                "delegation.audit_error",
                {
                    "delegation_id": delegation.id,
                    "error": audit_error,
                },
            )
        return delegation

    # ---------- recovery and watchdog ----------

    def recover(self) -> list[str]:
        """Mark residual active delegations and child loops interrupted."""
        recovered: list[str] = []
        for delegation in self.store.list_active():
            loop = self.agents.latest(delegation.child_run_id)
            if loop is not None and loop.status in _AGENT_TERMINAL:
                finished = self._sync_one(delegation)
                if finished.status not in DELEGATION_ACTIVE_STATUSES:
                    recovered.append(finished.id)
                continue
            self.agents.interrupt_loop(
                delegation.members[0].loop_id or (
                    loop.id if loop is not None else ""
                ),
                error_type="delegation_interrupted",
                detail="后台重启，委派已中断；Harness 未重放该步骤。",
            )
            delegation = self._finalize_interrupted(delegation)
            recovered.append(delegation.id)
        return recovered

    def _finalize_interrupted(self, delegation: Delegation) -> Delegation:
        now = utc_now()
        member = delegation.members[0]
        duration = self._duration_ms(member.started_at, now)
        member = member.model_copy(
            update={
                "status": "interrupted",
                "outcome": "interrupted",
                "ended_at": now,
                "duration_ms": duration,
                "failure_position": "delegation_interrupted",
            }
        )
        delegation = delegation.model_copy(
            update={
                "status": "interrupted",
                "members": [member],
                "stop_reason": "interrupted",
                "error_type": "delegation_interrupted",
                "error_detail": "后台重启，委派已中断；Harness 未重放。",
                "ended_at": now,
                "updated_at": now,
            }
        )
        self.store.save(delegation)
        self._append(
            delegation,
            "delegation.member_ended",
            {
                "delegation_id": delegation.id,
                "seq": 1,
                "outcome": "interrupted",
                "steps": member.steps,
                "tokens": member.tokens,
                "usage_unknown": member.usage_unknown,
                "duration_ms": duration,
                "failure_position": "delegation_interrupted",
            },
        )
        self._append(
            delegation,
            "delegation.interrupted",
            {
                "delegation_id": delegation.id,
                "parent_run_id": delegation.parent_run_id,
                "child_run_id": delegation.child_run_id,
                "reason": "backend_restart",
                "status": "interrupted",
            },
        )
        self._audit(
            "delegation.interrupted",
            delegation_id=delegation.id,
            parent_run_id=delegation.parent_run_id,
            child_run_id=delegation.child_run_id,
            reason="backend_restart",
        )
        return delegation

    def start_watchdog(self) -> None:
        if self._watchdog_thread is not None and self._watchdog_thread.is_alive():
            return
        self._watchdog_stop.clear()
        self._watchdog_thread = threading.Thread(
            target=self._watch,
            daemon=True,
            name="harness-delegation-watchdog",
        )
        self._watchdog_thread.start()

    def shutdown(self) -> None:
        self._watchdog_stop.set()
        thread = self._watchdog_thread
        if thread is not None:
            thread.join(timeout=2.0)
        self._watchdog_thread = None

    def _watch(self) -> None:
        while not self._watchdog_stop.wait(1.0):
            try:
                self.sync()
            except Exception as exc:
                self._audit(
                    "delegation.watchdog_error",
                    error_type=type(exc).__name__,
                )

    def sync(self) -> list[str]:
        """Finalize delegations whose child loops reached a terminal status."""
        finalized: list[str] = []
        for delegation in self.store.list_active():
            current = self._sync_one(delegation)
            if current.status not in DELEGATION_ACTIVE_STATUSES:
                finalized.append(current.id)
        return finalized
