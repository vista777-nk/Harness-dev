"""Workspace registry and bounded probes for Windows, WSL2 and SSH.

The registry is a local JSON file. It never deletes target files and never
stores SSH keys, passphrases or tokens. Probe failures are returned as data so
the UI can show an explicit unreachable state instead of silently falling back
to the local machine. SSH uses the system OpenSSH client only; every remote
file operation needs a fresh explicit authorization.
"""

from __future__ import annotations

import hashlib
import json
import os
import platform
import posixpath
import re
import shutil
import subprocess
import tempfile
import threading
import time
import uuid
from pathlib import Path
from typing import Literal

from pydantic import ValidationError

from .audit import AuditLog
from .config import utc_now
from .models import (
    SshTarget,
    Workspace,
    WorkspaceCapabilities,
    WorkspaceCreate,
    WorkspaceDirectoryListing,
    WorkspaceFileContent,
    WorkspaceFileEntry,
    WorkspaceFileRequest,
    WorkspaceProbe,
)
from .projects import ProjectRegistry, ProjectRegistryError

REGISTRY_VERSION = 2
_SUPPORTED_REGISTRY_VERSIONS = (1, REGISTRY_VERSION)
MAX_WORKSPACES = 50
_PROBE_LIMIT = 15
_SFTP_LIMIT = 20
_DETAIL_LIMIT = 500
_FILE_LIMIT = 256 * 1024
_LIST_LIMIT = 200
_SSH_CONNECT_TIMEOUT = 8
_EXCLUDED_DIR_NAMES = frozenset(
    {".git", ".venv", "node_modules", "__pycache__"}
)
_SENSITIVE_FILE_NAMES = frozenset(
    {
        ".env",
        ".git-credentials",
        ".netrc",
        ".npmrc",
        ".pypirc",
        "credentials",
        "credentials.json",
        "id_dsa",
        "id_ecdsa",
        "id_ed25519",
        "id_rsa",
        "known_hosts",
    }
)
_SENSITIVE_SUFFIXES = (
    ".key",
    ".kdbx",
    ".p12",
    ".pem",
    ".pfx",
    ".ppk",
)

_WSL_FILE_SCRIPT = """
import hashlib
import json
import os
import sys

EXCLUDED = {".git", ".venv", "node_modules", "__pycache__"}
SENSITIVE = {
    ".env",
    ".git-credentials",
    ".netrc",
    ".npmrc",
    ".pypirc",
    "credentials",
    "credentials.json",
    "id_dsa",
    "id_ecdsa",
    "id_ed25519",
    "id_rsa",
    "known_hosts",
}
SENSITIVE_SUFFIXES = (".key", ".kdbx", ".p12", ".pem", ".pfx", ".ppk")
LIMIT = 256 * 1024
LIST_LIMIT = 200


def fail(code, detail):
    print(json.dumps({"error": code, "detail": detail}, ensure_ascii=False))
    sys.exit(2)


def clean_name(name):
    if any(ord(char) < 32 or ord(char) == 127 for char in name):
        fail("workspace_filename_unsupported", "文件名包含控制字符。")
    try:
        name.encode("utf-8")
    except UnicodeEncodeError:
        fail("workspace_filename_unsupported", "文件名不是有效 UTF-8。")


def sensitive(name):
    lower = name.casefold()
    return lower in SENSITIVE or lower.startswith(".env.") or lower.endswith(
        SENSITIVE_SUFFIXES
    )


root = os.path.realpath(sys.argv[1])
mode = sys.argv[2]
raw = sys.argv[3]
if "\\x00" in raw or "\\\\" in raw:
    fail("workspace_path_invalid", "路径包含非法字符。")
candidate = raw if os.path.isabs(raw) else os.path.join(root, raw)
display = os.path.normpath(candidate)
real = os.path.realpath(candidate)
if real != root and not real.startswith(root + os.sep):
    fail("workspace_path_outside_root", "路径超出工作区根。")
relative = os.path.relpath(real, root)
parts = [] if relative == "." else relative.split(os.sep)
if any(part in EXCLUDED for part in parts):
    fail("workspace_path_excluded", "路径位于排除目录内。")

if mode == "list":
    if not os.path.isdir(real):
        fail("workspace_not_a_directory", "路径不是目录。")
    try:
        raw_entries = list(os.scandir(real))
    except PermissionError:
        fail("workspace_permission_denied", "目录权限不足。")
    except OSError as exc:
        fail("workspace_transfer_failed", str(exc))
    entries = []
    for entry in raw_entries:
        name = entry.name
        clean_name(name)
        try:
            is_dir = entry.is_dir(follow_symlinks=False)
            is_file = entry.is_file(follow_symlinks=False)
            is_link = entry.is_symlink()
            if is_dir and name in EXCLUDED:
                continue
            size = entry.stat(follow_symlinks=False).st_size if is_file else None
        except OSError as exc:
            fail("workspace_transfer_failed", str(exc))
        kind = (
            "directory"
            if is_dir
            else "file"
            if is_file
            else "symlink"
            if is_link
            else "other"
        )
        entries.append(
            {
                "name": name,
                "path": os.path.join(real, name),
                "kind": kind,
                "size": size,
            }
        )
    entries.sort(key=lambda item: (item["kind"] != "directory", item["name"].casefold()))
    truncated = len(entries) > LIST_LIMIT
    print(
        json.dumps(
            {"path": display, "entries": entries[:LIST_LIMIT], "truncated": truncated},
            ensure_ascii=False,
        )
    )
    sys.exit(0)

clean_name(os.path.basename(real))
if sensitive(os.path.basename(real)):
    fail("workspace_file_sensitive", "该文件属于默认拒绝的密钥/凭据类别。")
if not os.path.isfile(real):
    fail("workspace_not_a_file", "路径不是普通文件。")
stat = os.stat(real)
if stat.st_size > LIMIT:
    fail("workspace_file_too_large", "文件超过 256 KiB 上限。")
try:
    with open(real, "rb") as handle:
        data = handle.read(LIMIT + 1)
except PermissionError:
    fail("workspace_permission_denied", "文件权限不足。")
except OSError as exc:
    fail("workspace_transfer_failed", str(exc))
if len(data) > LIMIT:
    fail("workspace_file_too_large", "文件超过 256 KiB 上限。")
if b"\\x00" in data[:8000]:
    fail("workspace_file_binary", "文件疑似二进制；首版只读取 UTF-8 文本。")
try:
    content = data.decode("utf-8")
except UnicodeDecodeError:
    fail("workspace_file_encoding_invalid", "文件不是有效 UTF-8 文本。")
if content.startswith("\\ufeff"):
    content = content[1:]
print(
    json.dumps(
        {
            "path": display,
            "size": len(data),
            "sha256": hashlib.sha256(data).hexdigest(),
            "content": content,
        },
        ensure_ascii=False,
    )
)
""".strip()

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

_SSH_PROBE_SCRIPT = """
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
if [ -d "$1" ] && [ -r "$1" ] && [ -x "$1" ]; then
    printf 'root_exists=1\\n'
else
    printf 'root_exists=0\\n'
fi
""".strip()

_SSH_REALPATH_SCRIPT = 'readlink -f -- "$1"'
_SSH_RUN_PREFLIGHT_SCRIPT = """
root=$(readlink -f -- "$2" 2>/dev/null) || exit 2
cd -- "$1" 2>/dev/null || exit 2
cwd=$(pwd -P) || exit 2
case "$cwd" in
    "$root"|"$root"/*) ;;
    *) exit 4 ;;
esac
case "$3" in
    */*)
        candidate="$3"
        case "$candidate" in
            /*) ;;
            *) candidate="$cwd/$candidate" ;;
        esac
        ;;
    *) candidate=$(command -v -- "$3" 2>/dev/null) || exit 3 ;;
esac
resolved=$(readlink -f -- "$candidate" 2>/dev/null) || exit 3
[ -f "$resolved" ] && [ -x "$resolved" ] || exit 3
printf 'cwd=%s\\nroot=%s\\nexecutable=%s\\n' "$cwd" "$root" "$resolved"
""".strip()
_SSH_RUN_SCRIPT = 'cd -- "$1" 2>/dev/null || exit 200; shift; exec "$@"'
_SFTP_LIST_RE = re.compile(r"^(?P<mode>[bcdlps-])[rwxStTs?*-]{9}[.+@]?\s")


def _sh_quote(value: str) -> str:
    """Quote one POSIX shell word; the only caller-provided text is a path."""
    return "'" + value.replace("'", "'\\''") + "'"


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
    stdin_text: str | None = None,
) -> _CommandResult:
    try:
        if stdin_text is None:
            completed = subprocess.run(
                argv,
                cwd=str(cwd) if cwd is not None else None,
                stdin=subprocess.DEVNULL,
                capture_output=True,
                timeout=timeout,
                check=False,
            )
        else:
            completed = subprocess.run(
                argv,
                cwd=str(cwd) if cwd is not None else None,
                input=stdin_text.encode("utf-8"),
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
        if raw.get("version") not in _SUPPORTED_REGISTRY_VERSIONS:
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
            if workspace.kind not in ("windows_local", "wsl2", "ssh_remote"):
                raise WorkspaceError(
                    f"工作区类型不受支持：{workspace.kind}",
                    http_status=500,
                    error_type="workspace_registry_invalid",
                )
            if (workspace.kind == "ssh_remote") != (workspace.ssh is not None):
                raise WorkspaceError(
                    f"工作区 {workspace.name} 的 SSH 字段与类型不一致",
                    http_status=500,
                    error_type="workspace_registry_invalid",
                )
            if workspace.kind == "ssh_remote" and workspace.distro:
                raise WorkspaceError(
                    f"SSH 工作区 {workspace.name} 不能带发行版",
                    http_status=500,
                    error_type="workspace_registry_invalid",
                )
            if workspace.kind == "wsl2" and not workspace.distro:
                raise WorkspaceError(
                    f"WSL2 工作区 {workspace.name} 缺少发行版",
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

    @staticmethod
    def _canonical_ssh_root(value: str) -> str:
        if "\\" in value:
            raise WorkspaceError(
                "SSH 工作区根必须使用远端 POSIX 路径。",
                error_type="workspace_root_invalid",
            )
        if not posixpath.isabs(value):
            raise WorkspaceError(
                "SSH 工作区根必须是远端绝对路径。",
                error_type="workspace_root_invalid",
            )
        if ".." in value.split("/"):
            raise WorkspaceError(
                "SSH 工作区根不得包含 .. 越界段。",
                error_type="workspace_root_invalid",
            )
        normalized = posixpath.normpath(value)
        _reject_root(normalized)
        if normalized in ("", "."):
            raise WorkspaceError(
                "SSH 工作区根无效。",
                error_type="workspace_root_invalid",
            )
        return normalized

    @staticmethod
    def _canonical_known_hosts(value: str) -> str:
        candidate = Path(value).expanduser()
        if not candidate.is_absolute():
            raise WorkspaceError(
                "known_hosts 必须是本机绝对路径。",
                error_type="workspace_ssh_invalid",
            )
        try:
            resolved = candidate.resolve(strict=True)
        except OSError as exc:
            raise WorkspaceError(
                f"known_hosts 无法解析：{exc}",
                error_type="workspace_ssh_invalid",
            ) from exc
        if not resolved.is_file():
            raise WorkspaceError(
                "known_hosts 必须是已存在的文件；未知主机不得自动接受。",
                error_type="workspace_ssh_invalid",
            )
        return str(resolved)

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
        try:
            project = self.projects.require(data.project_id)
        except ProjectRegistryError as exc:
            raise WorkspaceError(
                str(exc),
                http_status=404,
                error_type="workspace_project_not_found",
            ) from exc

        ssh: SshTarget | None = None
        if data.kind == "windows_local":
            if data.ssh is not None:
                raise WorkspaceError(
                    "Windows 本机工作区不能填写 SSH 字段。",
                    error_type="workspace_ssh_invalid",
                )
            if data.distro:
                raise WorkspaceError(
                    "Windows 本机工作区不能填写 WSL 发行版。",
                    error_type="workspace_distro_required",
                )
            root = self._canonical_local_root(data.root)
            distro = ""
        elif data.kind == "wsl2":
            if data.ssh is not None:
                raise WorkspaceError(
                    "WSL2 工作区不能填写 SSH 字段。",
                    error_type="workspace_ssh_invalid",
                )
            if not data.distro:
                raise WorkspaceError(
                    "WSL2 工作区必须填写发行版名。",
                    error_type="workspace_distro_required",
                )
            root = self._canonical_wsl_root(data.root)
            distro = data.distro
        else:
            if data.ssh is None:
                raise WorkspaceError(
                    "SSH 工作区必须填写 host、port、user 与 known_hosts。",
                    error_type="workspace_ssh_required",
                )
            if data.distro:
                raise WorkspaceError(
                    "SSH 工作区不能填写 WSL 发行版。",
                    error_type="workspace_distro_required",
                )
            root = self._canonical_ssh_root(data.root)
            known_hosts = self._canonical_known_hosts(data.ssh.known_hosts)
            ssh = data.ssh.model_copy(update={"known_hosts": known_hosts})
            distro = ""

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
                ssh=ssh,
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


def _sftp_quote(value: str) -> str:
    return '"' + value.replace("\\", "\\\\").replace('"', '\\"') + '"'


_SSH_FAILURE_MESSAGES = {
    "ssh_host_key_mismatch": "SSH 主机密钥不匹配；已拒绝连接。",
    "ssh_auth_failed": "SSH 认证失败；请检查 ssh-agent 或默认密钥。",
    "ssh_unreachable": "SSH 目标不可达。",
}


def ssh_error_code_from_text(stdout: str, stderr: str, default: str = "") -> str:
    text = f"{stderr}\n{stdout}".lower()
    if "host key verification failed" in text or "remote host identification has changed" in text:
        return "ssh_host_key_mismatch"
    if "permission denied (" in text or "too many authentication failures" in text:
        return "ssh_auth_failed"
    if any(
        marker in text
        for marker in (
            "connection refused",
            "connection timed out",
            "no route to host",
            "network is unreachable",
            "could not resolve hostname",
            "connection closed",
            "connection reset",
            "closed by remote host",
            "broken pipe",
        )
    ):
        return "ssh_unreachable"
    return default


def _ssh_error_code(result: _CommandResult, default: str) -> str:
    return ssh_error_code_from_text(result.stdout, result.stderr, default)


def _parse_sftp_entries(stdout: str, base_path: str) -> list[WorkspaceFileEntry]:
    entries: list[WorkspaceFileEntry] = []
    for line in stdout.splitlines():
        match = _SFTP_LIST_RE.match(line)
        if match is None:
            continue
        parts = line.split(None, 8)
        if len(parts) < 9:
            continue
        mode = parts[0]
        name = parts[8]
        if mode.startswith("l") and " -> " in name:
            name = name.rsplit(" -> ", 1)[0]
        if name in ("", ".", ".."):
            continue
        if any(ord(char) < 32 for char in name):
            raise WorkspaceError(
                "远端目录包含无法安全显示的文件名。",
                error_type="workspace_filename_unsupported",
            )
        kind: Literal["file", "directory", "symlink", "other"] = "other"
        if mode.startswith("d"):
            kind = "directory"
        elif mode.startswith("-"):
            kind = "file"
        elif mode.startswith("l"):
            kind = "symlink"
        size: int | None = None
        if parts[4].isdigit():
            size = int(parts[4])
        entries.append(
            WorkspaceFileEntry(
                name=name,
                path=posixpath.join(base_path, name),
                kind=kind,
                size=size,
            )
        )
    return entries


class SshTransport:
    """System OpenSSH invocation with strict, explicit host key handling."""

    def __init__(
        self,
        *,
        ssh_path: str | None = None,
        sftp_path: str | None = None,
    ) -> None:
        if ssh_path is None:
            self.ssh_path = shutil.which("ssh.exe") or shutil.which("ssh")
        else:
            self.ssh_path = ssh_path or None
        if sftp_path is None:
            self.sftp_path = shutil.which("sftp.exe") or shutil.which("sftp")
        else:
            self.sftp_path = sftp_path or None

    @staticmethod
    def _options(target: SshTarget) -> list[str]:
        return [
            "-o",
            "BatchMode=yes",
            "-o",
            "PreferredAuthentications=publickey",
            "-o",
            "StrictHostKeyChecking=yes",
            "-o",
            f"UserKnownHostsFile={target.known_hosts}",
            "-o",
            "UpdateHostKeys=no",
            "-o",
            "ClearAllForwardings=yes",
            "-o",
            f"ConnectTimeout={_SSH_CONNECT_TIMEOUT}",
            "-o",
            "ConnectionAttempts=1",
            "-o",
            "ServerAliveInterval=15",
            "-o",
            "ServerAliveCountMax=1",
        ]

    def command_argv(self, workspace: Workspace, remote_command: str) -> list[str]:
        target = workspace.ssh
        if target is None:
            raise WorkspaceError(
                "SSH 工作区缺少连接配置。",
                error_type="workspace_ssh_required",
            )
        if not self.ssh_path:
            raise WorkspaceError(
                "找不到系统 ssh 客户端。",
                http_status=502,
                error_type="ssh_unavailable",
            )
        return [
            self.ssh_path,
            "-T",
            *self._options(target),
            "-p",
            str(target.port),
            "-l",
            target.user,
            target.host,
            remote_command,
        ]

    def ssh(
        self,
        workspace: Workspace,
        remote_command: str,
        *,
        timeout: float,
    ) -> _CommandResult:
        try:
            argv = self.command_argv(workspace, remote_command)
        except WorkspaceError as exc:
            return _CommandResult(None, "", "", error=exc.message)
        return _run_command(argv, timeout=timeout)

    def run_argv(
        self,
        workspace: Workspace,
        *,
        cwd: str,
        executable: str,
        argv: list[str],
    ) -> list[str]:
        """Build a single SSH invocation with every remote argv item quoted."""
        remote = " ".join(
            [
                "/bin/sh",
                "-c",
                _sh_quote(_SSH_RUN_SCRIPT),
                "sh",
                _sh_quote(cwd),
                _sh_quote(executable),
                *[_sh_quote(item) for item in argv[1:]],
            ]
        )
        return self.command_argv(workspace, remote)

    def preflight_run(
        self,
        workspace: Workspace,
        *,
        cwd: str,
        root: str,
        executable: str,
    ) -> tuple[str, str]:
        """Resolve cwd/executable remotely after approval, without running argv."""
        remote = " ".join(
            [
                "/bin/sh",
                "-c",
                _sh_quote(_SSH_RUN_PREFLIGHT_SCRIPT),
                "sh",
                _sh_quote(cwd),
                _sh_quote(root),
                _sh_quote(executable),
            ]
        )
        result = self.ssh(workspace, remote, timeout=_PROBE_LIMIT)
        if result.timed_out:
            raise WorkspaceError(
                "SSH 目标预检超时；未启动命令，也没有自动重试。",
                http_status=409,
                error_type="workspace_target_unavailable",
            )
        if result.error:
            raise WorkspaceError(
                f"SSH 目标预检无法启动：{result.error}",
                http_status=502,
                error_type="ssh_unavailable",
            )
        if result.returncode == 2:
            raise WorkspaceError(
                "SSH 工作目录不存在、不可进入或根路径无效。",
                error_type="workspace_cwd_invalid",
            )
        if result.returncode == 3:
            raise WorkspaceError(
                f"SSH 内找不到可执行文件：{executable!r}",
                error_type="executable_not_found",
            )
        if result.returncode == 4:
            raise WorkspaceError(
                "SSH cwd 解析符号链接后越出工作区根。",
                error_type="workspace_cwd_invalid",
            )
        if result.returncode != 0:
            code = _ssh_error_code(result, "")
            if code in _SSH_FAILURE_MESSAGES:
                raise WorkspaceError(
                    _SSH_FAILURE_MESSAGES[code],
                    http_status=502,
                    error_type=code,
                )
            raise WorkspaceError(
                f"SSH 目标预检失败；退出码 {result.returncode}。",
                http_status=409,
                error_type="workspace_target_unavailable",
            )
        fields: dict[str, str] = {}
        for line in result.stdout.splitlines():
            if "=" not in line:
                continue
            key, value = line.split("=", 1)
            if key in {"cwd", "root", "executable"}:
                fields[key] = value.strip()
        cwd_resolved = fields.get("cwd", "")
        root_resolved = fields.get("root", "")
        executable_resolved = fields.get("executable", "")
        if not (
            posixpath.isabs(cwd_resolved)
            and posixpath.isabs(root_resolved)
            and posixpath.isabs(executable_resolved)
        ):
            raise WorkspaceError(
                "SSH 目标预检输出不完整。",
                http_status=502,
                error_type="workspace_target_unavailable",
            )
        cwd_resolved = posixpath.normpath(cwd_resolved)
        root_resolved = posixpath.normpath(root_resolved)
        if (
            cwd_resolved != root_resolved
            and not cwd_resolved.startswith(root_resolved.rstrip("/") + "/")
        ):
            raise WorkspaceError(
                "SSH cwd 解析符号链接后越出工作区根。",
                error_type="workspace_cwd_invalid",
            )
        return cwd_resolved, posixpath.normpath(executable_resolved)

    def sftp(
        self,
        workspace: Workspace,
        commands: list[str],
        *,
        timeout: float,
    ) -> _CommandResult:
        target = workspace.ssh
        if target is None:
            return _CommandResult(None, "", "", error="SSH 配置缺失")
        if not self.sftp_path:
            return _CommandResult(None, "", "", error="找不到系统 sftp 客户端")
        argv = [
            self.sftp_path,
            "-q",
            "-b",
            "-",
            *self._options(target),
            "-P",
            str(target.port),
            f"{target.user}@{target.host}",
        ]
        return _run_command(
            argv,
            timeout=timeout,
            stdin_text="\n".join(commands) + "\n",
        )

    def realpath(self, workspace: Workspace, path: str) -> _CommandResult:
        remote = (
            f"/bin/sh -c {_sh_quote(_SSH_REALPATH_SCRIPT)} "
            f"sh {_sh_quote(path)}"
        )
        return self.ssh(workspace, remote, timeout=_SFTP_LIMIT)


class WorkspaceProbeService:
    """Run fixed, read-only probes; never accept user-supplied shell text."""

    def __init__(
        self,
        *,
        wsl_path: str | None = None,
        ssh_path: str | None = None,
        sftp_path: str | None = None,
        transport: SshTransport | None = None,
    ) -> None:
        if wsl_path is None:
            self.wsl_path = shutil.which("wsl.exe") or shutil.which("wsl")
        else:
            self.wsl_path = wsl_path or None
        self.transport = transport or SshTransport(
            ssh_path=ssh_path,
            sftp_path=sftp_path,
        )

    def probe(self, workspace: Workspace) -> WorkspaceProbe:
        if workspace.kind == "windows_local":
            return self._probe_local(workspace)
        if workspace.kind == "wsl2":
            return self._probe_wsl(workspace)
        if workspace.kind == "ssh_remote":
            return self._probe_ssh(workspace)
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
                read=root_exists,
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
                read=root_exists,
                git=bool(fields.get("git")),
            ),
        )

    def _probe_ssh(self, workspace: Workspace) -> WorkspaceProbe:
        if workspace.ssh is None:
            return self._failed(
                workspace,
                "workspace_ssh_required",
                "SSH 工作区缺少连接配置。",
            )
        remote = (
            f"/bin/sh -c {_sh_quote(_SSH_PROBE_SCRIPT)} "
            f"sh {_sh_quote(workspace.root)}"
        )
        result = self.transport.ssh(
            workspace,
            remote,
            timeout=_PROBE_LIMIT,
        )
        if result.timed_out:
            return self._failed(
                workspace,
                "workspace_probe_timeout",
                "SSH 探测超时；没有自动重试。",
            )
        if result.error:
            error_type = (
                "ssh_unavailable"
                if "ssh 客户端" in result.error
                else "ssh_probe_failed"
            )
            return self._failed(workspace, error_type, result.error)
        if result.returncode != 0:
            return self._failed(
                workspace,
                _ssh_error_code(result, "ssh_probe_failed"),
                f"SSH 探测退出码 {result.returncode}。",
                stdout=result.stdout,
                stderr=result.stderr,
            )

        fields: dict[str, str] = {}
        for line in result.stdout.splitlines():
            if "=" not in line:
                continue
            key, value = line.split("=", 1)
            if key in {"os", "arch", "distro", "shell", "python", "git", "root_exists"}:
                fields[key] = _clean_text(value)
        root_exists = fields.get("root_exists") == "1"
        if not root_exists:
            return WorkspaceProbe(
                workspace_id=workspace.id,
                project_id=workspace.project_id,
                kind=workspace.kind,
                reachable=True,
                root_exists=False,
                checked_at=utc_now(),
                os=fields.get("os", ""),
                arch=fields.get("arch", ""),
                distro=fields.get("distro", ""),
                shell=fields.get("shell", ""),
                python=fields.get("python", ""),
                git=fields.get("git", ""),
                error_type="workspace_root_not_found",
                error_detail="SSH 工作区根不存在或不可读。",
                capabilities=WorkspaceCapabilities(
                    probe=True,
                    git=bool(fields.get("git")),
                ),
            )

        sftp_result = self.transport.sftp(
            workspace,
            [f"cd {_sftp_quote(workspace.root)}", "pwd"],
            timeout=_SFTP_LIMIT,
        )
        sftp_ok = (
            not sftp_result.timed_out
            and not sftp_result.error
            and sftp_result.returncode == 0
        )
        detail = ""
        error_type = ""
        if not sftp_ok:
            error_type = "sftp_unavailable"
            detail = "SSH 可达，但 SFTP 只读通道不可用。"
            if sftp_result.timed_out:
                detail = "SSH 可达，但 SFTP 检查超时。"
            elif sftp_result.error:
                detail = f"SSH 可达，但 SFTP 不可用：{sftp_result.error}"
        return WorkspaceProbe(
            workspace_id=workspace.id,
            project_id=workspace.project_id,
            kind=workspace.kind,
            reachable=True,
            root_exists=True,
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
                run=True,
                read=sftp_ok,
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

    @staticmethod
    def _normalize_remote_path(root: str, value: str) -> str:
        if "\\" in value:
            raise WorkspaceError(
                "远端路径必须使用 POSIX 语法。",
                error_type="workspace_path_invalid",
            )
        candidate = (
            posixpath.normpath(value)
            if posixpath.isabs(value)
            else posixpath.normpath(posixpath.join(root, value))
        )
        if candidate in ("", "."):
            raise WorkspaceError(
                "远端路径无效。",
                error_type="workspace_path_invalid",
            )
        if candidate != root and not candidate.startswith(root + "/"):
            raise WorkspaceError(
                "远端路径超出工作区根。",
                error_type="workspace_path_outside_root",
            )
        return candidate

    @staticmethod
    def _ensure_resolved_in_root(root: str, resolved: str) -> str:
        normalized = posixpath.normpath(resolved.strip())
        if not posixpath.isabs(normalized):
            raise WorkspaceError(
                "远端路径解析结果不是绝对路径。",
                http_status=502,
                error_type="ssh_realpath_failed",
            )
        if normalized != root and not normalized.startswith(root + "/"):
            raise WorkspaceError(
                "解析符号链接后路径超出工作区根。",
                error_type="workspace_path_outside_root",
            )
        return normalized

    @staticmethod
    def _raise_sftp_failure(result: _CommandResult, operation: str) -> None:
        if result.timed_out:
            raise WorkspaceError(
                f"{operation}超时；没有自动重试。",
                http_status=502,
                error_type="workspace_transfer_timeout",
            )
        if result.error:
            raise WorkspaceError(
                f"{operation}无法启动：{result.error}",
                http_status=502,
                error_type="sftp_unavailable",
            )
        if result.returncode == 0:
            return
        code = _ssh_error_code(result, "")
        if code in _SSH_FAILURE_MESSAGES:
            raise WorkspaceError(
                _SSH_FAILURE_MESSAGES[code],
                http_status=502,
                error_type=code,
            )
        text = f"{result.stderr}\n{result.stdout}".lower()
        if "no such file" in text or "not found" in text:
            raise WorkspaceError(
                "远端路径不存在。",
                http_status=404,
                error_type="workspace_path_not_found",
            )
        if "permission denied" in text:
            raise WorkspaceError(
                "远端路径权限不足。",
                http_status=403,
                error_type="workspace_permission_denied",
            )
        raise WorkspaceError(
            f"{operation}失败；退出码 {result.returncode}。",
            http_status=502,
            error_type=_ssh_error_code(result, "ssh_transfer_failed"),
        )

    def _resolve_ssh_path(self, workspace: Workspace, path: str) -> str:
        result = self.probe_service.transport.realpath(workspace, path)
        if result.timed_out:
            raise WorkspaceError(
                "远端路径解析超时；没有自动重试。",
                http_status=502,
                error_type="workspace_transfer_timeout",
            )
        if result.error:
            raise WorkspaceError(
                f"远端路径解析无法启动：{result.error}",
                http_status=502,
                error_type="ssh_unavailable",
            )
        if result.returncode != 0:
            code = _ssh_error_code(result, "")
            if code in _SSH_FAILURE_MESSAGES:
                raise WorkspaceError(
                    _SSH_FAILURE_MESSAGES[code],
                    http_status=502,
                    error_type=code,
                )
            text = f"{result.stderr}\n{result.stdout}".lower()
            if "permission denied" in text:
                raise WorkspaceError(
                    "远端路径权限不足。",
                    http_status=403,
                    error_type="workspace_permission_denied",
                )
            raise WorkspaceError(
                "远端路径解析失败；目标可能缺少 readlink -f。",
                http_status=502,
                error_type="ssh_realpath_failed",
            )
        return self._ensure_resolved_in_root(workspace.root, result.stdout)

    def _sftp_stat(
        self,
        workspace: Workspace,
        resolved: str,
    ) -> WorkspaceFileEntry:
        directory_check = self.probe_service.transport.sftp(
            workspace,
            [f"cd {_sftp_quote(resolved)}"],
            timeout=_SFTP_LIMIT,
        )
        if (
            not directory_check.timed_out
            and not directory_check.error
            and directory_check.returncode == 0
        ):
            return WorkspaceFileEntry(
                name=posixpath.basename(resolved),
                path=resolved,
                kind="directory",
            )
        base = posixpath.dirname(resolved)
        name = posixpath.basename(resolved)
        result = self.probe_service.transport.sftp(
            workspace,
            [
                f"cd {_sftp_quote(base)}",
                f"ls -l {_sftp_quote(name)}",
            ],
            timeout=_SFTP_LIMIT,
        )
        self._raise_sftp_failure(result, "远端状态读取")
        entries = _parse_sftp_entries(result.stdout, base)
        if len(entries) != 1:
            raise WorkspaceError(
                "远端状态读取结果不完整。",
                http_status=502,
                error_type="ssh_transfer_failed",
            )
        return entries[0]

    @staticmethod
    def _local_candidate(root: Path, value: str) -> Path:
        candidate = Path(value)
        if not candidate.is_absolute():
            candidate = root / candidate
        return Path(os.path.normpath(str(candidate)))

    @staticmethod
    def _local_resolved(root: Path, candidate: Path) -> Path:
        try:
            root_resolved = root.resolve(strict=True)
        except (OSError, RuntimeError) as exc:
            raise WorkspaceError(
                "工作区根不存在或不可读。",
                http_status=404,
                error_type="workspace_root_not_found",
            ) from exc
        try:
            resolved = candidate.resolve(strict=True)
        except FileNotFoundError as exc:
            raise WorkspaceError(
                "路径不存在。",
                http_status=404,
                error_type="workspace_path_not_found",
            ) from exc
        except PermissionError as exc:
            raise WorkspaceError(
                "路径权限不足。",
                http_status=403,
                error_type="workspace_permission_denied",
            ) from exc
        except (OSError, RuntimeError) as exc:
            raise WorkspaceError(
                "路径无法解析。",
                error_type="workspace_path_invalid",
            ) from exc
        try:
            resolved.relative_to(root_resolved)
        except ValueError as exc:
            raise WorkspaceError(
                "路径超出工作区根。",
                error_type="workspace_path_outside_root",
            ) from exc
        return resolved

    @staticmethod
    def _relative_parts(root: Path, resolved: Path) -> tuple[str, ...]:
        return tuple(
            part
            for part in resolved.relative_to(root).parts
            if part not in ("", ".")
        )

    @classmethod
    def _reject_excluded_path(cls, root: Path, resolved: Path) -> None:
        parts = cls._relative_parts(root, resolved)
        if any(part.casefold() in _EXCLUDED_DIR_NAMES for part in parts):
            raise WorkspaceError(
                "路径位于默认排除目录内。",
                error_type="workspace_path_excluded",
            )

    @staticmethod
    def _is_sensitive_name(name: str) -> bool:
        lower = name.casefold()
        return (
            lower in _SENSITIVE_FILE_NAMES
            or lower.startswith(".env.")
            or lower.endswith(_SENSITIVE_SUFFIXES)
        )

    @staticmethod
    def _filename_issue(name: str) -> bool:
        return any(ord(char) < 32 or ord(char) == 127 for char in name)

    @staticmethod
    def _file_error_status(error_type: str) -> int:
        if error_type == "workspace_path_not_found":
            return 404
        if error_type == "workspace_permission_denied":
            return 403
        if error_type == "workspace_transfer_timeout":
            return 502
        if error_type == "workspace_file_tool_unavailable":
            return 409
        return 400

    def _list_local_files(
        self,
        workspace: Workspace,
        path: str,
        authorization: str,
    ) -> WorkspaceDirectoryListing:
        started = time.monotonic()
        display = str(self._local_candidate(Path(workspace.root), path))
        try:
            root = Path(workspace.root)
            resolved = self._local_resolved(root, Path(display))
            root_resolved = root.resolve(strict=True)
            self._reject_excluded_path(root_resolved, resolved)
            if not resolved.is_dir():
                raise WorkspaceError(
                    "路径不是目录。",
                    error_type="workspace_not_a_directory",
                )
            entries: list[WorkspaceFileEntry] = []
            try:
                iterator = os.scandir(resolved)
            except PermissionError as exc:
                raise WorkspaceError(
                    "目录权限不足。",
                    http_status=403,
                    error_type="workspace_permission_denied",
                ) from exc
            with iterator:
                for entry in iterator:
                    name = entry.name
                    if self._filename_issue(name):
                        raise WorkspaceError(
                            "目录中存在文件名含控制字符的条目，无法安全展示。",
                            error_type="workspace_filename_unsupported",
                        )
                    try:
                        is_dir = entry.is_dir(follow_symlinks=False)
                        is_file = entry.is_file(follow_symlinks=False)
                        is_link = entry.is_symlink()
                        if is_dir and name.casefold() in _EXCLUDED_DIR_NAMES:
                            continue
                        size = (
                            entry.stat(follow_symlinks=False).st_size
                            if is_file
                            else None
                        )
                    except OSError as exc:
                        raise WorkspaceError(
                            f"目录项无法读取：{exc}",
                            http_status=502,
                            error_type="workspace_transfer_failed",
                        ) from exc
                    kind: Literal["file", "directory", "symlink", "other"] = (
                        "directory"
                        if is_dir
                        else "file"
                        if is_file
                        else "symlink"
                        if is_link
                        else "other"
                    )
                    entries.append(
                        WorkspaceFileEntry(
                            name=name,
                            path=str(resolved / name),
                            kind=kind,
                            size=size,
                        )
                    )
        except WorkspaceError as exc:
            self._audit_transfer(
                workspace,
                "list",
                display,
                result="failed",
                error_type=exc.error_type,
                duration_ms=int((time.monotonic() - started) * 1000),
                authorization=authorization,
            )
            raise
        entries.sort(
            key=lambda entry: (entry.kind != "directory", entry.name.casefold())
        )
        truncated = len(entries) > _LIST_LIMIT
        visible = entries[:_LIST_LIMIT]
        duration_ms = int((time.monotonic() - started) * 1000)
        self._audit_transfer(
            workspace,
            "list",
            display,
            result="ok",
            duration_ms=duration_ms,
            entries=len(visible),
            authorization=authorization,
        )
        return WorkspaceDirectoryListing(
            workspace_id=workspace.id,
            path=display,
            entries=visible,
            truncated=truncated,
            checked_at=utc_now(),
        )

    def _read_local_file(
        self,
        workspace: Workspace,
        path: str,
        authorization: str,
    ) -> WorkspaceFileContent:
        started = time.monotonic()
        display = str(self._local_candidate(Path(workspace.root), path))
        try:
            root = Path(workspace.root)
            resolved = self._local_resolved(root, Path(display))
            root_resolved = root.resolve(strict=True)
            self._reject_excluded_path(root_resolved, resolved)
            if self._is_sensitive_name(resolved.name) or self._is_sensitive_name(
                Path(display).name
            ):
                raise WorkspaceError(
                    "该文件属于默认拒绝的密钥/凭据类别。",
                    error_type="workspace_file_sensitive",
                )
            if not resolved.is_file():
                raise WorkspaceError(
                    "路径不是普通文件。",
                    error_type="workspace_not_a_file",
                )
            stat = resolved.stat()
            if stat.st_size > _FILE_LIMIT:
                raise WorkspaceError(
                    f"文件超过 {_FILE_LIMIT} 字节上限。",
                    error_type="workspace_file_too_large",
                )
            try:
                data = resolved.read_bytes()
            except PermissionError as exc:
                raise WorkspaceError(
                    "文件权限不足。",
                    http_status=403,
                    error_type="workspace_permission_denied",
                ) from exc
            except OSError as exc:
                raise WorkspaceError(
                    f"文件无法读取：{exc}",
                    http_status=502,
                    error_type="workspace_transfer_failed",
                ) from exc
            if len(data) > _FILE_LIMIT:
                raise WorkspaceError(
                    f"文件超过 {_FILE_LIMIT} 字节上限。",
                    error_type="workspace_file_too_large",
                )
            if b"\x00" in data[:8000]:
                raise WorkspaceError(
                    "文件疑似二进制；首版只读取 UTF-8 文本。",
                    error_type="workspace_file_binary",
                )
            try:
                content = data.decode("utf-8")
            except UnicodeDecodeError as exc:
                raise WorkspaceError(
                    "文件不是有效 UTF-8 文本。",
                    error_type="workspace_file_encoding_invalid",
                ) from exc
            if content.startswith("\ufeff"):
                content = content[1:]
        except WorkspaceError as exc:
            self._audit_transfer(
                workspace,
                "read",
                display,
                result="failed",
                error_type=exc.error_type,
                duration_ms=int((time.monotonic() - started) * 1000),
                authorization=authorization,
            )
            raise
        duration_ms = int((time.monotonic() - started) * 1000)
        self._audit_transfer(
            workspace,
            "read",
            display,
            result="ok",
            duration_ms=duration_ms,
            size=len(data),
            authorization=authorization,
        )
        return WorkspaceFileContent(
            workspace_id=workspace.id,
            path=display,
            size=len(data),
            sha256=hashlib.sha256(data).hexdigest(),
            content=content,
            checked_at=utc_now(),
        )

    def _run_wsl_file(
        self,
        workspace: Workspace,
        mode: str,
        path: str,
    ) -> dict[str, object]:
        wsl_path = self.probe_service.wsl_path
        if not wsl_path:
            raise WorkspaceError(
                "当前主机找不到 wsl.exe；WSL2 工作区不可用。",
                http_status=409,
                error_type="wsl_unavailable",
            )
        result = _run_command(
            [
                wsl_path,
                "-d",
                workspace.distro,
                "--exec",
                "/usr/bin/python3",
                "-I",
                "-c",
                _WSL_FILE_SCRIPT,
                workspace.root,
                mode,
                path,
            ],
            timeout=_SFTP_LIMIT,
        )
        if result.timed_out:
            raise WorkspaceError(
                "WSL 文件操作超时；没有自动重试。",
                http_status=502,
                error_type="workspace_transfer_timeout",
            )
        if result.error:
            raise WorkspaceError(
                f"WSL 文件操作无法启动：{result.error}",
                http_status=409,
                error_type="workspace_file_tool_unavailable",
            )
        payload: object = None
        stdout = result.stdout.strip()
        if stdout:
            try:
                payload = json.loads(stdout.splitlines()[-1])
            except (ValueError, IndexError):
                payload = None
        if isinstance(payload, dict) and payload.get("error"):
            code = str(payload.get("error"))
            detail = _clean_text(str(payload.get("detail", ""))) or "WSL 文件操作失败。"
            raise WorkspaceError(
                detail,
                http_status=self._file_error_status(code),
                error_type=code,
            )
        if result.returncode != 0:
            detail = _clean_text(f"{result.stderr}\n{result.stdout}")
            lowered = detail.lower()
            if "python3" in lowered or "no such file" in lowered:
                raise WorkspaceError(
                    "WSL 内找不到可用的 python3；只读文件工具不可用。",
                    http_status=409,
                    error_type="workspace_file_tool_unavailable",
                )
            raise WorkspaceError(
                f"WSL 文件操作失败；退出码 {result.returncode}。",
                http_status=502,
                error_type="workspace_transfer_failed",
            )
        if not isinstance(payload, dict):
            raise WorkspaceError(
                "WSL 文件操作返回结果不完整。",
                http_status=502,
                error_type="workspace_transfer_failed",
            )
        return payload

    def _list_wsl_files(
        self,
        workspace: Workspace,
        path: str,
        authorization: str,
    ) -> WorkspaceDirectoryListing:
        started = time.monotonic()
        try:
            payload = self._run_wsl_file(workspace, "list", path)
            display = str(payload.get("path", path))
            raw_entries = payload.get("entries")
            if not isinstance(raw_entries, list):
                raise WorkspaceError(
                    "WSL 目录返回结果不完整。",
                    http_status=502,
                    error_type="workspace_transfer_failed",
                )
            try:
                entries = [
                    WorkspaceFileEntry.model_validate(item)
                    for item in raw_entries
                ]
            except ValidationError as exc:
                raise WorkspaceError(
                    "WSL 目录返回结果不完整。",
                    http_status=502,
                    error_type="workspace_transfer_failed",
                ) from exc
            truncated = bool(payload.get("truncated", False))
        except WorkspaceError as exc:
            self._audit_transfer(
                workspace,
                "list",
                path,
                result="failed",
                error_type=exc.error_type,
                duration_ms=int((time.monotonic() - started) * 1000),
                authorization=authorization,
            )
            raise
        entries.sort(
            key=lambda entry: (entry.kind != "directory", entry.name.casefold())
        )
        visible = entries[:_LIST_LIMIT]
        duration_ms = int((time.monotonic() - started) * 1000)
        self._audit_transfer(
            workspace,
            "list",
            display,
            result="ok",
            duration_ms=duration_ms,
            entries=len(visible),
            authorization=authorization,
        )
        return WorkspaceDirectoryListing(
            workspace_id=workspace.id,
            path=display,
            entries=visible,
            truncated=truncated,
            checked_at=utc_now(),
        )

    def _read_wsl_file(
        self,
        workspace: Workspace,
        path: str,
        authorization: str,
    ) -> WorkspaceFileContent:
        started = time.monotonic()
        try:
            payload = self._run_wsl_file(workspace, "read", path)
            display = str(payload.get("path", path))
            content = payload.get("content")
            size = payload.get("size")
            sha256 = payload.get("sha256")
            if (
                not isinstance(content, str)
                or not isinstance(size, int)
                or size < 0
                or size > _FILE_LIMIT
                or not isinstance(sha256, str)
                or re.fullmatch(r"[a-f0-9]{64}", sha256) is None
            ):
                raise WorkspaceError(
                    "WSL 文件返回结果不完整。",
                    http_status=502,
                    error_type="workspace_transfer_failed",
                )
        except WorkspaceError as exc:
            self._audit_transfer(
                workspace,
                "read",
                path,
                result="failed",
                error_type=exc.error_type,
                duration_ms=int((time.monotonic() - started) * 1000),
                authorization=authorization,
            )
            raise
        duration_ms = int((time.monotonic() - started) * 1000)
        self._audit_transfer(
            workspace,
            "read",
            display,
            result="ok",
            duration_ms=duration_ms,
            size=size,
            authorization=authorization,
        )
        return WorkspaceFileContent(
            workspace_id=workspace.id,
            path=display,
            size=size,
            sha256=sha256,
            content=content,
            checked_at=utc_now(),
        )

    def _audit_transfer(
        self,
        workspace: Workspace,
        operation: str,
        path: str,
        *,
        result: str,
        error_type: str = "",
        duration_ms: int = 0,
        size: int = 0,
        entries: int = 0,
        authorization: str = "explicit",
    ) -> None:
        target = workspace.ssh
        self.audit.append(
            "workspace.transfer",
            workspace_id=workspace.id,
            project_id=workspace.project_id,
            kind=workspace.kind,
            host=target.host if target else "",
            port=target.port if target else 0,
            user=target.user if target else "",
            root=workspace.root,
            operation=operation,
            path=path,
            result=result,
            error_type=error_type,
            duration_ms=duration_ms,
            bytes=size,
            entries=entries,
            authorization=authorization,
        )

    def list_files(
        self,
        workspace_id: str,
        request: WorkspaceFileRequest,
        *,
        authorization: str = "explicit",
    ) -> WorkspaceDirectoryListing:
        workspace = self.registry.require(workspace_id)
        if not request.authorize:
            raise WorkspaceError(
                "每次文件操作都需要独立授权。",
                http_status=400,
                error_type="workspace_authorization_required",
            )
        if workspace.kind == "windows_local":
            return self._list_local_files(workspace, request.path, authorization)
        if workspace.kind == "wsl2":
            return self._list_wsl_files(workspace, request.path, authorization)
        if workspace.kind != "ssh_remote" or workspace.ssh is None:
            raise WorkspaceError(
                "该工作区不支持文件读取。",
                error_type="workspace_read_not_supported",
            )
        path = self._normalize_remote_path(workspace.root, request.path)
        started = time.monotonic()
        try:
            resolved = self._resolve_ssh_path(workspace, path)
            stat = self._sftp_stat(workspace, resolved)
            if stat.kind != "directory":
                raise WorkspaceError(
                    "远端路径不是目录。",
                    error_type="workspace_not_a_directory",
                )
            result = self.probe_service.transport.sftp(
                workspace,
                [f"ls -l {_sftp_quote(resolved)}"],
                timeout=_SFTP_LIMIT,
            )
            self._raise_sftp_failure(result, "远端目录读取")
            entries = _parse_sftp_entries(result.stdout, resolved)
        except WorkspaceError as exc:
            self._audit_transfer(
                workspace,
                "list",
                path,
                result="failed",
                error_type=exc.error_type,
                duration_ms=int((time.monotonic() - started) * 1000),
                authorization=authorization,
            )
            raise
        entries.sort(
            key=lambda entry: (
                entry.kind != "directory",
                entry.name.casefold(),
            )
        )
        truncated = len(entries) > _LIST_LIMIT
        visible = entries[:_LIST_LIMIT]
        duration_ms = int((time.monotonic() - started) * 1000)
        self._audit_transfer(
            workspace,
            "list",
            path,
            result="ok",
            duration_ms=duration_ms,
            entries=len(visible),
            authorization=authorization,
        )
        return WorkspaceDirectoryListing(
            workspace_id=workspace.id,
            path=path,
            entries=visible,
            truncated=truncated,
            checked_at=utc_now(),
        )

    def read_file(
        self,
        workspace_id: str,
        request: WorkspaceFileRequest,
        *,
        authorization: str = "explicit",
    ) -> WorkspaceFileContent:
        workspace = self.registry.require(workspace_id)
        if not request.authorize:
            raise WorkspaceError(
                "每次文件操作都需要独立授权。",
                http_status=400,
                error_type="workspace_authorization_required",
            )
        if workspace.kind == "windows_local":
            return self._read_local_file(workspace, request.path, authorization)
        if workspace.kind == "wsl2":
            return self._read_wsl_file(workspace, request.path, authorization)
        if workspace.kind != "ssh_remote" or workspace.ssh is None:
            raise WorkspaceError(
                "该工作区不支持文件读取。",
                error_type="workspace_read_not_supported",
            )
        path = self._normalize_remote_path(workspace.root, request.path)
        started = time.monotonic()
        try:
            resolved = self._resolve_ssh_path(workspace, path)
            stat = self._sftp_stat(workspace, resolved)
            if stat.kind != "file":
                raise WorkspaceError(
                    "远端路径不是普通文件。",
                    error_type="workspace_not_a_file",
                )
            if stat.size is None:
                raise WorkspaceError(
                    "无法确认远端文件大小，已拒绝读取。",
                    error_type="workspace_file_size_unknown",
                )
            if stat.size > _FILE_LIMIT:
                raise WorkspaceError(
                    f"远端文件超过 {_FILE_LIMIT} 字节上限。",
                    error_type="workspace_file_too_large",
                )
            with tempfile.TemporaryDirectory(prefix="harness-sftp-") as tmp:
                local_path = Path(tmp) / "content"
                result = self.probe_service.transport.sftp(
                    workspace,
                    [
                        f"get {_sftp_quote(resolved)} "
                        f"{_sftp_quote(local_path.as_posix())}"
                    ],
                    timeout=_SFTP_LIMIT,
                )
                self._raise_sftp_failure(result, "远端文件读取")
                if not local_path.is_file():
                    raise WorkspaceError(
                        "远端文件读取没有产生本地临时文件。",
                        http_status=502,
                        error_type="ssh_transfer_failed",
                    )
                data = local_path.read_bytes()
            if len(data) > _FILE_LIMIT:
                raise WorkspaceError(
                    f"远端文件超过 {_FILE_LIMIT} 字节上限。",
                    error_type="workspace_file_too_large",
                )
            if b"\x00" in data[:8000]:
                raise WorkspaceError(
                    "远端文件疑似二进制；首版只读取 UTF-8 文本。",
                    error_type="workspace_file_binary",
                )
            try:
                content = data.decode("utf-8")
            except UnicodeDecodeError as exc:
                raise WorkspaceError(
                    "远端文件不是有效 UTF-8 文本。",
                    error_type="workspace_file_encoding_invalid",
                ) from exc
            if content.startswith("\ufeff"):
                content = content[1:]
        except WorkspaceError as exc:
            self._audit_transfer(
                workspace,
                "read",
                path,
                result="failed",
                error_type=exc.error_type,
                duration_ms=int((time.monotonic() - started) * 1000),
                authorization=authorization,
            )
            raise
        duration_ms = int((time.monotonic() - started) * 1000)
        self._audit_transfer(
            workspace,
            "read",
            path,
            result="ok",
            duration_ms=duration_ms,
            size=len(data),
            authorization=authorization,
        )
        return WorkspaceFileContent(
            workspace_id=workspace.id,
            path=path,
            size=len(data),
            sha256=hashlib.sha256(data).hexdigest(),
            content=content,
            checked_at=utc_now(),
        )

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
