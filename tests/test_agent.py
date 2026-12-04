from __future__ import annotations

import contextlib
import json
import sys
import time
import uuid
from collections.abc import Callable, Iterator
from datetime import UTC, datetime, timedelta
from pathlib import Path

import httpx
from fastapi.testclient import TestClient

from harness.agent import AgentStore
from harness.app import create_app
from harness.config import Settings, utc_now
from harness.models import AgentLoop, AgentMessage
from tests.conftest import TEST_BASE_URL, TEST_TOKEN

KEY = "synthetic-deepseek-key-0101"
PROJECT = "agent-project"
PROMPT = "SYNTHETIC_AGENT_PROMPT"
FINAL = "SYNTHETIC_AGENT_FINAL"


POLICY = f'''
[projects."{PROJECT}"]
mode = "cloud_allowed"
allowed_models = ["deepseek-chat"]
allowed_data = ["prompt", "metadata", "logs", "code", "artifacts"]
authorized_by = "owner"
authorized_at = "2026-11-29"
notes = "T-011 synthetic policy"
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


def tool_completion(command: str, args: list[str], *, total_tokens: int = 15) -> dict[str, object]:
    arguments = {
        "command": command,
        "args": args,
        "cwd": ".",
        "timeout_seconds": 30,
        "expected_exit_code": 0,
        "purpose": "只读冒烟",
    }
    return completion(
        tool_calls=[
            {
                "id": "call-1",
                "type": "function",
                "function": {
                    "name": "run_command",
                    "arguments": json.dumps(arguments, ensure_ascii=False),
                },
            }
        ],
        total_tokens=total_tokens,
    )


def save_key(client: TestClient) -> None:
    response = client.put(
        "/api/credentials/deepseek/default",
        json={"key": KEY},
    )
    assert response.status_code == 200, response.text


def prepare(
    client: TestClient,
    root: Path,
    *,
    tools: list[str] | None = None,
) -> tuple[str, dict[str, object]]:
    root.mkdir(parents=True, exist_ok=True)
    project = client.post(
        "/api/projects",
        json={
            "name": PROJECT,
            "root": str(root),
            "allowed_tools": ["run_command"] if tools is None else tools,
        },
    )
    assert project.status_code == 201, project.text
    run = client.post(
        "/api/runs",
        json={"title": "T-011 agent", "project": PROJECT, "model": "deepseek-chat"},
    )
    assert run.status_code == 201, run.text
    run_id = str(run.json()["id"])
    assert client.patch(f"/api/runs/{run_id}", json={"status": "running"}).status_code == 200
    return run_id, project.json()


def agent_body(**overrides: object) -> dict[str, object]:
    body: dict[str, object] = {
        "provider": "deepseek",
        "profile": "default",
        "model": "deepseek-chat",
        "prompt": PROMPT,
        "data_classes": ["prompt"],
        "temperature": 0.0,
        "max_tokens": 256,
        "max_steps": 4,
        "max_total_tokens": 10_000,
    }
    body.update(overrides)
    return body


def wait_terminal(client: TestClient, action_id: str, timeout: float = 10.0) -> dict[str, object]:
    terminal = {
        "succeeded",
        "failed",
        "timed_out",
        "cancelled",
        "rejected",
        "interrupted",
    }
    deadline = time.monotonic() + timeout
    last: dict[str, object] | None = None
    while time.monotonic() < deadline:
        response = client.get(f"/api/actions/{action_id}")
        assert response.status_code == 200, response.text
        last = response.json()
        if last["status"] in terminal:
            return last
        time.sleep(0.05)
    raise AssertionError(f"action did not finish: {last}")


def test_start_proposes_one_pending_action_without_running(
    settings: Settings,
    tmp_path: Path,
) -> None:
    settings.policies_path.write_text(POLICY, encoding="utf-8")
    handler = SequenceHandler([tool_completion(
                sys.executable,
                ["-c", "print(chr(90)+chr(89)+chr(88)+chr(87))"],
            )])
    with client_for(settings, MemoryBackend(), handler) as client:
        save_key(client)
        run_id, project = prepare(client, tmp_path / "workspace")
        response = client.post(f"/api/runs/{run_id}/agent/start", json=agent_body())

        assert response.status_code == 201, response.text
        loop = response.json()
        assert loop["status"] == "waiting_action"
        assert loop["steps"] == 1
        assert loop["tokens_used"] == 15
        assert loop["last_action_id"]
        assert loop["last_action"]["status"] == "pending_approval"
        assert loop["last_action"]["project_id"] == project["id"]
        assert loop["last_action"]["argv"][0] == sys.executable
        assert loop["last_action"]["started_at"] is None
        assert loop["messages"][-1]["role"] == "assistant"
        assert loop["messages"][-1]["tool_calls"][0]["name"] == "run_command"

        sent = handler.bodies[0]
        assert sent["tool_choice"] == "auto"
        assert isinstance(sent["tools"], list)
        assert sent["tools"][0]["function"]["name"] == "run_command"
        assert sent["messages"][0]["role"] == "system"
        assert sent["messages"][1] == {"role": "user", "content": PROMPT}
        assert sent["stream"] is False
        assert KEY not in response.text

        actions = client.get(f"/api/runs/{run_id}/actions").json()
        assert len(actions) == 1
        assert actions[0]["status"] == "pending_approval"
        assert actions[0]["started_at"] is None

        events = client.get(f"/api/runs/{run_id}/events").json()
        types = [event["type"] for event in events]
        assert types == [
            "run.created",
            "run.status_changed",
            "agent.started",
            "agent.step_requested",
            "model.requested",
            "model.responded",
            "agent.step_responded",
            "action.requested",
            "agent.tool_proposed",
            "agent.waiting_action",
        ]
        serialized = json.dumps(events, ensure_ascii=False)
        assert PROMPT not in serialized
        assert KEY not in serialized
        requested = next(event for event in events if event["type"] == "model.requested")
        assert requested["payload"]["data_classes"] == ["prompt"]
        assert requested["payload"]["tool_count"] == 1


def test_continue_requires_terminal_action_then_feeds_bounded_result(
    settings: Settings,
    tmp_path: Path,
) -> None:
    settings.policies_path.write_text(POLICY, encoding="utf-8")
    handler = SequenceHandler(
        [
            tool_completion(
                sys.executable,
                ["-c", "print(chr(90)+chr(89)+chr(88)+chr(87))"],
            ),
            completion(content=FINAL, total_tokens=20),
        ]
    )
    with client_for(settings, MemoryBackend(), handler) as client:
        save_key(client)
        run_id, _ = prepare(client, tmp_path / "workspace")
        loop = client.post(f"/api/runs/{run_id}/agent/start", json=agent_body()).json()
        action_id = str(loop["last_action_id"])

        blocked = client.post(f"/api/runs/{run_id}/agent/continue")
        assert blocked.status_code == 409
        assert "尚未结束" in blocked.json()["detail"]
        assert len(handler.bodies) == 1

        assert (
            client.post(
                f"/api/actions/{action_id}/approve",
                json={"note": "测试批准"},
            ).status_code
            == 200
        )
        assert client.post(f"/api/actions/{action_id}/execute").status_code == 202
        action = wait_terminal(client, action_id)
        assert action["status"] == "succeeded"

        response = client.post(f"/api/runs/{run_id}/agent/continue")
        assert response.status_code == 200, response.text
        final = response.json()
        assert final["status"] == "completed"
        assert final["steps"] == 2
        assert final["tokens_used"] == 35
        assert final["last_assistant_text"] == FINAL

        second = handler.bodies[1]
        roles = [message["role"] for message in second["messages"]]
        assert roles == ["system", "user", "assistant", "tool"]
        assert second["messages"][2]["tool_calls"][0]["id"] == "call-1"
        assert second["messages"][3]["tool_call_id"] == "call-1"
        tool_payload = json.loads(second["messages"][3]["content"])
        assert tool_payload["action_id"] == action_id
        assert tool_payload["status"] == "succeeded"
        assert "ZYXW" in tool_payload["stdout"]
        assert len(tool_payload["stdout"]) <= 2048

        events = client.get(f"/api/runs/{run_id}/events").json()
        types = [event["type"] for event in events]
        assert "agent.continued" in types
        assert types[-1] == "agent.completed"
        serialized = json.dumps(events, ensure_ascii=False)
        assert FINAL not in serialized
        assert "ZYXW" not in serialized
        requested = next(
            event
            for event in events
            if event["type"] == "model.requested"
            and "logs" in event["payload"]["data_classes"]
        )
        assert requested["payload"]["data_classes"] == [
            "prompt",
            "logs",
            "metadata",
        ]


def test_invalid_tool_arguments_fail_without_creating_an_action(
    settings: Settings,
    tmp_path: Path,
) -> None:
    settings.policies_path.write_text(POLICY, encoding="utf-8")
    bad_arguments = json.dumps(
        {"command": sys.executable, "args": [], "purpose": "x", "shell": True}
    )
    handler = SequenceHandler(
        [
            completion(
                tool_calls=[
                    {
                        "id": "call-bad",
                        "type": "function",
                        "function": {
                            "name": "run_command",
                            "arguments": bad_arguments,
                        },
                    }
                ]
            )
        ]
    )
    with client_for(settings, MemoryBackend(), handler) as client:
        save_key(client)
        run_id, _ = prepare(client, tmp_path / "workspace")
        response = client.post(f"/api/runs/{run_id}/agent/start", json=agent_body())

        assert response.status_code == 201
        loop = response.json()
        assert loop["status"] == "failed"
        assert loop["error_type"] == "arguments_unknown_field"
        assert "shell" in loop["error_detail"]
        assert loop["action_ids"] == []
        assert client.get(f"/api/runs/{run_id}/actions").json() == []


def test_egress_denial_fails_loop_without_network(
    settings: Settings,
    tmp_path: Path,
) -> None:
    # No policy entry: the gate must deny before any credential or HTTP use.
    def handler(_: httpx.Request) -> httpx.Response:
        raise AssertionError("network must not be reached when the gate denies")

    with client_for(settings, MemoryBackend(), handler) as client:
        save_key(client)
        run_id, _ = prepare(client, tmp_path / "workspace")
        response = client.post(f"/api/runs/{run_id}/agent/start", json=agent_body())

        assert response.status_code == 201
        loop = response.json()
        assert loop["status"] == "failed"
        assert loop["error_type"] == "egress_blocked"
        assert "项目策略" in loop["error_detail"] or "未找到项目策略" in loop["error_detail"]

        events = client.get(f"/api/runs/{run_id}/events").json()
        types = [event["type"] for event in events]
        assert "model.requested" not in types
        assert types[-1] == "agent.failed"
        assert events[-1]["payload"]["stage"] == "egress"
        assert PROMPT not in json.dumps(events, ensure_ascii=False)


def test_continue_rechecks_egress_with_tool_result_classes(
    settings: Settings,
    tmp_path: Path,
) -> None:
    settings.policies_path.write_text(POLICY, encoding="utf-8")
    handler = SequenceHandler(
        [tool_completion(
                sys.executable,
                ["-c", "print(chr(90)+chr(89)+chr(88)+chr(87))"],
            )]
    )
    with client_for(settings, MemoryBackend(), handler) as client:
        save_key(client)
        run_id, _ = prepare(client, tmp_path / "workspace")
        loop = client.post(f"/api/runs/{run_id}/agent/start", json=agent_body()).json()
        action_id = str(loop["last_action_id"])
        client.post(f"/api/actions/{action_id}/approve", json={"note": "测试批准"})
        client.post(f"/api/actions/{action_id}/execute")
        wait_terminal(client, action_id)

        limited = POLICY.replace(
            'allowed_data = ["prompt", "metadata", "logs", "code", "artifacts"]',
            'allowed_data = ["prompt", "metadata"]',
        )
        settings.policies_path.write_text(limited, encoding="utf-8")
        response = client.post(f"/api/runs/{run_id}/agent/continue")

        assert response.status_code == 200
        loop = response.json()
        assert loop["status"] == "failed"
        assert loop["error_type"] == "egress_blocked"
        assert len(handler.bodies) == 1

        events = client.get(f"/api/runs/{run_id}/events").json()
        assert events[-1]["type"] == "agent.failed"
        assert "logs" in events[-1]["payload"]["detail"]
        assert "ZYXW" not in json.dumps(events, ensure_ascii=False)


def test_token_limit_stops_before_action_creation(
    settings: Settings,
    tmp_path: Path,
) -> None:
    settings.policies_path.write_text(POLICY, encoding="utf-8")
    handler = SequenceHandler(
        [tool_completion(sys.executable, ["-c", "print(1)"], total_tokens=60)]
    )
    with client_for(settings, MemoryBackend(), handler) as client:
        save_key(client)
        run_id, _ = prepare(client, tmp_path / "workspace")
        response = client.post(
            f"/api/runs/{run_id}/agent/start",
            json=agent_body(max_total_tokens=50),
        )

        assert response.status_code == 201
        loop = response.json()
        assert loop["status"] == "limit_reached"
        assert loop["error_type"] == "limit_tokens"
        assert loop["tokens_used"] == 60
        assert client.get(f"/api/runs/{run_id}/actions").json() == []
        assert client.get(f"/api/runs/{run_id}/events").json()[-1]["type"] == "agent.limit_reached"


def test_start_requires_running_run_and_enabled_tool(
    settings: Settings,
    tmp_path: Path,
) -> None:
    settings.policies_path.write_text(POLICY, encoding="utf-8")

    def handler(_: httpx.Request) -> httpx.Response:
        raise AssertionError("network must not be reached for a rejected start")

    with client_for(settings, MemoryBackend(), handler) as client:
        save_key(client)
        run_id, _ = prepare(client, tmp_path / "workspace", tools=[])
        rejected = client.post(f"/api/runs/{run_id}/agent/start", json=agent_body())
        assert rejected.status_code == 409
        assert "Agent 工具" in rejected.json()["detail"]

        client.patch(f"/api/runs/{run_id}", json={"status": "created"})
        not_running = client.post(f"/api/runs/{run_id}/agent/start", json=agent_body())
        assert not_running.status_code == 409
        assert "运行中" in not_running.json()["detail"]


def test_cancel_leaves_the_pending_action_untouched(
    settings: Settings,
    tmp_path: Path,
) -> None:
    settings.policies_path.write_text(POLICY, encoding="utf-8")
    handler = SequenceHandler([tool_completion(sys.executable, ["-c", "print(1)"])])
    with client_for(settings, MemoryBackend(), handler) as client:
        save_key(client)
        run_id, _ = prepare(client, tmp_path / "workspace")
        client.post(f"/api/runs/{run_id}/agent/start", json=agent_body())

        response = client.post(
            f"/api/runs/{run_id}/agent/cancel",
            json={"note": "本轮先停"},
        )
        assert response.status_code == 200
        cancelled = response.json()
        assert cancelled["status"] == "cancelled"
        assert cancelled["last_action"]["status"] == "pending_approval"

        actions = client.get(f"/api/runs/{run_id}/actions").json()
        assert actions[0]["status"] == "pending_approval"
        events = client.get(f"/api/runs/{run_id}/events").json()
        assert events[-1]["type"] == "agent.cancelled"

        again = client.post(
            f"/api/runs/{run_id}/agent/cancel",
            json={"note": "重复取消"},
        )
        assert again.status_code == 409


def test_recover_marks_requesting_loop_interrupted(
    settings: Settings,
    tmp_path: Path,
    client: TestClient,
) -> None:
    store: AgentStore = client.app.state.agent_store  # type: ignore[attr-defined]
    run_id, project = prepare(client, tmp_path / "workspace")
    now = utc_now()
    loop = AgentLoop(
        id=uuid.uuid4().hex,
        run_id=run_id,
        project_id=str(project["id"]),
        project_name=PROJECT,
        provider="deepseek",
        profile="default",
        model="deepseek-chat",
        prompt=PROMPT,
        data_classes=["prompt"],
        allowed_tools=["run_command"],
        temperature=None,
        max_tokens=256,
        max_steps=4,
        max_total_tokens=10_000,
        status="requesting",
        messages=[AgentMessage(role="user", content=PROMPT)],
        created_at=now,
        updated_at=now,
    )
    store.save(loop)

    recovered = client.app.state.agent_runtime.recover()  # type: ignore[attr-defined]
    assert loop.id in recovered
    reloaded = store.get(loop.id)
    assert reloaded is not None
    assert reloaded.status == "interrupted"
    assert reloaded.error_type == "backend_restart"

    events = client.get(f"/api/runs/{run_id}/events").json()
    assert events[-1]["type"] == "agent.interrupted"
    assert events[-1]["payload"]["loop_id"] == loop.id


def test_get_agent_returns_null_before_any_loop(
    settings: Settings,
    tmp_path: Path,
    client: TestClient,
) -> None:
    run_id, _ = prepare(client, tmp_path / "workspace")
    response = client.get(f"/api/runs/{run_id}/agent")
    assert response.status_code == 200
    assert response.json() is None


def file_tool_completion(
    name: str,
    path: str,
    *,
    total_tokens: int = 15,
) -> dict[str, object]:
    arguments = {"path": path, "purpose": "只读文本检查"}
    return completion(
        tool_calls=[
            {
                "id": f"call-{name}",
                "type": "function",
                "function": {
                    "name": name,
                    "arguments": json.dumps(arguments, ensure_ascii=False),
                },
            }
        ],
        total_tokens=total_tokens,
    )


def prepare_workspace_run(
    client: TestClient,
    root: Path,
    *,
    tools: list[str],
) -> tuple[str, dict[str, object], dict[str, object]]:
    root.mkdir(parents=True, exist_ok=True)
    project = client.post(
        "/api/projects",
        json={"name": PROJECT, "root": str(root), "allowed_tools": tools},
    )
    assert project.status_code == 201, project.text
    workspace = client.post(
        "/api/workspaces",
        json={
            "project_id": project.json()["id"],
            "name": "本机读取",
            "kind": "windows_local",
            "root": str(root),
        },
    )
    assert workspace.status_code == 201, workspace.text
    run = client.post(
        "/api/runs",
        json={
            "title": "T-018 agent file",
            "workspace_id": workspace.json()["id"],
        },
    )
    assert run.status_code == 201, run.text
    run_id = str(run.json()["id"])
    assert client.patch(f"/api/runs/{run_id}", json={"status": "running"}).status_code == 200
    return run_id, project.json(), workspace.json()


def test_agent_file_read_round_trip_requires_code_egress_class(
    settings: Settings,
    tmp_path: Path,
) -> None:
    settings.policies_path.write_text(POLICY, encoding="utf-8")
    root = tmp_path / "workspace"
    content = "hello agent file\n"
    handler = SequenceHandler(
        [
            file_tool_completion("read_file", "notes.txt"),
            completion(content=FINAL, total_tokens=20),
        ]
    )
    with client_for(settings, MemoryBackend(), handler) as client:
        save_key(client)
        run_id, project, _ = prepare_workspace_run(
            client, root, tools=["list_files", "read_file"]
        )
        (root / "notes.txt").write_bytes(content.encode("utf-8"))
        started = client.post(
            f"/api/runs/{run_id}/agent/start", json=agent_body()
        )
        assert started.status_code == 201, started.text
        loop = started.json()
        assert loop["status"] == "waiting_action"
        action = loop["last_action"]
        assert action["tool"] == "read_file"
        assert action["path"] == "notes.txt"
        assert action["argv"] == []
        assert action["project_id"] == project["id"]

        sent = handler.bodies[0]
        assert [tool["function"]["name"] for tool in sent["tools"]] == [
            "list_files",
            "read_file",
        ]

        approve = client.post(
            f"/api/actions/{action['id']}/approve",
            json={"note": "只读文本已核对"},
        )
        assert approve.status_code == 200, approve.text
        executed = client.post(f"/api/actions/{action['id']}/execute")
        assert executed.status_code == 202, executed.text
        finished = wait_terminal(client, str(action["id"]))
        assert finished["status"] == "succeeded"
        assert finished["file_preview"] == content

        continued = client.post(f"/api/runs/{run_id}/agent/continue")
        assert continued.status_code == 200, continued.text
        second = continued.json()
        assert second["status"] == "completed"
        assert second["steps"] == 2
        tool_messages = [
            message for message in second["messages"] if message["role"] == "tool"
        ]
        assert len(tool_messages) == 1
        result = json.loads(tool_messages[0]["content"])
        assert result["tool"] == "read_file"
        assert result["content"] == content
        assert result["entries"] == []

        events = client.get(f"/api/runs/{run_id}/events").json()
        step_events = [
            event for event in events if event["type"] == "agent.step_requested"
        ]
        assert step_events[-1]["payload"]["data_classes"] == [
            "prompt",
            "logs",
            "metadata",
            "code",
        ]
        model_events = [
            event for event in events if event["type"] == "model.requested"
        ]
        assert model_events[-1]["payload"]["data_classes"] == [
            "prompt",
            "logs",
            "metadata",
            "code",
        ]
        serialized = json.dumps(events, ensure_ascii=False)
        assert content not in serialized
        assert KEY not in serialized


def test_agent_file_read_is_blocked_when_policy_lacks_code(
    settings: Settings,
    tmp_path: Path,
) -> None:
    settings.policies_path.write_text(
        POLICY.replace('"code", ', ""),
        encoding="utf-8",
    )
    root = tmp_path / "workspace"
    secret_text = "LOCAL_FILE_ONLY_CONTENT\n"
    handler = SequenceHandler([file_tool_completion("read_file", "notes.txt")])
    with client_for(settings, MemoryBackend(), handler) as client:
        save_key(client)
        run_id, _, _ = prepare_workspace_run(
            client, root, tools=["read_file"]
        )
        (root / "notes.txt").write_bytes(secret_text.encode("utf-8"))
        started = client.post(
            f"/api/runs/{run_id}/agent/start", json=agent_body()
        )
        assert started.status_code == 201, started.text
        action = started.json()["last_action"]
        assert (
            client.post(
                f"/api/actions/{action['id']}/approve",
                json={"note": "允许本地读取"},
            ).status_code
            == 200
        )
        assert (
            client.post(f"/api/actions/{action['id']}/execute").status_code
            == 202
        )
        assert wait_terminal(client, str(action["id"]))["status"] == "succeeded"

        continued = client.post(f"/api/runs/{run_id}/agent/continue")
        assert continued.status_code == 200, continued.text
        loop = continued.json()
        assert loop["status"] == "failed"
        assert loop["error_type"] == "egress_blocked"
        assert len(handler.bodies) == 1
        events = client.get(f"/api/runs/{run_id}/events").json()
        types = [event["type"] for event in events]
        assert "agent.failed" in types
        serialized = json.dumps(events, ensure_ascii=False)
        assert secret_text not in serialized


def test_start_rejects_file_only_tools_without_workspace(
    settings: Settings,
    tmp_path: Path,
) -> None:
    settings.policies_path.write_text(POLICY, encoding="utf-8")
    handler = SequenceHandler([])
    with client_for(settings, MemoryBackend(), handler) as client:
        save_key(client)
        run_id, _ = prepare(
            client, tmp_path / "workspace", tools=["read_file"]
        )
        response = client.post(
            f"/api/runs/{run_id}/agent/start", json=agent_body()
        )
        assert response.status_code == 409
        assert "工作区" in response.json()["detail"]
        assert handler.bodies == []


def test_grant_auto_executes_read_only_and_continues_to_completion(
    settings: Settings,
    tmp_path: Path,
) -> None:
    settings.policies_path.write_text(POLICY, encoding="utf-8")
    root = tmp_path / "workspace"
    content = "grant auto read\n"
    handler = SequenceHandler(
        [
            file_tool_completion("read_file", "notes.txt"),
            completion(content=FINAL, total_tokens=20),
        ]
    )
    with client_for(settings, MemoryBackend(), handler) as client:
        save_key(client)
        run_id, _, _ = prepare_workspace_run(
            client, root, tools=["read_file"]
        )
        (root / "notes.txt").write_bytes(content.encode("utf-8"))
        response = client.post(
            f"/api/runs/{run_id}/agent/start",
            json=agent_body(
                grant={
                    "tools": ["read_file"],
                    "max_wall_clock_seconds": 900,
                }
            ),
        )

        assert response.status_code == 201, response.text
        loop = response.json()
        assert loop["status"] == "completed"
        assert loop["steps"] == 2
        assert loop["tokens_used"] == 35
        assert loop["grant"]["status"] == "ended"
        assert loop["grant"]["end_reason"] == "completed"
        assert loop["wall_clock_remaining_seconds"] == 0
        action = loop["last_action"]
        assert action["status"] == "succeeded"
        assert action["approval_source"] == "grant"
        assert action["grant_id"] == loop["grant"]["id"]
        assert action["file_preview"] == content

        actions = client.get(f"/api/runs/{run_id}/actions").json()
        assert len(actions) == 1
        assert actions[0]["approval_source"] == "grant"

        events = client.get(f"/api/runs/{run_id}/events").json()
        types = [event["type"] for event in events]
        assert "agent.grant_issued" in types
        assert types.count("action.approved") == 1
        assert types.count("action.started") == 1
        assert types.count("action.succeeded") == 1
        assert types.count("agent.continued") == 1
        assert types[-1] == "agent.grant_ended"
        approved = next(
            event for event in events if event["type"] == "action.approved"
        )
        assert approved["payload"]["approval_source"] == "grant"
        assert approved["payload"]["grant_id"] == loop["grant"]["id"]
        serialized = json.dumps(events, ensure_ascii=False)
        assert content not in serialized
        assert KEY not in serialized
        assert len(handler.bodies) == 2

        audit_lines = [
            json.loads(line)
            for line in settings.audit_path.read_text(encoding="utf-8").splitlines()
        ]
        audit_actions = [record["action"] for record in audit_lines]
        assert "agent.grant_issued" in audit_actions
        assert "agent.grant_ended" in audit_actions
        assert content not in settings.audit_path.read_text(encoding="utf-8")

        ledger = client.get(f"/api/usage?run_id={run_id}").json()
        assert ledger["calls"] == 2
        assert ledger["known_usage_calls"] == 2
        assert ledger["unknown_usage_calls"] == 0
        assert ledger["total_tokens"] == 35
        assert ledger["incomplete"] is False
        by_tool = {bucket["key"]: bucket for bucket in ledger["by_tool"]}
        assert by_tool["read_file"]["calls"] == 1
        assert by_tool[""]["calls"] == 1
        by_class = {
            bucket["key"]: bucket for bucket in ledger["by_data_class"]
        }
        assert by_class["code"]["calls"] == 1
        assert by_class["prompt"]["calls"] == 1


def test_grant_leaves_run_command_pending_for_manual_approval(
    settings: Settings,
    tmp_path: Path,
) -> None:
    settings.policies_path.write_text(POLICY, encoding="utf-8")
    handler = SequenceHandler(
        [tool_completion(sys.executable, ["-c", "print(1)"])]
    )
    with client_for(settings, MemoryBackend(), handler) as client:
        save_key(client)
        run_id, _, _ = prepare_workspace_run(
            client, tmp_path / "workspace", tools=["run_command", "read_file"]
        )
        response = client.post(
            f"/api/runs/{run_id}/agent/start",
            json=agent_body(grant={"tools": ["read_file"]}),
        )

        assert response.status_code == 201, response.text
        loop = response.json()
        assert loop["status"] == "waiting_action"
        assert loop["grant"]["status"] == "active"
        assert loop["wall_clock_remaining_seconds"] > 0
        assert loop["last_action"]["status"] == "pending_approval"
        events = client.get(f"/api/runs/{run_id}/events").json()
        types = [event["type"] for event in events]
        assert "agent.grant_issued" in types
        assert "action.approved" not in types
        assert "action.started" not in types


def test_revoke_grant_cancels_pending_action_immediately(
    settings: Settings,
    tmp_path: Path,
) -> None:
    settings.policies_path.write_text(POLICY, encoding="utf-8")
    handler = SequenceHandler(
        [tool_completion(sys.executable, ["-c", "print(1)"])]
    )
    with client_for(settings, MemoryBackend(), handler) as client:
        save_key(client)
        run_id, _, _ = prepare_workspace_run(
            client, tmp_path / "workspace", tools=["run_command", "read_file"]
        )
        started = client.post(
            f"/api/runs/{run_id}/agent/start",
            json=agent_body(grant={"tools": ["read_file"]}),
        ).json()
        action_id = str(started["last_action_id"])

        response = client.post(
            f"/api/runs/{run_id}/agent/grant/revoke",
            json={"note": "撤销测试"},
        )
        assert response.status_code == 200, response.text
        loop = response.json()
        assert loop["status"] == "cancelled"
        assert loop["error_type"] == "grant_revoked"
        assert loop["grant"]["status"] == "revoked"
        assert loop["wall_clock_remaining_seconds"] == 0
        assert loop["last_action"]["status"] == "cancelled"

        events = client.get(f"/api/runs/{run_id}/events").json()
        types = [event["type"] for event in events]
        revoked_at = types.index("agent.grant_revoked")
        assert "agent.cancelled" in types[revoked_at:]
        grant_event = events[revoked_at]
        assert grant_event["payload"]["status"] == "revoked"
        assert grant_event["payload"]["reason"] == "撤销测试"

        again = client.post(
            f"/api/runs/{run_id}/agent/grant/revoke",
            json={"note": "重复撤销"},
        )
        assert again.status_code == 409
        assert client.get(f"/api/actions/{action_id}").json()["status"] == "cancelled"


def test_wall_clock_expiry_stops_waiting_grant(
    settings: Settings,
    tmp_path: Path,
) -> None:
    settings.policies_path.write_text(POLICY, encoding="utf-8")
    handler = SequenceHandler(
        [tool_completion(sys.executable, ["-c", "print(1)"])]
    )
    with client_for(settings, MemoryBackend(), handler) as client:
        save_key(client)
        run_id, _, _ = prepare_workspace_run(
            client, tmp_path / "workspace", tools=["run_command", "read_file"]
        )
        started = client.post(
            f"/api/runs/{run_id}/agent/start",
            json=agent_body(grant={"tools": ["read_file"]}),
        ).json()
        runtime = client.app.state.agent_runtime  # type: ignore[attr-defined]
        future = datetime.now(UTC) + timedelta(seconds=1000)

        expired = runtime.expire_grants(now=future)

        assert started["id"] in expired
        loop = client.get(f"/api/runs/{run_id}/agent").json()
        assert loop["status"] == "cancelled"
        assert loop["error_type"] == "grant_expired"
        assert loop["grant"]["status"] == "expired"
        assert loop["last_action"]["status"] == "cancelled"
        events = client.get(f"/api/runs/{run_id}/events").json()
        assert "agent.grant_expired" in [event["type"] for event in events]


def test_grant_rejected_for_local_only_project_without_model_call(
    settings: Settings,
    tmp_path: Path,
) -> None:
    settings.policies_path.write_text(
        POLICY.replace('mode = "cloud_allowed"', 'mode = "local_only"'),
        encoding="utf-8",
    )
    handler = SequenceHandler([])
    with client_for(settings, MemoryBackend(), handler) as client:
        save_key(client)
        run_id, _, _ = prepare_workspace_run(
            client, tmp_path / "workspace", tools=["read_file"]
        )
        response = client.post(
            f"/api/runs/{run_id}/agent/start",
            json=agent_body(grant={"tools": ["read_file"]}),
        )

        assert response.status_code == 403
        assert "local_only" in response.json()["detail"] or "本地" in response.json()["detail"]
        assert handler.bodies == []
        events = client.get(f"/api/runs/{run_id}/events").json()
        assert "agent.started" not in [event["type"] for event in events]
        assert client.get(f"/api/runs/{run_id}/agent").json() is None


def test_grant_requires_bound_workspace(
    settings: Settings,
    tmp_path: Path,
) -> None:
    settings.policies_path.write_text(POLICY, encoding="utf-8")
    handler = SequenceHandler([])
    with client_for(settings, MemoryBackend(), handler) as client:
        save_key(client)
        run_id, _ = prepare(client, tmp_path / "plain", tools=["read_file"])
        rejected = client.post(
            f"/api/runs/{run_id}/agent/start",
            json=agent_body(grant={"tools": ["read_file"]}),
        )
        assert rejected.status_code == 422
        assert rejected.json()["detail"].startswith("只读授权需要任务绑定工作区")
        assert handler.bodies == []


def test_grant_rejects_tool_not_enabled_by_project(
    settings: Settings,
    tmp_path: Path,
) -> None:
    settings.policies_path.write_text(POLICY, encoding="utf-8")
    handler = SequenceHandler([])
    with client_for(settings, MemoryBackend(), handler) as client:
        save_key(client)
        run_id, _, _ = prepare_workspace_run(
            client, tmp_path / "workspace", tools=["list_files"]
        )
        not_allowed = client.post(
            f"/api/runs/{run_id}/agent/start",
            json=agent_body(grant={"tools": ["read_file"]}),
        )
        assert not_allowed.status_code == 422
        assert "read_file" in not_allowed.json()["detail"]
        assert handler.bodies == []


def test_recovery_invalidates_active_grant_but_keeps_loop_waiting(
    settings: Settings,
    tmp_path: Path,
) -> None:
    settings.policies_path.write_text(POLICY, encoding="utf-8")
    handler = SequenceHandler(
        [tool_completion(sys.executable, ["-c", "print(1)"])]
    )
    with client_for(settings, MemoryBackend(), handler) as client:
        save_key(client)
        run_id, _, _ = prepare_workspace_run(
            client, tmp_path / "workspace", tools=["run_command", "read_file"]
        )
        started = client.post(
            f"/api/runs/{run_id}/agent/start",
            json=agent_body(grant={"tools": ["read_file"]}),
        ).json()
        assert started["grant"]["status"] == "active"

        runtime = client.app.state.agent_runtime  # type: ignore[attr-defined]
        runtime.recover()

        loop = client.get(f"/api/runs/{run_id}/agent").json()
        assert loop["status"] == "waiting_action"
        assert loop["grant"]["status"] == "interrupted"
        assert loop["wall_clock_remaining_seconds"] == 0
        events = client.get(f"/api/runs/{run_id}/events").json()
        assert events[-1]["type"] == "agent.grant_interrupted"
