from __future__ import annotations

import contextlib
from collections.abc import Callable, Iterator

import httpx
import pytest
from fastapi.testclient import TestClient

from harness.app import create_app
from harness.config import Settings
from harness.gitea import GiteaError, GiteaService
from tests.conftest import TEST_BASE_URL, TEST_TOKEN

TOKEN = "synthetic-gitea-token-0007"


class MemoryBackend:
    def __init__(self) -> None:
        self.values: dict[str, str] = {}

    def get(self, credential_id: str) -> str | None:
        return self.values.get(credential_id)

    def set(self, credential_id: str, secret: str) -> None:
        self.values[credential_id] = secret

    def delete(self, credential_id: str) -> bool:
        return self.values.pop(credential_id, None) is not None


Handler = Callable[[httpx.Request], httpx.Response]


@contextlib.contextmanager
def client_for(
    settings: Settings,
    backend: MemoryBackend,
    handler: Handler,
) -> Iterator[TestClient]:
    app = create_app(
        settings,
        credential_backend=backend,
        gitea_transport=httpx.MockTransport(handler),
    )
    with TestClient(app, base_url=TEST_BASE_URL) as client:
        client.headers.update({"Authorization": f"Bearer {TEST_TOKEN}"})
        yield client


def save_token(client: TestClient) -> None:
    client.app.state.credentials.save("gitea", "lab", TOKEN, "Lab Gitea")


def repo_payload(
    *,
    owner: str = "RZTL",
    name: str = "pilot-sandbox",
    private: bool = True,
) -> dict[str, object]:
    return {
        "id": 17,
        "owner": {"login": owner},
        "name": name,
        "full_name": f"{owner}/{name}",
        "private": private,
        "description": "integration sandbox",
        "default_branch": "main",
        "html_url": f"http://127.0.0.1:13000/{owner}/{name}",
        "updated_at": "2026-12-02T10:00:00+08:00",
    }


def handler_for(routes: dict[str, Callable[[httpx.Request], httpx.Response]]) -> Handler:
    def handler(request: httpx.Request) -> httpx.Response:
        assert request.headers["authorization"] == f"token {TOKEN}"
        route = routes.get(request.url.path)
        if route is None:
            return httpx.Response(404, json={"message": "missing"})
        return route(request)

    return handler


def test_status_requires_session(anon_client: TestClient) -> None:
    assert anon_client.get("/api/gitea/status").status_code == 401


def test_status_without_credential_never_calls_gitea(settings: Settings) -> None:
    backend = MemoryBackend()

    def must_not_be_called(_: httpx.Request) -> httpx.Response:
        raise AssertionError("Gitea must not be contacted without a credential")

    with client_for(settings, backend, must_not_be_called) as client:
        response = client.get("/api/gitea/status")

    assert response.status_code == 200
    body = response.json()
    assert body["configured"] is False
    assert body["authenticated"] is False
    assert body["reachable"] is False
    assert "provider=gitea" in body["detail"]
    assert "profile=lab" in body["detail"]
    assert TOKEN not in response.text


def test_status_reports_version_and_user(settings: Settings) -> None:
    backend = MemoryBackend()
    routes = {
        "/api/v1/version": lambda _: httpx.Response(200, json={"version": "28.4.0"}),
        "/api/v1/user": lambda _: httpx.Response(
            200,
            json={"login": "vista777-nk", "full_name": "Lab Researcher"},
        ),
    }
    with client_for(settings, backend, handler_for(routes)) as client:
        save_token(client)
        response = client.get("/api/gitea/status")

    assert response.status_code == 200
    body = response.json()
    assert body["configured"] is True
    assert body["reachable"] is True
    assert body["authenticated"] is True
    assert body["version"] == "28.4.0"
    assert body["base_url"] == "http://127.0.0.1:13000"
    assert body["user"] == {"login": "vista777-nk", "full_name": "Lab Researcher"}
    assert body["detail"] == ""
    assert TOKEN not in response.text


def test_status_reports_tunnel_failure_without_leaking_token(settings: Settings) -> None:
    backend = MemoryBackend()

    def unreachable(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("connection refused", request=request)

    with client_for(settings, backend, unreachable) as client:
        save_token(client)
        response = client.get("/api/gitea/status")

    assert response.status_code == 200
    body = response.json()
    assert body["configured"] is True
    assert body["reachable"] is False
    assert body["authenticated"] is False
    assert "127.0.0.1:13000" in body["detail"]
    assert "SSH" in body["detail"]
    assert TOKEN not in response.text


def test_status_reports_auth_failure(settings: Settings) -> None:
    backend = MemoryBackend()
    routes = {
        "/api/v1/version": lambda _: httpx.Response(
            403, json={"message": "Only signed in user is allowed to call APIs."}
        ),
    }
    with client_for(settings, backend, handler_for(routes)) as client:
        save_token(client)
        response = client.get("/api/gitea/status")

    assert response.status_code == 200
    body = response.json()
    assert body["reachable"] is True
    assert body["authenticated"] is False
    assert "HTTP 403" in body["detail"]
    assert TOKEN not in response.text


def test_repo_list_and_detail(settings: Settings) -> None:
    backend = MemoryBackend()
    detail = repo_payload()
    routes = {
        "/api/v1/user/repos": lambda _: httpx.Response(200, json=[detail]),
        "/api/v1/repos/RZTL/pilot-sandbox": lambda _: httpx.Response(200, json=detail),
        "/api/v1/repos/RZTL/pilot-sandbox/branches": lambda _: httpx.Response(
            200,
            json=[
                {
                    "name": "main",
                    "protected": True,
                    "commit": {"id": "a" * 40, "message": "protect main"},
                },
                {
                    "name": "feat/gitea",
                    "protected": False,
                    "commit": {"id": "b" * 40, "message": "read-only browser"},
                },
            ],
        ),
        "/api/v1/repos/RZTL/pilot-sandbox/commits": lambda _: httpx.Response(
            200,
            json=[
                {
                    "sha": "c" * 40,
                    "html_url": "http://127.0.0.1:13000/RZTL/pilot-sandbox/commit/c",
                    "commit": {
                        "message": "initial",
                        "author": {"name": "Chisato", "date": "2026-12-01T09:00:00Z"},
                    },
                }
            ],
        ),
        "/api/v1/repos/RZTL/pilot-sandbox/pulls": lambda _: httpx.Response(
            200,
            json=[
                {
                    "number": 3,
                    "title": "Add Gitea integration",
                    "state": "open",
                    "user": {"login": "vista777-nk"},
                    "head": {"ref": "feat/gitea"},
                    "base": {"ref": "main"},
                    "updated_at": "2026-12-02T09:00:00Z",
                }
            ],
        ),
        "/api/v1/repos/RZTL/pilot-sandbox/issues": lambda _: httpx.Response(
            200,
            json=[
                {
                    "number": 8,
                    "title": "Document token scopes",
                    "state": "open",
                    "user": {"login": "chisato"},
                    "updated_at": "2026-12-02T08:00:00Z",
                }
            ],
        ),
    }
    with client_for(settings, backend, handler_for(routes)) as client:
        save_token(client)

        listed = client.get("/api/gitea/repos")
        assert listed.status_code == 200
        body = listed.json()
        assert body["truncated"] is False
        assert body["repos"] == [
            {
                "id": 17,
                "owner": "RZTL",
                "name": "pilot-sandbox",
                "full_name": "RZTL/pilot-sandbox",
                "private": True,
                "description": "integration sandbox",
                "default_branch": "main",
                "html_url": "http://127.0.0.1:13000/RZTL/pilot-sandbox",
                "updated_at": "2026-12-02T10:00:00+08:00",
            }
        ]
        assert TOKEN not in listed.text

        response = client.get("/api/gitea/repos/RZTL/pilot-sandbox")
        assert response.status_code == 200
        detail_body = response.json()
        assert detail_body["repo"]["full_name"] == "RZTL/pilot-sandbox"
        assert detail_body["branches"][0]["name"] == "main"
        assert detail_body["branches"][0]["protected"] is True
        assert detail_body["branches"][1]["message"] == "read-only browser"
        assert detail_body["commits"][0]["author"] == "Chisato"
        assert detail_body["pulls"][0]["head"] == "feat/gitea"
        assert detail_body["issues"][0]["number"] == 8
        assert TOKEN not in response.text


def test_repo_detail_uses_default_branch_for_commits(settings: Settings) -> None:
    backend = MemoryBackend()
    seen: list[httpx.URL] = []
    detail = repo_payload()

    def repo(_: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json=detail)

    def commits(request: httpx.Request) -> httpx.Response:
        seen.append(request.url)
        return httpx.Response(200, json=[])

    routes = {
        "/api/v1/repos/RZTL/pilot-sandbox": repo,
        "/api/v1/repos/RZTL/pilot-sandbox/branches": lambda _: httpx.Response(200, json=[]),
        "/api/v1/repos/RZTL/pilot-sandbox/commits": commits,
        "/api/v1/repos/RZTL/pilot-sandbox/pulls": lambda _: httpx.Response(200, json=[]),
        "/api/v1/repos/RZTL/pilot-sandbox/issues": lambda _: httpx.Response(200, json=[]),
    }
    with client_for(settings, backend, handler_for(routes)) as client:
        save_token(client)
        response = client.get("/api/gitea/repos/RZTL/pilot-sandbox")

    assert response.status_code == 200
    assert seen[0].params["sha"] == "main"
    assert seen[0].params["stat"] == "false"
    assert seen[0].params["verification"] == "false"
    assert seen[0].params["files"] == "false"


def test_repo_detail_timeout_does_not_blame_the_tunnel(settings: Settings) -> None:
    backend = MemoryBackend()
    detail = repo_payload()

    def slow_commits(request: httpx.Request) -> httpx.Response:
        raise httpx.ReadTimeout("slow commits", request=request)

    routes = {
        "/api/v1/repos/RZTL/pilot-sandbox": lambda _: httpx.Response(200, json=detail),
        "/api/v1/repos/RZTL/pilot-sandbox/branches": lambda _: httpx.Response(200, json=[]),
        "/api/v1/repos/RZTL/pilot-sandbox/commits": slow_commits,
        "/api/v1/repos/RZTL/pilot-sandbox/pulls": lambda _: httpx.Response(200, json=[]),
        "/api/v1/repos/RZTL/pilot-sandbox/issues": lambda _: httpx.Response(200, json=[]),
    }
    with client_for(settings, backend, handler_for(routes)) as client:
        save_token(client)
        response = client.get("/api/gitea/repos/RZTL/pilot-sandbox")

    assert response.status_code == 504
    message = response.json()["detail"]
    assert "超时" in message
    assert "SSH" not in message
    assert TOKEN not in response.text


def test_invalid_owner_is_rejected_without_a_request(settings: Settings) -> None:
    backend = MemoryBackend()
    backend.values["harness:gitea:lab"] = TOKEN
    client = TestClient(
        create_app(
            settings,
            credential_backend=backend,
            gitea_transport=httpx.MockTransport(
                lambda request: (_ for _ in ()).throw(
                    AssertionError("must not call Gitea")
                )
            ),
        ),
        base_url=TEST_BASE_URL,
    )
    service = GiteaService(client.app.state.credentials)
    with pytest.raises(GiteaError) as caught:
        service.get_repo("../secret", "repo")
    assert caught.value.http_status == 400
    assert "owner" in caught.value.message


def test_malformed_repo_payload_is_an_explicit_error(settings: Settings) -> None:
    backend = MemoryBackend()
    broken = repo_payload()
    broken.pop("name")
    routes = {
        "/api/v1/user/repos": lambda _: httpx.Response(200, json=[broken]),
    }
    with client_for(settings, backend, handler_for(routes)) as client:
        save_token(client)
        response = client.get("/api/gitea/repos")

    assert response.status_code == 502
    assert "无法识别的数据" in response.json()["detail"]
    assert "repos[].name" in response.json()["detail"]
    assert TOKEN not in response.text


def test_missing_repo_returns_404(settings: Settings) -> None:
    backend = MemoryBackend()

    def missing(_: httpx.Request) -> httpx.Response:
        return httpx.Response(404, json={"message": "not found"})

    with client_for(settings, backend, missing) as client:
        save_token(client)
        response = client.get("/api/gitea/repos/RZTL/missing")

    assert response.status_code == 404
    assert "找不到该仓库" in response.json()["detail"]
