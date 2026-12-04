from __future__ import annotations

import contextlib
import json
import sys
import uuid
from collections.abc import Callable, Iterator
from pathlib import Path

import httpx
from fastapi.testclient import TestClient

from harness.app import create_app
from harness.config import Settings
from tests.conftest import TEST_BASE_URL, TEST_TOKEN

KEY = "synthetic-deepseek-key-d2"
PROJECT = "delegation-project"
PARENT_TITLE = "parent-run"
CHILD_PROMPT = "SYNTHETIC_DELEGATION_PROMPT"
CHILD_FINAL = "SYNTHETIC_DELEGATION_FINAL"


POLICY = f'''
[projects."{PROJECT}"]
mode = "cloud_allowed"
allowed_models = ["deepseek-chat"]
allowed_data = ["prompt", "metadata", "logs", "code", "artifacts"]
authorized_by = "owner"
authorized_at = "2026-11-29"
notes = "T-021 D2 synthetic policy"
'''


class MemoryBackend:
    def __init__(self) -> None:
        self.values: dict[str, str] = {}

    def get(self, credential_id: str) -> str | None:
        return self.values.get(credential_id)

    def set(self, credential_id: str, secret: str) -> None:
        self.values[credential_id] = secret

    def delete(self, credential_id: str) -> bool:
        return self.values.pop(credential_id, None) is not None


class SequenceHandler:
    def __init__(self, responses: list[dict[str, object]]) -> None:
        self.responses = list(responses)
        self.bodies: list[dict[str, object]] = []

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.bodies.append(json.loads(request.content))
        if not self.responses:
            raise AssertionError("unexpected extra model request")
        return httpx.Response(200, json=self.responses.pop(0))


@contextlib.contextmanager
def client_for(
    settings: Settings,
    backend: MemoryBackend,
    handler: Callable[[httpx.Request], httpx.Response],
) -> Iterator[TestClient]:
    app = create_app(
        settings,
        credential_backend=backend,
        model_transport=httpx.MockTransport(handler),
    )
    with TestClient(app, base_url=TEST_BASE_URL) as client:
        client.headers.update({"Authorization": f"Bearer {TEST_TOKEN}"})
        yield client


def completion(
    *,
    content: str = "",
    tool_calls: list[dict[str, object]] | None = None,
    total_tokens: int = 15,
) -> dict[str, object]:
    message: dict[str, object] = {"role": "assistant", "content": content or None}
    if tool_calls is not None:
        message["tool_calls"] = tool_calls
    return {
        "id": f"chatcmpl-{uuid.uuid4().hex[:8]}",
        "model": "deepseek-chat",
        "choices": [
            {
                "message": message,
                "finish_reason": "tool_calls" if tool_calls else "stop",
            }
        ],
        "usage": {
            "prompt_tokens": max(total_tokens - 5, 0),
            "completion_tokens": min(total_tokens, 5),
            "total_tokens": total_tokens,
        },
    }


def tool_completion() -> dict[str, object]:
    arguments = {
        "command": sys.executable,
        "args": ["-c", "print('CHILD')"],
        "cwd": ".",
        "timeout_seconds": 30,
        "expected_exit_code": 0,
        "purpose": "只读冒烟",
    }
    return completion(
        tool_calls=[
            {
                "id": "call-child-1",
                "type": "function",
                "function": {
                    "name": "run_command",
                    "arguments": json.dumps(arguments, ensure_ascii=False),
                },
            }
        ]
    )


def save_key(client: TestClient) -> None:
    response = client.put(
        "/api/credentials/deepseek/default",
        json={"key": KEY},
    )
    assert response.status_code == 200, response.text


def prepare_parent(
    client: TestClient,
    root: Path,
    *,
    project: str | None = PROJECT,
) -> str:
    root.mkdir(parents=True, exist_ok=True)
    if project is not None:
        response = client.post(
            "/api/projects",
            json={
                "name": project,
                "root": str(root),
                "allowed_tools": ["run_command"],
            },
        )
        assert response.status_code == 201, response.text
    created = client.post(
        "/api/runs",
        json={
            "title": PARENT_TITLE,
            "project": project or "missing-project",
            "model": "deepseek-chat",
        },
    )
    assert created.status_code == 201, created.text
    run_id = str(created.json()["id"])
    assert (
        client.patch(f"/api/runs/{run_id}", json={"status": "running"}).status_code
        == 200
    )
    return run_id


def delegation_body(**overrides: object) -> dict[str, object]:
    body: dict[str, object] = {
        "name": "子代理一",
        "provider": "deepseek",
        "profile": "default",
        "model": "deepseek-chat",
        "prompt": CHILD_PROMPT,
        "data_classes": ["prompt"],
        "temperature": 0.0,
        "max_tokens": 256,
        "max_steps": 4,
        "max_total_tokens": 10_000,
    }
    body.update(overrides)
    return body


def parent_events(client: TestClient, run_id: str) -> list[dict[str, object]]:
    response = client.get(f"/api/runs/{run_id}/events")
    assert response.status_code == 200, response.text
    return response.json()


def delegation_events(
    client: TestClient,
    run_id: str,
) -> list[dict[str, object]]:
    return [
        event
        for event in parent_events(client, run_id)
        if str(event["type"]).startswith("delegation.")
    ]


def assert_reserved_empty(payload: dict[str, object]) -> None:
    assert payload["task_id"] == ""
    assert payload["owner"] == ""
    assert payload["depends_on"] == []
    assert payload["ready"] is None


def test_delegation_completes_child_run_and_writes_four_events(
    settings: Settings,
    tmp_path: Path,
) -> None:
    settings.policies_path.write_text(POLICY, encoding="utf-8")
    handler = SequenceHandler([completion(content=CHILD_FINAL)])
    with client_for(settings, MemoryBackend(), handler) as client:
        save_key(client)
        parent_id = prepare_parent(client, tmp_path / "project")
        response = client.post(
            f"/api/runs/{parent_id}/delegations",
            json=delegation_body(),
        )

        assert response.status_code == 201, response.text
        created = response.json()
        assert created["status"] == "completed"
        assert created["stop_reason"] == "completed"
        assert created["budget"] == {
            "max_steps": 12,
            "max_wall_clock_seconds": 900,
        }
        assert_reserved_empty(created)
        member = created["members"][0]
        assert member["seq"] == 1
        assert member["label"] == "子代理一"
        assert member["outcome"] == "completed"
        assert member["tokens"] == 15
        assert member["loop_id"]
        child_id = created["child_run_id"]
        assert created["child_run"]["id"] == child_id
        assert created["child_run"]["project"] == PROJECT
        assert created["child_run"]["status"] == "running"
        assert created["child_loop"]["status"] == "completed"

        metadata = created["child_run"]["metadata"]
        assert metadata["parent_run_id"] == parent_id
        assert metadata["delegation_id"] == created["id"]
        assert metadata["delegation_role"] == "subagent"
        assert metadata["task_id"] == ""
        assert metadata["owner"] == ""
        assert metadata["depends_on"] == []
        assert metadata["ready"] is None

        child = client.get(f"/api/runs/{child_id}")
        assert child.status_code == 200
        assert child.json()["title"] == "子代理一"
        child_loop = client.get(f"/api/runs/{child_id}/agent")
        assert child_loop.status_code == 200
        assert child_loop.json()["status"] == "completed"

        types = [str(event["type"]) for event in delegation_events(client, parent_id)]
        assert types == [
            "delegation.started",
            "delegation.member_started",
            "delegation.member_ended",
            "delegation.ended",
        ]
        for event in delegation_events(client, parent_id):
            assert_reserved_empty(event["payload"])
        raw = json.dumps(
            delegation_events(client, parent_id),
            ensure_ascii=False,
        )
        assert CHILD_PROMPT not in raw
        assert CHILD_FINAL not in raw
        assert KEY not in raw

        fetched = client.get(f"/api/delegations/{created['id']}")
        assert fetched.status_code == 200
        assert fetched.json()["status"] == "completed"
        listed = client.get(f"/api/runs/{parent_id}/delegations")
        assert listed.status_code == 200
        assert len(listed.json()) == 1
        assert listed.json()[0]["id"] == created["id"]

        client.app.state.memory.sync(  # type: ignore[attr-defined]
            client.app.state.store,  # type: ignore[attr-defined]
            client.app.state.event_log,  # type: ignore[attr-defined]
        )
        timeline = client.get(
            "/api/memory/timeline",
            params={"project": PROJECT},
        )
        assert timeline.status_code == 200, timeline.text
        entries = timeline.json()["entries"]
        assert entries
        for entry in entries:
            assert entry["task_id"] == ""
            assert entry["owner"] == ""
            assert entry["depends_on"] == []
            assert entry["ready"] is None


def test_delegation_is_serial_per_parent(
    settings: Settings,
    tmp_path: Path,
) -> None:
    settings.policies_path.write_text(POLICY, encoding="utf-8")
    handler = SequenceHandler([tool_completion()])
    with client_for(settings, MemoryBackend(), handler) as client:
        save_key(client)
        parent_id = prepare_parent(client, tmp_path / "project")
        first = client.post(
            f"/api/runs/{parent_id}/delegations",
            json=delegation_body(),
        )
        assert first.status_code == 201, first.text
        assert first.json()["status"] == "running"
        assert first.json()["child_loop"]["status"] == "waiting_action"

        runs_before = len(client.get("/api/runs").json())
        second = client.post(
            f"/api/runs/{parent_id}/delegations",
            json=delegation_body(name="子代理二"),
        )
        assert second.status_code == 409
        assert "已有进行中的委派" in second.text
        assert len(client.get("/api/runs").json()) == runs_before
        assert len(handler.bodies) == 1

        child_id = first.json()["child_run_id"]
        cancelled = client.post(
            f"/api/runs/{child_id}/agent/cancel",
            json={"note": "测试清理"},
        )
        assert cancelled.status_code == 200, cancelled.text
        fetched = client.get(f"/api/delegations/{first.json()['id']}")
        assert fetched.status_code == 200
        assert fetched.json()["status"] == "cancelled"
        assert fetched.json()["stop_reason"] == "cancelled"
        assert fetched.json()["members"][0]["outcome"] == "cancelled"
        ended = [
            event
            for event in delegation_events(client, parent_id)
            if event["type"] == "delegation.ended"
        ]
        assert len(ended) == 1
        assert ended[0]["payload"]["stop_reason"] == "cancelled"


def test_subagent_cannot_delegate_again(
    settings: Settings,
    tmp_path: Path,
) -> None:
    settings.policies_path.write_text(POLICY, encoding="utf-8")
    handler = SequenceHandler([completion(content=CHILD_FINAL)])
    with client_for(settings, MemoryBackend(), handler) as client:
        save_key(client)
        parent_id = prepare_parent(client, tmp_path / "project")
        first = client.post(
            f"/api/runs/{parent_id}/delegations",
            json=delegation_body(),
        )
        assert first.status_code == 201, first.text
        child_id = first.json()["child_run_id"]
        assert first.json()["status"] == "completed"

        nested = client.post(
            f"/api/runs/{child_id}/delegations",
            json=delegation_body(name="孙代理"),
        )
        assert nested.status_code == 422
        assert "只允许父任务向子代理委派一层" in nested.text
        assert len(handler.bodies) == 1


def test_delegation_failure_is_ledgered(
    settings: Settings,
    tmp_path: Path,
) -> None:
    settings.policies_path.write_text(POLICY, encoding="utf-8")
    handler = SequenceHandler([])
    with client_for(settings, MemoryBackend(), handler) as client:
        save_key(client)
        parent_id = prepare_parent(
            client,
            tmp_path / "project",
            project=None,
        )
        response = client.post(
            f"/api/runs/{parent_id}/delegations",
            json=delegation_body(),
        )
        assert response.status_code == 409
        assert "项目未登记" in response.text
        assert handler.bodies == []

        listed = client.get(f"/api/runs/{parent_id}/delegations")
        assert listed.status_code == 200
        entries = listed.json()
        assert len(entries) == 1
        assert entries[0]["status"] == "failed"
        assert entries[0]["stop_reason"] == "error"
        assert entries[0]["error_type"] == "project_not_registered"
        assert entries[0]["members"][0]["outcome"] == "failed"
        types = [str(event["type"]) for event in delegation_events(client, parent_id)]
        assert types == [
            "delegation.started",
            "delegation.member_started",
            "delegation.member_ended",
            "delegation.ended",
        ]
        assert (
            delegation_events(client, parent_id)[-1]["payload"]["stop_reason"]
            == "error"
        )


def test_policy_denied_child_loop_is_ledgered(
    settings: Settings,
    tmp_path: Path,
) -> None:
    settings.policies_path.write_text(
        f'''
[projects."{PROJECT}"]
mode = "local_only"
notes = "T-021 D2 local only"
''',
        encoding="utf-8",
    )
    handler = SequenceHandler([])
    with client_for(settings, MemoryBackend(), handler) as client:
        save_key(client)
        parent_id = prepare_parent(client, tmp_path / "project")
        response = client.post(
            f"/api/runs/{parent_id}/delegations",
            json=delegation_body(),
        )
        assert response.status_code == 201, response.text
        created = response.json()
        assert created["status"] == "failed"
        assert created["stop_reason"] == "error"
        assert created["error_type"] == "egress_blocked"
        assert created["members"][0]["failure_position"] == "egress_blocked"
        assert created["child_loop"]["status"] == "failed"
        assert handler.bodies == []


def test_backend_restart_writes_explicit_interrupted(
    settings: Settings,
    tmp_path: Path,
) -> None:
    settings.policies_path.write_text(POLICY, encoding="utf-8")
    backend = MemoryBackend()
    handler = SequenceHandler([tool_completion()])
    with client_for(settings, backend, handler) as client:
        save_key(client)
        parent_id = prepare_parent(client, tmp_path / "project")
        created = client.post(
            f"/api/runs/{parent_id}/delegations",
            json=delegation_body(),
        )
        assert created.status_code == 201, created.text
        assert created.json()["status"] == "running"
        delegation_id = created.json()["id"]
        child_id = created.json()["child_run_id"]

    second_handler = SequenceHandler([])
    with client_for(settings, backend, second_handler) as client:
        recovered = client.app.state.recovered_delegation_ids  # type: ignore[attr-defined]
        assert delegation_id in recovered
        fetched = client.get(f"/api/delegations/{delegation_id}")
        assert fetched.status_code == 200
        body = fetched.json()
        assert body["status"] == "interrupted"
        assert body["stop_reason"] == "interrupted"
        assert body["members"][0]["outcome"] == "interrupted"
        assert body["child_loop"]["status"] == "interrupted"
        child_events = parent_events(client, child_id)
        assert any(
            event["type"] == "agent.interrupted" for event in child_events
        )
        types = [str(event["type"]) for event in delegation_events(client, parent_id)]
        assert types == [
            "delegation.started",
            "delegation.member_started",
            "delegation.member_ended",
            "delegation.interrupted",
        ]
        interrupted = delegation_events(client, parent_id)[-1]
        assert interrupted["payload"]["reason"] == "backend_restart"
        assert_reserved_empty(interrupted["payload"])
        assert second_handler.bodies == []


def test_delegation_requires_session(anon_client: TestClient) -> None:
    response = anon_client.post(
        f"/api/runs/{uuid.uuid4().hex}/delegations",
        json=delegation_body(),
    )
    assert response.status_code == 401
    assert anon_client.get(f"/api/delegations/{uuid.uuid4().hex}").status_code == 401
