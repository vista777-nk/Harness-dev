"""Gitea API access over a user-managed loopback tunnel.

The lab Gitea instance is reachable only through an SSH local port forward to
``127.0.0.1:13000``. Harness never creates, manages, or stores tunnel or SSH
credentials. A personal access token is read from the operating-system
credential store under ``harness:gitea:<profile>`` and is sent only in an
HTTP Authorization header. It is never placed in a URL, argv, response body,
event log, audit record, SQLite row, or frontend storage.

Read operations cover connection diagnostics and repository browsing. The
only remote write in this module is pull-request creation; branch, commit, and
push remain in :mod:`harness.gitea_workspace`, where the token is injected only
into a child-process environment. Pull-request merge, approval, and branch
deletion are intentionally absent.
"""

from __future__ import annotations

from typing import Any, cast
from urllib.parse import quote

import httpx
from pydantic import BaseModel, Field

from .config import utc_now
from .credentials import CredentialError, CredentialStore

GITEA_BASE_URL = "http://127.0.0.1:13000"
DEFAULT_PROVIDER = "gitea"
DEFAULT_PROFILE = "lab"

_MAX_LIST_ITEMS = 50
_MAX_COMMITS = 20
_MAX_BRANCHES = 50
_CONNECT_TIMEOUT = 3.0
_READ_TIMEOUT = 10.0


class GiteaError(RuntimeError):
    """A user-safe Gitea failure with an HTTP mapping for the local API."""

    def __init__(
        self,
        message: str,
        *,
        http_status: int = 502,
        error_type: str = "gitea_error",
    ) -> None:
        super().__init__(message)
        self.message = message
        self.http_status = http_status
        self.error_type = error_type


class GiteaNotConfiguredError(GiteaError):
    def __init__(self) -> None:
        super().__init__(
            "尚未保存 Gitea 访问令牌。请先在「凭证」面板保存 provider=gitea、"
            f"profile={DEFAULT_PROFILE} 的令牌。",
            http_status=400,
            error_type="gitea_not_configured",
        )


class GiteaUnreachableError(GiteaError):
    def __init__(self) -> None:
        super().__init__(
            f"无法连接 {GITEA_BASE_URL}。请先建立指向实验室 Gitea 13000 端口的 "
            "SSH 本地转发；Harness 不管理隧道的建立与凭证。",
            http_status=502,
            error_type="gitea_unreachable",
        )


class GiteaTimeoutError(GiteaError):
    def __init__(self) -> None:
        super().__init__(
            f"Gitea 请求超时：{_READ_TIMEOUT:g} 秒内未返回数据。隧道可以连接，但"
            "服务或仓库数据响应过慢；请稍后重试，并检查实验室 Gitea 的负载与仓库规模。",
            http_status=504,
            error_type="gitea_timeout",
        )


class GiteaAuthError(GiteaError):
    def __init__(self, status_code: int) -> None:
        super().__init__(
            f"Gitea 拒绝了访问令牌或权限不足（HTTP {status_code}）。"
            "请检查令牌是否有效、是否具备仓库读取权限。",
            http_status=502,
            error_type="gitea_auth",
        )


class GiteaNotFoundError(GiteaError):
    def __init__(self) -> None:
        super().__init__(
            "Gitea 中找不到该仓库，或令牌无权访问。",
            http_status=404,
            error_type="gitea_not_found",
        )


class GiteaPayloadError(GiteaError):
    def __init__(self, detail: str) -> None:
        super().__init__(
            f"Gitea 返回了无法识别的数据：{detail}",
            http_status=502,
            error_type="gitea_payload",
        )


class GiteaRequestRejectedError(GiteaError):
    def __init__(self, status_code: int, detail: str = "") -> None:
        suffix = f"：{detail}" if detail else ""
        super().__init__(
            f"Gitea 拒绝了请求（HTTP {status_code}）{suffix}",
            http_status=409 if status_code == 409 else 422,
            error_type="gitea_request_rejected",
        )


class GiteaUser(BaseModel):
    login: str
    full_name: str = ""


class GiteaStatus(BaseModel):
    configured: bool
    base_url: str = GITEA_BASE_URL
    provider: str = DEFAULT_PROVIDER
    profile: str = DEFAULT_PROFILE
    reachable: bool = False
    authenticated: bool = False
    version: str = ""
    user: GiteaUser | None = None
    detail: str = ""
    checked_at: str = Field(default_factory=utc_now)


class GiteaRepo(BaseModel):
    id: int
    owner: str
    name: str
    full_name: str
    private: bool = False
    description: str = ""
    default_branch: str = ""
    html_url: str = ""
    updated_at: str = ""


class GiteaRepoList(BaseModel):
    repos: list[GiteaRepo]
    truncated: bool = False


class GiteaBranch(BaseModel):
    name: str
    protected: bool = False
    commit_id: str = ""
    message: str = ""


class GiteaCommit(BaseModel):
    sha: str
    message: str = ""
    author: str = ""
    date: str = ""
    html_url: str = ""


class GiteaPullRequest(BaseModel):
    number: int
    title: str
    state: str = "open"
    user: str = ""
    head: str = ""
    base: str = ""
    updated_at: str = ""
    html_url: str = ""


class GiteaIssue(BaseModel):
    number: int
    title: str
    state: str = "open"
    user: str = ""
    updated_at: str = ""
    html_url: str = ""


class GiteaRepoDetail(BaseModel):
    repo: GiteaRepo
    branches: list[GiteaBranch]
    commits: list[GiteaCommit]
    pulls: list[GiteaPullRequest]
    issues: list[GiteaIssue]


def _required_str(data: dict[str, Any], key: str, context: str) -> str:
    value = data.get(key)
    if not isinstance(value, str):
        raise GiteaPayloadError(f"{context}.{key} 缺失或不是字符串")
    return value


def _optional_str(data: dict[str, Any], key: str) -> str:
    value = data.get(key)
    return value if isinstance(value, str) else ""


def _optional_bool(data: dict[str, Any], key: str) -> bool:
    return data.get(key) is True


def _optional_int(data: dict[str, Any], key: str) -> int:
    value = data.get(key)
    if isinstance(value, int) and not isinstance(value, bool):
        return value
    return 0


def _response_message(response: httpx.Response) -> str:
    try:
        payload = response.json()
    except ValueError:
        return ""
    if not isinstance(payload, dict):
        return ""
    message = payload.get("message")
    if not isinstance(message, str):
        return ""
    return message.strip()[:300]


def _dict(value: Any, context: str) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise GiteaPayloadError(f"{context} 不是对象")
    return cast(dict[str, Any], value)


def _list(value: Any, context: str) -> list[Any]:
    if not isinstance(value, list):
        raise GiteaPayloadError(f"{context} 不是数组")
    return value


class GiteaService:
    """Read-only API client with an injectable transport for tests."""

    def __init__(
        self,
        credentials: CredentialStore,
        *,
        provider: str = DEFAULT_PROVIDER,
        profile: str = DEFAULT_PROFILE,
        transport: httpx.BaseTransport | None = None,
    ) -> None:
        self.credentials = credentials
        self.provider = provider
        self.profile = profile
        self.transport = transport

    def _client(self) -> httpx.Client:
        return httpx.Client(
            base_url=GITEA_BASE_URL,
            timeout=httpx.Timeout(_READ_TIMEOUT, connect=_CONNECT_TIMEOUT),
            transport=self.transport,
            trust_env=False,
            follow_redirects=False,
        )

    def _read_token(self) -> str:
        try:
            return self.credentials.get_secret(self.provider, self.profile)
        except CredentialError as exc:
            raise GiteaNotConfiguredError() from exc

    def _request(
        self,
        path: str,
        *,
        token: str,
        method: str = "GET",
        params: dict[str, str | int] | None = None,
        json_body: dict[str, object] | None = None,
    ) -> Any:
        headers = {
            "Authorization": f"token {token}",
            "Accept": "application/json",
        }
        try:
            with self._client() as client:
                response = client.request(
                    method,
                    path,
                    params=params,
                    headers=headers,
                    json=json_body,
                )
        except httpx.ConnectError as exc:
            raise GiteaUnreachableError() from exc
        except httpx.ConnectTimeout as exc:
            raise GiteaUnreachableError() from exc
        except httpx.TimeoutException as exc:
            raise GiteaTimeoutError() from exc
        except httpx.HTTPError as exc:
            raise GiteaUnreachableError() from exc

        if response.status_code in {401, 403}:
            raise GiteaAuthError(response.status_code)
        if response.status_code == 404:
            raise GiteaNotFoundError()
        if response.status_code in {409, 422}:
            raise GiteaRequestRejectedError(
                response.status_code,
                _response_message(response),
            )
        if response.status_code >= 400:
            raise GiteaError(
                f"Gitea 返回 HTTP {response.status_code}；请检查服务状态与令牌权限。",
                error_type="gitea_http",
            )
        try:
            return response.json()
        except ValueError as exc:
            raise GiteaPayloadError("响应不是 JSON") from exc

    def status(self) -> GiteaStatus:
        """Diagnose credential, tunnel, and token without raising."""
        result = GiteaStatus(configured=False)
        try:
            token = self._read_token()
        except GiteaError as exc:
            result.detail = exc.message
            return result

        result.configured = True
        try:
            version_payload = _dict(
                self._request("/api/v1/version", token=token),
                "version",
            )
            result.version = _required_str(version_payload, "version", "version")
            result.reachable = True
        except GiteaUnreachableError as exc:
            result.detail = exc.message
            return result
        except GiteaAuthError as exc:
            result.reachable = True
            result.detail = exc.message
            return result
        except GiteaError as exc:
            result.reachable = True
            result.detail = exc.message
            return result

        try:
            user_payload = _dict(self._request("/api/v1/user", token=token), "user")
            login = _required_str(user_payload, "login", "user")
            result.user = GiteaUser(
                login=login,
                full_name=_optional_str(user_payload, "full_name"),
            )
            result.authenticated = True
        except GiteaAuthError as exc:
            result.detail = exc.message
        except GiteaError as exc:
            result.detail = exc.message
        return result

    def list_repos(self) -> GiteaRepoList:
        token = self._read_token()
        payload = _list(
            self._request(
                "/api/v1/user/repos",
                token=token,
                params={"limit": _MAX_LIST_ITEMS, "page": 1},
            ),
            "repos",
        )
        repos = [self._parse_repo(item, "repos[]") for item in payload]
        repos.sort(key=lambda item: item.updated_at, reverse=True)
        return GiteaRepoList(
            repos=repos[:_MAX_LIST_ITEMS],
            truncated=len(payload) >= _MAX_LIST_ITEMS,
        )

    def repo_info(self, owner: str, name: str) -> GiteaRepo:
        """Read only the repository metadata needed for branch safety checks."""
        owner = _validate_name(owner, "owner")
        name = _validate_name(name, "repo")
        token = self._read_token()
        base = f"/api/v1/repos/{_quote(owner)}/{_quote(name)}"
        return self._parse_repo(
            _dict(self._request(base, token=token), "repo"),
            "repo",
        )

    def list_branches(self, owner: str, name: str) -> list[GiteaBranch]:
        owner = _validate_name(owner, "owner")
        name = _validate_name(name, "repo")
        token = self._read_token()
        base = f"/api/v1/repos/{_quote(owner)}/{_quote(name)}/branches"
        payload = _list(
            self._request(
                base,
                token=token,
                params={"limit": _MAX_BRANCHES},
            ),
            "branches",
        )
        return [self._parse_branch(item, "branches[]") for item in payload]

    def get_branch(self, owner: str, name: str, branch: str) -> GiteaBranch:
        owner = _validate_name(owner, "owner")
        name = _validate_name(name, "repo")
        branch = _validate_branch_name(branch)
        token = self._read_token()
        path = (
            f"/api/v1/repos/{_quote(owner)}/{_quote(name)}"
            f"/branches/{_quote(branch)}"
        )
        return self._parse_branch(
            _dict(self._request(path, token=token), "branch"),
            "branch",
        )

    def create_pull_request(
        self,
        owner: str,
        name: str,
        *,
        title: str,
        body: str,
        head: str,
        base_branch: str,
    ) -> GiteaPullRequest:
        owner = _validate_name(owner, "owner")
        name = _validate_name(name, "repo")
        title = _validate_pull_title(title)
        body = _validate_pull_body(body)
        head = _validate_branch_name(head)
        base_branch = _validate_branch_name(base_branch)
        token = self._read_token()
        path = f"/api/v1/repos/{_quote(owner)}/{_quote(name)}/pulls"
        payload = self._request(
            path,
            token=token,
            method="POST",
            json_body={
                "title": title,
                "body": body,
                "head": head,
                "base": base_branch,
            },
        )
        return self._parse_pull(_dict(payload, "pull"), "pull")

    def get_repo(self, owner: str, name: str) -> GiteaRepoDetail:
        owner = _validate_name(owner, "owner")
        name = _validate_name(name, "repo")
        token = self._read_token()
        base = f"/api/v1/repos/{_quote(owner)}/{_quote(name)}"

        repo = self._parse_repo(
            _dict(self._request(base, token=token), "repo"),
            "repo",
        )

        branches_payload = _list(
            self._request(
                f"{base}/branches",
                token=token,
                params={"limit": _MAX_BRANCHES},
            ),
            "branches",
        )
        branches = [
            self._parse_branch(item, "branches[]") for item in branches_payload
        ]

        commit_params: dict[str, str | int] = {
            "limit": _MAX_COMMITS,
            "stat": "false",
            "verification": "false",
            "files": "false",
        }
        if repo.default_branch:
            commit_params["sha"] = repo.default_branch
        commits_payload = _list(
            self._request(f"{base}/commits", token=token, params=commit_params),
            "commits",
        )
        commits = [self._parse_commit(item, "commits[]") for item in commits_payload]

        pulls_payload = _list(
            self._request(
                f"{base}/pulls",
                token=token,
                params={"state": "open", "limit": _MAX_LIST_ITEMS},
            ),
            "pulls",
        )
        pulls = [self._parse_pull(item, "pulls[]") for item in pulls_payload]

        issues_payload = _list(
            self._request(
                f"{base}/issues",
                token=token,
                params={
                    "state": "open",
                    "type": "issues",
                    "limit": _MAX_LIST_ITEMS,
                },
            ),
            "issues",
        )
        issues = [self._parse_issue(item, "issues[]") for item in issues_payload]

        return GiteaRepoDetail(
            repo=repo,
            branches=branches,
            commits=commits,
            pulls=pulls,
            issues=issues,
        )

    def _parse_repo(self, value: Any, context: str) -> GiteaRepo:
        data = _dict(value, context)
        owner_data = _dict(data.get("owner"), f"{context}.owner")
        return GiteaRepo(
            id=_optional_int(data, "id"),
            owner=_required_str(owner_data, "login", f"{context}.owner"),
            name=_required_str(data, "name", context),
            full_name=_required_str(data, "full_name", context),
            private=_optional_bool(data, "private"),
            description=_optional_str(data, "description"),
            default_branch=_optional_str(data, "default_branch"),
            html_url=_optional_str(data, "html_url"),
            updated_at=_optional_str(data, "updated_at"),
        )

    def _parse_branch(self, value: Any, context: str) -> GiteaBranch:
        data = _dict(value, context)
        commit = _dict(data.get("commit"), f"{context}.commit")
        return GiteaBranch(
            name=_required_str(data, "name", context),
            protected=_optional_bool(data, "protected"),
            commit_id=_required_str(commit, "id", f"{context}.commit"),
            message=_optional_str(commit, "message"),
        )

    def _parse_commit(self, value: Any, context: str) -> GiteaCommit:
        data = _dict(value, context)
        commit = _dict(data.get("commit"), f"{context}.commit")
        author = _dict(commit.get("author"), f"{context}.commit.author")
        return GiteaCommit(
            sha=_required_str(data, "sha", context),
            message=_optional_str(commit, "message"),
            author=_optional_str(author, "name"),
            date=_optional_str(author, "date"),
            html_url=_optional_str(data, "html_url"),
        )

    def _parse_pull(self, value: Any, context: str) -> GiteaPullRequest:
        data = _dict(value, context)
        user = _dict(data.get("user"), f"{context}.user")
        head = _dict(data.get("head"), f"{context}.head")
        base = _dict(data.get("base"), f"{context}.base")
        return GiteaPullRequest(
            number=_optional_int(data, "number"),
            title=_required_str(data, "title", context),
            state=_optional_str(data, "state") or "open",
            user=_required_str(user, "login", f"{context}.user"),
            head=_optional_str(head, "ref"),
            base=_optional_str(base, "ref"),
            updated_at=_optional_str(data, "updated_at"),
            html_url=_optional_str(data, "html_url"),
        )

    def _parse_issue(self, value: Any, context: str) -> GiteaIssue:
        data = _dict(value, context)
        user = _dict(data.get("user"), f"{context}.user")
        return GiteaIssue(
            number=_optional_int(data, "number"),
            title=_required_str(data, "title", context),
            state=_optional_str(data, "state") or "open",
            user=_required_str(user, "login", f"{context}.user"),
            updated_at=_optional_str(data, "updated_at"),
            html_url=_optional_str(data, "html_url"),
        )


def _validate_branch_name(value: str) -> str:
    value = value.strip()
    if (
        not value
        or len(value) > 200
        or value.startswith("-")
        or value.endswith("/")
        or "\\" in value
        or any(ord(char) < 33 or ord(char) == 127 for char in value)
    ):
        raise GiteaError(
            "非法的 Git 分支名。",
            http_status=400,
            error_type="gitea_invalid_branch",
        )
    return value


def _validate_pull_title(value: str) -> str:
    value = value.strip()
    if not value or len(value) > 255 or any(ord(char) < 32 for char in value):
        raise GiteaError(
            "PR 标题必须在 1 到 255 个字符之间，且不能包含控制字符。",
            http_status=400,
            error_type="gitea_invalid_pull_title",
        )
    return value


def _validate_pull_body(value: str) -> str:
    value = value.strip()
    if len(value) > 10_000:
        raise GiteaError(
            "PR 描述最多 10000 个字符。",
            http_status=400,
            error_type="gitea_invalid_pull_body",
        )
    return value


def _validate_name(value: str, label: str) -> str:
    value = value.strip()
    if (
        not value
        or len(value) > 100
        or value in {".", ".."}
        or "/" in value
        or "\\" in value
        or any(ord(char) < 33 or ord(char) == 127 for char in value)
    ):
        raise GiteaError(
            f"非法的 Gitea {label}。",
            http_status=400,
            error_type="gitea_invalid_name",
        )
    return value


def _quote(value: str) -> str:
    return quote(value, safe="")
