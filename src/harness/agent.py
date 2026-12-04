"""Local Agent loop v0: model proposals, human approval, bounded steps.

The loop never executes commands or reads files itself. It asks the model for
at most one tool proposal per step, validates it, and creates a normal pending
action. The user approves and executes that action separately, then explicitly
continues the loop. The transcript lives in SQLite; the event log keeps only
metadata and never prompt, completion, tool arguments, or tool output text.
"""

from __future__ import annotations

import json
import sqlite3
import threading
import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any, cast

from pydantic import ValidationError

from .actions import ActionError, ActionRuntime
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
    ActionCreate,
    ActionTool,
    ActionView,
    AgentCancel,
    AgentLoop,
    AgentLoopCreate,
    AgentLoopView,
    AgentMessage,
    AgentStatus,
    AgentToolCall,
    EventIn,
)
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

SYSTEM_PROMPT = (
    "You are the model half of Harness, a local-first agent workbench for one "
    "researcher. You may propose at most ONE tool call per assistant turn. "
    "Tools are limited to the list supplied with this request: a local command, "
    "a directory listing, or a read-only text file read inside the run's bound "
    "workspace. Every proposal is shown to the human, who must approve and "
    "execute it separately; you cannot run or read anything yourself. After a "
    "tool result arrives, either propose the next single tool call or give a "
    "final answer in plain text. Never claim that a command ran or a file was "
    "read unless a tool result says so. Do not invent results. If no listed "
    "tool is suitable, answer in text."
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
            "The human must approve and execute this proposal."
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
            "denied. The human must approve and execute this proposal."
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
    ) -> None:
        self.runs = runs
        self.store = store
        self.events = events
        self.projects = projects
        self.actions = actions
        self.gateway = gateway
        self._locks: dict[str, threading.RLock] = {}
        self._locks_guard = threading.Lock()

    def _lock(self, run_id: str) -> threading.RLock:
        with self._locks_guard:
            return self._locks.setdefault(run_id, threading.RLock())

    # ---------- views and recovery ----------

    def view(self, loop: AgentLoop) -> AgentLoopView:
        last_action: ActionView | None = None
        if loop.last_action_id:
            try:
                last_action = self.actions.get_view(loop.last_action_id)
            except ActionError:
                last_action = None
        return AgentLoopView(**loop.model_dump(), last_action=last_action)

    def latest(self, run_id: str) -> AgentLoopView | None:
        loop = self.store.latest_for_run(run_id)
        return self.view(loop) if loop is not None else None

    def recover(self) -> list[str]:
        """Mark loops that were mid-request when the backend died."""
        recovered: list[str] = []
        for loop in self.store.list_by_status("requesting"):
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
        return recovered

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
                        action.file_preview
                        if action.tool == "read_file"
                        else ""
                    ),
                    "error_type": action.error_type,
                    "note": note,
                }
            content = json.dumps(result, ensure_ascii=False, separators=(",", ":"))
            loop.messages.append(
                AgentMessage(
                    role="tool",
                    content=content,
                    tool_call_id=tool_call_id,
                )
            )
            loop.updated_at = utc_now()
            self.store.save(loop)
            self.events.append(
                run_id,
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
            return self.view(self._step(loop))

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
            return self.view(loop)

    # ---------- one model step ----------

    def _step(self, loop: AgentLoop) -> AgentLoop:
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
            return loop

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
        return loop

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
        return loop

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
        return loop
