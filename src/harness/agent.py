"""Local Agent loop v0: model proposals, human approval, bounded steps.

The loop never executes commands or reads files itself. It asks the model for
at most one tool proposal per step, validates it, and creates a normal pending
action. The user approves and executes that action separately, then explicitly
continues the loop. The transcript lives in SQLite; the event log keeps only
metadata and never prompt, completion, tool arguments, or tool output text.
"""

from __future__ import annotations

import json
import math
import sqlite3
import threading
import uuid
from collections.abc import Iterator, Sequence
from contextlib import contextmanager
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any, cast

from pydantic import ValidationError

from .actions import ActionError, ActionRuntime
from .audit import AuditLog
from .config import utc_now
from .credentials import CredentialError
from .events import EventLog
from .llm import (
    ChatCompletion,
    ModelAdapterError,
    ModelEgressDeniedError,
    ModelGateway,
    get_provider,
)
from .models import (
    AGENT_ACTIVE_STATUSES,
    ActionCancel,
    ActionCreate,
    ActionTool,
    ActionView,
    AgentCancel,
    AgentGrantRevoke,
    AgentLoop,
    AgentLoopCreate,
    AgentLoopView,
    AgentMessage,
    AgentStatus,
    AgentToolCall,
    AutonomyGrant,
    EventIn,
)
from .policy import DataClass
from .projects import ProjectRegistry, ProjectRegistryError
from .store import RunStore

TERMINAL_ACTION_STATUSES = frozenset(
    {
        "succeeded",
        "failed",
        "timed_out",
        "cancelled",
        "rejected",
        "interrupted",
    }
)
_GRANT_TOOLS = frozenset({"list_files", "read_file"})
_WALL_CLOCK_REASON = "授权墙钟已到期；未再发起新的模型步骤。"

SYSTEM_PROMPT = (
    "You are the model half of Harness, a local-first agent workbench for one "
    "researcher. You may propose at most ONE tool call per assistant turn. "
    "Tools are limited to the list supplied with this request: a local command, "
    "a directory listing, or a read-only text file read inside the run's bound "
    "workspace. Every proposal is shown to the human. A read-only file proposal "
    "may run automatically only when the human granted a one-run read-only "
    "scope; commands and writes still require separate approval and execution. "
    "You cannot run or read anything yourself. After a tool result arrives, "
    "either propose the next single tool call or give a final answer in plain "
    "text. Never claim that a command ran or a file was read unless a tool "
    "result says so. Do not invent results. If no listed tool is suitable, "
    "answer in text."
)

RUN_COMMAND_TOOL: dict[str, Any] = {
    "type": "function",
    "function": {
        "name": "run_command",
        "description": (
            "Propose exactly one local command for the human to review and run. "
            "The command runs with the current user's OS permissions, without a "
            "sandbox or network isolation. Do not include secrets in arguments. "
            "The working directory must stay inside the registered project root."
        ),
        "parameters": {
            "type": "object",
            "additionalProperties": False,
            "properties": {
                "command": {
                    "type": "string",
                    "description": (
                        "Executable path, a path relative to the project root, or "
                        "a bare program name. No shell."
                    ),
                },
                "args": {
                    "type": "array",
                    "items": {"type": "string"},
                    "maxItems": 63,
                    "description": (
                        "Arguments as separate strings; no shell quoting, pipes, "
                        "redirection, or command substitution."
                    ),
                },
                "cwd": {
                    "type": "string",
                    "description": "Existing directory relative to the project root.",
                },
                "timeout_seconds": {
                    "type": "integer",
                    "minimum": 1,
                    "maximum": 3600,
                },
                "expected_exit_code": {
                    "type": "integer",
                    "minimum": -255,
                    "maximum": 255,
                },
                "purpose": {
                    "type": "string",
                    "description": (
                        "Short reason shown to the human. Do not include secrets."
                    ),
                },
            },
            "required": ["command", "purpose"],
        },
    },
}

_RUN_COMMAND_FIELDS = frozenset(
    {"command", "args", "cwd", "timeout_seconds", "expected_exit_code", "purpose"}
)
_FILE_ARGUMENT_FIELDS = frozenset({"path", "purpose"})

LIST_FILES_TOOL: dict[str, Any] = {
    "type": "function",
    "function": {
        "name": "list_files",
        "description": (
            "Propose listing one directory inside the run's bound workspace. "
            "The workspace is required; .git, .venv, node_modules and "
            "__pycache__ are excluded. The result is capped at 200 entries. "
            "Approval may be manual or covered by a one-run read-only grant."
        ),
        "parameters": {
            "type": "object",
            "additionalProperties": False,
            "properties": {
                "path": {
                    "type": "string",
                    "description": (
                        "Directory path relative to the workspace root, or an "
                        "absolute path inside it."
                    ),
                },
                "purpose": {
                    "type": "string",
                    "description": (
                        "Short reason shown to the human. Do not include secrets."
                    ),
                },
            },
            "required": ["path", "purpose"],
        },
    },
}

READ_FILE_TOOL: dict[str, Any] = {
    "type": "function",
    "function": {
        "name": "read_file",
        "description": (
            "Propose reading one UTF-8 text file inside the run's bound "
            "workspace. The file must be at most 256 KiB. Common secret and "
            "credential filenames, binary files, and excluded directories are "
            "denied. Approval may be manual or covered by a one-run read-only "
            "grant."
        ),
        "parameters": {
            "type": "object",
            "additionalProperties": False,
            "properties": {
                "path": {
                    "type": "string",
                    "description": (
                        "File path relative to the workspace root, or an "
                        "absolute path inside it."
                    ),
                },
                "purpose": {
                    "type": "string",
                    "description": (
                        "Short reason shown to the human. Do not include secrets."
                    ),
                },
            },
            "required": ["path", "purpose"],
        },
    },
}

_TOOL_SCHEMAS: dict[str, dict[str, Any]] = {
    "run_command": RUN_COMMAND_TOOL,
    "list_files": LIST_FILES_TOOL,
    "read_file": READ_FILE_TOOL,
}


class AgentError(RuntimeError):
    """A safe, user-facing loop state error with an HTTP status hint."""

    def __init__(
        self,
        message: str,
        *,
        http_status: int = 409,
        error_type: str = "agent_state",
    ) -> None:
        super().__init__(message)
        self.message = message
        self.http_status = http_status
        self.error_type = error_type


class AgentToolError(RuntimeError):
    """A model proposal that must not become an action."""

    def __init__(self, error_type: str, detail: str) -> None:
        super().__init__(detail)
        self.error_type = error_type
        self.detail = detail


class AgentStore:
    """SQLite index for loop state and transcript payloads."""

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
                CREATE TABLE IF NOT EXISTS agent_loops (
                    id TEXT PRIMARY KEY,
                    run_id TEXT NOT NULL,
                    status TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    payload TEXT NOT NULL
                )
                """
            )
            connection.execute(
                "CREATE INDEX IF NOT EXISTS idx_agent_run "
                "ON agent_loops(run_id, created_at)"
            )
            connection.execute(
                "CREATE INDEX IF NOT EXISTS idx_agent_status ON agent_loops(status)"
            )

    def save(self, loop: AgentLoop) -> None:
        payload = loop.model_dump_json()
        with self._write_lock, self._connect() as connection:
            connection.execute(
                """
                INSERT INTO agent_loops
                    (id, run_id, status, created_at, updated_at, payload)
                VALUES (?, ?, ?, ?, ?, ?)
                ON CONFLICT(id) DO UPDATE SET
                    status = excluded.status,
                    updated_at = excluded.updated_at,
                    payload = excluded.payload
                """,
                (
                    loop.id,
                    loop.run_id,
                    loop.status,
                    loop.created_at,
                    loop.updated_at,
                    payload,
                ),
            )

    def get(self, loop_id: str) -> AgentLoop | None:
        with self._connect() as connection:
            row = connection.execute(
                "SELECT payload FROM agent_loops WHERE id = ?",
                (loop_id,),
            ).fetchone()
        return self._load_row(row)

    def latest_for_run(self, run_id: str) -> AgentLoop | None:
        with self._connect() as connection:
            row = connection.execute(
                "SELECT payload FROM agent_loops WHERE run_id = ? "
                "ORDER BY rowid DESC LIMIT 1",
                (run_id,),
            ).fetchone()
        return self._load_row(row)

    def active_for_run(self, run_id: str) -> AgentLoop | None:
        placeholders = ",".join("?" for _ in AGENT_ACTIVE_STATUSES)
        with self._connect() as connection:
            row = connection.execute(
                f"SELECT payload FROM agent_loops WHERE run_id = ? "
                f"AND status IN ({placeholders}) ORDER BY rowid DESC LIMIT 1",
                (run_id, *sorted(AGENT_ACTIVE_STATUSES)),
            ).fetchone()
        return self._load_row(row)

    def list_by_status(self, status: AgentStatus) -> list[AgentLoop]:
        with self._connect() as connection:
            rows = connection.execute(
                "SELECT payload FROM agent_loops WHERE status = ? ORDER BY rowid ASC",
                (status,),
            ).fetchall()
        return [
            AgentLoop.model_validate_json(str(row["payload"])) for row in rows
        ]

    @staticmethod
    def _load_row(row: sqlite3.Row | None) -> AgentLoop | None:
        if row is None:
            return None
        return AgentLoop.model_validate_json(str(row["payload"]))


class AgentRuntime:
    """State machine around one model call per step and one optional action."""

    def __init__(
        self,
        runs: RunStore,
        store: AgentStore,
        events: EventLog,
        projects: ProjectRegistry,
        actions: ActionRuntime,
        gateway: ModelGateway,
        audit: AuditLog | None = None,
    ) -> None:
        self.runs = runs
        self.store = store
        self.events = events
        self.projects = projects
        self.actions = actions
        self.gateway = gateway
        self.audit = audit
        self._locks: dict[str, threading.RLock] = {}
        self._locks_guard = threading.Lock()
        self._stop_requests: dict[str, tuple[str, str]] = {}
        self._stop_requests_guard = threading.Lock()
        self._watchdog_stop = threading.Event()
        self._watchdog_thread: threading.Thread | None = None

    def _lock(self, run_id: str) -> threading.RLock:
        with self._locks_guard:
            return self._locks.setdefault(run_id, threading.RLock())

    @staticmethod
    def _remaining_seconds(
        grant: AutonomyGrant,
        now: datetime | None = None,
    ) -> int:
        if grant.status != "active":
            return 0
        try:
            expires = datetime.fromisoformat(grant.expires_at)
        except ValueError:
            return 0
        moment = now or datetime.now(UTC)
        return max(0, math.ceil((expires - moment).total_seconds()))

    def _request_stop(self, loop_id: str, status: str, note: str) -> None:
        with self._stop_requests_guard:
            self._stop_requests[loop_id] = (status, note)

    def _take_stop(self, loop_id: str) -> tuple[str, str] | None:
        with self._stop_requests_guard:
            return self._stop_requests.pop(loop_id, None)

    def _audit(self, action: str, **fields: object) -> str:
        if self.audit is None:
            return ""
        try:
            self.audit.append(action, **fields)
        except OSError as exc:
            return f"审计写入失败：{exc}"
        return ""

    # ---------- views and recovery ----------

    def view(self, loop: AgentLoop) -> AgentLoopView:
        last_action: ActionView | None = None
        if loop.last_action_id:
            try:
                last_action = self.actions.get_view(loop.last_action_id)
            except ActionError:
                last_action = None
        remaining = (
            self._remaining_seconds(loop.grant) if loop.grant is not None else 0
        )
        return AgentLoopView(
            **loop.model_dump(),
            last_action=last_action,
            wall_clock_remaining_seconds=remaining,
        )

    def latest(self, run_id: str) -> AgentLoopView | None:
        loop = self.store.latest_for_run(run_id)
        return self.view(loop) if loop is not None else None

    def recover(self) -> list[str]:
        """Mark loops that were mid-request when the backend died.

        Every active grant is invalidated on restart: it was bound to one run
        and cannot survive a process boundary. Waiting loops stay waiting but
        fall back to manual approval.
        """
        recovered: list[str] = []
        for loop in self.store.list_by_status("requesting"):
            loop = self._end_grant(loop, "interrupted", "backend_restart")
            now = utc_now()
            loop = loop.model_copy(
                update={
                    "status": "interrupted",
                    "updated_at": now,
                    "error_type": "backend_restart",
                    "error_detail": (
                        "后台在模型请求期间重启；Harness 未重放该步骤。"
                    ),
                }
            )
            self.store.save(loop)
            self.events.append(
                loop.run_id,
                EventIn(
                    type="agent.interrupted",
                    payload={
                        "loop_id": loop.id,
                        "step": loop.steps,
                        "error_type": "backend_restart",
                    },
                ),
            )
            recovered.append(loop.id)
        for loop in self.store.list_by_status("waiting_action"):
            self._end_grant(loop, "interrupted", "backend_restart")
        return recovered

    def interrupt_loop(
        self,
        loop_id: str,
        *,
        error_type: str,
        detail: str,
    ) -> AgentLoop | None:
        """Interrupt one active loop and cancel its pending action.

        Used by delegation recovery: a child loop must not stay continuable
        after its delegation was marked interrupted.
        """
        loop = self.store.get(loop_id)
        if loop is None:
            return None
        with self._lock(loop.run_id):
            current = self.store.get(loop_id)
            if current is None or current.status not in AGENT_ACTIVE_STATUSES:
                return current
            if current.status == "waiting_action":
                self._cancel_grant_action(current, detail)
            now = utc_now()
            current = current.model_copy(
                update={
                    "status": "interrupted",
                    "updated_at": now,
                    "error_type": error_type,
                    "error_detail": detail[:500],
                }
            )
            self.store.save(current)
            self.events.append(
                current.run_id,
                EventIn(
                    type="agent.interrupted",
                    payload={
                        "loop_id": current.id,
                        "step": current.steps,
                        "error_type": error_type,
                    },
                ),
            )
            return self._end_grant(current, "interrupted", error_type)

    def start_watchdog(self) -> None:
        if self._watchdog_thread is not None and self._watchdog_thread.is_alive():
            return
        self._watchdog_stop.clear()
        self._watchdog_thread = threading.Thread(
            target=self._watch_grants,
            daemon=True,
            name="harness-grant-watchdog",
        )
        self._watchdog_thread.start()

    def shutdown(self) -> None:
        self._watchdog_stop.set()
        thread = self._watchdog_thread
        if thread is not None:
            thread.join(timeout=2.0)
        self._watchdog_thread = None

    def _watch_grants(self) -> None:
        while not self._watchdog_stop.wait(1.0):
            try:
                self.expire_grants()
            except Exception as exc:
                self._audit(
                    "agent.watchdog_error",
                    error_type=type(exc).__name__,
                )

    def expire_grants(self, now: datetime | None = None) -> list[str]:
        """Finalize expired grants; in-flight steps stop after their response."""
        moment = now or datetime.now(UTC)
        loops: list[AgentLoop] = []
        for status in sorted(AGENT_ACTIVE_STATUSES):
            loops.extend(self.store.list_by_status(status))
        expired: list[str] = []
        for loop in loops:
            grant = loop.grant
            if grant is None or grant.status != "active":
                continue
            if self._remaining_seconds(grant, moment) > 0:
                continue
            self._request_stop(loop.id, "expired", _WALL_CLOCK_REASON)
            expired.append(loop.id)
            if loop.status != "waiting_action":
                # A model request is in flight; _step finalizes after it
                # returns so its in-memory copy cannot overwrite the stop.
                continue
            with self._lock(loop.run_id):
                current = self.store.get(loop.id)
                if (
                    current is not None
                    and current.status == "waiting_action"
                    and current.grant is not None
                    and current.grant.status == "active"
                ):
                    self._finalize_stop(
                        current,
                        "expired",
                        _WALL_CLOCK_REASON,
                    )
        return expired

    def _end_grant(self, loop: AgentLoop, status: str, reason: str) -> AgentLoop:
        grant = loop.grant
        if grant is None or grant.status != "active":
            return loop
        now = utc_now()
        updated_grant = grant.model_copy(
            update={
                "status": status,
                "ended_at": now,
                "end_reason": reason[:500],
            }
        )
        loop = loop.model_copy(
            update={"grant": updated_grant, "updated_at": now}
        )
        self.store.save(loop)
        event_type = {
            "ended": "agent.grant_ended",
            "revoked": "agent.grant_revoked",
            "expired": "agent.grant_expired",
            "interrupted": "agent.grant_interrupted",
        }.get(status, "agent.grant_ended")
        audit_error = self._audit(
            event_type,
            grant_id=grant.id,
            run_id=loop.run_id,
            project_id=grant.project_id,
            workspace_id=grant.workspace_id,
            status=status,
            reason=reason[:500],
        )
        self.events.append(
            loop.run_id,
            EventIn(
                type=event_type,
                payload={
                    "loop_id": loop.id,
                    "grant_id": grant.id,
                    "status": status,
                    "reason": reason[:500],
                    "audit_error": audit_error,
                },
            ),
        )
        return loop

    def _cancel_grant_action(self, loop: AgentLoop, note: str) -> str:
        if loop.status != "waiting_action" or not loop.last_action_id:
            return ""
        try:
            action = self.actions.get_view(loop.last_action_id)
        except ActionError:
            return "动作已不存在，未取消。"
        if action.status not in {"pending_approval", "approved", "running"}:
            return ""
        if action.status == "running" and action.tool not in _GRANT_TOOLS:
            # TDR-020 §6.2 still leaves running command semantics open.
            return "运行中的命令不随授权撤销自动终止。"
        try:
            self.actions.cancel(
                action.id,
                ActionCancel(note=note[:2000]),
            )
        except ActionError as exc:
            return f"取消动作失败：{exc.message[:300]}"
        return ""

    def _finalize_stop(self, loop: AgentLoop, status: str, note: str) -> AgentLoop:
        grant = loop.grant
        if grant is None or grant.status != "active":
            self._take_stop(loop.id)
            return loop
        reason = note or (
            "用户撤销了单次只读授权。" if status == "revoked" else _WALL_CLOCK_REASON
        )
        cancel_error = self._cancel_grant_action(loop, reason)
        now = utc_now()
        updated_grant = grant.model_copy(
            update={
                "status": status,
                "ended_at": now,
                "end_reason": reason[:500],
            }
        )
        loop = loop.model_copy(
            update={
                "grant": updated_grant,
                "status": "cancelled",
                "error_type": f"grant_{status}",
                "error_detail": reason[:500],
                "updated_at": now,
            }
        )
        self.store.save(loop)
        event_type = (
            "agent.grant_revoked" if status == "revoked" else "agent.grant_expired"
        )
        audit_error = self._audit(
            event_type,
            grant_id=grant.id,
            run_id=loop.run_id,
            project_id=grant.project_id,
            workspace_id=grant.workspace_id,
            status=status,
            reason=reason[:500],
        )
        self.events.append(
            loop.run_id,
            EventIn(
                type=event_type,
                payload={
                    "loop_id": loop.id,
                    "grant_id": grant.id,
                    "status": status,
                    "reason": reason[:500],
                    "last_action_id": loop.last_action_id,
                    "action_cancel_error": cancel_error,
                    "audit_error": audit_error,
                },
            ),
        )
        self.events.append(
            loop.run_id,
            EventIn(
                type="agent.cancelled",
                payload={
                    "loop_id": loop.id,
                    "note": reason[:500],
                    "last_action_id": loop.last_action_id,
                    "cause": f"grant_{status}",
                },
            ),
        )
        self._take_stop(loop.id)
        return loop

    def _check_grant_stop(self, loop: AgentLoop) -> AgentLoop | None:
        stop = self._take_stop(loop.id)
        if stop is not None:
            return self._finalize_stop(loop, stop[0], stop[1])
        grant = loop.grant
        if (
            grant is not None
            and grant.status == "active"
            and self._remaining_seconds(grant) <= 0
        ):
            return self._finalize_stop(loop, "expired", _WALL_CLOCK_REASON)
        return None

    @staticmethod
    def _grant_classes(tools: list[str]) -> list[DataClass]:
        classes: list[DataClass] = ["prompt", "metadata"]
        if tools:
            classes.append("logs")
        if "read_file" in tools:
            classes.append("code")
        return list(dict.fromkeys(classes))

    def _issue_grant(
        self,
        *,
        run_id: str,
        project_id: str,
        project_name: str,
        workspace_id: str,
        data: AgentLoopCreate,
        allowed_tools: Sequence[str],
    ) -> AutonomyGrant | None:
        request = data.grant
        if request is None:
            return None
        missing = [tool for tool in request.tools if tool not in allowed_tools]
        if missing:
            raise AgentError(
                "授权请求包含项目未启用的工具：" + "、".join(missing),
                http_status=422,
                error_type="grant_tool_not_allowed",
            )
        classes = self._grant_classes([str(tool) for tool in request.tools])
        decision = self.gateway.preflight(project_name, data.model, classes)
        if not decision.allowed:
            raise AgentError(
                f"数据出机策略拒绝只读授权：{decision.detail}",
                http_status=403,
                error_type="grant_egress_blocked",
            )
        started = datetime.now(UTC)
        grant = AutonomyGrant(
            id=uuid.uuid4().hex,
            project_id=project_id,
            project_name=project_name,
            workspace_id=workspace_id,
            provider=data.provider,
            profile=data.profile,
            model=data.model,
            tools=list(request.tools),
            data_classes=classes,
            max_steps=data.max_steps,
            max_wall_clock_seconds=request.max_wall_clock_seconds,
            started_at=started.isoformat(timespec="milliseconds"),
            expires_at=(
                started + timedelta(seconds=request.max_wall_clock_seconds)
            ).isoformat(timespec="milliseconds"),
        )
        audit_error = self._audit(
            "agent.grant_issued",
            grant_id=grant.id,
            run_id=run_id,
            project_id=project_id,
            project_name=project_name,
            provider=grant.provider,
            profile=grant.profile,
            model=grant.model,
            tools=list(grant.tools),
            data_classes=list(grant.data_classes),
            max_steps=grant.max_steps,
            max_wall_clock_seconds=grant.max_wall_clock_seconds,
            policy_fingerprint=decision.policy_fingerprint,
        )
        if audit_error:
            raise AgentError(
                "授权无法写入审计日志，已拒绝发起。",
                http_status=503,
                error_type="audit_write_failed",
            )
        return grant

    # ---------- lifecycle ----------

    def start(self, run_id: str, data: AgentLoopCreate) -> AgentLoopView:
        with self._lock(run_id):
            run = self.runs.get_run(run_id)
            if run is None:
                raise AgentError(
                    "任务不存在。",
                    http_status=404,
                    error_type="run_not_found",
                )
            if run.status != "running":
                raise AgentError(
                    "任务必须处于运行中才能启动 Agent 循环。",
                    error_type="run_not_running",
                )
            project_name = (run.project or "").strip()
            if not project_name:
                raise AgentError(
                    "任务未设置项目，无法绑定工具白名单。",
                    http_status=422,
                    error_type="project_missing",
                )
            try:
                projects = self.projects.list()
            except ProjectRegistryError as exc:
                raise AgentError(
                    f"项目登记无法读取：{exc.message}",
                    http_status=500,
                    error_type="project_registry_invalid",
                ) from exc
            project = next(
                (item for item in projects if item.name == project_name),
                None,
            )
            if project is None:
                raise AgentError(
                    f"项目未登记：{project_name!r}；请先在项目面板登记项目根。",
                    error_type="project_not_registered",
                )
            if data.grant is not None and not run.workspace_id:
                raise AgentError(
                    "只读授权需要任务绑定工作区；请先绑定工作区。",
                    http_status=422,
                    error_type="grant_requires_workspace",
                )
            allowed_tools = [
                tool for tool in project.allowed_tools if tool in _TOOL_SCHEMAS
            ]
            if not run.workspace_id:
                file_tools = [
                    tool for tool in allowed_tools if tool != "run_command"
                ]
                allowed_tools = [
                    tool for tool in allowed_tools if tool == "run_command"
                ]
                if file_tools and not allowed_tools:
                    raise AgentError(
                        "只读文件工具需要任务绑定工作区；请绑定工作区或启用 "
                        "run_command。",
                        error_type="workspace_required_for_file_tools",
                    )
            if not allowed_tools:
                raise AgentError(
                    "项目未启用任何 Agent 工具，Agent 循环没有可用工具。",
                    error_type="tool_not_allowed",
                )
            if self.store.active_for_run(run_id) is not None:
                raise AgentError(
                    "该任务已有进行中的 Agent 循环；请先完成或取消它。",
                    error_type="loop_active",
                )

            # Unknown providers are rejected before a loop record exists.
            get_provider(data.provider)
            grant = self._issue_grant(
                run_id=run_id,
                project_id=project.id,
                project_name=project.name,
                workspace_id=run.workspace_id or "",
                data=data,
                allowed_tools=allowed_tools,
            )

            now = utc_now()
            declared = list(dict.fromkeys([*data.data_classes, "prompt"]))
            loop = AgentLoop(
                id=uuid.uuid4().hex,
                run_id=run_id,
                project_id=project.id,
                project_name=project.name,
                provider=data.provider,
                profile=data.profile,
                model=data.model,
                prompt=data.prompt,
                data_classes=declared,
                allowed_tools=allowed_tools,
                temperature=data.temperature,
                max_tokens=data.max_tokens,
                max_steps=data.max_steps,
                max_total_tokens=data.max_total_tokens,
                grant=grant,
                status="requesting",
                messages=[
                    AgentMessage(role="system", content=SYSTEM_PROMPT),
                    AgentMessage(role="user", content=data.prompt),
                ],
                created_at=now,
                updated_at=now,
            )
            self.store.save(loop)
            self.events.append(
                run_id,
                EventIn(
                    type="agent.started",
                    payload={
                        "loop_id": loop.id,
                        "project_id": project.id,
                        "project_name": project.name,
                        "provider": loop.provider,
                        "profile": loop.profile,
                        "model": loop.model,
                        "allowed_tools": list(loop.allowed_tools),
                        "data_classes": list(self._classes(loop)),
                        "max_steps": loop.max_steps,
                        "max_total_tokens": loop.max_total_tokens,
                        "max_tokens": loop.max_tokens,
                        "temperature": loop.temperature,
                        "grant_id": grant.id if grant is not None else "",
                        "grant_tools": (
                            list(grant.tools) if grant is not None else []
                        ),
                        "grant_wall_clock_seconds": (
                            grant.max_wall_clock_seconds
                            if grant is not None
                            else 0
                        ),
                    },
                ),
            )
            if grant is not None:
                self.events.append(
                    run_id,
                    EventIn(
                        type="agent.grant_issued",
                        payload={
                            "loop_id": loop.id,
                            "grant_id": grant.id,
                            "project_id": grant.project_id,
                            "workspace_id": grant.workspace_id,
                            "tools": list(grant.tools),
                            "data_classes": list(grant.data_classes),
                            "max_steps": grant.max_steps,
                            "max_wall_clock_seconds": (
                                grant.max_wall_clock_seconds
                            ),
                            "started_at": grant.started_at,
                            "expires_at": grant.expires_at,
                        },
                    ),
                )
            return self.view(self._step(loop))

    def continue_loop(self, run_id: str) -> AgentLoopView:
        with self._lock(run_id):
            run = self.runs.get_run(run_id)
            if run is None:
                raise AgentError(
                    "任务不存在。",
                    http_status=404,
                    error_type="run_not_found",
                )
            if run.status != "running":
                raise AgentError(
                    "任务必须处于运行中才能继续 Agent 循环。",
                    error_type="run_not_running",
                )
            loop = self.store.active_for_run(run_id)
            if loop is None:
                raise AgentError(
                    "没有等待工具结果的 Agent 循环。",
                    error_type="loop_not_waiting",
                )
            if loop.status != "waiting_action" or not loop.last_action_id:
                raise AgentError(
                    "Agent 循环当前不在等待工具结果。",
                    error_type="loop_not_waiting",
                )
            action_id = loop.last_action_id
            tool_call_id = loop.last_tool_call_id
            if not tool_call_id:
                loop = self._fail(
                    loop,
                    stage="state",
                    error_type="tool_call_missing",
                    detail="循环缺少上一次工具调用 id，无法回填结果。",
                )
                return self.view(loop)

            try:
                action = self.actions.get_view(action_id)
            except ActionError:
                loop = self._fail(
                    loop,
                    stage="state",
                    error_type="action_missing",
                    detail="循环引用的动作已不存在，无法回填结果。",
                )
                return self.view(loop)
            if action.status not in TERMINAL_ACTION_STATUSES:
                raise AgentError(
                    f"动作 {action.id} 尚未结束（{action.status}）；"
                    "请先批准并执行，或拒绝/取消它。",
                    error_type="action_not_terminal",
                )

            return self.view(self._resume_from_action(loop, action))

    def _resume_from_action(self, loop: AgentLoop, action: ActionView) -> AgentLoop:
        note = action.cancel_note or (
            action.error_detail
            if action.status in {"rejected", "failed", "timed_out", "interrupted"}
            else ""
        )
        if action.tool == "run_command":
            result: dict[str, object] = {
                "action_id": action.id,
                "tool": action.tool,
                "status": action.status,
                "exit_code": action.exit_code,
                "expected_exit_code": action.expected_exit_code,
                "timed_out": action.timed_out,
                "duration_ms": action.duration_ms,
                "stdout_bytes": action.stdout_bytes,
                "stderr_bytes": action.stderr_bytes,
                "stdout_truncated": action.stdout_truncated,
                "stderr_truncated": action.stderr_truncated,
                "stdout": action.stdout_preview,
                "stderr": action.stderr_preview,
                "error_type": action.error_type,
                "note": note,
            }
        else:
            result = {
                "action_id": action.id,
                "tool": action.tool,
                "status": action.status,
                "path": action.path,
                "resolved_path": action.resolved_path,
                "workspace_id": action.workspace_id,
                "workspace_name": action.workspace_name,
                "target_kind": action.target_kind,
                "duration_ms": action.duration_ms,
                "file_size": action.file_size,
                "file_sha256": action.file_sha256,
                "file_truncated": action.file_truncated,
                "entries": [
                    entry.model_dump() for entry in action.file_entries
                ],
                "content": (
                    action.file_preview if action.tool == "read_file" else ""
                ),
                "error_type": action.error_type,
                "note": note,
            }
        content = json.dumps(result, ensure_ascii=False, separators=(",", ":"))
        loop.messages.append(
            AgentMessage(
                role="tool",
                content=content,
                tool_call_id=loop.last_tool_call_id,
            )
        )
        loop.updated_at = utc_now()
        self.store.save(loop)
        self.events.append(
            loop.run_id,
            EventIn(
                type="agent.continued",
                payload={
                    "loop_id": loop.id,
                    "action_id": action.id,
                    "action_status": action.status,
                    "step": loop.steps + 1,
                    "result_chars": len(content),
                },
            ),
        )
        return self._step(loop)

    def cancel(self, run_id: str, data: AgentCancel) -> AgentLoopView:
        with self._lock(run_id):
            run = self.runs.get_run(run_id)
            if run is None:
                raise AgentError(
                    "任务不存在。",
                    http_status=404,
                    error_type="run_not_found",
                )
            loop = self.store.active_for_run(run_id)
            if loop is None or loop.status != "waiting_action":
                raise AgentError(
                    "只有等待动作结果的 Agent 循环可以取消。",
                    error_type="loop_not_waiting",
                )
            now = utc_now()
            loop = loop.model_copy(
                update={
                    "status": "cancelled",
                    "updated_at": now,
                    "error_type": "cancelled",
                    "error_detail": data.note,
                }
            )
            self.store.save(loop)
            self.events.append(
                run_id,
                EventIn(
                    type="agent.cancelled",
                    payload={
                        "loop_id": loop.id,
                        "note": data.note,
                        "last_action_id": loop.last_action_id,
                    },
                ),
            )
            loop = self._end_grant(loop, "ended", "cancelled")
            return self.view(loop)

    def revoke_grant(
        self,
        run_id: str,
        data: AgentGrantRevoke,
    ) -> AgentLoopView:
        loop = self.store.active_for_run(run_id)
        if loop is None:
            raise AgentError(
                "没有进行中的 Agent 循环。",
                error_type="loop_not_active",
            )
        if loop.grant is None:
            raise AgentError(
                "该循环没有可撤销的只读授权。",
                error_type="grant_missing",
            )
        if loop.grant.status != "active":
            raise AgentError(
                "该授权已经结束，无法再次撤销。",
                error_type="grant_not_active",
            )
        # Set the stop flag before taking the run lock so an in-flight model
        # request cannot start another action after it returns.
        self._request_stop(loop.id, "revoked", data.note)
        with self._lock(run_id):
            current = self.store.get(loop.id)
            if (
                current is not None
                and current.grant is not None
                and current.grant.status == "active"
            ):
                current = self._finalize_stop(current, "revoked", data.note)
            elif current is not None:
                self._take_stop(current.id)
            if current is None:
                raise AgentError(
                    "Agent 循环已不存在。",
                    http_status=404,
                    error_type="loop_not_found",
                )
            return self.view(current)

    # ---------- one model step ----------

    def _step(self, loop: AgentLoop) -> AgentLoop:
        stopped = self._check_grant_stop(loop)
        if stopped is not None:
            return stopped
        if loop.steps >= loop.max_steps:
            return self._limit(loop, "steps")
        if not loop.usage_unknown and loop.tokens_used >= loop.max_total_tokens:
            return self._limit(loop, "tokens")

        loop.steps += 1
        loop.status = "requesting"
        loop.error_type = ""
        loop.error_detail = ""
        loop.updated_at = utc_now()
        self.store.save(loop)
        classes = self._classes(loop)
        self.events.append(
            loop.run_id,
            EventIn(
                type="agent.step_requested",
                payload={
                    "loop_id": loop.id,
                    "step": loop.steps,
                    "message_count": len(loop.messages),
                    "has_tool_results": any(
                        message.role == "tool" for message in loop.messages
                    ),
                    "data_classes": list(classes),
                    "max_steps": loop.max_steps,
                    "max_total_tokens": loop.max_total_tokens,
                    "tokens_used": loop.tokens_used,
                },
            ),
        )

        tools = [
            _TOOL_SCHEMAS[name]
            for name in loop.allowed_tools
            if name in _TOOL_SCHEMAS
        ] or None
        try:
            completion, _decision = self.gateway.complete(
                loop.run_id,
                provider=loop.provider,
                profile=loop.profile,
                model=loop.model,
                messages=self._provider_messages(loop),
                tools=tools,
                data_classes=classes,
                temperature=loop.temperature,
                max_tokens=loop.max_tokens,
                require_content=False,
                loop_id=loop.id,
                step=loop.steps,
            )
        except ModelEgressDeniedError as exc:
            return self._fail(
                loop,
                stage="egress",
                error_type="egress_blocked",
                detail=exc.decision.detail,
            )
        except CredentialError as exc:
            return self._fail(
                loop,
                stage="credential",
                error_type=type(exc).__name__,
                detail=str(exc),
            )
        except ModelAdapterError as exc:
            return self._fail(
                loop,
                stage=exc.stage,
                error_type=exc.error_type or type(exc).__name__,
                detail=exc.message,
            )
        except Exception as exc:  # keep the loop state truthful, then surface it
            self._fail(
                loop,
                stage="internal",
                error_type=type(exc).__name__,
                detail="Agent 循环内部错误；详情未写入事件。",
            )
            raise

        self._account_usage(loop, completion)
        tool_calls = [
            AgentToolCall(id=call.id, name=call.name, arguments=call.arguments)
            for call in completion.tool_calls
        ]
        loop.messages.append(
            AgentMessage(
                role="assistant",
                content=completion.content,
                tool_calls=tool_calls,
            )
        )
        loop.last_assistant_text = completion.content
        loop.updated_at = utc_now()
        self.store.save(loop)
        self.events.append(
            loop.run_id,
            EventIn(
                type="agent.step_responded",
                payload={
                    "loop_id": loop.id,
                    "step": loop.steps,
                    "finish_reason": completion.finish_reason,
                    "usage": completion.usage.model_dump(),
                    "tokens_used": loop.tokens_used,
                    "usage_unknown": loop.usage_unknown,
                    "response_chars": len(completion.content),
                    "tool_call_count": len(tool_calls),
                },
            ),
        )

        stopped = self._check_grant_stop(loop)
        if stopped is not None:
            return stopped
        if not tool_calls:
            loop.status = "completed"
            loop.updated_at = utc_now()
            self.store.save(loop)
            self.events.append(
                loop.run_id,
                EventIn(
                    type="agent.completed",
                    payload={
                        "loop_id": loop.id,
                        "steps": loop.steps,
                        "tokens_used": loop.tokens_used,
                        "usage_unknown": loop.usage_unknown,
                        "response_chars": len(completion.content),
                    },
                ),
            )
            return self._end_grant(loop, "ended", "completed")

        if loop.steps >= loop.max_steps:
            return self._limit(loop, "steps")
        if not loop.usage_unknown and loop.tokens_used >= loop.max_total_tokens:
            return self._limit(loop, "tokens")
        if len(tool_calls) != 1:
            return self._fail(
                loop,
                stage="tool_call",
                error_type="too_many_tool_calls",
                detail=(
                    f"模型一次提议了 {len(tool_calls)} 个工具调用；"
                    "v0 每步只允许 1 个。"
                ),
            )

        stopped = self._check_grant_stop(loop)
        if stopped is not None:
            return stopped
        call = tool_calls[0]
        try:
            action = self._create_action(loop, call)
        except AgentToolError as exc:
            return self._fail(
                loop,
                stage="tool_call",
                error_type=exc.error_type,
                detail=exc.detail,
            )

        loop.status = "waiting_action"
        loop.last_action_id = action.id
        loop.last_tool_call_id = call.id
        loop.action_ids.append(action.id)
        loop.updated_at = utc_now()
        self.store.save(loop)
        self.events.append(
            loop.run_id,
            EventIn(
                type="agent.tool_proposed",
                payload={
                    "loop_id": loop.id,
                    "step": loop.steps,
                    "tool_call_id": call.id,
                    "tool": call.name,
                    "action_id": action.id,
                },
            ),
        )
        self.events.append(
            loop.run_id,
            EventIn(
                type="agent.waiting_action",
                payload={
                    "loop_id": loop.id,
                    "action_id": action.id,
                    "step": loop.steps,
                },
            ),
        )
        stopped = self._check_grant_stop(loop)
        if stopped is not None:
            return stopped
        if (
            loop.grant is not None
            and loop.grant.status == "active"
            and action.tool in loop.grant.tools
        ):
            return self._auto_execute(loop, action)
        return loop

    def _auto_execute(self, loop: AgentLoop, action: ActionView) -> AgentLoop:
        grant = loop.grant
        if grant is None or grant.status != "active":
            return loop
        try:
            self.actions.approve_with_grant(action.id, grant_id=grant.id)
            executed = self.actions.execute(action.id)
        except ActionError as exc:
            try:
                latest = self.actions.get_view(action.id)
                if latest.status in {"pending_approval", "approved"}:
                    self.actions.cancel(
                        action.id,
                        ActionCancel(note=f"授权自动执行失败：{exc.message[:1800]}"),
                    )
            except ActionError:
                pass
            return self._fail(
                loop,
                stage="grant",
                error_type="auto_execution_failed",
                detail=exc.message,
            )
        return self._resume_from_action(loop, executed)

    def _create_action(self, loop: AgentLoop, call: AgentToolCall) -> ActionView:
        if call.name not in _TOOL_SCHEMAS:
            raise AgentToolError(
                "unknown_tool",
                f"模型提议了未启用的工具 {call.name!r}。",
            )
        try:
            raw = json.loads(call.arguments)
        except (TypeError, ValueError) as exc:
            raise AgentToolError(
                "arguments_not_json",
                "工具参数不是有效 JSON。",
            ) from exc
        if not isinstance(raw, dict):
            raise AgentToolError(
                "arguments_not_object",
                "工具参数必须是 JSON 对象。",
            )
        if call.name == "run_command":
            return self._create_command_action(loop, raw)
        return self._create_file_action(loop, cast(ActionTool, call.name), raw)

    def _create_command_action(
        self,
        loop: AgentLoop,
        raw: dict[str, Any],
    ) -> ActionView:
        unknown = sorted(set(raw) - _RUN_COMMAND_FIELDS)
        if unknown:
            raise AgentToolError(
                "arguments_unknown_field",
                "工具参数包含未知字段：" + "、".join(unknown)[:300],
            )

        command = raw.get("command")
        if not isinstance(command, str) or not command.strip():
            raise AgentToolError(
                "arguments_invalid",
                "command 必须是非空字符串。",
            )
        purpose = raw.get("purpose")
        if not isinstance(purpose, str) or not purpose.strip():
            raise AgentToolError(
                "arguments_invalid",
                "purpose 必须是非空字符串。",
            )
        args = raw.get("args", [])
        if not isinstance(args, list) or any(
            not isinstance(item, str) for item in args
        ):
            raise AgentToolError(
                "arguments_invalid",
                "args 必须是字符串数组。",
            )
        cwd = raw.get("cwd", ".")
        if not isinstance(cwd, str) or not cwd.strip():
            raise AgentToolError(
                "arguments_invalid",
                "cwd 必须是非空字符串。",
            )
        timeout = raw.get("timeout_seconds", 300)
        expected = raw.get("expected_exit_code", 0)
        if (
            not isinstance(timeout, int)
            or isinstance(timeout, bool)
            or not 1 <= timeout <= 3600
        ):
            raise AgentToolError(
                "arguments_invalid",
                "timeout_seconds 必须是 1–3600 的整数。",
            )
        if (
            not isinstance(expected, int)
            or isinstance(expected, bool)
            or not -255 <= expected <= 255
        ):
            raise AgentToolError(
                "arguments_invalid",
                "expected_exit_code 必须是 -255–255 的整数。",
            )

        try:
            data = ActionCreate(
                project_id=loop.project_id,
                tool="run_command",
                argv=[command, *args],
                cwd=cwd,
                timeout_seconds=timeout,
                expected_exit_code=expected,
                purpose=purpose,
            )
        except ValidationError as exc:
            first = exc.errors()[0]
            location = ".".join(str(part) for part in first.get("loc", ()))
            message = str(first.get("msg", "invalid value"))
            raise AgentToolError(
                "arguments_invalid",
                f"工具参数校验失败：{location} {message}"[:500],
            ) from exc

        try:
            return self.actions.create(loop.run_id, data)
        except ActionError as exc:
            raise AgentToolError(
                "action_rejected",
                exc.message[:500],
            ) from exc

    def _create_file_action(
        self,
        loop: AgentLoop,
        tool: ActionTool,
        raw: dict[str, Any],
    ) -> ActionView:
        unknown = sorted(set(raw) - _FILE_ARGUMENT_FIELDS)
        if unknown:
            raise AgentToolError(
                "arguments_unknown_field",
                "工具参数包含未知字段：" + "、".join(unknown)[:300],
            )
        path = raw.get("path")
        if not isinstance(path, str) or not path.strip():
            raise AgentToolError(
                "arguments_invalid",
                "path 必须是非空字符串。",
            )
        purpose = raw.get("purpose")
        if not isinstance(purpose, str) or not purpose.strip():
            raise AgentToolError(
                "arguments_invalid",
                "purpose 必须是非空字符串。",
            )
        try:
            data = ActionCreate(
                project_id=loop.project_id,
                tool=tool,
                path=path,
                purpose=purpose,
            )
        except ValidationError as exc:
            first = exc.errors()[0]
            location = ".".join(str(part) for part in first.get("loc", ()))
            message = str(first.get("msg", "invalid value"))
            raise AgentToolError(
                "arguments_invalid",
                f"工具参数校验失败：{location} {message}"[:500],
            ) from exc

        try:
            return self.actions.create(loop.run_id, data)
        except ActionError as exc:
            raise AgentToolError(
                "action_rejected",
                exc.message[:500],
            ) from exc

    # ---------- helpers ----------

    def _classes(self, loop: AgentLoop) -> tuple[str, ...]:
        classes = list(loop.data_classes)
        tool_names: dict[str, str] = {}
        has_tool_result = False
        has_file_content = False
        for message in loop.messages:
            if message.role == "assistant":
                for call in message.tool_calls:
                    tool_names[call.id] = call.name
            elif message.role == "tool":
                has_tool_result = True
                if tool_names.get(message.tool_call_id or "") == "read_file":
                    has_file_content = True
        if has_tool_result:
            classes.extend(["logs", "metadata"])
        if has_file_content:
            classes.append("code")
        return tuple(dict.fromkeys(classes))

    @staticmethod
    def _provider_messages(loop: AgentLoop) -> list[dict[str, Any]]:
        messages: list[dict[str, Any]] = []
        for message in loop.messages:
            if message.role == "tool":
                messages.append(
                    {
                        "role": "tool",
                        "tool_call_id": message.tool_call_id or "",
                        "content": message.content,
                    }
                )
                continue
            item: dict[str, Any] = {
                "role": message.role,
                "content": message.content,
            }
            if message.role == "assistant" and message.tool_calls:
                if not message.content:
                    item["content"] = None
                item["tool_calls"] = [
                    {
                        "id": call.id,
                        "type": "function",
                        "function": {
                            "name": call.name,
                            "arguments": call.arguments,
                        },
                    }
                    for call in message.tool_calls
                ]
            messages.append(item)
        return messages

    @staticmethod
    def _account_usage(loop: AgentLoop, completion: ChatCompletion) -> None:
        usage = completion.usage
        if usage.total_tokens is not None:
            loop.tokens_used += usage.total_tokens
        elif (
            usage.prompt_tokens is not None
            and usage.completion_tokens is not None
        ):
            loop.tokens_used += usage.prompt_tokens + usage.completion_tokens
        else:
            loop.usage_unknown = True

    def _fail(
        self,
        loop: AgentLoop,
        *,
        stage: str,
        error_type: str,
        detail: str,
    ) -> AgentLoop:
        loop.status = "failed"
        loop.updated_at = utc_now()
        loop.error_type = error_type
        loop.error_detail = detail[:500]
        self.store.save(loop)
        self.events.append(
            loop.run_id,
            EventIn(
                type="agent.failed",
                payload={
                    "loop_id": loop.id,
                    "step": loop.steps,
                    "stage": stage,
                    "error_type": error_type,
                    "detail": detail[:500],
                },
            ),
        )
        return self._end_grant(loop, "ended", error_type)

    def _limit(self, loop: AgentLoop, reason: str) -> AgentLoop:
        loop.status = "limit_reached"
        loop.updated_at = utc_now()
        loop.error_type = f"limit_{reason}"
        loop.error_detail = (
            f"达到{'步数' if reason == 'steps' else 'token'}上限："
            f"steps={loop.steps}/{loop.max_steps}, "
            f"tokens={loop.tokens_used}/{loop.max_total_tokens}"
            f"{'（用量未报告）' if loop.usage_unknown else ''}。"
        )
        self.store.save(loop)
        self.events.append(
            loop.run_id,
            EventIn(
                type="agent.limit_reached",
                payload={
                    "loop_id": loop.id,
                    "reason": reason,
                    "steps": loop.steps,
                    "max_steps": loop.max_steps,
                    "tokens_used": loop.tokens_used,
                    "max_total_tokens": loop.max_total_tokens,
                    "usage_unknown": loop.usage_unknown,
                },
            ),
        )
        return self._end_grant(loop, "ended", f"limit_{reason}")
