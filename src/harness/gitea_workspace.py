"""Local Git workspaces backed by the loopback-only Gitea instance.

This module is the T-015B layer: explicit clone destinations, project
registration, workspace status, diff, fetch, and fast-forward-only pull. It
never manages the SSH tunnel, never stores a token in Git configuration, and
never accepts a token or remote URL from the browser.

Network Git commands receive the token only through a child-process
``http.extraHeader`` configuration. System and global Git configuration are
disabled, local URL rewrites/includes are rejected before a token is injected,
hooks are disabled for the invocation, redirects are disabled, and proxy
variables are removed. The token is sanitized from every captured output.
Write operations (branch, commit, push, pull request) remain T-015C.

Only the fixed loopback Gitea URL is recognized as a remote. Other remotes are
ignored as non-Gitea projects rather than exposing their URLs over HTTP.
"""

from __future__ import annotations

import os
import shutil
import subprocess
import threading
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import quote, unquote, urlsplit

from pydantic import BaseModel, Field

from .credentials import CredentialError, CredentialStore
from .gitea import (
    DEFAULT_PROFILE,
    DEFAULT_PROVIDER,
    GITEA_BASE_URL,
    GiteaError,
    GiteaNotConfiguredError,
    GiteaNotFoundError,
    GiteaUnreachableError,
)
from .models import ActionTool, Project, ProjectCreate
from .projects import ProjectRegistry, ProjectRegistryError

_MAX_CHANGES = 200
_MAX_CHANGE_COUNT = 2_000
_MAX_DIFFSTAT = 20_000
_MAX_DIFF = 65_536
_MAX_OUTPUT = 4_000
_GITEA_HOST = "127.0.0.1"
_GITEA_PORT = 13000
_CHANGE_CODES = frozenset({"1", "2", "u", "?", "!", "U"})


class GitWorkspaceError(GiteaError):
    """A local Git workspace failure mapped to the local API."""


class GitWorkspaceNotFoundError(GitWorkspaceError):
    def __init__(self, message: str = "项目或 Gitea 工作区不存在。") -> None:
        super().__init__(
            message,
            http_status=404,
            error_type="git_workspace_not_found",
        )


class GitChange(BaseModel):
    code: str
    path: str
    kind: str


class GitWorkspaceSummary(BaseModel):
    project_id: str
    project_name: str
    root: str
    owner: str
    repo: str
    full_name: str
    remote_url: str
    branch: str = ""
    upstream: str = ""
    ahead: int = 0
    behind: int = 0
    dirty: bool = False
    change_count: int = 0
    last_commit: str = ""
    last_commit_subject: str = ""
    last_commit_author: str = ""
    last_commit_at: str = ""


class GitWorkspaceStatus(GitWorkspaceSummary):
    changes: list[GitChange] = Field(default_factory=list)
    changes_truncated: bool = False
    diffstat: str = ""
    diffstat_truncated: bool = False


class GitWorkspaceList(BaseModel):
    workspaces: list[GitWorkspaceSummary] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)


class GitWorkspaceDiff(BaseModel):
    project_id: str
    full_name: str
    diff: str = ""
    truncated: bool = False


class GitWorkspaceCloneInput(BaseModel):
    destination: str = Field(min_length=1, max_length=2000)
    project_name: str = Field(min_length=1, max_length=200)
    allow_run_command: bool = False


class GitWorkspaceCloneResult(BaseModel):
    project: Project
    workspace: GitWorkspaceSummary
    output: str = ""
    output_truncated: bool = False


class GitWorkspaceOperation(BaseModel):
    ok: bool = True
    message: str
    output: str = ""
    output_truncated: bool = False
    workspace: GitWorkspaceStatus


GitRunner = Callable[
    [list[str], Path, dict[str, str], float],
    subprocess.CompletedProcess[str],
]


@dataclass(frozen=True)
class RemoteRef:
    owner: str
    repo: str

    @property
    def full_name(self) -> str:
        return f"{self.owner}/{self.repo}"

    @property
    def url(self) -> str:
        return (
            f"{GITEA_BASE_URL}/{quote(self.owner, safe='')}/"
            f"{quote(self.repo, safe='')}.git"
        )


@dataclass(frozen=True)
class _GitOutput:
    returncode: int
    stdout: str
    stderr: str


@dataclass(frozen=True)
class _RepoState:
    branch: str
    upstream: str
    ahead: int
    behind: int
    changes: list[GitChange]
    change_count: int


def _default_runner(
    argv: list[str],
    cwd: Path,
    env: dict[str, str],
    timeout: float,
) -> subprocess.CompletedProcess[str]:
    if os.name == "nt":
        return subprocess.run(
            argv,
            cwd=cwd,
            env=env,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout,
            check=False,
            shell=False,
            creationflags=subprocess.CREATE_NO_WINDOW,
        )
    return subprocess.run(
        argv,
        cwd=cwd,
        env=env,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=timeout,
        check=False,
        shell=False,
    )


def _trim(text: str, limit: int) -> tuple[str, bool]:
    if len(text) <= limit:
        return text, False
    return text[:limit].rstrip() + "\n…（已截断）", True


def _tail(text: str, limit: int) -> tuple[str, bool]:
    if len(text) <= limit:
        return text, False
    return "…（仅保留末尾）\n" + text[-limit:].lstrip(), True


def _validate_segment(value: str, label: str) -> str:
    value = value.strip()
    if (
        not value
        or len(value) > 100
        or value in {".", ".."}
        or "/" in value
        or "\\" in value
        or any(ord(char) < 33 or ord(char) == 127 for char in value)
    ):
        raise GitWorkspaceError(
            f"非法的 Gitea {label}。",
            http_status=400,
            error_type="gitea_invalid_name",
        )
    return value


class GitWorkspaceService:
    """Explicit local workspaces with loopback-only Git authentication."""

    def __init__(
        self,
        projects: ProjectRegistry,
        credentials: CredentialStore,
        *,
        provider: str = DEFAULT_PROVIDER,
        profile: str = DEFAULT_PROFILE,
        runner: GitRunner | None = None,
    ) -> None:
        self.projects = projects
        self.credentials = credentials
        self.provider = provider
        self.profile = profile
        self.runner = runner or _default_runner
        self.git = shutil.which("git") or "git"
        self._network_lock = threading.Lock()

        support = projects.path.parent / "git-support"
        support.mkdir(parents=True, exist_ok=True)
        self._no_hooks = support / "no-hooks"
        self._no_hooks.mkdir(parents=True, exist_ok=True)
        self._empty_config = support / "empty.gitconfig"
        if not self._empty_config.exists():
            self._empty_config.write_text("", encoding="utf-8")

    def _read_token(self) -> str:
        try:
            return self.credentials.get_secret(self.provider, self.profile)
        except CredentialError as exc:
            raise GiteaNotConfiguredError() from exc

    def _env(self, token: str | None) -> dict[str, str]:
        env: dict[str, str] = {}
        for key, value in os.environ.items():
            upper = key.upper()
            if upper in {
                "HTTP_PROXY",
                "HTTPS_PROXY",
                "ALL_PROXY",
                "NO_PROXY",
                "GIT_CURL_VERBOSE",
                "GIT_CONFIG_COUNT",
                "GIT_CONFIG_PARAMETERS",
                "GIT_DIR",
                "GIT_WORK_TREE",
                "GIT_INDEX_FILE",
                "GIT_OBJECT_DIRECTORY",
                "GIT_ALTERNATE_OBJECT_DIRECTORIES",
                "GIT_NAMESPACE",
                "GIT_ASKPASS",
                "SSH_ASKPASS",
                "GIT_CONFIG_GLOBAL",
                "GIT_CONFIG_SYSTEM",
                "GIT_CONFIG_NOSYSTEM",
                "GIT_TERMINAL_PROMPT",
                "GCM_INTERACTIVE",
                "GIT_PAGER",
                "PAGER",
            }:
                continue
            if upper.startswith("GIT_TRACE") or upper in {
                "GIT_CONFIG_KEY_0",
                "GIT_CONFIG_VALUE_0",
            }:
                continue
            env[key] = value

        env["GIT_TERMINAL_PROMPT"] = "0"
        env["GCM_INTERACTIVE"] = "never"
        env["GIT_CONFIG_NOSYSTEM"] = "1"
        env["GIT_CONFIG_GLOBAL"] = str(self._empty_config)
        env["GIT_PAGER"] = "cat"
        env["PAGER"] = "cat"
        if token is not None:
            env["GIT_CONFIG_COUNT"] = "1"
            env["GIT_CONFIG_KEY_0"] = "http.extraHeader"
            env["GIT_CONFIG_VALUE_0"] = f"Authorization: token {token}"
        return env

    def _sanitize(self, text: str, token: str | None) -> str:
        if token:
            return text.replace(token, "***")
        return text

    def _run(
        self,
        args: list[str],
        *,
        cwd: Path,
        token: str | None = None,
        timeout: float = 20.0,
    ) -> _GitOutput:
        argv = [
            self.git,
            "-c",
            f"core.hooksPath={self._no_hooks.as_posix()}",
            "-c",
            "core.quotepath=false",
            "-c",
            "credential.helper=",
            "-c",
            "http.followRedirects=false",
            "-c",
            "http.proxy=",
            *args,
        ]
        try:
            completed = self.runner(argv, cwd, self._env(token), timeout)
        except FileNotFoundError as exc:
            raise GitWorkspaceError(
                "找不到 git 可执行文件。请先安装 Git，并确保它在本机 PATH 中。",
                http_status=500,
                error_type="git_unavailable",
            ) from exc
        except subprocess.TimeoutExpired as exc:
            raise GitWorkspaceError(
                f"Git 命令超过 {int(timeout)} 秒未完成，已终止。",
                http_status=504,
                error_type="git_timeout",
            ) from exc
        except OSError as exc:
            raise GitWorkspaceError(
                f"无法启动 Git 命令：{exc}",
                http_status=500,
                error_type="git_start_failed",
            ) from exc
        return _GitOutput(
            returncode=completed.returncode,
            stdout=self._sanitize(completed.stdout or "", token),
            stderr=self._sanitize(completed.stderr or "", token),
        )

    def _failure(self, output: _GitOutput) -> GiteaError:
        text = (output.stderr or output.stdout).strip()
        lower = text.lower()
        if any(
            marker in lower
            for marker in (
                "authentication failed",
                "could not read username",
                "terminal prompts disabled",
                "401 unauthorized",
                "403 forbidden",
                "invalid username or password",
            )
        ):
            return GitWorkspaceError(
                "Git 认证失败：令牌无效、已过期或没有仓库读取权限。",
                http_status=502,
                error_type="gitea_git_auth",
            )
        if any(
            marker in lower
            for marker in (
                "connection refused",
                "failed to connect",
                "could not resolve host",
                "connection reset",
                "timed out",
                "unable to access",
            )
        ):
            return GiteaUnreachableError()
        if "repository not found" in lower:
            return GiteaNotFoundError()
        detail, _ = _tail(text, 800)
        if not detail:
            detail = f"退出码 {output.returncode}"
        return GitWorkspaceError(
            f"Git 命令失败：{detail}",
            http_status=502,
            error_type="git_command_failed",
        )

    def _checked(
        self,
        args: list[str],
        *,
        cwd: Path,
        token: str | None = None,
        timeout: float = 20.0,
    ) -> str:
        output = self._run(args, cwd=cwd, token=token, timeout=timeout)
        if output.returncode != 0:
            raise self._failure(output)
        return output.stdout

    def _optional(self, args: list[str], *, cwd: Path, timeout: float = 5.0) -> str:
        output = self._run(args, cwd=cwd, timeout=timeout)
        return output.stdout if output.returncode == 0 else ""

    def _project(self, project_id: str) -> Project:
        project = self.projects.get(project_id)
        if project is None:
            raise GitWorkspaceNotFoundError()
        return project

    def _remote_info(self, root: Path) -> tuple[RemoteRef | None, str]:
        raw = self._optional(
            ["config", "--get-all", "remote.origin.url"],
            cwd=root,
            timeout=5,
        )
        values = [line.strip() for line in raw.splitlines() if line.strip()]
        if not values:
            return None, ""
        if len(values) > 1:
            return None, "origin 配置了多个 URL；请只保留实验室 Gitea 地址。"
        try:
            parts = urlsplit(values[0])
            port = parts.port
        except ValueError:
            return None, "origin URL 无法解析；请检查仓库远端配置。"
        if (
            parts.scheme != "http"
            or (parts.hostname or "").lower() != _GITEA_HOST
            or port != _GITEA_PORT
        ):
            return None, ""
        if parts.username is not None or parts.password is not None:
            return None, "origin URL 含内嵌凭据；请先移除后再使用 Harness。"

        path = unquote(parts.path).strip("/")
        if path.endswith(".git"):
            path = path[:-4]
        segments = [item for item in path.split("/") if item]
        if len(segments) != 2:
            return None, "origin URL 不是可识别的 Gitea 仓库地址。"
        try:
            owner = _validate_segment(segments[0], "owner")
            repo = _validate_segment(segments[1], "repo")
        except GitWorkspaceError:
            return None, "origin URL 的 owner/repo 不合法。"
        return RemoteRef(owner=owner, repo=repo), ""

    def _workspace_ref(self, project: Project) -> RemoteRef:
        root = Path(project.root)
        if not (root / ".git").exists():
            raise GitWorkspaceNotFoundError(
                f"项目「{project.name}」不是 Git 工作区。"
            )
        ref, warning = self._remote_info(root)
        if warning:
            raise GitWorkspaceError(
                warning,
                http_status=409,
                error_type="git_remote_unsafe",
            )
        if ref is None:
            raise GitWorkspaceNotFoundError(
                f"项目「{project.name}」的 origin 不是实验室 Gitea 仓库。"
            )
        return ref

    def _read_state(self, root: Path) -> _RepoState:
        text = self._checked(
            [
                "status",
                "--porcelain=v2",
                "--branch",
                "--untracked-files=normal",
            ],
            cwd=root,
            timeout=15,
        )
        branch = ""
        upstream = ""
        ahead = 0
        behind = 0
        changes: list[GitChange] = []
        change_count = 0
        for line in text.splitlines():
            if line.startswith("# branch.head "):
                branch = line[len("# branch.head ") :].strip()
                continue
            if line.startswith("# branch.upstream "):
                upstream = line[len("# branch.upstream ") :].strip()
                continue
            if line.startswith("# branch.ab "):
                fields = line[len("# branch.ab ") :].split()
                if len(fields) == 2:
                    try:
                        ahead = int(fields[0].lstrip("+"))
                        behind = int(fields[1].lstrip("-"))
                    except ValueError:
                        ahead = 0
                        behind = 0
                continue
            if not line or line.startswith("#"):
                continue
            change_count += 1
            if len(changes) >= _MAX_CHANGES:
                continue
            changes.append(self._parse_change(line))
        return _RepoState(
            branch=branch,
            upstream=upstream,
            ahead=ahead,
            behind=behind,
            changes=changes,
            change_count=change_count,
        )

    def _parse_change(self, line: str) -> GitChange:
        record = line[0]
        if record == "1":
            fields = line.split(" ", 8)
            if len(fields) == 9:
                return GitChange(code=fields[1], path=fields[8], kind="tracked")
        elif record == "2":
            fields = line.split(" ", 9)
            if len(fields) == 10:
                path = fields[9].split("\t", 1)[0]
                return GitChange(code=fields[1], path=path, kind="renamed")
        elif record == "u":
            fields = line.split(" ", 10)
            if len(fields) == 11:
                return GitChange(code=fields[1], path=fields[10], kind="unmerged")
        elif record == "?":
            return GitChange(code="??", path=line[2:], kind="untracked")
        elif record == "!":
            return GitChange(code="!!", path=line[2:], kind="ignored")
        known = record in _CHANGE_CODES
        return GitChange(
            code=line[:2] if known else record,
            path=line,
            kind="unknown" if not known else "other",
        )

    def _last_commit(self, root: Path) -> tuple[str, str, str, str]:
        text = self._optional(
            ["log", "-1", "--format=%h%x00%s%x00%an%x00%cI"],
            cwd=root,
            timeout=10,
        )
        fields = text.rstrip("\n").split("\x00")
        if len(fields) != 4:
            return "", "", "", ""
        return fields[0], fields[1], fields[2], fields[3]

    def _summary(
        self,
        project: Project,
        ref: RemoteRef,
        state: _RepoState,
    ) -> GitWorkspaceSummary:
        sha, subject, author, committed_at = self._last_commit(Path(project.root))
        return GitWorkspaceSummary(
            project_id=project.id,
            project_name=project.name,
            root=project.root,
            owner=ref.owner,
            repo=ref.repo,
            full_name=ref.full_name,
            remote_url=ref.url,
            branch=state.branch,
            upstream=state.upstream,
            ahead=state.ahead,
            behind=state.behind,
            dirty=state.change_count > 0,
            change_count=state.change_count,
            last_commit=sha,
            last_commit_subject=subject,
            last_commit_author=author,
            last_commit_at=committed_at,
        )

    def _diffstat(self, root: Path) -> tuple[str, bool]:
        parts: list[str] = []
        for args in (
            ["diff", "--stat"],
            ["diff", "--cached", "--stat"],
        ):
            text = self._checked(args, cwd=root, timeout=15)
            if text.strip():
                parts.append(text.rstrip())
        return _trim("\n".join(parts).strip(), _MAX_DIFFSTAT)

    def _status(self, project: Project, ref: RemoteRef) -> GitWorkspaceStatus:
        root = Path(project.root)
        state = self._read_state(root)
        summary = self._summary(project, ref, state)
        diffstat, diffstat_truncated = self._diffstat(root)
        return GitWorkspaceStatus(
            **summary.model_dump(),
            changes=state.changes,
            changes_truncated=state.change_count > len(state.changes),
            diffstat=diffstat,
            diffstat_truncated=diffstat_truncated,
        )

    def list_workspaces(self) -> GitWorkspaceList:
        try:
            projects = self.projects.list()
        except ProjectRegistryError as exc:
            raise GitWorkspaceError(
                exc.message,
                http_status=500,
                error_type="project_registry_error",
            ) from exc

        workspaces: list[GitWorkspaceSummary] = []
        warnings: list[str] = []
        for project in projects:
            root = Path(project.root)
            if not (root / ".git").exists():
                continue
            try:
                ref, warning = self._remote_info(root)
                if warning:
                    warnings.append(f"{project.name}: {warning}")
                    continue
                if ref is None:
                    continue
                state = self._read_state(root)
                workspaces.append(self._summary(project, ref, state))
            except GiteaError as exc:
                warnings.append(f"{project.name}: {exc.message}")
        return GitWorkspaceList(workspaces=workspaces, warnings=warnings)

    def clone(
        self,
        owner: str,
        repo: str,
        data: GitWorkspaceCloneInput,
    ) -> GitWorkspaceCloneResult:
        owner = _validate_segment(owner, "owner")
        repo = _validate_segment(repo, "repo")
        ref = RemoteRef(owner=owner, repo=repo)
        name = data.project_name.strip()
        if (
            not name
            or len(name) > 200
            or any(ord(char) < 32 or ord(char) == 127 for char in name)
        ):
            raise GitWorkspaceError(
                "项目名必须在 1 到 200 个字符之间，且不能包含控制字符。",
                http_status=400,
                error_type="git_invalid_project_name",
            )

        raw_destination = data.destination.strip()
        if "\x00" in raw_destination:
            raise GitWorkspaceError(
                "目标路径不能包含 NUL。",
                http_status=400,
                error_type="git_invalid_destination",
            )
        destination = Path(raw_destination).expanduser()
        if not destination.is_absolute():
            raise GitWorkspaceError(
                "克隆目标必须是绝对路径。",
                http_status=400,
                error_type="git_invalid_destination",
            )
        try:
            destination = destination.resolve(strict=False)
        except OSError as exc:
            raise GitWorkspaceError(
                f"目标路径无法解析：{exc}",
                http_status=400,
                error_type="git_invalid_destination",
            ) from exc
        if destination == Path(destination.anchor):
            raise GitWorkspaceError(
                "克隆目标不能是文件系统根。",
                http_status=400,
                error_type="git_invalid_destination",
            )
        parent = destination.parent
        if not parent.is_dir():
            raise GitWorkspaceError(
                f"目标父目录不存在：{parent}",
                http_status=400,
                error_type="git_invalid_destination",
            )
        if destination.exists():
            raise GitWorkspaceError(
                f"目标路径已存在，拒绝覆盖：{destination}",
                http_status=409,
                error_type="git_destination_exists",
            )

        try:
            existing_projects = self.projects.list()
        except ProjectRegistryError as exc:
            raise GitWorkspaceError(
                exc.message,
                http_status=500,
                error_type="project_registry_error",
            ) from exc
        destination_key = os.path.normcase(str(destination))
        for project in existing_projects:
            if project.name.casefold() == name.casefold():
                raise GitWorkspaceError(
                    f"项目名已存在：{name}",
                    http_status=409,
                    error_type="project_name_exists",
                )
            if os.path.normcase(project.root) == destination_key:
                raise GitWorkspaceError(
                    f"目标路径已登记为项目：{destination}",
                    http_status=409,
                    error_type="project_root_exists",
                )

        token = self._read_token()
        with self._network_lock:
            output = self._run(
                ["clone", "--origin", "origin", "--", ref.url, str(destination)],
                cwd=parent,
                token=token,
                timeout=300.0,
            )
            if output.returncode != 0:
                failure = self._failure(output)
                suffix = ""
                if destination.exists():
                    suffix = " 目标目录可能留下了未完成内容；Harness 不会自动删除。"
                raise GitWorkspaceError(
                    failure.message + suffix,
                    http_status=failure.http_status,
                    error_type=failure.error_type,
                ) from failure

            tools: list[ActionTool] = (
                ["run_command"] if data.allow_run_command else []
            )
            try:
                project = self.projects.create(
                    ProjectCreate(
                        name=name,
                        root=str(destination),
                        allowed_tools=tools,
                    )
                )
            except ProjectRegistryError as exc:
                raise GitWorkspaceError(
                    "克隆已完成，但项目登记失败："
                    f"{exc.message}。请到「项目」面板手动登记 {destination}。",
                    http_status=exc.http_status,
                    error_type="project_registry_error",
                ) from exc

            state = self._read_state(destination)
            summary = self._summary(project, ref, state)

        text = "\n".join(
            item.strip() for item in (output.stdout, output.stderr) if item.strip()
        )
        trimmed, truncated = _tail(text, _MAX_OUTPUT)
        return GitWorkspaceCloneResult(
            project=project,
            workspace=summary,
            output=trimmed,
            output_truncated=truncated,
        )

    def get_status(self, project_id: str) -> GitWorkspaceStatus:
        project = self._project(project_id)
        ref = self._workspace_ref(project)
        return self._status(project, ref)

    def get_diff(self, project_id: str) -> GitWorkspaceDiff:
        project = self._project(project_id)
        ref = self._workspace_ref(project)
        root = Path(project.root)
        parts: list[str] = []
        for args in (
            [
                "diff",
                "--no-color",
                "--no-ext-diff",
                "--src-prefix=a/",
                "--dst-prefix=b/",
            ],
            [
                "diff",
                "--cached",
                "--no-color",
                "--no-ext-diff",
                "--src-prefix=a/",
                "--dst-prefix=b/",
            ],
        ):
            text = self._checked(args, cwd=root, timeout=20)
            if text.strip():
                parts.append(text.rstrip())
        diff, truncated = _trim("\n".join(parts), _MAX_DIFF)
        return GitWorkspaceDiff(
            project_id=project.id,
            full_name=ref.full_name,
            diff=diff,
            truncated=truncated,
        )

    def _guard_network_config(self, root: Path) -> None:
        output = self._run(
            ["config", "--local", "--list"],
            cwd=root,
            timeout=5,
        )
        if output.returncode != 0:
            raise self._failure(output)
        for line in output.stdout.splitlines():
            key = line.split("=", 1)[0].strip().lower()
            if (
                key.startswith("include.")
                or key.startswith("includeif.")
                or key.startswith("url.")
                or key == "http.proxy"
                or key == "http.followredirects"
                or (
                    key.endswith(".proxy")
                    and (key.startswith("http.") or key.startswith("remote."))
                )
            ):
                raise GitWorkspaceError(
                    "本地 Git 配置包含 URL 重写、include 或代理设置。"
                    "为避免令牌被改道，Harness 拒绝执行网络操作；"
                    "请先检查并移除这些配置。",
                    http_status=409,
                    error_type="git_unsafe_config",
                )

    def _network_context(self, project_id: str) -> tuple[Project, RemoteRef, Path]:
        project = self._project(project_id)
        root = Path(project.root)
        ref = self._workspace_ref(project)
        self._guard_network_config(root)
        return project, ref, root

    def fetch(self, project_id: str) -> GitWorkspaceOperation:
        _, ref, root = self._network_context(project_id)
        token = self._read_token()
        with self._network_lock:
            output = self._run(
                [
                    "fetch",
                    "--prune",
                    ref.url,
                    "+refs/heads/*:refs/remotes/origin/*",
                ],
                cwd=root,
                token=token,
                timeout=120.0,
            )
            if output.returncode != 0:
                raise self._failure(output)
            status = self.get_status(project_id)

        text = "\n".join(
            item.strip() for item in (output.stdout, output.stderr) if item.strip()
        )
        trimmed, truncated = _tail(text, _MAX_OUTPUT)
        return GitWorkspaceOperation(
            message=f"已从 {ref.full_name} 执行 fetch。",
            output=trimmed,
            output_truncated=truncated,
            workspace=status,
        )

    def pull(self, project_id: str) -> GitWorkspaceOperation:
        project, ref, root = self._network_context(project_id)
        state = self._read_state(root)
        if state.change_count:
            raise GitWorkspaceError(
                "工作区有未提交变更，拒绝 pull；Harness 不会自动 stash、reset "
                "或丢弃本地改动。请先自行提交或处理。",
                http_status=409,
                error_type="git_dirty_worktree",
            )
        if not state.branch or state.branch in {"(detached)", "(initial)"}:
            raise GitWorkspaceError(
                "当前处于 detached HEAD，拒绝 pull。请先自行切换到分支。",
                http_status=409,
                error_type="git_detached_head",
            )

        token = self._read_token()
        outputs: list[str] = []
        with self._network_lock:
            fetched = self._run(
                [
                    "fetch",
                    "--prune",
                    ref.url,
                    "+refs/heads/*:refs/remotes/origin/*",
                ],
                cwd=root,
                token=token,
                timeout=120.0,
            )
            if fetched.returncode != 0:
                raise self._failure(fetched)
            if fetched.stdout.strip() or fetched.stderr.strip():
                outputs.append(fetched.stdout.strip())
                outputs.append(fetched.stderr.strip())

            remote_ref = f"refs/remotes/origin/{state.branch}"
            merged = self._run(
                ["merge", "--ff-only", remote_ref],
                cwd=root,
                timeout=60.0,
            )
            if merged.returncode != 0:
                text = (merged.stderr or merged.stdout).lower()
                if "not possible to fast-forward" in text or "diverg" in text:
                    raise GitWorkspaceError(
                        f"无法快进到 origin/{state.branch}：本地分支与远端已分叉。"
                        "Harness 不会 rebase、reset 或覆盖本地提交。",
                        http_status=409,
                        error_type="git_not_fast_forward",
                    )
                raise self._failure(merged)
            if merged.stdout.strip() or merged.stderr.strip():
                outputs.append(merged.stdout.strip())
                outputs.append(merged.stderr.strip())
            status = self.get_status(project_id)

        trimmed, truncated = _tail(
            "\n".join(item for item in outputs if item),
            _MAX_OUTPUT,
        )
        return GitWorkspaceOperation(
            message=f"已快进合并 origin/{state.branch}。",
            output=trimmed,
            output_truncated=truncated,
            workspace=status,
        )
