from __future__ import annotations

import sys
import time
from pathlib import Path

from fastapi import FastAPI
from fastapi.testclient import TestClient

from harness.app import create_app
from harness.config import Settings
from tests.conftest import TEST_BASE_URL, TEST_TOKEN


def authenticated(app: FastAPI) -> TestClient:
    client = TestClient(app, base_url=TEST_BASE_URL)
    client.headers.update({"Authorization": f"Bearer {TEST_TOKEN}"})
    return client


def register_project(
    client: TestClient,
    root: Path,
    *,
    name: str = "T010 project",
    tools: list[str] | None = None,
) -> dict[str, object]:
    response = client.post(
        "/api/projects",
        json={
            "name": name,
            "root": str(root),
            "allowed_tools": ["run_command"] if tools is None else tools,
        },
    )
    assert response.status_code == 201, response.text
    return response.json()


def create_running_run(
    client: TestClient,
    project: str,
) -> str:
    run = client.post(
        "/api/runs",
        json={"title": "T-010 action", "project": project},
    ).json()
    assert client.patch(f"/api/runs/{run['id']}", json={"status": "running"}).status_code == 200
    return str(run["id"])


def create_action(
    client: TestClient,
    run_id: str,
    project_id: str,
    argv: list[str],
    *,
    cwd: str = ".",
    timeout_seconds: int = 30,
    expected_exit_code: int = 0,
) -> dict[str, object]:
    response = client.post(
        f"/api/runs/{run_id}/actions",
        json={
            "project_id": project_id,
            "tool": "run_command",
            "argv": argv,
            "cwd": cwd,
            "timeout_seconds": timeout_seconds,
            "expected_exit_code": expected_exit_code,
            "purpose": "T-010 API test",
        },
    )
    assert response.status_code == 201, response.text
    return response.json()


def approve(client: TestClient, action_id: str) -> dict[str, object]:
    response = client.post(
        f"/api/actions/{action_id}/approve",
        json={"note": "测试批准：命令与路径已核对"},
    )
    assert response.status_code == 200, response.text
    return response.json()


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


def test_project_and_tool_listing(client: TestClient, tmp_path: Path) -> None:
    tools = client.get("/api/tools")
    assert tools.status_code == 200
    assert [item["name"] for item in tools.json()] == ["run_command"]
    assert tools.json()[0]["approval_required"] is True

    root = tmp_path / "workspace"
    root.mkdir()
    project = register_project(client, root, name="项目 A")
    listed = client.get("/api/projects")
    assert listed.status_code == 200
    assert [item["id"] for item in listed.json()] == [project["id"]]


def test_project_api_rejects_duplicates(client: TestClient, tmp_path: Path) -> None:
    root = tmp_path / "workspace"
    root.mkdir()
    register_project(client, root, name="项目 A")
    duplicate = client.post(
        "/api/projects",
        json={"name": "项目 a", "root": str(root), "allowed_tools": []},
    )
    assert duplicate.status_code == 409


def test_create_does_not_start_and_execute_requires_approval(
    client: TestClient,
    tmp_path: Path,
) -> None:
    root = tmp_path / "workspace"
    root.mkdir()
    project = register_project(client, root)
    run_id = create_running_run(client, str(project["name"]))
    action = create_action(
        client,
        run_id,
        str(project["id"]),
        [
            sys.executable,
            "-c",
            "import sys; sys.stdout.write('OUT'); sys.stderr.write('ERR')",
        ],
    )
    assert action["status"] == "pending_approval"
    assert action["pid"] is None
    events = client.get(f"/api/runs/{run_id}/events").json()
    assert [event["type"] for event in events][-1] == "action.requested"
    assert "action.started" not in [event["type"] for event in events]

    early = client.post(f"/api/actions/{action['id']}/execute")
    assert early.status_code == 409
    assert "批准" in early.json()["detail"]

    approved = approve(client, str(action["id"]))
    assert approved["status"] == "approved"
    started = client.post(f"/api/actions/{action['id']}/execute")
    assert started.status_code == 202, started.text
    assert started.json()["status"] in {"running", "succeeded"}

    finished = wait_terminal(client, str(action["id"]))
    assert finished["status"] == "succeeded"
    assert finished["exit_code"] == 0
    assert finished["duration_ms"] >= 0
    assert finished["stdout_bytes"] == len("OUT")
    assert finished["stderr_bytes"] == len("ERR")
    assert finished["stdout_truncated"] is False
    assert finished["stdout_preview"] == "OUT"
    assert finished["stderr_preview"] == "ERR"
    assert finished["stdout_artifact"]["sha256"]
    assert finished["stderr_artifact"]["sha256"]

    stdout = client.get(f"/api/artifacts/{finished['stdout_artifact']['sha256']}")
    assert stdout.status_code == 200
    assert stdout.content == b"OUT"
    stderr = client.get(f"/api/artifacts/{finished['stderr_artifact']['sha256']}")
    assert stderr.content == b"ERR"

    events = client.get(f"/api/runs/{run_id}/events").json()
    types = [event["type"] for event in events]
    assert types[-4:] == [
        "action.requested",
        "action.approved",
        "action.started",
        "action.succeeded",
    ]
    assert events[-1]["payload"]["exit_code"] == 0
    assert events[-1]["payload"]["stdout_artifact"]["sha256"] == (
        finished["stdout_artifact"]["sha256"]
    )


def test_nonzero_exit_and_expected_exit_code(client: TestClient, tmp_path: Path) -> None:
    problem = tmp_path / "workspace"
    problem.mkdir()
    project = register_project(client, problem)
    run_id = create_running_run(client, str(project["name"]))

    action = create_action(
        client,
        run_id,
        str(project["id"]),
        [sys.executable, "-c", "import sys; sys.exit(7)"],
    )
    approve(client, str(action["id"]))
    client.post(f"/api/actions/{action['id']}/execute")
    failed = wait_terminal(client, str(action["id"]))
    assert failed["status"] == "failed"
    assert failed["exit_code"] == 7
    assert failed["error_type"] == "exit_code"

    expected = create_action(
        client,
        run_id,
        str(project["id"]),
        [sys.executable, "-c", "import sys; sys.exit(7)"],
        expected_exit_code=7,
    )
    approve(client, str(expected["id"]))
    client.post(f"/api/actions/{expected['id']}/execute")
    succeeded = wait_terminal(client, str(expected["id"]))
    assert succeeded["status"] == "succeeded"
    assert succeeded["exit_code"] == 7


def test_timeout_records_partial_output(client: TestClient, tmp_path: Path) -> None:
    root = tmp_path / "workspace"
    root.mkdir()
    project = register_project(client, root)
    run_id = create_running_run(client, str(project["name"]))
    action = create_action(
        client,
        run_id,
        str(project["id"]),
        [sys.executable, "-u", "-c", "import time; print('before'); time.sleep(5)"],
        timeout_seconds=1,
    )
    approve(client, str(action["id"]))
    client.post(f"/api/actions/{action['id']}/execute")
    finished = wait_terminal(client, str(action["id"]))
    assert finished["status"] == "timed_out"
    assert finished["timed_out"] is True
    assert finished["stdout_preview"].startswith("before")
    assert finished["stdout_artifact"]["sha256"]
    events = client.get(f"/api/runs/{run_id}/events").json()
    assert events[-1]["type"] == "action.timed_out"
    assert events[-1]["payload"]["timed_out"] is True


def test_reject_and_cancel_are_distinct(client: TestClient, tmp_path: Path) -> None:
    root = tmp_path / "workspace"
    root.mkdir()
    project = register_project(client, root)
    run_id = create_running_run(client, str(project["name"]))

    rejected = create_action(client, run_id, str(project["id"]), [sys.executable, "-c", "print(1)"])
    response = client.post(
        f"/api/actions/{rejected['id']}/reject",
        json={"note": "路径不对，拒绝执行"},
    )
    assert response.status_code == 200
    assert response.json()["status"] == "rejected"
    assert client.post(f"/api/actions/{rejected['id']}/execute").status_code == 409

    running = create_action(
        client,
        run_id,
        str(project["id"]),
        [sys.executable, "-c", "import time; time.sleep(10)"],
        timeout_seconds=30,
    )
    approve(client, str(running["id"]))
    assert client.post(f"/api/actions/{running['id']}/execute").status_code == 202
    time.sleep(0.1)
    cancelled = client.post(
        f"/api/actions/{running['id']}/cancel",
        json={"note": "测试取消；已核实没有需要保留的工作"},
    )
    assert cancelled.status_code == 200
    finished = wait_terminal(client, str(running["id"]))
    assert finished["status"] == "cancelled"
    assert finished["cancel_requested"] is True
    assert finished["cancel_note"] == "测试取消；已核实没有需要保留的工作"
    events = client.get(f"/api/runs/{run_id}/events").json()
    types = [event["type"] for event in events]
    assert "action.rejected" in types
    assert "action.cancel_requested" in types
    assert "action.cancelled" in types


def test_unapproved_tool_cwd_and_secret_are_rejected(
    client: TestClient,
    tmp_path: Path,
) -> None:
    root = tmp_path / "workspace"
    root.mkdir()
    disabled = register_project(client, root, name="未启用工具", tools=[])
    run_id = create_running_run(client, "未启用工具")
    response = client.post(
        f"/api/runs/{run_id}/actions",
        json={
            "project_id": disabled["id"],
            "argv": [sys.executable, "-c", "print(1)"],
            "purpose": "不应执行",
        },
    )
    assert response.status_code == 403

    sub = root / "sub"
    sub.mkdir()
    enabled = register_project(client, sub, name="启用工具")
    run_id = create_running_run(client, "启用工具")
    for cwd, code in (("..", 400), (str(root), 400)):
        response = client.post(
            f"/api/runs/{run_id}/actions",
            json={
                "project_id": enabled["id"],
                "argv": [sys.executable, "-c", "print(1)"],
                "cwd": cwd,
                "purpose": "越界测试",
            },
        )
        assert response.status_code == code, response.text

    secret = client.post(
        f"/api/runs/{run_id}/actions",
        json={
            "project_id": enabled["id"],
            "argv": [sys.executable, "-c", "print(1)", "--api-key=sk-abcdefghijkl"],
            "purpose": "密钥测试",
        },
    )
    assert secret.status_code == 400
    assert "密钥" in secret.json()["detail"]


def test_project_mismatch_is_rejected(client: TestClient, tmp_path: Path) -> None:
    root = tmp_path / "workspace"
    root.mkdir()
    project = register_project(client, root, name="A")
    run = client.post("/api/runs", json={"title": "mismatch", "project": "B"}).json()
    response = client.post(
        f"/api/runs/{run['id']}/actions",
        json={
            "project_id": project["id"],
            "argv": [sys.executable, "-c", "print(1)"],
            "purpose": "项目不一致",
        },
    )
    assert response.status_code == 409
    assert "不一致" in response.json()["detail"]


def test_invalid_policy_blocks_action_creation(
    client: TestClient,
    settings: Settings,
    tmp_path: Path,
) -> None:
    root = tmp_path / "workspace"
    root.mkdir()
    project = register_project(client, root)
    run_id = create_running_run(client, str(project["name"]))
    settings.policies_path.write_text("[projects]\nbad = [", encoding="utf-8")
    response = client.post(
        f"/api/runs/{run_id}/actions",
        json={
            "project_id": project["id"],
            "argv": [sys.executable, "-c", "print(1)"],
            "purpose": "策略无效",
        },
    )
    assert response.status_code == 409
    assert "策略" in response.json()["detail"]


def test_running_action_becomes_interrupted_after_restart(
    settings: Settings,
    tmp_path: Path,
) -> None:
    root = tmp_path / "workspace"
    root.mkdir()
    app = create_app(settings)
    with authenticated(app) as client:
        project = register_project(client, root)
        run_id = create_running_run(client, str(project["name"]))
        action = create_action(
            client,
            run_id,
            str(project["id"]),
            [sys.executable, "-c", "print(1)"],
        )
        stored = app.state.action_store.get(str(action["id"]))
        assert stored is not None
        app.state.action_store.save(
            stored.model_copy(update={"status": "running", "pid": 424242})
        )

    app = create_app(settings)
    with authenticated(app) as client:
        fetched = client.get(f"/api/actions/{action['id']}")
        assert fetched.status_code == 200
        assert fetched.json()["status"] == "interrupted"
        events = client.get(f"/api/runs/{run_id}/events").json()
        assert events[-1]["type"] == "action.interrupted"
        assert events[-1]["payload"]["status"] == "interrupted"
    assert app.state.recovered_action_ids == [action["id"]]
