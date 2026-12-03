"""Workspace registry and bounded target probes for Windows and WSL2.

The registry is a local JSON file. It never deletes target files and never
stores SSH keys, passphrases or tokens. Probe failures are returned as data so
the UI can show an explicit unreachable state instead of silently falling back
to the local machine.
"""

from __future__ import annotations

import json
import os
import platform
import posixpath
import shutil
import subprocess
import threading
import time
import uuid
from pathlib import Path

from pydantic import ValidationError

from .audit import AuditLog
from .config import utc_now
from .models import (
    Workspace,
    WorkspaceCapabilities,
    WorkspaceCreate,
    WorkspaceProbe,
)
from .projects import ProjectRegistry, ProjectRegistryError

REGISTRY_VERSION = 1
MAX_WORKSPACES = 50
_PROBE_LIMIT = 15
_DETAIL_LIMIT = 500

_WSL_PROBE_SCRIPT = """
printf 'os=%s\\n' "$(uname -s 2>/dev/null)"
printf 'arch=%s\\n' "$(uname -m 2>/dev/null)"
printf 'shell=%s\\n' "${SHELL:-}"
if [ -r /etc/os-release ]; then
    . /etc/os-release
    printf 'distro=%s\\n' "${PRETTY_NAME:-}"
fi
if command -v python3 >/dev/null 2>&1; then
    printf 'python=%s\\n' "$(python3 --version 2>&1)"
fi
if command -v git >/dev/null 2>&1; then
    printf 'git=%s\\n' "$(git --version 2>&1)"
fi
""".strip()


class WorkspaceError(RuntimeError):
    """A safe, user-facing workspace failure with a stable error code."""

    def __init__(
        self,
        message: str,
        *,
        http_status: int = 400,
        error_type: str = "workspace_invalid",
    ) -> None:
        super().__init__(message)
        self.message = message
        self.http_status = http_status
        self.error_type = error_type


def _reject_root(path: str) -> None:
    if path == posixpath.sep:
        raise WorkspaceError(
            "工作区根不能是文件系统根。",
            error_type="workspace_root_invalid",
        )


def _clean_text(value: str, limit: int = _DETAIL_LIMIT) -> str:
    cleaned = "".join(
        char for char in value if char == "\n" or char == "\t" or ord(char) >= 32
    )
    return cleaned.strip()[:limit]


def _decode_output(data: bytes | str | None) -> str:
    if not data:
        return ""
    if isinstance(data, str):
        return data
    if data.startswith((b"\xff\xfe", b"\xfe\xff")):
        return data.decode("utf-16", errors="replace")
    if b"\x00" in data[:200]:
        return data.decode("utf-16-le", errors="replace")
    return data.decode("utf-8", errors="replace")


class _CommandResult:
    def __init__(
        self,
        returncode: int | None,
        stdout: str,
        stderr: str,
        *,
        timed_out: bool = False,
        error: str = "",
    ) -> None:
        self.returncode = returncode
        self.stdout = stdout
        self.stderr = stderr
        self.timed_out = timed_out
        self.error = error


def _run_command(
    argv: list[str],
    *,
    timeout: float,
    cwd: Path | None = None,
) -> _CommandResult:
    try:
        completed = subprocess.run(
            argv,
            cwd=str(cwd) if cwd is not None else None,
            stdin=subprocess.DEVNULL,
            capture_output=True,
            timeout=timeout,
            check=False,
        )
    except subprocess.TimeoutExpired as exc:
        return _CommandResult(
            None,
            _decode_output(exc.stdout),
            _decode_output(exc.stderr),
            timed_out=True,
        )
    except OSError as exc:
        return _CommandResult(None, "", "", error=str(exc))
    return _CommandResult(
        completed.returncode,
        _decode_output(completed.stdout),
        _decode_output(completed.stderr),
    )


class WorkspaceRegistry:
    """A strict JSON registry of execution targets, scoped to projects."""

    def __init__(self, path: Path, projects: ProjectRegistry) -> None:
        self.path = path
        self.projects = projects
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.Lock()

    def _load(self) -> list[Workspace]:
        if not self.path.exists():
            return []
        try:
            raw = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, ValueError) as exc:
            raise WorkspaceError(
                f"无法读取工作区登记：{exc}",
                http_status=500,
                error_type="workspace_registry_invalid",
            ) from exc
        if not isinstance(raw, dict):
            raise WorkspaceError(
                "工作区登记必须是 JSON 对象",
                http_status=500,
                error_type="workspace_registry_invalid",
            )
        unknown = sorted(set(raw) - {"version", "workspaces"})
        if unknown:
            raise WorkspaceError(
                f"工作区登记包含未知字段：{'、'.join(unknown)}",
                http_status=500,
                error_type="workspace_registry_invalid",
            )
        if raw.get("version") != REGISTRY_VERSION:
            raise WorkspaceError(
                f"工作区登记版本不受支持：{raw.get('version')!r}",
                http_status=500,
                error_type="workspace_registry_invalid",
            )
        items = raw.get("workspaces")
        if not isinstance(items, list):
            raise WorkspaceError(
                "workspaces 必须是数组",
                http_status=500,
                error_type="workspace_registry_invalid",
            )
        if len(items) > MAX_WORKSPACES:
            raise WorkspaceError(
                f"工作区数量超过上限 {MAX_WORKSPACES}",
                http_status=500,
                error_type="workspace_registry_invalid",
            )

        workspaces: list[Workspace] = []
        ids: set[str] = set()
        names: set[tuple[str, str]] = set()
        for index, item in enumerate(items, start=1):
            if not isinstance(item, dict):
                raise WorkspaceError(
                    f"workspaces 第 {index} 项必须是对象",
                    http_status=500,
                    error_type="workspace_registry_invalid",
                )
            try:
                workspace = Workspace.model_validate(item)
            except ValidationError as exc:
                raise WorkspaceError(
                    f"workspaces 第 {index} 项校验失败：{exc}",
                    http_status=500,
                    error_type="workspace_registry_invalid",
                ) from exc
            if workspace.kind not in ("windows_local", "wsl2"):
                raise WorkspaceError(
                    f"工作区类型不受支持：{workspace.kind}",
                    http_status=500,
                    error_type="workspace_registry_invalid",
                )
            if workspace.id in ids:
                raise WorkspaceError(
                    f"工作区 id 重复：{workspace.id}",
                    http_status=500,
                    error_type="workspace_registry_invalid",
                )
            key = (workspace.project_id, workspace.name.casefold())
            if key in names:
                raise WorkspaceError(
                    f"同一项目内工作区名重复：{workspace.name}",
                    http_status=500,
                    error_type="workspace_registry_invalid",
                )
            if self.projects.get(workspace.project_id) is None:
                raise WorkspaceError(
                    f"工作区绑定的项目不存在：{workspace.project_id}",
                    http_status=500,
                    error_type="workspace_registry_invalid",
                )
            ids.add(workspace.id)
            names.add(key)
            workspaces.append(workspace)
        return workspaces

    def _write(self, workspaces: list[Workspace]) -> None:
        payload = {
            "version": REGISTRY_VERSION,
            "workspaces": [workspace.model_dump(mode="json") for workspace in workspaces],
        }
        tmp_path = self.path.with_name(f"{self.path.name}.{uuid.uuid4().hex}.tmp")
        try:
            tmp_path.write_text(
                json.dumps(payload, ensure_ascii=False, indent=2) + "\n",
                encoding="utf-8",
            )
            os.replace(tmp_path, self.path)
        finally:
            tmp_path.unlink(missing_ok=True)

    @staticmethod
    def _canonical_local_root(value: str) -> str:
        candidate = Path(value).expanduser()
        if not candidate.is_absolute():
            raise WorkspaceError(
                "Windows 本机工作区根必须是绝对路径。",
                error_type="workspace_root_invalid",
            )
        try:
            root = candidate.resolve(strict=True)
        except OSError as exc:
            raise WorkspaceError(
                f"工作区根无法解析：{exc}",
                error_type="workspace_root_invalid",
            ) from exc
        if not root.is_dir():
            raise WorkspaceError(
                "工作区根必须是已存在的目录。",
                error_type="workspace_root_invalid",
            )
        if root == Path(root.anchor):
            raise WorkspaceError(
                "工作区根不能是文件系统根。",
                error_type="workspace_root_invalid",
            )
        return str(root)

    @staticmethod
    def _canonical_wsl_root(value: str) -> str:
        if "\\" in value:
            raise WorkspaceError(
                "WSL2 工作区根必须使用 POSIX 路径。",
                error_type="workspace_root_invalid",
            )
        if not posixpath.isabs(value):
            raise WorkspaceError(
                "WSL2 工作区根必须是绝对路径。",
                error_type="workspace_root_invalid",
            )
        if ".." in value.split("/"):
            raise WorkspaceError(
                "WSL2 工作区根不得包含 .. 越界段。",
                error_type="workspace_root_invalid",
            )
        normalized = posixpath.normpath(value)
        _reject_root(normalized)
        if normalized in ("", "."):
            raise WorkspaceError(
                "WSL2 工作区根无效。",
                error_type="workspace_root_invalid",
            )
        return normalized

    def list(self, project_id: str | None = None) -> list[Workspace]:
        with self._lock:
            workspaces = self._load()
        if project_id:
            return [item for item in workspaces if item.project_id == project_id]
        return workspaces

    def get(self, workspace_id: str) -> Workspace | None:
        with self._lock:
            for workspace in self._load():
                if workspace.id == workspace_id:
                    return workspace
        return None

    def require(self, workspace_id: str) -> Workspace:
        workspace = self.get(workspace_id)
        if workspace is None:
            raise WorkspaceError(
                f"工作区未登记：{workspace_id}",
                http_status=404,
                error_type="workspace_not_found",
            )
        return workspace

    def create(self, data: WorkspaceCreate) -> Workspace:
        if data.kind == "ssh_remote":
            raise WorkspaceError(
                "SSH 工作区尚未实现；T-016C 再开放。",
                error_type="workspace_kind_not_supported",
            )
        try:
            project = self.projects.require(data.project_id)
        except ProjectRegistryError as exc:
            raise WorkspaceError(
                str(exc),
                http_status=404,
                error_type="workspace_project_not_found",
            ) from exc

        if data.kind == "windows_local":
            if data.distro:
                raise WorkspaceError(
                    "Windows 本机工作区不能填写 WSL 发行版。",
                    error_type="workspace_distro_required",
                )
            root = self._canonical_local_root(data.root)
            distro = ""
        else:
            if not data.distro:
                raise WorkspaceError(
                    "WSL2 工作区必须填写发行版名。",
                    error_type="workspace_distro_required",
                )
            root = self._canonical_wsl_root(data.root)
            distro = data.distro

        with self._lock:
            workspaces = self._load()
            if len(workspaces) >= MAX_WORKSPACES:
                raise WorkspaceError(
                    f"工作区数量已达到上限 {MAX_WORKSPACES}。",
                    http_status=409,
                    error_type="workspace_limit_reached",
                )
            if any(
                item.project_id == data.project_id
                and item.name.casefold() == data.name.casefold()
                for item in workspaces
            ):
                raise WorkspaceError(
                    f"同一项目内工作区名已存在：{data.name}",
                    http_status=409,
                    error_type="workspace_name_exists",
                )
            now = utc_now()
            workspace = Workspace(
                id=uuid.uuid4().hex,
                project_id=project.id,
                name=data.name,
                kind=data.kind,
                root=root,
                distro=distro,
                created_at=now,
                updated_at=now,
            )
            workspaces.append(workspace)
            self._write(workspaces)
            return workspace

    def delete(self, workspace_id: str) -> Workspace:
        with self._lock:
            workspaces = self._load()
            target = next(
                (item for item in workspaces if item.id == workspace_id), None
            )
            if target is None:
                raise WorkspaceError(
                    f"工作区未登记：{workspace_id}",
                    http_status=404,
                    error_type="workspace_not_found",
                )
            self._write([item for item in workspaces if item.id != workspace_id])
            return target


class WorkspaceProbeService:
    """Run fixed, read-only probes; never accept user-supplied shell text."""

    def __init__(self, *, wsl_path: str | None = None) -> None:
        if wsl_path is None:
            self.wsl_path = shutil.which("wsl.exe") or shutil.which("wsl")
        else:
            self.wsl_path = wsl_path or None

    def probe(self, workspace: Workspace) -> WorkspaceProbe:
        if workspace.kind == "windows_local":
            return self._probe_local(workspace)
        if workspace.kind == "wsl2":
            return self._probe_wsl(workspace)
        return self._failed(
            workspace,
            "workspace_kind_not_supported",
            "该工作区类型尚未实现。",
        )

    def _failed(
        self,
        workspace: Workspace,
        error_type: str,
        detail: str,
        *,
        stdout: str = "",
        stderr: str = "",
    ) -> WorkspaceProbe:
        merged = "\n".join(part for part in (stderr, stdout, detail) if part)
        return WorkspaceProbe(
            workspace_id=workspace.id,
            project_id=workspace.project_id,
            kind=workspace.kind,
            reachable=False,
            root_exists=False,
            checked_at=utc_now(),
            error_type=error_type,
            error_detail=_clean_text(merged),
            capabilities=WorkspaceCapabilities(),
        )

    def _probe_local(self, workspace: Workspace) -> WorkspaceProbe:
        root = Path(workspace.root)
        root_exists = root.is_dir()
        shell = (
            os.environ.get("COMSPEC", "")
            or shutil.which("pwsh")
            or shutil.which("powershell")
            or shutil.which("bash")
            or ""
        )
        git = ""
        result = _run_command(
            ["git", "--version"],
            timeout=_PROBE_LIMIT,
            cwd=root if root_exists else None,
        )
        if result.returncode == 0:
            git = _clean_text(result.stdout.splitlines()[0]) if result.stdout else ""
        error_type = "" if root_exists else "workspace_root_not_found"
        return WorkspaceProbe(
            workspace_id=workspace.id,
            project_id=workspace.project_id,
            kind=workspace.kind,
            reachable=root_exists,
            root_exists=root_exists,
            checked_at=utc_now(),
            os=platform.system(),
            arch=platform.machine(),
            shell=shell,
            python=platform.python_version(),
            git=git,
            error_type=error_type,
            error_detail="" if root_exists else "工作区根不存在或不是目录。",
            capabilities=WorkspaceCapabilities(
                probe=True,
                run=root_exists,
                git=bool(git),
            ),
        )

    def _probe_wsl(self, workspace: Workspace) -> WorkspaceProbe:
        if not self.wsl_path:
            return self._failed(
                workspace,
                "wsl_unavailable",
                "当前主机找不到 wsl.exe；WSL2 工作区不可用。",
            )
        base = [
            self.wsl_path,
            "-d",
            workspace.distro,
            "--exec",
        ]
        result = _run_command(
            [*base, "/bin/sh", "-c", _WSL_PROBE_SCRIPT],
            timeout=_PROBE_LIMIT,
        )
        if result.timed_out:
            return self._failed(
                workspace,
                "workspace_probe_timeout",
                "WSL 探测超时；没有自动重试。",
            )
        if result.error:
            return self._failed(
                workspace,
                "wsl_probe_failed",
                result.error,
            )
        if result.returncode != 0:
            return self._failed(
                workspace,
                "wsl_probe_failed",
                f"WSL 探测退出码 {result.returncode}。",
                stdout=result.stdout,
                stderr=result.stderr,
            )

        fields: dict[str, str] = {}
        for line in result.stdout.splitlines():
            if "=" not in line:
                continue
            key, value = line.split("=", 1)
            if key in {"os", "arch", "distro", "shell", "python", "git"}:
                fields[key] = _clean_text(value)
        root_check = _run_command(
            [*base, "/bin/sh", "-c", 'test -d "$1"', "sh", workspace.root],
            timeout=_PROBE_LIMIT,
        )
        if root_check.timed_out:
            return self._failed(
                workspace,
                "workspace_probe_timeout",
                "WSL 根路径检查超时；没有自动重试。",
                stdout=result.stdout,
            )
        root_exists = root_check.returncode == 0
        error_type = "" if root_exists else "workspace_root_not_found"
        detail = "" if root_exists else "WSL 工作区根不存在或不可读。"
        return WorkspaceProbe(
            workspace_id=workspace.id,
            project_id=workspace.project_id,
            kind=workspace.kind,
            reachable=root_exists,
            root_exists=root_exists,
            checked_at=utc_now(),
            os=fields.get("os", ""),
            arch=fields.get("arch", ""),
            distro=fields.get("distro", ""),
            shell=fields.get("shell", ""),
            python=fields.get("python", ""),
            git=fields.get("git", ""),
            error_type=error_type,
            error_detail=detail,
            capabilities=WorkspaceCapabilities(
                probe=True,
                run=root_exists,
                git=bool(fields.get("git")),
            ),
        )


class WorkspaceService:
    """Registry + probe + audit; the HTTP layer maps errors to stable codes."""

    def __init__(
        self,
        registry: WorkspaceRegistry,
        probe: WorkspaceProbeService,
        audit: AuditLog,
    ) -> None:
        self.registry = registry
        self.probe_service = probe
        self.audit = audit

    def create(self, data: WorkspaceCreate) -> Workspace:
        workspace = self.registry.create(data)
        self.audit.append(
            "workspace.added",
            workspace_id=workspace.id,
            project_id=workspace.project_id,
            kind=workspace.kind,
            name=workspace.name,
            root=workspace.root,
            result="ok",
        )
        return workspace

    def delete(self, workspace_id: str) -> Workspace:
        workspace = self.registry.delete(workspace_id)
        self.audit.append(
            "workspace.removed",
            workspace_id=workspace.id,
            project_id=workspace.project_id,
            kind=workspace.kind,
            name=workspace.name,
            root=workspace.root,
            result="ok",
        )
        return workspace

    def probe(self, workspace_id: str) -> WorkspaceProbe:
        workspace = self.registry.require(workspace_id)
        started = time.monotonic()
        result = self.probe_service.probe(workspace)
        duration_ms = int((time.monotonic() - started) * 1000)
        self.audit.append(
            "workspace.probe",
            workspace_id=workspace.id,
            project_id=workspace.project_id,
            kind=workspace.kind,
            reachable=result.reachable,
            root_exists=result.root_exists,
            error_type=result.error_type,
            duration_ms=duration_ms,
            result="ok" if result.reachable else "failed",
        )
        return result

    def resolve_run_project(
        self,
        workspace_id: str,
        project_name: str | None,
    ) -> tuple[Workspace, str]:
        """Bind a run to a workspace and return its canonical project name.

        An empty project name inherits the workspace's project; a conflicting
        name is rejected instead of silently rewriting the caller's input.
        """
        workspace = self.registry.require(workspace_id)
        project = self.registry.projects.get(workspace.project_id)
        if project is None:
            raise WorkspaceError(
                "工作区绑定的项目已不存在。",
                http_status=409,
                error_type="workspace_project_not_found",
            )
        requested = (project_name or "").strip()
        if requested and requested != project.name:
            raise WorkspaceError(
                "任务的 project 与工作区所属项目不一致。",
                http_status=409,
                error_type="workspace_project_mismatch",
            )
        return workspace, project.name
