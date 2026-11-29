"""Project-scoped local commands with explicit approval and durable evidence.

A command is never started by ``create``. The user must approve the exact argv
and then execute it. Output bytes are stored as content-addressed artifacts;
the event log records only metadata. This module is not a sandbox: commands run
as the current OS user and may access files or networks outside the project.
"""

from __future__ import annotations

import contextlib
import os
import re
import shutil
import sqlite3
import subprocess
import threading
import time
import traceback
import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import IO

from .artifacts import ArtifactError, ArtifactStore
from .config import utc_now
from .events import EventLog
from .models import (
    Action,
    ActionApproval,
    ActionCancel,
    ActionCreate,
    ActionStatus,
    ActionView,
    Artifact,
    EventIn,
    ToolInfo,
)
from .policy import load_policies
from .projects import ProjectRegistry, ProjectRegistryError
from .store import RunStore

MAX_OUTPUT_BYTES = 1024 * 1024
PREVIEW_BYTES = 2048
_READ_CHUNK = 65536

TOOL_INFOS: tuple[ToolInfo, ...] = (
    ToolInfo(
        name="run_command",
        description="在已登记项目根内以 argv 执行一个本地命令；每次执行都需要显式批准。",
        approval_required=True,
        command_scoped=True,
    ),
)

_SECRET_PATTERNS: tuple[re.Pattern[str], ...] = (
    re.compile(r"(?i)\bsk-[a-z0-9_-]{8,}"),
    re.compile(r"(?i)\bbearer\s+\S{8,}"),
    re.compile(r"(?i)(api[_-]?key|token|secret|password)\s*[=:]\s*\S{3,}"),
    re.compile(
        r"(?i)^--?(api[_-]?key|token|secret|password|access[_-]?key)(=|$)"
    ),
)


class ActionError(RuntimeError):
    """A safe, user-facing action failure with an HTTP status hint."""

    def __init__(
        self,
        message: str,
        *,
        http_status: int = 400,
        error_type: str = "invalid_action",
    ) -> None:
        super().__init__(message)
        self.message = message
        self.http_status = http_status
        self.error_type = error_type


def list_tool_infos() -> list[ToolInfo]:
    """Return the fixed v0 tool whitelist."""
    return [info.model_copy(deep=True) for info in TOOL_INFOS]


def _inside(root: Path, candidate: Path) -> bool:
    try:
        candidate.relative_to(root)
    except ValueError:
        return False
    return True


def _validate_existing_cwd(root: Path, candidate: Path) -> Path:
    try:
        resolved = candidate.resolve(strict=True)
    except OSError as exc:
        raise ActionError(f"cwd 无法解析：{exc}", error_type="cwd_invalid") from exc
    if not _inside(root, resolved):
        raise ActionError(
            "cwd 越出登记的项目根。",
            error_type="cwd_outside_project",
        )
    if not resolved.is_dir():
        raise ActionError("cwd 必须是已存在的目录。", error_type="cwd_not_directory")
    return resolved


def _resolve_cwd(root: Path, value: str) -> Path:
    candidate = Path(value)
    if candidate.is_absolute():
        raise ActionError(
            "cwd 必须是项目根内的相对路径。",
            error_type="cwd_not_relative",
        )
    return _validate_existing_cwd(root, root / candidate)


def _resolve_executable(argv0: str, root: Path, cwd: Path) -> Path:
    candidate = Path(argv0).expanduser()
    has_separator = candidate.parent != Path(".")
    if candidate.is_absolute():
        try:
            resolved = candidate.resolve(strict=True)
        except OSError as exc:
            raise ActionError(
                f"可执行文件不存在：{exc}",
                error_type="executable_not_found",
            ) from exc
    elif has_separator:
        try:
            resolved = (cwd / candidate).resolve(strict=True)
        except OSError as exc:
            raise ActionError(
                f"相对可执行文件不存在：{exc}",
                error_type="executable_not_found",
            ) from exc
        if not _inside(root, resolved):
            raise ActionError(
                "相对可执行文件越出登记的项目根。",
                error_type="executable_outside_project",
            )
    else:
        which = shutil.which(argv0)
        if which is None:
            raise ActionError(
                f"找不到命令：{argv0!r}",
                error_type="executable_not_found",
            )
        resolved = Path(which).resolve(strict=True)
    if not resolved.is_file():
        raise ActionError("可执行文件必须是普通文件。", error_type="executable_not_file")
    return resolved


def _check_argv_secrets(argv: list[str]) -> None:
    for index, item in enumerate(argv, start=1):
        for pattern in _SECRET_PATTERNS:
            if pattern.search(item):
                raise ActionError(
                    f"argv 第 {index} 项疑似包含密钥或令牌；v0 拒绝把凭据写入事件日志。"
                    " 请改用本机凭证库或环境变量，且不要打印密钥。",
                    error_type="secret_in_argv",
                )


def _policy_snapshot(policy_path: Path, project: str) -> tuple[str, str]:
    document = load_policies(policy_path)
    file_issues = document.file_issues()
    if file_issues:
        detail = "；".join(issue.message for issue in file_issues)
        raise ActionError(
            f"策略文件无效，拒绝创建本地动作：{detail}",
            http_status=409,
            error_type="policy_file_invalid",
        )
    project_issues = document.project_issues(project)
    if project_issues:
        detail = "；".join(issue.message for issue in project_issues)
        raise ActionError(
            f"项目策略无效，拒绝创建本地动作：{detail}",
            http_status=409,
            error_type="policy_invalid",
        )
    policy = document.policies.get(project)
    return (policy.mode if policy else "unconfigured", document.fingerprint)


class ActionStore:
    """SQLite index for actions; the event log and artifacts remain files."""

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
                CREATE TABLE IF NOT EXISTS actions (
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
                "CREATE INDEX IF NOT EXISTS idx_actions_run ON actions(run_id, created_at)"
            )
            connection.execute(
                "CREATE INDEX IF NOT EXISTS idx_actions_status ON actions(status)"
            )

    def save(self, action: Action) -> None:
        payload = action.model_dump_json()
        with self._write_lock, self._connect() as connection:
            connection.execute(
                """
                INSERT INTO actions (id, run_id, status, created_at, updated_at, payload)
                VALUES (?, ?, ?, ?, ?, ?)
                ON CONFLICT(id) DO UPDATE SET
                    status = excluded.status,
                    updated_at = excluded.updated_at,
                    payload = excluded.payload
                """,
                (
                    action.id,
                    action.run_id,
                    action.status,
                    action.created_at,
                    action.updated_at,
                    payload,
                ),
            )

    def get(self, action_id: str) -> Action | None:
        with self._connect() as connection:
            row = connection.execute(
                "SELECT payload FROM actions WHERE id = ?",
                (action_id,),
            ).fetchone()
        if row is None:
            return None
        return Action.model_validate_json(str(row["payload"]))

    def list_for_run(self, run_id: str) -> list[Action]:
        with self._connect() as connection:
            rows = connection.execute(
                "SELECT payload FROM actions WHERE run_id = ? ORDER BY rowid ASC",
                (run_id,),
            ).fetchall()
        return [Action.model_validate_json(str(row["payload"])) for row in rows]

    def list_by_status(self, status: ActionStatus) -> list[Action]:
        with self._connect() as connection:
            rows = connection.execute(
                "SELECT payload FROM actions WHERE status = ? ORDER BY rowid ASC",
                (status,),
            ).fetchall()
        return [Action.model_validate_json(str(row["payload"])) for row in rows]


class _StreamCollector(threading.Thread):
    """Drain one pipe while keeping only the first bounded bytes."""

    def __init__(self, stream: IO[bytes] | None, limit: int) -> None:
        super().__init__(daemon=True)
        self.stream = stream
        self.limit = limit
        self.data = bytearray()
        self.total = 0
        self.truncated = False
        self.error = ""

    def run(self) -> None:
        if self.stream is None:
            return
        try:
            while True:
                chunk = self.stream.read(_READ_CHUNK)
                if not chunk:
                    break
                self.total += len(chunk)
                remaining = self.limit - len(self.data)
                if remaining > 0:
                    self.data.extend(chunk[:remaining])
                if len(chunk) > remaining:
                    self.truncated = True
        except (OSError, ValueError) as exc:
            self.error = f"{type(exc).__name__}: {exc}"[:300]


class ActionRuntime:
    """Approval, execution, output capture, and restart semantics for actions."""

    def __init__(
        self,
        runs: RunStore,
        store: ActionStore,
        events: EventLog,
        projects: ProjectRegistry,
        artifacts: ArtifactStore,
        policy_path: Path,
    ) -> None:
        self.runs = runs
        self.store = store
        self.events = events
        self.projects = projects
        self.artifacts = artifacts
        self.policy_path = policy_path
        self._active: dict[str, subprocess.Popen[bytes]] = {}
        self._cancel_requested: set[str] = set()
        self._interrupted: set[str] = set()
        self._lock = threading.RLock()
        self._execute_lock = threading.Lock()
        self._shutdown = False

    # ---------- views and policy ----------

    @staticmethod
    def _preview(artifact: Artifact | None, store: ArtifactStore) -> str:
        if artifact is None:
            return ""
        try:
            path = store.data_path(artifact.sha256)
            if path is None:
                return ""
            with path.open("rb") as handle:
                data = handle.read(PREVIEW_BYTES + 1)
        except (ArtifactError, OSError):
            return ""
        clipped = len(data) > PREVIEW_BYTES
        text = data[:PREVIEW_BYTES].decode("utf-8", errors="replace")
        return text + ("\n…" if clipped else "")

    def view(self, action: Action) -> ActionView:
        return ActionView(
            **action.model_dump(),
            stdout_preview=self._preview(action.stdout_artifact, self.artifacts),
            stderr_preview=self._preview(action.stderr_artifact, self.artifacts),
        )

    def list_views(self, run_id: str) -> list[ActionView]:
        return [self.view(action) for action in self.store.list_for_run(run_id)]

    def get_view(self, action_id: str) -> ActionView:
        action = self.store.get(action_id)
        if action is None:
            raise ActionError(
                "动作不存在。",
                http_status=404,
                error_type="action_not_found",
            )
        return self.view(action)

    # ---------- lifecycle ----------

    def recover(self) -> list[str]:
        """Mark actions left running by a previous backend as interrupted."""
        recovered: list[str] = []
        for action in self.store.list_by_status("running"):
            now = utc_now()
            updated = action.model_copy(
                update={
                    "status": "interrupted",
                    "updated_at": now,
                    "finished_at": now,
                    "error_type": "backend_restart",
                    "error_detail": (
                        "后台在动作运行期间重启；Harness 未探活、未重放、未接管原进程。"
                    ),
                }
            )
            self.store.save(updated)
            self._append_status(updated, "action.interrupted")
            recovered.append(action.id)
        return recovered

    def create(self, run_id: str, data: ActionCreate) -> ActionView:
        run = self.runs.get_run(run_id)
        if run is None:
            raise ActionError(
                "任务不存在。",
                http_status=404,
                error_type="run_not_found",
            )
        try:
            project = self.projects.require(data.project_id)
        except ProjectRegistryError as exc:
            raise ActionError(str(exc), http_status=404, error_type="project_not_found") from exc
        if data.tool not in project.allowed_tools:
            raise ActionError(
                f"项目未启用工具 {data.tool!r}；请先登记白名单。",
                http_status=403,
                error_type="tool_not_allowed",
            )
        if run.project and run.project.strip() != project.name:
            raise ActionError(
                "任务的 project 与所选登记项目名不一致，拒绝把动作挂到错误项目根。",
                http_status=409,
                error_type="project_mismatch",
            )
        root = Path(project.root)
        cwd = _resolve_cwd(root, data.cwd)
        executable = _resolve_executable(data.argv[0], root, cwd)
        _check_argv_secrets(data.argv)
        policy_mode, policy_fingerprint = _policy_snapshot(
            self.policy_path, project.name
        )
        now = utc_now()
        action = Action(
            id=uuid.uuid4().hex,
            run_id=run_id,
            project_id=project.id,
            project_name=project.name,
            tool=data.tool,
            argv=data.argv,
            resolved_executable=str(executable),
            cwd=str(cwd),
            timeout_seconds=data.timeout_seconds,
            expected_exit_code=data.expected_exit_code,
            purpose=data.purpose,
            status="pending_approval",
            created_at=now,
            updated_at=now,
            policy_mode=policy_mode,
            policy_fingerprint=policy_fingerprint,
        )
        self.store.save(action)
        self.events.append(
            run_id,
            EventIn(
                type="action.requested",
                payload={
                    "action_id": action.id,
                    "project_id": project.id,
                    "project_name": project.name,
                    "tool": action.tool,
                    "argv": action.argv,
                    "resolved_executable": action.resolved_executable,
                    "cwd": action.cwd,
                    "timeout_seconds": action.timeout_seconds,
                    "expected_exit_code": action.expected_exit_code,
                    "purpose": action.purpose,
                    "policy_mode": action.policy_mode,
                    "policy_fingerprint": action.policy_fingerprint,
                },
            ),
        )
        return self.view(action)

    def approve(self, action_id: str, data: ActionApproval) -> ActionView:
        action = self._require(action_id)
        if action.status != "pending_approval":
            raise ActionError(
                "只有待批准的动作可以批准。",
                http_status=409,
                error_type="not_pending",
            )
        now = utc_now()
        updated = action.model_copy(
            update={
                "status": "approved",
                "approved_at": now,
                "approval_note": data.note,
                "updated_at": now,
            }
        )
        self.store.save(updated)
        self.events.append(
            action.run_id,
            EventIn(
                type="action.approved",
                payload={
                    "action_id": action.id,
                    "approval_note": data.note,
                    "approved_at": now,
                },
            ),
        )
        return self.view(updated)

    def reject(self, action_id: str, data: ActionApproval) -> ActionView:
        action = self._require(action_id)
        if action.status not in {"pending_approval", "approved"}:
            raise ActionError(
                "只有待批准或已批准但未执行的动作可以拒绝。",
                http_status=409,
                error_type="not_rejectable",
            )
        now = utc_now()
        updated = action.model_copy(
            update={
                "status": "rejected",
                "updated_at": now,
                "finished_at": now,
                "error_type": "rejected",
                "error_detail": data.note,
            }
        )
        self.store.save(updated)
        self.events.append(
            action.run_id,
            EventIn(
                type="action.rejected",
                payload={"action_id": action.id, "note": data.note},
            ),
        )
        return self.view(updated)

    def cancel(self, action_id: str, data: ActionCancel) -> ActionView:
        action = self._require(action_id)
        now = utc_now()
        if action.status in {"pending_approval", "approved"}:
            updated = action.model_copy(
                update={
                    "status": "cancelled",
                    "updated_at": now,
                    "finished_at": now,
                    "cancel_note": data.note,
                    "error_type": "cancelled",
                    "error_detail": data.note,
                }
            )
            self.store.save(updated)
            self._append_status(updated, "action.cancelled", note=data.note)
            return self.view(updated)
        if action.status != "running":
            raise ActionError(
                "只有待批准、已批准或运行中的动作可以取消。",
                http_status=409,
                error_type="not_cancellable",
            )
        updated = action.model_copy(
            update={
                "cancel_requested": True,
                "cancel_note": data.note,
                "updated_at": now,
            }
        )
        self.store.save(updated)
        self._append_status(updated, "action.cancel_requested", note=data.note)
        with self._lock:
            self._cancel_requested.add(action.id)
            process = self._active.get(action.id)
        if process is not None:
            self._terminate(process)
        return self.view(self._require(action_id))

    def execute(self, action_id: str) -> ActionView:
        with self._execute_lock:
            if self._shutdown:
                raise ActionError(
                    "后台正在关闭，拒绝启动新动作。",
                    http_status=503,
                    error_type="shutting_down",
                )
            action = self._require(action_id)
            if action.status != "approved":
                raise ActionError(
                    "只有已批准的动作可以执行。",
                    http_status=409,
                    error_type="not_approved",
                )
            run = self.runs.get_run(action.run_id)
            if run is None:
                raise ActionError(
                    "任务不存在。",
                    http_status=404,
                    error_type="run_not_found",
                )
            if run.status != "running":
                raise ActionError(
                    "任务必须处于运行中；已中断任务请先核实并恢复。",
                    http_status=409,
                    error_type="run_not_running",
                )
            if any(
                item.status == "running"
                for item in self.store.list_for_run(action.run_id)
            ):
                raise ActionError(
                    "该任务已有运行中的动作；v0 同时只允许一个。",
                    http_status=409,
                    error_type="action_already_running",
                )
            try:
                project = self.projects.require(action.project_id)
            except ProjectRegistryError as exc:
                self._fail_before_start(action, "project_not_found", str(exc))
                raise ActionError(
                    str(exc), http_status=409, error_type="project_not_found"
                ) from exc
            if project.name != action.project_name or action.tool not in project.allowed_tools:
                self._fail_before_start(
                    action,
                    "project_changed",
                    "项目登记在批准后发生变化。",
                )
                raise ActionError(
                    "项目登记在批准后发生变化，拒绝执行。",
                    http_status=409,
                    error_type="project_changed",
                )
            try:
                root = Path(project.root)
                cwd = _validate_existing_cwd(root, Path(action.cwd))
                executable = _resolve_executable(
                    action.resolved_executable, root, cwd
                )
                policy_mode, policy_fingerprint = _policy_snapshot(
                    self.policy_path, project.name
                )
            except ActionError as exc:
                self._fail_before_start(action, exc.error_type, exc.message)
                raise
            started = time.monotonic()
            now = utc_now()
            env = os.environ.copy()
            env.update(
                {
                    "HARNESS_RUN_ID": action.run_id,
                    "HARNESS_ACTION_ID": action.id,
                    "HARNESS_PROJECT_ID": action.project_id,
                }
            )
            try:
                process = subprocess.Popen(
                    [str(executable), *action.argv[1:]],
                    cwd=str(cwd),
                    stdin=subprocess.DEVNULL,
                    stdout=subprocess.PIPE,
                    stderr=subprocess.PIPE,
                    shell=False,
                    bufsize=0,
                    env=env,
                )
            except OSError as exc:
                self._fail_before_start(
                    action,
                    type(exc).__name__,
                    f"启动命令失败：{exc}",
                )
                raise ActionError(
                    f"启动命令失败：{exc}",
                    http_status=500,
                    error_type="spawn_failed",
                ) from exc
            running = action.model_copy(
                update={
                    "status": "running",
                    "updated_at": now,
                    "started_at": now,
                    "pid": process.pid,
                    "policy_mode": policy_mode,
                    "policy_fingerprint": policy_fingerprint,
                }
            )
            self.store.save(running)
            self.events.append(
                action.run_id,
                EventIn(
                    type="action.started",
                    payload={
                        "action_id": action.id,
                        "pid": process.pid,
                        "argv": running.argv,
                        "resolved_executable": str(executable),
                        "cwd": str(cwd),
                        "timeout_seconds": running.timeout_seconds,
                        "expected_exit_code": running.expected_exit_code,
                        "policy_mode": policy_mode,
                        "policy_fingerprint": policy_fingerprint,
                    },
                ),
            )
            stdout_reader = _StreamCollector(process.stdout, MAX_OUTPUT_BYTES)
            stderr_reader = _StreamCollector(process.stderr, MAX_OUTPUT_BYTES)
            stdout_reader.start()
            stderr_reader.start()
            with self._lock:
                self._active[action.id] = process
            monitor = threading.Thread(
                target=self._monitor,
                args=(
                    running,
                    process,
                    started,
                    cwd,
                    executable,
                    stdout_reader,
                    stderr_reader,
                ),
                daemon=True,
                name=f"harness-action-{action.id[:8]}",
            )
            monitor.start()
            return self.view(running)

    def shutdown(self) -> None:
        """Terminate this process's actions and mark them interrupted."""
        with self._lock:
            self._shutdown = True
            active = list(self._active.items())
            self._interrupted.update(action_id for action_id, _ in active)
        for _, process in active:
            self._terminate(process)
        deadline = time.monotonic() + 5.0
        while time.monotonic() < deadline:
            with self._lock:
                if not self._active:
                    return
            time.sleep(0.05)

    # ---------- internals ----------

    def _require(self, action_id: str) -> Action:
        action = self.store.get(action_id)
        if action is None:
            raise ActionError(
                "动作不存在。",
                http_status=404,
                error_type="action_not_found",
            )
        return action

    def _append_status(
        self,
        action: Action,
        event_type: str,
        *,
        note: str = "",
    ) -> None:
        payload: dict[str, object] = {
            "action_id": action.id,
            "status": action.status,
            "exit_code": action.exit_code,
            "duration_ms": action.duration_ms,
            "error_type": action.error_type,
            "error_detail": action.error_detail,
        }
        if note:
            payload["note"] = note
        self.events.append(action.run_id, EventIn(type=event_type, payload=payload))

    def _fail_before_start(self, action: Action, error_type: str, detail: str) -> None:
        now = utc_now()
        updated = action.model_copy(
            update={
                "status": "failed",
                "updated_at": now,
                "finished_at": now,
                "error_type": error_type,
                "error_detail": detail[:1000],
            }
        )
        self.store.save(updated)
        self._append_status(updated, "action.failed")

    @staticmethod
    def _terminate(process: subprocess.Popen[bytes]) -> None:
        if process.poll() is not None:
            return
        try:
            process.terminate()
            process.wait(timeout=2.0)
        except (OSError, subprocess.TimeoutExpired):
            with contextlib.suppress(OSError):
                process.kill()

    def _monitor(
        self,
        action: Action,
        process: subprocess.Popen[bytes],
        started: float,
        cwd: Path,
        executable: Path,
        stdout_reader: _StreamCollector,
        stderr_reader: _StreamCollector,
    ) -> None:
        timed_out = False
        try:
            try:
                process.wait(timeout=action.timeout_seconds)
            except subprocess.TimeoutExpired:
                timed_out = True
                self._terminate(process)
            stdout_reader.join(timeout=3.0)
            stderr_reader.join(timeout=3.0)
            duration_ms = max(0, int((time.monotonic() - started) * 1000))
            with self._lock:
                cancelled = action.id in self._cancel_requested
                interrupted = action.id in self._interrupted
            latest = self.store.get(action.id) or action
            reader_errors = [
                f"{name}: {reader.error}"
                for name, reader in (
                    ("stdout", stdout_reader),
                    ("stderr", stderr_reader),
                )
                if reader.error
            ]

            stdout_bytes = bytes(stdout_reader.data)
            stderr_bytes = bytes(stderr_reader.data)
            artifact_error = ""
            stdout_artifact: Artifact | None = None
            stderr_artifact: Artifact | None = None
            try:
                if stdout_bytes:
                    stdout_artifact = self.artifacts.put_bytes(
                        stdout_bytes,
                        name=f"action-{action.id}-stdout.log",
                        media_type="text/plain; charset=utf-8",
                    )
                if stderr_bytes:
                    stderr_artifact = self.artifacts.put_bytes(
                        stderr_bytes,
                        name=f"action-{action.id}-stderr.log",
                        media_type="text/plain; charset=utf-8",
                    )
            except (ArtifactError, OSError) as exc:
                artifact_error = f"输出产物写入失败：{exc}"[:1000]

            exit_code = process.returncode
            if interrupted:
                status: ActionStatus = "interrupted"
                error_type = "backend_shutdown"
                detail = "后台关闭时终止了该动作；未自动重放。"
            elif cancelled:
                status = "cancelled"
                error_type = "cancelled"
                detail = latest.cancel_note or "用户取消了动作。"
            elif timed_out:
                status = "timed_out"
                error_type = "timeout"
                detail = f"超过 {action.timeout_seconds} 秒，已终止直接子进程。"
            elif artifact_error:
                status = "failed"
                error_type = "artifact_write_failed"
                detail = artifact_error
            elif reader_errors:
                status = "failed"
                error_type = "output_reader_error"
                detail = "；".join(reader_errors)[:1000]
            elif exit_code == action.expected_exit_code:
                status = "succeeded"
                error_type = ""
                detail = ""
            else:
                status = "failed"
                error_type = "exit_code"
                detail = (
                    f"退出码 {exit_code}，期望 {action.expected_exit_code}。"
                )

            now = utc_now()
            finished = latest.model_copy(
                update={
                    "status": status,
                    "updated_at": now,
                    "finished_at": now,
                    "exit_code": exit_code,
                    "duration_ms": duration_ms,
                    "timed_out": timed_out,
                    "stdout_artifact": stdout_artifact,
                    "stderr_artifact": stderr_artifact,
                    "stdout_bytes": stdout_reader.total,
                    "stderr_bytes": stderr_reader.total,
                    "stdout_truncated": stdout_reader.truncated,
                    "stderr_truncated": stderr_reader.truncated,
                    "error_type": error_type,
                    "error_detail": detail[:1000],
                    "cwd": str(cwd),
                    "resolved_executable": str(executable),
                }
            )
            self.store.save(finished)
            self.events.append(
                action.run_id,
                EventIn(
                    type=f"action.{status}",
                    payload={
                        "action_id": action.id,
                        "status": status,
                        "exit_code": exit_code,
                        "expected_exit_code": action.expected_exit_code,
                        "duration_ms": duration_ms,
                        "timed_out": timed_out,
                        "stdout_bytes": stdout_reader.total,
                        "stderr_bytes": stderr_reader.total,
                        "stdout_truncated": stdout_reader.truncated,
                        "stderr_truncated": stderr_reader.truncated,
                        "stdout_artifact": (
                            stdout_artifact.model_dump() if stdout_artifact else None
                        ),
                        "stderr_artifact": (
                            stderr_artifact.model_dump() if stderr_artifact else None
                        ),
                        "error_type": error_type,
                        "error_detail": detail[:1000],
                    },
                ),
            )
        except Exception as exc:
            # The monitor runs on its own thread. Never leave an action stuck as
            # "running" without at least one visible failure record.
            try:
                now = utc_now()
                failed = action.model_copy(
                    update={
                        "status": "failed",
                        "updated_at": now,
                        "finished_at": now,
                        "error_type": "monitor_error",
                        "error_detail": f"{type(exc).__name__}: {exc}"[:1000],
                    }
                )
                self.store.save(failed)
                self._append_status(failed, "action.failed")
            except Exception:
                traceback.print_exc()
        finally:
            with self._lock:
                self._active.pop(action.id, None)
                self._cancel_requested.discard(action.id)
                self._interrupted.discard(action.id)
