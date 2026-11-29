from __future__ import annotations

import contextlib
import json
from collections.abc import Callable, Iterator
from pathlib import Path

import httpx
import pytest
from fastapi.testclient import TestClient

from harness.app import create_app
from harness.config import Settings
from harness.llm import ModelAdapter
from tests.conftest import TEST_BASE_URL, TEST_TOKEN

KEY = "synthetic-deepseek-key-0003"
PROJECT = "University studies/机器学习/实验作业2"
PROMPT = "SYNTHETIC_PROMPT_TEXT"
REPLY = "SYNTHETIC_REPLY_TEXT"

POLICY = f'''
[projects."{PROJECT}"]
mode = "cloud_allowed"
allowed_models = ["deepseek-chat"]
allowed_data = ["prompt", "metadata"]
authorized_by = "owner"
authorized_at = "2026-11-29"
notes = "T-003 synthetic policy"
'''


class MemoryBackend:
    """In-memory OS credential backend for adapter tests."""

    def __init__(self) -> None:
        self.values: dict[str, str] = {}
        self.gets: list[str] = []

    def get(self, credential_id: str) -> str | None:
        self.gets.append(credential_id)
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
        model_transport=httpx.MockTransport(handler),
    )
    with TestClient(app, base_url=TEST_BASE_URL) as client:
        client.headers.update({"Authorization": f"Bearer {TEST_TOKEN}"})
        yield client


def read_audit(path: Path) -> list[dict[str, object]]:
    if not path.exists():
        return []
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]


def prepare_run(client: TestClient, project: str | None = PROJECT) -> str:
    response = client.post(
        "/api/runs",
        json={"title": "T-003 模型调用", "project": project, "model": "deepseek-chat"},
    )
    assert response.status_code == 201
    return str(response.json()["id"])


def save_key(client: TestClient) -> None:
    response = client.put(
        "/api/credentials/deepseek/default",
        json={"key": KEY},
    )
    assert response.status_code == 200


def chat_body() -> dict[str, object]:
    return {
        "provider": "deepseek",
        "profile": "default",
        "model": "deepseek-chat",
        "prompt": PROMPT,
        "data_classes": ["metadata"],
        "temperature": 0.0,
        "max_tokens": 16,
    }


def test_chat_allowed_records_metadata_without_content(
    settings: Settings,
) -> None:
    settings.policies_path.write_text(POLICY, encoding="utf-8")
    backend = MemoryBackend()
    captured: dict[str, object] = {}

    def handler(request: httpx.Request) -> httpx.Response:
        captured["method"] = request.method
        captured["path"] = request.url.path
        captured["authorization"] = request.headers.get("authorization")
        captured["body"] = json.loads(request.content)
        return httpx.Response(
            200,
            json={
                "id": "chatcmpl-t003",
                "model": "deepseek-chat",
                "choices": [
                    {
                        "message": {"role": "assistant", "content": REPLY},
                        "finish_reason": "stop",
                    }
                ],
                "usage": {
                    "prompt_tokens": 11,
                    "completion_tokens": 4,
                    "total_tokens": 15,
                },
            },
        )

    with client_for(settings, backend, handler) as client:
        save_key(client)
        run_id = prepare_run(client)
        response = client.post(f"/api/runs/{run_id}/model/chat", json=chat_body())

        assert response.status_code == 200
        body = response.json()
        assert body["content"] == REPLY
        assert body["response_model"] == "deepseek-chat"
        assert body["request_id"] == "chatcmpl-t003"
        assert body["usage"] == {
            "prompt_tokens": 11,
            "completion_tokens": 4,
            "total_tokens": 15,
        }
        assert body["data_classes"] == ["metadata", "prompt"]
        assert body["policy_fingerprint"]
        assert KEY not in response.text

        assert captured["method"] == "POST"
        assert captured["path"] == "/chat/completions"
        assert captured["authorization"] == f"Bearer {KEY}"
        sent = captured["body"]
        assert isinstance(sent, dict)
        assert sent["model"] == "deepseek-chat"
        assert sent["messages"] == [{"role": "user", "content": PROMPT}]
        assert sent["temperature"] == 0.0
        assert sent["max_tokens"] == 16
        assert sent["stream"] is False

        events = client.get(f"/api/runs/{run_id}/events").json()
        types = [event["type"] for event in events]
        assert types == ["run.created", "model.requested", "model.responded"]
        serialized = json.dumps(events, ensure_ascii=False)
        assert KEY not in serialized
        assert PROMPT not in serialized
        assert REPLY not in serialized
        requested = next(event for event in events if event["type"] == "model.requested")
        assert requested["payload"]["prompt_chars"] == len(PROMPT)
        assert requested["payload"]["data_classes"] == ["metadata", "prompt"]
        responded = next(event for event in events if event["type"] == "model.responded")
        assert responded["payload"]["usage"]["total_tokens"] == 15
        assert responded["payload"]["response_chars"] == len(REPLY)

    audit = read_audit(settings.audit_path)
    assert audit[-1]["action"] == "egress.allowed"
    assert audit[-1]["data_classes"] == ["metadata", "prompt"]
    assert KEY not in json.dumps(audit, ensure_ascii=False)


def test_prompt_is_checked_even_when_caller_omits_it(
    settings: Settings,
) -> None:
    limited = POLICY.replace(
        'allowed_data = ["prompt", "metadata"]',
        'allowed_data = ["metadata"]',
    )
    settings.policies_path.write_text(limited, encoding="utf-8")
    backend = MemoryBackend()

    def handler(_: httpx.Request) -> httpx.Response:
        raise AssertionError("network must not be reached when the gate denies")

    with client_for(settings, backend, handler) as client:
        save_key(client)
        backend.gets.clear()
        run_id = prepare_run(client)
        response = client.post(f"/api/runs/{run_id}/model/chat", json=chat_body())

        assert response.status_code == 403
        body = response.json()
        assert body["allowed"] is False
        assert "data_class_not_allowed" in body["reasons"]
        assert "prompt" in body["detail"]
        assert backend.gets == []
        events = client.get(f"/api/runs/{run_id}/events").json()
        assert [event["type"] for event in events] == ["run.created"]

    audit = read_audit(settings.audit_path)
    assert audit[-1]["action"] == "egress.blocked"
    assert KEY not in json.dumps(audit, ensure_ascii=False)


def test_missing_credential_is_recorded_and_sends_nothing(
    settings: Settings,
) -> None:
    settings.policies_path.write_text(POLICY, encoding="utf-8")

    def handler(_: httpx.Request) -> httpx.Response:
        raise AssertionError("network must not be reached without a credential")

    backend = MemoryBackend()
    with client_for(settings, backend, handler) as client:
        run_id = prepare_run(client)
        response = client.post(f"/api/runs/{run_id}/model/chat", json=chat_body())

        assert response.status_code == 404
        assert "凭证" in response.json()["detail"]
        events = client.get(f"/api/runs/{run_id}/events").json()
        assert [event["type"] for event in events] == [
            "run.created",
            "model.requested",
            "model.failed",
        ]
        failed = events[-1]["payload"]
        assert failed["stage"] == "credential"
        assert failed["error_type"] == "CredentialNotFoundError"
        assert KEY not in json.dumps(events, ensure_ascii=False)


def test_upstream_error_is_recorded_without_key(
    settings: Settings,
) -> None:
    settings.policies_path.write_text(POLICY, encoding="utf-8")
    backend = MemoryBackend()

    def handler(_: httpx.Request) -> httpx.Response:
        return httpx.Response(
            401,
            json={
                "error": {
                    "type": "authentication_error",
                    "message": "Invalid credentials",
                }
            },
        )

    with client_for(settings, backend, handler) as client:
        save_key(client)
        run_id = prepare_run(client)
        response = client.post(f"/api/runs/{run_id}/model/chat", json=chat_body())

        assert response.status_code == 502
        assert "HTTP 401" in response.json()["detail"]
        assert "Invalid credentials" in response.json()["detail"]
        assert KEY not in response.text

        events = client.get(f"/api/runs/{run_id}/events").json()
        failed = events[-1]
        assert failed["type"] == "model.failed"
        assert failed["payload"]["stage"] == "request"
        assert failed["payload"]["status_code"] == 401
        assert failed["payload"]["error_type"] == "authentication_error"
        assert KEY not in json.dumps(events, ensure_ascii=False)


def test_timeout_is_recorded_as_a_failure(settings: Settings) -> None:
    settings.policies_path.write_text(POLICY, encoding="utf-8")
    backend = MemoryBackend()

    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.TimeoutException("synthetic timeout", request=request)

    with client_for(settings, backend, handler) as client:
        save_key(client)
        run_id = prepare_run(client)
        response = client.post(f"/api/runs/{run_id}/model/chat", json=chat_body())

        assert response.status_code == 504
        events = client.get(f"/api/runs/{run_id}/events").json()
        failed = events[-1]
        assert failed["type"] == "model.failed"
        assert failed["payload"]["stage"] == "request"
        assert failed["payload"]["error_type"] == "timeout"
        assert KEY not in json.dumps(events, ensure_ascii=False)


def test_probe_lists_models_and_is_audited(settings: Settings) -> None:
    backend = MemoryBackend()
    captured: dict[str, str | None] = {}

    def handler(request: httpx.Request) -> httpx.Response:
        captured["method"] = request.method
        captured["path"] = request.url.path
        captured["authorization"] = request.headers.get("authorization")
        return httpx.Response(
            200,
            json={
                "data": [
                    {"id": "deepseek-reasoner"},
                    {"id": "deepseek-chat"},
                ]
            },
        )

    with client_for(settings, backend, handler) as client:
        save_key(client)
        response = client.post(
            "/api/models/probe",
            json={"provider": "deepseek", "profile": "default"},
        )

        assert response.status_code == 200
        body = response.json()
        assert body["provider"] == "deepseek"
        assert body["base_url"] == "https://api.deepseek.com"
        assert body["models"] == ["deepseek-chat", "deepseek-reasoner"]
        assert body["latency_ms"] >= 0
        assert captured == {
            "method": "GET",
            "path": "/models",
            "authorization": f"Bearer {KEY}",
        }
        assert KEY not in response.text

    audit = read_audit(settings.audit_path)
    assert audit[-1]["action"] == "model.probe"
    assert audit[-1]["result"] == "ok"
    assert audit[-1]["model_count"] == 2
    assert KEY not in json.dumps(audit, ensure_ascii=False)


def test_probe_rejects_unknown_provider_and_missing_credential(
    settings: Settings,
) -> None:
    backend = MemoryBackend()

    def handler(_: httpx.Request) -> httpx.Response:
        raise AssertionError("network must not be reached")

    with client_for(settings, backend, handler) as client:
        unknown = client.post(
            "/api/models/probe",
            json={"provider": "anthropic", "profile": "default"},
        )
        assert unknown.status_code == 400
        assert "deepseek" in unknown.json()["detail"]
        assert backend.gets == []

        missing = client.post(
            "/api/models/probe",
            json={"provider": "deepseek", "profile": "default"},
        )
        assert missing.status_code == 404
        assert "凭证" in missing.json()["detail"]

    audit = read_audit(settings.audit_path)
    assert [entry["action"] for entry in audit] == ["model.probe"]
    assert audit[0]["result"] == "error"
    assert audit[0]["error_type"] == "CredentialNotFoundError"


def test_model_api_requires_session_and_origin(settings: Settings) -> None:
    backend = MemoryBackend()

    def handler(_: httpx.Request) -> httpx.Response:
        raise AssertionError("network must not be reached")

    app = create_app(
        settings,
        credential_backend=backend,
        model_transport=httpx.MockTransport(handler),
    )
    with TestClient(app, base_url=TEST_BASE_URL) as anon:
        assert (
            anon.post(
                "/api/models/probe",
                json={"provider": "deepseek", "profile": "default"},
            ).status_code
            == 401
        )

    with client_for(settings, backend, handler) as client:
        run_id = prepare_run(client)
        rejected = client.post(
            f"/api/runs/{run_id}/model/chat",
            json=chat_body(),
            headers={"Origin": "http://evil.example"},
        )
        assert rejected.status_code == 403
        assert read_audit(settings.audit_path) == []

        too_long = client.post(
            f"/api/runs/{run_id}/model/chat",
            json={**chat_body(), "prompt": "x" * 20_001},
        )
        assert too_long.status_code == 422
        assert all("input" not in error for error in too_long.json()["detail"])


def test_chat_without_project_is_rejected_before_network(
    settings: Settings,
) -> None:
    settings.policies_path.write_text(POLICY, encoding="utf-8")
    backend = MemoryBackend()

    def handler(_: httpx.Request) -> httpx.Response:
        raise AssertionError("network must not be reached without a project")

    with client_for(settings, backend, handler) as client:
        save_key(client)
        run_id = prepare_run(client, project=None)
        response = client.post(f"/api/runs/{run_id}/model/chat", json=chat_body())

        assert response.status_code == 422
        assert "项目" in response.json()["detail"]
        assert backend.gets == []
        events = client.get(f"/api/runs/{run_id}/events").json()
        assert [event["type"] for event in events] == ["run.created"]

    assert [entry["action"] for entry in read_audit(settings.audit_path)] == [
        "credential.create"
    ]


def test_chat_unknown_run_returns_404(settings: Settings) -> None:
    backend = MemoryBackend()

    def handler(_: httpx.Request) -> httpx.Response:
        raise AssertionError("network must not be reached")

    with client_for(settings, backend, handler) as client:
        response = client.post(f"/api/runs/{'0' * 32}/model/chat", json=chat_body())
        assert response.status_code == 404
        assert "任务不存在" in response.json()["detail"]


@pytest.mark.parametrize(
    "malformed",
    [
        {"data": [{"name": "missing-id"}]},
        {"data": []},
        {"models": ["deepseek-chat"]},
    ],
)
def test_probe_rejects_malformed_model_lists(
    settings: Settings,
    malformed: dict[str, object],
) -> None:
    settings.policies_path.write_text(POLICY, encoding="utf-8")
    backend = MemoryBackend()

    def handler(_: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json=malformed)

    with client_for(settings, backend, handler) as client:
        save_key(client)
        response = client.post(
            "/api/models/probe",
            json={"provider": "deepseek", "profile": "default"},
        )
        assert response.status_code == 502
        assert "模型列表" in response.json()["detail"]


def test_adapter_client_ignores_malformed_proxy_environment(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # httpx 0.29 rejects bracketed-IPv6 NO_PROXY entries such as "[::1]"
    # when trust_env is on; the adapter must keep direct egress predictable.
    monkeypatch.setenv("NO_PROXY", "localhost,127.0.0.1,[::1]")
    adapter = ModelAdapter()
    with adapter._client():
        pass
