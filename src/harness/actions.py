"""Project-scoped local commands with explicit approval and durable evidence.

A command is never started by ``create``. The user must approve the exact argv
and then execute it. Output bytes are stored as content-addressed artifacts;
the event log records only metadata. This module is not a sandbox: commands run
as the current OS user and may access files or networks outside the project.
"""

from __future__ import annotations

import contextlib
import hashlib
import json
import os
import posixpath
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
from dataclasses import dataclass
from pathlib import Path
from typing import IO

from .artifacts import ArtifactError, ArtifactStore
from .audit import AuditLog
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
    Project,
    Run,
    ToolInfo,
    Workspace,
    WorkspaceFileEntry,
    WorkspaceFileRequest,
)
from .policy import load_policies
from .projects import ProjectRegistry, ProjectRegistryError
from .store import RunStore
from .workspaces import (
    SshTransport,
    WorkspaceError,
    WorkspaceRegistry,
    WorkspaceService,
    ssh_error_code_from_text,
)

MAX_OUTPUT_BYTES = 1024 * 1024
PREVIEW_BYTES = 2048
FILE_PREVIEW_BYTES = 16 * 1024
_READ_CHUNK = 65536
_FILE_TOOLS = frozenset({"list_files", "read_file"})

TOOL_INFOS: tuple[ToolInfo, ...] = (
    ToolInfo(
        name="run_command",
        description=(
            "在任务绑定的执行目标内以 argv 执行命令；未绑定工作区时沿用项目根，"
            "每次执行都需要显式批准。"
        ),
        approval_required=True,
        command_scoped=True,
    ),
    ToolInfo(
        name="list_files",
        description=(
            "列出任务绑定的执行目标内某个目录的条目；路径限制在工作区根内，"
            "默认排除 .git/.venv/node_modules/__pycache__，每次执行都需要显式批准。"
        ),
        approval_required=True,
    ),
    ToolInfo(
        name="read_file",
        description=(
            "读取任务绑定的执行目标内的 UTF-8 文本文件；路径限制在工作区根内，"
            "最多 256 KiB，默认拒绝密钥/凭据类文件名，每次执行都需要显式批准。"
        ),
        approval_required=True,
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

_SSH_RUN_FAILURE_DETAILS = {
    "ssh_host_key_mismatch": "SSH 主机密钥不匹配；已拒绝连接。",
    "ssh_auth_failed": "SSH 认证失败；请检查 ssh-agent 或默认密钥。",
    "ssh_unreachable": "SSH 连接中断或目标不可达；没有自动重连。",
}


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


def _workspace_action_error(exc: WorkspaceError) -> ActionError:
    return ActionError(
        exc.message,
        http_status=exc.http_status,
        error_type=exc.error_type,
    )


def _local_workspace_root(workspace: Workspace) -> Path:
    candidate = Path(workspace.root)
    if not candidate.is_absolute():
        raise ActionError(
            "工作区根必须是绝对路径。",
            error_type="workspace_root_invalid",
        )
    try:
        root = candidate.resolve(strict=True)
    except OSError as exc:
        raise ActionError(
            f"工作区根无法解析：{exc}",
            error_type="workspace_root_invalid",
        ) from exc
    if root == Path(root.anchor):
        raise ActionError(
            "工作区根不能是文件系统根。",
            error_type="workspace_root_invalid",
        )
    if not root.is_dir():
        raise ActionError(
            "工作区根必须是已存在的目录。",
            error_type="workspace_root_invalid",
        )
    return root


def _wsl_root(workspace: Workspace) -> str:
    root = workspace.root
    if "\\" in root or not posixpath.isabs(root):
        raise ActionError(
            "WSL2 工作区根必须是 POSIX 绝对路径。",
            error_type="workspace_root_invalid",
        )
    if ".." in root.split("/"):
        raise ActionError(
            "WSL2 工作区根不得包含 .. 越界段。",
            error_type="workspace_root_invalid",
        )
    normalized = posixpath.normpath(root)
    if normalized in ("", ".", "/"):
        raise ActionError(
            "WSL2 工作区根无效。",
            error_type="workspace_root_invalid",
        )
    return normalized


def _check_wsl_inside(root: str, value: str) -> str:
    if "\\" in value:
        raise ActionError(
            "WSL2 的 cwd 必须使用 POSIX 路径。",
            error_type="cwd_not_relative",
        )
    if ".." in value.split("/"):
        raise ActionError(
            "cwd 越出 WSL2 工作区根。",
            error_type="cwd_outside_project",
        )
    resolved = posixpath.normpath(value)
    if resolved != root and not resolved.startswith(root.rstrip("/") + "/"):
        raise ActionError(
            "cwd 越出 WSL2 工作区根。",
            error_type="cwd_outside_project",
        )
    return resolved


def _resolve_wsl_cwd(root: str, value: str) -> str:
    if posixpath.isabs(value):
        raise ActionError(
            "cwd 必须是工作区根内的相对路径。",
            error_type="cwd_not_relative",
        )
    return _check_wsl_inside(root, posixpath.join(root, value))


def _validate_wsl_cwd(root: str, value: str) -> str:
    if not posixpath.isabs(value):
        raise ActionError(
            "已批准动作的 cwd 必须是工作区根内的绝对 POSIX 路径。",
            error_type="cwd_invalid",
        )
    return _check_wsl_inside(root, value)


def _ssh_root(workspace: Workspace) -> str:
    root = workspace.root
    if "\\" in root or not posixpath.isabs(root):
        raise ActionError(
            "SSH 工作区根必须是 POSIX 绝对路径。",
            error_type="workspace_root_invalid",
        )
    if ".." in root.split("/"):
        raise ActionError(
            "SSH 工作区根不得包含 .. 越界段。",
            error_type="workspace_root_invalid",
        )
    normalized = posixpath.normpath(root)
    if normalized in ("", ".", "/"):
        raise ActionError(
            "SSH 工作区根无效。",
            error_type="workspace_root_invalid",
        )
    return normalized


def _check_ssh_inside(root: str, value: str) -> str:
    if "\\" in value:
        raise ActionError(
            "SSH 的 cwd 必须使用 POSIX 路径。",
            error_type="cwd_not_relative",
        )
    if ".." in value.split("/"):
        raise ActionError(
            "cwd 越出 SSH 工作区根。",
            error_type="cwd_outside_project",
        )
    resolved = posixpath.normpath(value)
    if resolved != root and not resolved.startswith(root.rstrip("/") + "/"):
        raise ActionError(
            "cwd 越出 SSH 工作区根。",
            error_type="cwd_outside_project",
        )
    return resolved


def _resolve_ssh_cwd(root: str, value: str) -> str:
    if posixpath.isabs(value):
        raise ActionError(
            "cwd 必须是工作区根内的相对路径。",
            error_type="cwd_not_relative",
        )
    return _check_ssh_inside(root, posixpath.join(root, value))


def _validate_ssh_cwd(root: str, value: str) -> str:
    if not posixpath.isabs(value):
        raise ActionError(
            "已批准动作的 cwd 必须是工作区根内的绝对 POSIX 路径。",
            error_type="cwd_invalid",
        )
    return _check_ssh_inside(root, value)


_WSL_RESOLVE_SCRIPT = """
cd "$1" 2>/dev/null || exit 2
resolved=$(command -v "$2" 2>/dev/null) || exit 3
case "$resolved" in
    /*) ;;
    *) resolved="$1/$resolved" ;;
esac
[ -f "$resolved" ] && [ -x "$resolved" ] || exit 3
printf '%s\\n' "$resolved"
""".strip()


def _decode_wsl_output(data: bytes) -> str:
    if not data:
        return ""
    if data.startswith((b"\xff\xfe", b"\xfe\xff")):
        return data.decode("utf-16", errors="replace")
    if b"\x00" in data[:200]:
        return data.decode("utf-16-le", errors="replace")
    return data.decode("utf-8", errors="replace")


def _resolve_wsl_executable(
    wsl_path: str,
    distro: str,
    cwd: str,
    executable: str,
) -> str:
    """Validate cwd/executable inside WSL and return the absolute target path."""
    try:
        completed = subprocess.run(
            [
                wsl_path,
                "-d",
                distro,
                "--exec",
                "/bin/sh",
                "-c",
                _WSL_RESOLVE_SCRIPT,
                "sh",
                cwd,
                executable,
            ],
            stdin=subprocess.DEVNULL,
            capture_output=True,
            timeout=15,
            check=False,
        )
    except subprocess.TimeoutExpired as exc:
        raise ActionError(
            "WSL 目标检查超时；未启动命令，也没有自动重试。",
            http_status=409,
            error_type="workspace_target_unavailable",
        ) from exc
    except OSError as exc:
        raise ActionError(
            f"无法启动 wsl.exe：{exc}",
            http_status=409,
            error_type="workspace_target_unavailable",
        ) from exc
    stdout = _decode_wsl_output(completed.stdout).strip()
    stderr = _decode_wsl_output(completed.stderr).strip()
    if completed.returncode == 0 and posixpath.isabs(stdout):
        return posixpath.normpath(stdout)
    if completed.returncode == 2:
        raise ActionError(
            "WSL 工作目录不存在或不可进入。",
            error_type="workspace_cwd_invalid",
        )
    if completed.returncode == 3:
        raise ActionError(
            f"WSL 内找不到可执行文件：{executable!r}",
            error_type="executable_not_found",
        )
    detail = stderr or stdout or f"退出码 {completed.returncode}"
    raise ActionError(
        f"WSL 目标检查失败：{detail[:500]}",
        http_status=409,
        error_type="workspace_target_unavailable",
    )


@dataclass(frozen=True)
class _TargetCommand:
    workspace_id: str
    workspace_name: str
    target_kind: str
    target_root: str
    target_distro: str
    cwd: str
    resolved_executable: str
    spawn_argv: list[str]
    spawn_cwd: Path | None
    pid_scope: str


@dataclass(frozen=True)
class _TargetFile:
    workspace_id: str
    workspace_name: str
    target_kind: str
    target_root: str
    target_distro: str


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
        *,
        workspaces: WorkspaceRegistry | None = None,
        audit: AuditLog | None = None,
        wsl_path: str | None = None,
        ssh_transport: SshTransport | None = None,
        workspace_service: WorkspaceService | None = None,
    ) -> None:
        self.runs = runs
        self.store = store
        self.events = events
        self.projects = projects
        self.artifacts = artifacts
        self.policy_path = policy_path
        self.workspaces = workspaces
        self.audit = audit
        self.workspace_service = workspace_service
        self.wsl_path = (
            (shutil.which("wsl.exe") or shutil.which("wsl"))
            if wsl_path is None
            else (wsl_path or None)
        )
        self.ssh_transport = ssh_transport or SshTransport()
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

    @staticmethod
    def _file_preview(artifact: Artifact | None, store: ArtifactStore) -> str:
        if artifact is None:
            return ""
        try:
            path = store.data_path(artifact.sha256)
            if path is None:
                return ""
            with path.open("rb") as handle:
                data = handle.read(FILE_PREVIEW_BYTES + 1)
        except (ArtifactError, OSError):
            return ""
        clipped = len(data) > FILE_PREVIEW_BYTES
        text = data[:FILE_PREVIEW_BYTES].decode("utf-8", errors="replace")
        return text + ("\n…" if clipped else "")

    def view(self, action: Action) -> ActionView:
        return ActionView(
            **action.model_dump(),
            stdout_preview=self._preview(action.stdout_artifact, self.artifacts),
            stderr_preview=self._preview(action.stderr_artifact, self.artifacts),
            file_preview=self._file_preview(action.file_artifact, self.artifacts),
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

    def _prepare_target(
        self,
        *,
        run: Run,
        project_id: str,
        project_root: str,
        cwd_value: str,
        executable: str,
        argv: list[str],
        pinned: Action | None = None,
    ) -> _TargetCommand:
        """Resolve the approved command against the run's target.

        Legacy runs without ``workspace_id`` keep the project-root behavior.
        A workspace-bound run never falls back to the project root.
        """
        if pinned is not None and pinned.workspace_id != run.workspace_id:
            raise ActionError(
                "动作创建时的执行目标与任务当前工作区不一致；请重新提议动作。",
                http_status=409,
                error_type="workspace_changed",
            )
        if not run.workspace_id:
            root = Path(project_root)
            cwd = (
                _resolve_cwd(root, cwd_value)
                if pinned is None
                else _validate_existing_cwd(root, Path(cwd_value))
            )
            resolved = _resolve_executable(executable, root, cwd)
            return _TargetCommand(
                workspace_id="",
                workspace_name="",
                target_kind="windows_local",
                target_root=str(root),
                target_distro="",
                cwd=str(cwd),
                resolved_executable=str(resolved),
                spawn_argv=[str(resolved), *argv[1:]],
                spawn_cwd=cwd,
                pid_scope="process",
            )

        if self.workspaces is None:
            raise ActionError(
                "工作区注册表未接入，拒绝执行绑定工作区的动作。",
                http_status=500,
                error_type="workspace_target_unavailable",
            )
        try:
            workspace = self.workspaces.require(run.workspace_id)
        except WorkspaceError as exc:
            raise _workspace_action_error(exc) from exc
        if workspace.project_id != project_id:
            raise ActionError(
                "动作项目与任务绑定的工作区所属项目不一致。",
                http_status=409,
                error_type="workspace_project_mismatch",
            )
        if pinned is not None and (
            pinned.workspace_name != workspace.name
            or pinned.target_kind != workspace.kind
            or pinned.target_root != workspace.root
            or pinned.target_distro != workspace.distro
        ):
            raise ActionError(
                "工作区登记在批准后发生变化；请重新提议并核对目标。",
                http_status=409,
                error_type="workspace_changed",
            )

        if workspace.kind == "windows_local":
            local_root = _local_workspace_root(workspace)
            local_cwd = (
                _resolve_cwd(local_root, cwd_value)
                if pinned is None
                else _validate_existing_cwd(local_root, Path(cwd_value))
            )
            local_executable = _resolve_executable(
                executable, local_root, local_cwd
            )
            return _TargetCommand(
                workspace_id=workspace.id,
                workspace_name=workspace.name,
                target_kind=workspace.kind,
                target_root=str(local_root),
                target_distro="",
                cwd=str(local_cwd),
                resolved_executable=str(local_executable),
                spawn_argv=[str(local_executable), *argv[1:]],
                spawn_cwd=local_cwd,
                pid_scope="process",
            )
        if workspace.kind == "wsl2":
            wsl_root = _wsl_root(workspace)
            wsl_cwd = (
                _resolve_wsl_cwd(wsl_root, cwd_value)
                if pinned is None
                else _validate_wsl_cwd(wsl_root, cwd_value)
            )
            if not self.wsl_path:
                raise ActionError(
                    "当前主机找不到 wsl.exe；WSL2 工作区不可用。",
                    http_status=409,
                    error_type="workspace_target_unavailable",
                )
            wsl_executable = _resolve_wsl_executable(
                self.wsl_path,
                workspace.distro,
                wsl_cwd,
                executable,
            )
            return _TargetCommand(
                workspace_id=workspace.id,
                workspace_name=workspace.name,
                target_kind=workspace.kind,
                target_root=wsl_root,
                target_distro=workspace.distro,
                cwd=wsl_cwd,
                resolved_executable=wsl_executable,
                spawn_argv=[
                    self.wsl_path,
                    "-d",
                    workspace.distro,
                    "--cd",
                    wsl_cwd,
                    "--exec",
                    wsl_executable,
                    *argv[1:],
                ],
                spawn_cwd=None,
                pid_scope="wsl_bridge",
            )
        if workspace.kind == "ssh_remote":
            ssh_root = _ssh_root(workspace)
            ssh_cwd = (
                _resolve_ssh_cwd(ssh_root, cwd_value)
                if pinned is None
                else _validate_ssh_cwd(ssh_root, cwd_value)
            )
            resolved_ssh_executable = executable
            if pinned is not None:
                try:
                    ssh_cwd, resolved_ssh_executable = (
                        self.ssh_transport.preflight_run(
                            workspace,
                            cwd=ssh_cwd,
                            root=ssh_root,
                            executable=executable,
                        )
                    )
                except WorkspaceError as exc:
                    raise _workspace_action_error(exc) from exc
            try:
                spawn_argv = self.ssh_transport.run_argv(
                    workspace,
                    cwd=ssh_cwd,
                    executable=resolved_ssh_executable,
                    argv=argv,
                )
            except WorkspaceError as exc:
                raise _workspace_action_error(exc) from exc
            return _TargetCommand(
                workspace_id=workspace.id,
                workspace_name=workspace.name,
                target_kind=workspace.kind,
                target_root=ssh_root,
                target_distro="",
                cwd=ssh_cwd,
                resolved_executable=resolved_ssh_executable,
                spawn_argv=spawn_argv,
                spawn_cwd=None,
                pid_scope="ssh_client",
            )
        raise ActionError(
            f"工作区类型 {workspace.kind!r} 尚未支持执行。",
            http_status=400,
            error_type="workspace_kind_not_supported",
        )

    def _prepare_file_target(
        self,
        *,
        run: Run,
        project_id: str,
        pinned: Action | None = None,
    ) -> _TargetFile:
        """Resolve the approval-time file-tool target without touching files."""
        if not run.workspace_id:
            raise ActionError(
                "文件工具需要任务绑定工作区；请先创建或绑定工作区。",
                http_status=409,
                error_type="workspace_required_for_file_tools",
            )
        if pinned is not None and pinned.workspace_id != run.workspace_id:
            raise ActionError(
                "动作创建时的执行目标与任务当前工作区不一致；请重新提议动作。",
                http_status=409,
                error_type="workspace_changed",
            )
        if self.workspaces is None:
            raise ActionError(
                "工作区注册表未接入，拒绝执行文件工具。",
                http_status=500,
                error_type="workspace_target_unavailable",
            )
        try:
            workspace = self.workspaces.require(run.workspace_id)
        except WorkspaceError as exc:
            raise _workspace_action_error(exc) from exc
        if workspace.project_id != project_id:
            raise ActionError(
                "动作项目与任务绑定的工作区所属项目不一致。",
                http_status=409,
                error_type="workspace_project_mismatch",
            )
        if workspace.kind not in {"windows_local", "wsl2", "ssh_remote"}:
            raise ActionError(
                f"工作区类型 {workspace.kind!r} 尚未支持文件工具。",
                http_status=400,
                error_type="workspace_kind_not_supported",
            )
        if pinned is not None and (
            pinned.workspace_name != workspace.name
            or pinned.target_kind != workspace.kind
            or pinned.target_root != workspace.root
            or pinned.target_distro != workspace.distro
        ):
            raise ActionError(
                "工作区登记在批准后发生变化；请重新提议并核对目标。",
                http_status=409,
                error_type="workspace_changed",
            )
        return _TargetFile(
            workspace_id=workspace.id,
            workspace_name=workspace.name,
            target_kind=workspace.kind,
            target_root=workspace.root,
            target_distro=workspace.distro,
        )

    def _audit_workspace_command(
        self,
        action: Action,
        phase: str,
        result: str,
        **fields: object,
    ) -> None:
        if not action.workspace_id or self.audit is None:
            return
        self.audit.append(
            "workspace.command",
            workspace_id=action.workspace_id,
            workspace_name=action.workspace_name,
            project_id=action.project_id,
            kind=action.target_kind,
            root=action.target_root,
            action_id=action.id,
            phase=phase,
            result=result,
            **fields,
        )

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
        now = utc_now()
        policy_mode, policy_fingerprint = _policy_snapshot(
            self.policy_path, project.name
        )
        if data.tool == "run_command":
            target = self._prepare_target(
                run=run,
                project_id=project.id,
                project_root=project.root,
                cwd_value=data.cwd,
                executable=data.argv[0],
                argv=data.argv,
            )
            _check_argv_secrets(data.argv)
            action = Action(
                id=uuid.uuid4().hex,
                run_id=run_id,
                project_id=project.id,
                project_name=project.name,
                workspace_id=target.workspace_id,
                workspace_name=target.workspace_name,
                target_kind=target.target_kind,
                target_root=target.target_root,
                target_distro=target.target_distro,
                pid_scope=target.pid_scope,
                tool=data.tool,
                argv=data.argv,
                resolved_executable=target.resolved_executable,
                cwd=target.cwd,
                timeout_seconds=data.timeout_seconds,
                expected_exit_code=data.expected_exit_code,
                purpose=data.purpose,
                status="pending_approval",
                created_at=now,
                updated_at=now,
                policy_mode=policy_mode,
                policy_fingerprint=policy_fingerprint,
            )
            requested_payload: dict[str, object] = {
                "action_id": action.id,
                "project_id": project.id,
                "project_name": project.name,
                "workspace_id": action.workspace_id,
                "workspace_name": action.workspace_name,
                "target_kind": action.target_kind,
                "target_root": action.target_root,
                "target_distro": action.target_distro,
                "pid_scope": action.pid_scope,
                "tool": action.tool,
                "argv": action.argv,
                "resolved_executable": action.resolved_executable,
                "cwd": action.cwd,
                "timeout_seconds": action.timeout_seconds,
                "expected_exit_code": action.expected_exit_code,
                "purpose": action.purpose,
                "policy_mode": action.policy_mode,
                "policy_fingerprint": action.policy_fingerprint,
            }
        else:
            file_target = self._prepare_file_target(
                run=run,
                project_id=project.id,
            )
            action = Action(
                id=uuid.uuid4().hex,
                run_id=run_id,
                project_id=project.id,
                project_name=project.name,
                workspace_id=file_target.workspace_id,
                workspace_name=file_target.workspace_name,
                target_kind=file_target.target_kind,
                target_root=file_target.target_root,
                target_distro=file_target.target_distro,
                pid_scope="file",
                tool=data.tool,
                path=data.path,
                cwd=".",
                timeout_seconds=data.timeout_seconds,
                expected_exit_code=0,
                purpose=data.purpose,
                status="pending_approval",
                created_at=now,
                updated_at=now,
                policy_mode=policy_mode,
                policy_fingerprint=policy_fingerprint,
            )
            requested_payload = {
                "action_id": action.id,
                "project_id": project.id,
                "project_name": project.name,
                "workspace_id": action.workspace_id,
                "workspace_name": action.workspace_name,
                "target_kind": action.target_kind,
                "target_root": action.target_root,
                "target_distro": action.target_distro,
                "pid_scope": action.pid_scope,
                "tool": action.tool,
                "path": action.path,
                "purpose": action.purpose,
                "policy_mode": action.policy_mode,
                "policy_fingerprint": action.policy_fingerprint,
            }
        self.store.save(action)
        self.events.append(
            run_id,
            EventIn(
                type="action.requested",
                payload=requested_payload,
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
            if action.tool in _FILE_TOOLS:
                return self._execute_file_action(action, run, project)
            try:
                target = self._prepare_target(
                    run=run,
                    project_id=project.id,
                    project_root=project.root,
                    cwd_value=action.cwd,
                    executable=action.resolved_executable,
                    argv=action.argv,
                    pinned=action,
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
            if target.workspace_id:
                env["HARNESS_WORKSPACE_ID"] = target.workspace_id
            if target.target_kind == "wsl2":
                shared = [
                    "HARNESS_RUN_ID",
                    "HARNESS_ACTION_ID",
                    "HARNESS_PROJECT_ID",
                    "HARNESS_WORKSPACE_ID",
                ]
                existing = env.get("WSLENV", "").strip(":")
                entries = [f"{name}/u" for name in shared]
                env["WSLENV"] = ":".join(
                    ([existing] if existing else []) + entries
                )
            try:
                process = subprocess.Popen(
                    target.spawn_argv,
                    cwd=str(target.spawn_cwd) if target.spawn_cwd else None,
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
                    "workspace_id": target.workspace_id,
                    "workspace_name": target.workspace_name,
                    "target_kind": target.target_kind,
                    "target_root": target.target_root,
                    "target_distro": target.target_distro,
                    "pid_scope": target.pid_scope,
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
                        "pid_scope": target.pid_scope,
                        "argv": running.argv,
                        "workspace_id": target.workspace_id,
                        "workspace_name": target.workspace_name,
                        "target_kind": target.target_kind,
                        "target_root": target.target_root,
                        "target_distro": target.target_distro,
                        "resolved_executable": target.resolved_executable,
                        "cwd": target.cwd,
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
            self._audit_workspace_command(running, "started", "ok")
            monitor = threading.Thread(
                target=self._monitor,
                args=(
                    running,
                    process,
                    started,
                    target,
                    stdout_reader,
                    stderr_reader,
                ),
                daemon=True,
                name=f"harness-action-{action.id[:8]}",
            )
            monitor.start()
            return self.view(running)

    def _execute_file_action(
        self,
        action: Action,
        run: Run,
        project: Project,
    ) -> ActionView:
        try:
            target = self._prepare_file_target(
                run=run,
                project_id=project.id,
                pinned=action,
            )
            policy_mode, policy_fingerprint = _policy_snapshot(
                self.policy_path, project.name
            )
        except ActionError as exc:
            self._fail_before_start(action, exc.error_type, exc.message)
            raise
        if self.workspace_service is None:
            error = ActionError(
                "工作区文件服务未接入，拒绝执行文件工具。",
                http_status=500,
                error_type="workspace_target_unavailable",
            )
            self._fail_before_start(action, error.error_type, error.message)
            raise error

        started = time.monotonic()
        now = utc_now()
        running = action.model_copy(
            update={
                "status": "running",
                "updated_at": now,
                "started_at": now,
                "workspace_id": target.workspace_id,
                "workspace_name": target.workspace_name,
                "target_kind": target.target_kind,
                "target_root": target.target_root,
                "target_distro": target.target_distro,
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
                    "tool": action.tool,
                    "path": action.path,
                    "workspace_id": target.workspace_id,
                    "workspace_name": target.workspace_name,
                    "target_kind": target.target_kind,
                    "target_root": target.target_root,
                    "target_distro": target.target_distro,
                    "pid_scope": "file",
                    "purpose": action.purpose,
                    "policy_mode": policy_mode,
                    "policy_fingerprint": policy_fingerprint,
                },
            ),
        )

        request = WorkspaceFileRequest(path=action.path, authorize=True)
        artifact: Artifact | None = None
        entries: list[WorkspaceFileEntry] = []
        resolved_path = ""
        file_size = 0
        file_sha256 = ""
        file_truncated = False
        error_type = ""
        error_detail = ""
        try:
            if action.tool == "list_files":
                listing = self.workspace_service.list_files(
                    target.workspace_id,
                    request,
                    authorization="action_approved",
                )
                resolved_path = listing.path
                entries = listing.entries
                file_truncated = listing.truncated
                payload = {
                    "workspace_id": listing.workspace_id,
                    "path": listing.path,
                    "entries": [
                        entry.model_dump() for entry in listing.entries
                    ],
                    "truncated": listing.truncated,
                    "checked_at": listing.checked_at,
                }
                data = json.dumps(
                    payload, ensure_ascii=False, indent=2
                ).encode("utf-8")
                artifact = self.artifacts.put_bytes(
                    data,
                    name=f"action-{action.id}-listing.json",
                    media_type="application/json; charset=utf-8",
                )
                file_size = len(data)
                file_sha256 = hashlib.sha256(data).hexdigest()
            else:
                content = self.workspace_service.read_file(
                    target.workspace_id,
                    request,
                    authorization="action_approved",
                )
                resolved_path = content.path
                data = content.content.encode("utf-8")
                artifact = self.artifacts.put_bytes(
                    data,
                    name=f"action-{action.id}-file.txt",
                    media_type="text/plain; charset=utf-8",
                )
                file_size = len(data)
                file_sha256 = hashlib.sha256(data).hexdigest()
        except WorkspaceError as exc:
            error_type = exc.error_type
            error_detail = exc.message
        except (ArtifactError, OSError) as exc:
            error_type = "artifact_write_failed"
            error_detail = f"文件产物写入失败：{exc}"

        duration_ms = max(0, int((time.monotonic() - started) * 1000))
        latest = self.store.get(action.id) or running
        if error_type:
            status: ActionStatus = "failed"
            detail = error_detail[:1000]
        elif latest.cancel_requested:
            status = "cancelled"
            error_type = "cancelled"
            detail = latest.cancel_note or "用户取消了文件动作。"
        else:
            status = "succeeded"
            detail = ""
        now = utc_now()
        finished = latest.model_copy(
            update={
                "status": status,
                "updated_at": now,
                "finished_at": now,
                "exit_code": 0 if status == "succeeded" else None,
                "duration_ms": duration_ms,
                "timed_out": False,
                "resolved_path": resolved_path,
                "file_artifact": artifact,
                "file_size": file_size,
                "file_sha256": file_sha256,
                "file_entries": entries,
                "file_truncated": file_truncated,
                "error_type": error_type,
                "error_detail": detail,
                "workspace_id": target.workspace_id,
                "workspace_name": target.workspace_name,
                "target_kind": target.target_kind,
                "target_root": target.target_root,
                "target_distro": target.target_distro,
                "pid_scope": "file",
                "policy_mode": policy_mode,
                "policy_fingerprint": policy_fingerprint,
            }
        )
        self.store.save(finished)
        self.events.append(
            action.run_id,
            EventIn(
                type=f"action.{status}",
                payload={
                    "action_id": action.id,
                    "tool": action.tool,
                    "status": status,
                    "path": action.path,
                    "resolved_path": resolved_path,
                    "workspace_id": target.workspace_id,
                    "workspace_name": target.workspace_name,
                    "target_kind": target.target_kind,
                    "target_root": target.target_root,
                    "target_distro": target.target_distro,
                    "pid_scope": "file",
                    "duration_ms": duration_ms,
                    "file_size": file_size,
                    "file_sha256": file_sha256,
                    "entries": len(entries),
                    "file_truncated": file_truncated,
                    "error_type": error_type,
                    "error_detail": detail[:1000],
                },
            ),
        )
        return self.view(finished)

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
        if updated.tool == "run_command":
            self._audit_workspace_command(
                updated,
                "preflight",
                "failed",
                error_type=error_type,
            )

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
        target: _TargetCommand,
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
            ssh_failure_code = ""
            if (
                target.target_kind == "ssh_remote"
                and not (interrupted or cancelled or timed_out)
                and exit_code == 255
            ):
                ssh_failure_code = ssh_error_code_from_text(
                    stdout_bytes.decode("utf-8", errors="replace"),
                    stderr_bytes.decode("utf-8", errors="replace"),
                )
            stop_result = ""
            if interrupted:
                status: ActionStatus = "interrupted"
                error_type = "backend_shutdown"
                if target.target_kind == "wsl2":
                    detail = (
                        "后台关闭时终止了 wsl.exe 桥接；WSL 内进程状态未知，"
                        "未自动重放。"
                    )
                elif target.target_kind == "ssh_remote":
                    detail = (
                        "后台关闭时终止了本机 ssh 客户端；远端进程状态未知，"
                        "未自动重放。"
                    )
                else:
                    detail = "后台关闭时终止了该动作；未自动重放。"
            elif cancelled:
                status = "cancelled"
                error_type = "cancelled"
                detail = latest.cancel_note or "用户取消了动作。"
                if target.target_kind == "wsl2":
                    detail += (
                        "；已终止 wsl.exe 桥接，WSL 内进程可能仍在运行，"
                        "停止结果未知。"
                    )
                elif target.target_kind == "ssh_remote":
                    detail += (
                        "；已终止本机 ssh 客户端，远端进程可能仍在运行，"
                        "停止结果未知。"
                    )
            elif timed_out:
                status = "timed_out"
                error_type = "timeout"
                if target.target_kind == "wsl2":
                    detail = (
                        f"超过 {action.timeout_seconds} 秒，已终止 wsl.exe 桥接；"
                        "WSL 内进程可能仍在运行，停止结果未知。"
                    )
                elif target.target_kind == "ssh_remote":
                    detail = (
                        f"超过 {action.timeout_seconds} 秒，已终止本机 ssh 客户端；"
                        "远端进程可能仍在运行，停止结果未知。"
                    )
                else:
                    detail = (
                        f"超过 {action.timeout_seconds} 秒，已终止直接子进程。"
                    )
            elif artifact_error:
                status = "failed"
                error_type = "artifact_write_failed"
                detail = artifact_error
            elif reader_errors:
                status = "failed"
                error_type = "output_reader_error"
                detail = "；".join(reader_errors)[:1000]
            elif ssh_failure_code:
                status = "failed"
                error_type = ssh_failure_code
                detail = (
                    f"{_SSH_RUN_FAILURE_DETAILS[ssh_failure_code]}"
                    f" ssh 退出码 {exit_code}。"
                )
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
            if status in {"cancelled", "timed_out", "interrupted"}:
                stop_result = (
                    "unknown"
                    if target.target_kind in {"wsl2", "ssh_remote"}
                    else "direct_child_terminated"
                )
            elif status == "failed" and error_type == "ssh_unreachable":
                stop_result = "unknown"
            elif status == "failed" and error_type in {
                "ssh_host_key_mismatch",
                "ssh_auth_failed",
            }:
                stop_result = "not_started"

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
                    "stop_result": stop_result,
                    "workspace_id": target.workspace_id,
                    "workspace_name": target.workspace_name,
                    "target_kind": target.target_kind,
                    "target_root": target.target_root,
                    "target_distro": target.target_distro,
                    "pid_scope": target.pid_scope,
                    "cwd": target.cwd,
                    "resolved_executable": target.resolved_executable,
                }
            )
            self.store.save(finished)
            self._audit_workspace_command(
                finished,
                "finished",
                status,
                exit_code=exit_code,
                duration_ms=duration_ms,
                error_type=error_type,
                stop_result=stop_result,
            )
            self.events.append(
                action.run_id,
                EventIn(
                    type=f"action.{status}",
                    payload={
                        "action_id": action.id,
                        "status": status,
                        "exit_code": exit_code,
                        "expected_exit_code": action.expected_exit_code,
                        "workspace_id": target.workspace_id,
                        "workspace_name": target.workspace_name,
                        "target_kind": target.target_kind,
                        "target_root": target.target_root,
                        "target_distro": target.target_distro,
                        "pid_scope": target.pid_scope,
                        "stop_result": stop_result,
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
