"""Local, rebuildable memory index over run metadata.

The index is derived data: run cards, deterministic event summaries, and
artifact names. Event payloads pass through an explicit whitelist so free-form
content (prompts, checkpoint notes, stdout, argv) cannot leak into the index.
Nothing here calls a model or touches the network; v1 is metadata only and
keeps ``workspace_id`` reserved for the Workspace v1 schema.
"""

from __future__ import annotations

import json
import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Literal

from .config import utc_now
from .events import EventLog
from .models import (
    Checkpoint,
    Event,
    MemoryHit,
    MemoryStatus,
    MemoryTimeline,
    MemoryTimelineEntry,
    ResumeSummary,
    ResumeSummaryAction,
    ResumeSummaryArtifact,
    ResumeSummaryCheckpoint,
    ResumeSummaryEvent,
    ResumeSummaryModelCall,
    Run,
)
from .store import RunStore

MAX_RUNS_PER_SYNC = 10_000
MAX_BODY_CHARS = 2000
MAX_FIELD_CHARS = 120
_MATCH_MIN_CHARS = 3

_TERMINAL_ACTION_STATUSES = {
    "succeeded",
    "failed",
    "timed_out",
    "cancelled",
    "interrupted",
}

_ACTION_LABELS = {
    "succeeded": "动作成功",
    "failed": "动作失败",
    "timed_out": "动作超时",
    "cancelled": "动作已取消",
    "interrupted": "动作中断",
}

_KIND_COLUMNS = ("run", "event", "artifact")


class MemoryIndexError(RuntimeError):
    """Raised when the derived index cannot be read or updated."""


class MemoryUnavailableError(MemoryIndexError):
    """Raised when this SQLite build cannot provide FTS5 trigram search."""


def _text(value: Any, limit: int = MAX_FIELD_CHARS) -> str:
    if value is None:
        return ""
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, (int, float)):
        return str(value)
    if isinstance(value, str):
        return " ".join(value.split())[:limit]
    if isinstance(value, list):
        items = [_text(item, 40) for item in value[:8]]
        return ",".join(item for item in items if item)[:limit]
    return ""


def _fields(payload: dict[str, Any], keys: tuple[str, ...]) -> str:
    """Render a whitelist of scalar payload fields for the index."""
    parts: list[str] = []
    for key in keys:
        if key not in payload:
            continue
        rendered = _text(payload[key])
        if rendered:
            parts.append(f"{key}={rendered}")
    return " · ".join(parts)


def summarize_event(event: Event) -> tuple[str, str]:
    """Return a deterministic (title, body) summary for one event.

    Unknown events keep their type only; arbitrary caller payloads are never
    copied into the index.
    """
    payload = event.payload
    etype = event.type

    if etype == "run.created":
        return "任务已登记", _fields(payload, ("project", "model", "status"))
    if etype == "run.status_changed":
        before = _text(payload.get("from"), 40)
        after = _text(payload.get("to"), 40)
        return f"状态改为 {after or 'unknown'}", f"from={before} · to={after}"
    if etype == "run.checkpoint":
        label = _text(payload.get("label"), 80)
        state = _text(payload.get("external_state"), 40)
        return f"检查点：{label or '未命名'}", f"external_state={state or 'unknown'}"
    if etype == "run.resumed":
        return "从检查点恢复", _fields(payload, ("checkpoint_seq", "external_state"))
    if etype == "run.interrupted":
        return "后台重启标记中断", _fields(payload, ("reason", "previous_status"))
    if etype == "artifact.added":
        name = _text(payload.get("name"), 80)
        return f"产物：{name or '未命名'}", _fields(
            payload, ("media_type", "size", "sha256")
        )
    if etype == "action.requested":
        tool = _text(payload.get("tool"), 40)
        purpose = _text(payload.get("purpose"), 160)
        detail = _fields(payload, ("tool", "cwd", "timeout_seconds"))
        return f"动作请求：{tool or 'run_command'}", (
            f"purpose={purpose} · {detail}" if purpose else detail
        )
    if etype == "action.approved":
        return "动作已批准", _fields(payload, ("action_id",))
    if etype == "action.rejected":
        return "动作已拒绝", _fields(payload, ("action_id",))
    if etype == "action.started":
        return "动作开始执行", _fields(payload, ("action_id", "pid", "timeout_seconds"))
    if etype.startswith("action."):
        status = etype.removeprefix("action.")
        if status in _TERMINAL_ACTION_STATUSES:
            return _ACTION_LABELS[status], _fields(
                payload,
                (
                    "action_id",
                    "exit_code",
                    "expected_exit_code",
                    "duration_ms",
                    "timed_out",
                    "error_type",
                ),
            )
    if etype == "agent.started":
        return "Agent 循环开始", _fields(
            payload, ("provider", "model", "max_steps", "allowed_tools")
        )
    if etype == "agent.step_requested":
        return "Agent 请求模型", _fields(
            payload, ("step", "message_count", "tokens_used", "data_classes")
        )
    if etype == "agent.step_responded":
        return "Agent 收到回复", _fields(
            payload,
            ("step", "finish_reason", "tokens_used", "tool_call_count", "response_chars"),
        )
    if etype == "agent.tool_proposed":
        return "Agent 提议工具", _fields(payload, ("tool", "action_id", "step"))
    if etype == "agent.waiting_action":
        return "Agent 等待动作结果", _fields(payload, ("action_id", "step"))
    if etype == "agent.continued":
        return "Agent 继续下一步", _fields(payload, ("action_status", "step"))
    if etype == "agent.completed":
        return "Agent 循环完成", _fields(
            payload, ("steps", "tokens_used", "usage_unknown", "response_chars")
        )
    if etype == "agent.failed":
        return "Agent 循环失败", _fields(payload, ("stage", "error_type", "step"))
    if etype == "agent.cancelled":
        return "Agent 循环已取消", _fields(payload, ("loop_id", "last_action_id"))
    if etype == "agent.limit_reached":
        return "Agent 达到上限", _fields(
            payload, ("reason", "steps", "tokens_used", "max_total_tokens")
        )
    if etype == "agent.interrupted":
        return "Agent 循环中断", _fields(payload, ("step", "error_type"))
    if etype == "model.requested":
        return "模型请求已发送", _fields(
            payload,
            ("provider", "model", "data_classes", "prompt_chars", "message_count"),
        )
    if etype == "model.responded":
        return "模型回复已收到", _fields(
            payload,
            (
                "provider",
                "model",
                "response_model",
                "finish_reason",
                "latency_ms",
                "response_chars",
                "request_id",
            ),
        )
    if etype == "model.failed":
        return "模型调用失败", _fields(
            payload, ("provider", "model", "stage", "error_type", "status_code")
        )
    return f"事件 {etype}", ""


def _run_card(run: Run, events: list[Event]) -> str:
    lines = [
        f"项目：{run.project or '未登记'}",
        f"模型：{run.model or '未指定'}",
        f"状态：{run.status}",
        f"事件数：{len(events)}",
        f"创建：{run.created_at}",
        f"更新：{run.updated_at}",
    ]
    if events:
        title, _ = summarize_event(events[-1])
        lines.append(f"最近事件：{events[-1].ts} {title}")
    checkpoints = [event for event in events if event.type == "run.checkpoint"]
    if checkpoints:
        payload = checkpoints[-1].payload
        label = _text(payload.get("label"), 80) or "未命名"
        state = _text(payload.get("external_state"), 40) or "unknown"
        lines.append(f"最新检查点：{label}（外部状态 {state}）")
    artifact_names = [
        _text(event.payload.get("name"), 80)
        for event in events
        if event.type == "artifact.added"
    ]
    names = [name for name in artifact_names if name][-5:]
    if names:
        lines.append("最近产物：" + "、".join(names))
    purposes = [
        _text(event.payload.get("purpose"), 80)
        for event in events
        if event.type == "action.requested"
    ]
    recent_purposes = [purpose for purpose in purposes if purpose][-3:]
    if recent_purposes:
        lines.append("最近动作：" + "；".join(recent_purposes))
    return "\n".join(lines)[:MAX_BODY_CHARS]


def _escape_like(value: str) -> str:
    return value.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


def _parse_depends_on(value: object) -> list[str]:
    if not isinstance(value, str) or not value:
        return []
    try:
        parsed = json.loads(value)
    except (TypeError, ValueError):
        return []
    if not isinstance(parsed, list):
        return []
    return [item for item in parsed if isinstance(item, str)]


def _parse_ready(value: object) -> bool | None:
    if value is None:
        return None
    if isinstance(value, int):
        return bool(value)
    return None


def _like_snippet(body: str, query: str) -> str:
    if not body:
        return ""
    index = body.casefold().find(query.casefold())
    if index < 0:
        return body[:180]
    start = max(0, index - 60)
    end = min(len(body), index + len(query) + 120)
    prefix = "…" if start > 0 else ""
    suffix = "…" if end < len(body) else ""
    return f"{prefix}{body[start:end]}{suffix}"


def _action_summaries(events: list[Event]) -> list[ResumeSummaryAction]:
    states: dict[str, dict[str, Any]] = {}
    order: list[str] = []
    for event in events:
        if not event.type.startswith("action."):
            continue
        action_id = event.payload.get("action_id")
        if not isinstance(action_id, str) or not action_id:
            continue
        if action_id not in states:
            states[action_id] = {
                "action_id": action_id,
                "tool": "",
                "status": "",
                "purpose": "",
                "exit_code": None,
            }
            order.append(action_id)
        state = states[action_id]
        if event.type == "action.requested":
            state["tool"] = _text(event.payload.get("tool"), 60)
            state["purpose"] = _text(event.payload.get("purpose"), 160)
            state["status"] = "pending_approval"
        elif event.type == "action.approved":
            state["status"] = "approved"
        elif event.type == "action.rejected":
            state["status"] = "rejected"
        elif event.type == "action.started":
            state["status"] = "running"
        else:
            status = event.type.removeprefix("action.")
            if status in _TERMINAL_ACTION_STATUSES:
                state["status"] = status
                exit_code = event.payload.get("exit_code")
                if isinstance(exit_code, int):
                    state["exit_code"] = exit_code
    return [ResumeSummaryAction(**states[action_id]) for action_id in order[-5:]]


def _model_call_summaries(events: list[Event]) -> list[ResumeSummaryModelCall]:
    statuses: dict[str, Literal["requested", "responded", "failed"]] = {
        "model.requested": "requested",
        "model.responded": "responded",
        "model.failed": "failed",
    }
    calls = [
        ResumeSummaryModelCall(
            provider=_text(event.payload.get("provider"), 60),
            model=_text(event.payload.get("model"), 100),
            status=status,
            ts=event.ts,
        )
        for event in events
        if (status := statuses.get(event.type)) is not None
    ]
    return calls[-5:]


def build_resume_summary(
    run: Run,
    events: list[Event],
    checkpoints: list[Checkpoint],
) -> ResumeSummary:
    """Build the deterministic handoff summary shown before continuing work."""
    latest_events = [
        ResumeSummaryEvent(
            seq=event.seq,
            ts=event.ts,
            type=event.type,
            summary=summarize_event(event)[0],
        )
        for event in events[-5:]
    ]
    artifacts: list[ResumeSummaryArtifact] = []
    for event in events:
        if event.type != "artifact.added":
            continue
        size_value = event.payload.get("size")
        artifacts.append(
            ResumeSummaryArtifact(
                sha256=_text(event.payload.get("sha256"), 64),
                name=_text(event.payload.get("name"), 200),
                media_type=_text(event.payload.get("media_type"), 120),
                size=size_value if isinstance(size_value, int) else 0,
                seq=event.seq,
            )
        )
    artifacts = artifacts[-10:]
    actions = _action_summaries(events)
    model_calls = _model_call_summaries(events)

    next_steps: list[str] = []
    if run.status == "interrupted":
        next_steps.append(
            "状态为已中断：先在检查点面板核实外部状态，再通过恢复接口从最新检查点继续；"
            "Harness 不探活外部进程。"
        )
    elif run.status == "unknown":
        next_steps.append("状态未知：先人工核实外部状态并记录检查点，再决定是否恢复。")
    elif run.status == "failed":
        next_steps.append(
            "状态为失败：查看最近事件中的错误类型与失败位置，修复后记录检查点并新建或恢复任务。"
        )
    elif run.status == "running":
        next_steps.append(
            "状态为运行中：确认后台未被重启；后台重启会把残留运行标记为中断且不重放动作。"
        )
    elif run.status == "created":
        next_steps.append("任务尚未开始：可登记检查点、发起模型调用或创建本机动作。")
    elif run.status == "succeeded":
        next_steps.append(
            "任务已完成：如需继续，基于最新产物新建任务，或在同一任务记录新的检查点。"
        )
    elif run.status == "cancelled":
        next_steps.append("任务已取消：如需继续，请新建任务或在人工核实后记录检查点。")

    if checkpoints:
        latest = checkpoints[-1]
        next_steps.append(
            f"最新检查点 #{latest.seq}「{latest.label}」（外部状态 {latest.external_state}）。"
        )
    elif run.status in {"interrupted", "unknown"}:
        next_steps.append("没有可用检查点：恢复接口会拒绝；请先人工核实并记录检查点。")

    pending_actions = [action for action in actions if action.status == "pending_approval"]
    if pending_actions:
        next_steps.append(
            f"有 {len(pending_actions)} 个动作待批准；批准与执行相互独立，执行前请复核命令。"
        )
    if not events:
        next_steps.append("还没有事件：任务只有登记信息。")
    next_steps.append("本摘要由固定规则生成，未调用模型。")

    return ResumeSummary(
        run_id=run.id,
        title=run.title,
        project=run.project or "",
        model=run.model or "",
        status=run.status,
        created_at=run.created_at,
        updated_at=run.updated_at,
        event_count=len(events),
        checkpoints=[
            ResumeSummaryCheckpoint(
                id=checkpoint.id,
                seq=checkpoint.seq,
                label=checkpoint.label,
                external_state=checkpoint.external_state,
                created_at=checkpoint.created_at,
            )
            for checkpoint in checkpoints
        ],
        latest_events=latest_events,
        artifacts=artifacts,
        actions=actions,
        recent_model_calls=model_calls,
        next_steps=next_steps,
        generated_at=utc_now(),
    )


class MemoryIndex:
    """SQLite FTS5 index over run metadata; safe to delete and rebuild."""

    def __init__(self, db_path: Path) -> None:
        self.db_path = db_path
        db_path.parent.mkdir(parents=True, exist_ok=True)
        self.fts_available = False
        self.fts_detail = ""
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
                CREATE TABLE IF NOT EXISTS memory_docs (
                    id TEXT PRIMARY KEY,
                    kind TEXT NOT NULL,
                    run_id TEXT NOT NULL DEFAULT '',
                    project TEXT NOT NULL DEFAULT '',
                    title TEXT NOT NULL,
                    body TEXT NOT NULL DEFAULT '',
                    status TEXT NOT NULL DEFAULT '',
                    model TEXT NOT NULL DEFAULT '',
                    event_count INTEGER NOT NULL DEFAULT 0,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    workspace_id TEXT NOT NULL DEFAULT '',
                    task_id TEXT NOT NULL DEFAULT '',
                    owner TEXT NOT NULL DEFAULT '',
                    depends_on TEXT NOT NULL DEFAULT '[]',
                    ready INTEGER
                )
                """
            )
            columns = {
                row["name"]
                for row in connection.execute(
                    "PRAGMA table_info(memory_docs)"
                ).fetchall()
            }
            for name, ddl in (
                ("task_id", "TEXT NOT NULL DEFAULT ''"),
                ("owner", "TEXT NOT NULL DEFAULT ''"),
                ("depends_on", "TEXT NOT NULL DEFAULT '[]'"),
                ("ready", "INTEGER"),
            ):
                if name not in columns:
                    connection.execute(
                        f"ALTER TABLE memory_docs ADD COLUMN {name} {ddl}"
                    )
            connection.execute(
                "CREATE INDEX IF NOT EXISTS idx_memory_docs_kind "
                "ON memory_docs(kind, updated_at DESC)"
            )
            connection.execute(
                "CREATE INDEX IF NOT EXISTS idx_memory_docs_project "
                "ON memory_docs(project, updated_at DESC)"
            )
            connection.execute(
                """
                CREATE TABLE IF NOT EXISTS memory_cursor (
                    run_id TEXT PRIMARY KEY,
                    last_seq INTEGER NOT NULL,
                    updated_at TEXT NOT NULL
                )
                """
            )
            connection.execute(
                """
                CREATE TABLE IF NOT EXISTS memory_meta (
                    key TEXT PRIMARY KEY,
                    value TEXT NOT NULL
                )
                """
            )
            self.fts_available, self.fts_detail = self._ensure_fts(connection)

    @staticmethod
    def _ensure_fts(connection: sqlite3.Connection) -> tuple[bool, str]:
        try:
            connection.execute(
                """
                CREATE VIRTUAL TABLE IF NOT EXISTS memory_fts USING fts5(
                    title,
                    body,
                    content='memory_docs',
                    content_rowid='rowid',
                    tokenize='trigram'
                )
                """
            )
        except sqlite3.OperationalError as exc:
            return False, f"FTS5 trigram 不可用：{exc}"
        connection.execute(
            """
            CREATE TRIGGER IF NOT EXISTS memory_docs_ai AFTER INSERT ON memory_docs BEGIN
                INSERT INTO memory_fts(rowid, title, body)
                VALUES (new.rowid, new.title, new.body);
            END
            """
        )
        connection.execute(
            """
            CREATE TRIGGER IF NOT EXISTS memory_docs_ad AFTER DELETE ON memory_docs BEGIN
                INSERT INTO memory_fts(memory_fts, rowid, title, body)
                VALUES ('delete', old.rowid, old.title, old.body);
            END
            """
        )
        connection.execute(
            """
            CREATE TRIGGER IF NOT EXISTS memory_docs_au AFTER UPDATE ON memory_docs BEGIN
                INSERT INTO memory_fts(memory_fts, rowid, title, body)
                VALUES ('delete', old.rowid, old.title, old.body);
                INSERT INTO memory_fts(rowid, title, body)
                VALUES (new.rowid, new.title, new.body);
            END
            """
        )
        doc_count = connection.execute("SELECT COUNT(*) FROM memory_docs").fetchone()[0]
        fts_count = connection.execute("SELECT COUNT(*) FROM memory_fts").fetchone()[0]
        if doc_count != fts_count:
            connection.execute("INSERT INTO memory_fts(memory_fts) VALUES('rebuild')")
        return True, "tokenizer=trigram"

    @staticmethod
    def _set_meta(connection: sqlite3.Connection, key: str, value: str) -> None:
        connection.execute(
            """
            INSERT INTO memory_meta(key, value) VALUES (?, ?)
            ON CONFLICT(key) DO UPDATE SET value = excluded.value
            """,
            (key, value),
        )

    def _record_error(self, detail: str) -> None:
        with self._connect() as connection:
            self._set_meta(connection, "sync_error", detail[:1000])

    def sync(
        self,
        runs: RunStore,
        events: EventLog,
        *,
        max_runs: int = MAX_RUNS_PER_SYNC,
    ) -> MemoryStatus:
        """Incrementally index new events, then refresh run cards."""
        if not self.fts_available:
            raise MemoryUnavailableError(self.fts_detail)
        try:
            with self._connect() as connection:
                run_list = runs.list_runs(limit=max_runs)
                truncated = len(run_list) == max_runs
                for run in run_list:
                    run_events = events.read(run.id)
                    self._upsert_run_doc(connection, run, run_events)
                    row = connection.execute(
                        "SELECT last_seq FROM memory_cursor WHERE run_id = ?",
                        (run.id,),
                    ).fetchone()
                    last_seq = int(row["last_seq"]) if row is not None else 0
                    for event in run_events:
                        if event.seq > last_seq:
                            self._upsert_event_doc(connection, run, event)
                    connection.execute(
                        """
                        INSERT INTO memory_cursor(run_id, last_seq, updated_at)
                        VALUES (?, ?, ?)
                        ON CONFLICT(run_id) DO UPDATE SET
                            last_seq = excluded.last_seq,
                            updated_at = excluded.updated_at
                        """,
                        (run.id, len(run_events), utc_now()),
                    )
                self._set_meta(connection, "last_sync_at", utc_now())
                self._set_meta(connection, "runs_truncated", "1" if truncated else "0")
                self._set_meta(connection, "sync_error", "")
        except (sqlite3.Error, MemoryIndexError) as exc:
            self._record_error(f"{type(exc).__name__}: {exc}")
            raise MemoryIndexError(str(exc)) from exc
        except Exception as exc:
            self._record_error(f"{type(exc).__name__}: {exc}")
            raise
        return self.status()

    def _upsert_run_doc(
        self,
        connection: sqlite3.Connection,
        run: Run,
        events: list[Event],
    ) -> None:
        updated_at = run.updated_at
        if events:
            updated_at = max(updated_at, events[-1].ts)
        self._upsert_doc(
            connection,
            doc_id=f"run:{run.id}",
            kind="run",
            run_id=run.id,
            project=run.project or "",
            title=run.title,
            body=_run_card(run, events),
            status=run.status,
            model=run.model or "",
            event_count=len(events),
            created_at=run.created_at,
            updated_at=updated_at,
            workspace_id=run.workspace_id,
        )

    def _upsert_event_doc(
        self,
        connection: sqlite3.Connection,
        run: Run,
        event: Event,
    ) -> None:
        title, body = summarize_event(event)
        self._upsert_doc(
            connection,
            doc_id=f"event:{run.id}:{event.seq}",
            kind="event",
            run_id=run.id,
            project=run.project or "",
            title=title,
            body=body,
            status="",
            model="",
            event_count=0,
            created_at=event.ts,
            updated_at=event.ts,
            workspace_id=run.workspace_id,
        )
        if event.type != "artifact.added":
            return
        sha256 = _text(event.payload.get("sha256"), 64)
        name = _text(event.payload.get("name"), 200)
        if not sha256 or not name:
            return
        size = event.payload.get("size")
        media_type = _text(event.payload.get("media_type"), 120)
        body = "\n".join(
            [
                f"项目：{run.project or '未登记'}",
                f"运行：{run.title}",
                f"类型：{media_type or 'unknown'}",
                f"大小：{size} 字节" if isinstance(size, int) else "大小：未知",
                f"SHA-256：{sha256}",
            ]
        )
        self._upsert_doc(
            connection,
            doc_id=f"artifact:{run.id}:{sha256}",
            kind="artifact",
            run_id=run.id,
            project=run.project or "",
            title=name,
            body=body,
            status="",
            model="",
            event_count=0,
            created_at=event.ts,
            updated_at=event.ts,
            workspace_id=run.workspace_id,
        )

    @staticmethod
    def _upsert_doc(
        connection: sqlite3.Connection,
        *,
        doc_id: str,
        kind: Literal["run", "event", "artifact"],
        run_id: str,
        project: str,
        title: str,
        body: str,
        status: str,
        model: str,
        event_count: int,
        created_at: str,
        updated_at: str,
        workspace_id: str = "",
        task_id: str = "",
        owner: str = "",
        depends_on: list[str] | None = None,
        ready: bool | None = None,
    ) -> None:
        connection.execute(
            """
            INSERT INTO memory_docs (
                id, kind, run_id, project, title, body, status, model,
                event_count, created_at, updated_at, workspace_id,
                task_id, owner, depends_on, ready
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(id) DO UPDATE SET
                kind = excluded.kind,
                run_id = excluded.run_id,
                project = excluded.project,
                title = excluded.title,
                body = excluded.body,
                status = excluded.status,
                model = excluded.model,
                event_count = excluded.event_count,
                created_at = excluded.created_at,
                updated_at = excluded.updated_at,
                workspace_id = excluded.workspace_id,
                task_id = excluded.task_id,
                owner = excluded.owner,
                depends_on = excluded.depends_on,
                ready = excluded.ready
            """,
            (
                doc_id,
                kind,
                run_id,
                project,
                title[:500],
                body[:MAX_BODY_CHARS],
                status[:40],
                model[:200],
                event_count,
                created_at,
                updated_at,
                workspace_id,
                task_id,
                owner,
                json.dumps(depends_on or [], ensure_ascii=False),
                None if ready is None else int(ready),
            ),
        )

    def search(
        self,
        query: str,
        *,
        project: str | None = None,
        run_id: str | None = None,
        kind: Literal["run", "event", "artifact"] | None = None,
        limit: int = 20,
    ) -> list[MemoryHit]:
        if not self.fts_available:
            raise MemoryUnavailableError(self.fts_detail)
        phrase = query.strip()
        if not phrase:
            return []
        bounded = max(1, min(limit, 100))
        filters: list[str] = []
        params: list[Any] = []
        if project is not None:
            filters.append("d.project = ?")
            params.append(project)
        if run_id is not None:
            filters.append("d.run_id = ?")
            params.append(run_id)
        if kind is not None:
            filters.append("d.kind = ?")
            params.append(kind)
        filter_sql = "".join(f" AND {item}" for item in filters)

        with self._connect() as connection:
            if len(phrase) >= _MATCH_MIN_CHARS:
                match = '"' + phrase.replace('"', '""') + '"'
                rows = connection.execute(
                    f"""
                    SELECT d.*,
                           snippet(memory_fts, -1, '', '', ' … ', 24) AS snippet,
                           bm25(memory_fts) AS rank
                    FROM memory_fts
                    JOIN memory_docs d ON d.rowid = memory_fts.rowid
                    WHERE memory_fts MATCH ?{filter_sql}
                    ORDER BY rank
                    LIMIT ?
                    """,
                    [match, *params, bounded],
                ).fetchall()
            else:
                like = "%" + _escape_like(phrase) + "%"
                rows = connection.execute(
                    f"""
                    SELECT d.*, '' AS snippet, NULL AS rank
                    FROM memory_docs d
                    WHERE (d.title LIKE ? ESCAPE '\\' OR d.body LIKE ? ESCAPE '\\')
                    {filter_sql}
                    ORDER BY d.updated_at DESC
                    LIMIT ?
                    """,
                    [like, like, *params, bounded],
                ).fetchall()

        hits: list[MemoryHit] = []
        for row in rows:
            snippet = row["snippet"]
            if not isinstance(snippet, str) or not snippet:
                snippet = _like_snippet(row["body"] or "", phrase)
            rank = row["rank"]
            hits.append(
                MemoryHit(
                    doc_id=row["id"],
                    kind=row["kind"],
                    run_id=row["run_id"],
                    project=row["project"],
                    title=row["title"],
                    snippet=snippet,
                    status=row["status"],
                    model=row["model"],
                    created_at=row["created_at"],
                    updated_at=row["updated_at"],
                    workspace_id=row["workspace_id"],
                    task_id=row["task_id"],
                    owner=row["owner"],
                    depends_on=_parse_depends_on(row["depends_on"]),
                    ready=_parse_ready(row["ready"]),
                    rank=float(rank) if isinstance(rank, (int, float)) else None,
                )
            )
        return hits

    def timeline(self, *, project: str | None = None, limit: int = 50) -> MemoryTimeline:
        bounded = max(1, min(limit, 200))
        with self._connect() as connection:
            if project is None:
                rows = connection.execute(
                    """
                    SELECT * FROM memory_docs
                    WHERE kind = 'run'
                    ORDER BY updated_at DESC, rowid DESC
                    LIMIT ?
                    """,
                    (bounded,),
                ).fetchall()
            else:
                rows = connection.execute(
                    """
                    SELECT * FROM memory_docs
                    WHERE kind = 'run' AND project = ?
                    ORDER BY updated_at DESC, rowid DESC
                    LIMIT ?
                    """,
                    (project, bounded),
                ).fetchall()
            indexed_at = self._meta_value(connection, "last_sync_at")
        entries = [
            MemoryTimelineEntry(
                run_id=row["run_id"],
                title=row["title"],
                project=row["project"],
                status=row["status"],
                model=row["model"],
                event_count=row["event_count"],
                created_at=row["created_at"],
                updated_at=row["updated_at"],
                workspace_id=row["workspace_id"],
                task_id=row["task_id"],
                owner=row["owner"],
                depends_on=_parse_depends_on(row["depends_on"]),
                ready=_parse_ready(row["ready"]),
            )
            for row in rows
        ]
        return MemoryTimeline(
            project=project or "",
            entries=entries,
            indexed_at=indexed_at,
        )

    def status(self) -> MemoryStatus:
        with self._connect() as connection:
            counts: dict[str, int] = {kind: 0 for kind in _KIND_COLUMNS}
            for row in connection.execute(
                "SELECT kind, COUNT(*) AS total FROM memory_docs GROUP BY kind"
            ):
                counts[str(row["kind"])] = int(row["total"])
            meta = {
                str(row["key"]): str(row["value"])
                for row in connection.execute("SELECT key, value FROM memory_meta")
            }
        return MemoryStatus(
            available=self.fts_available,
            detail=self.fts_detail,
            tokenizer="trigram" if self.fts_available else "",
            docs=sum(counts.values()),
            runs_indexed=counts.get("run", 0),
            events_indexed=counts.get("event", 0),
            artifacts_indexed=counts.get("artifact", 0),
            last_sync_at=meta.get("last_sync_at", ""),
            sync_error=meta.get("sync_error", ""),
            runs_truncated=meta.get("runs_truncated") == "1",
        )

    def rebuild(
        self,
        runs: RunStore,
        events: EventLog,
        *,
        max_runs: int = MAX_RUNS_PER_SYNC,
    ) -> MemoryStatus:
        if not self.fts_available:
            raise MemoryUnavailableError(self.fts_detail)
        with self._connect() as connection:
            connection.execute("DELETE FROM memory_docs")
            connection.execute("DELETE FROM memory_cursor")
            connection.execute("INSERT INTO memory_fts(memory_fts) VALUES('rebuild')")
            self._set_meta(connection, "last_sync_at", "")
            self._set_meta(connection, "runs_truncated", "0")
            self._set_meta(connection, "sync_error", "")
        return self.sync(runs, events, max_runs=max_runs)

    @staticmethod
    def _meta_value(connection: sqlite3.Connection, key: str) -> str:
        row = connection.execute(
            "SELECT value FROM memory_meta WHERE key = ?", (key,)
        ).fetchone()
        return str(row["value"]) if row is not None else ""
