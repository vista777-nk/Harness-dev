from __future__ import annotations

import hashlib
import io
import json
import os
import subprocess
import sys
import threading
import time
from pathlib import Path

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

import harness.actions as actions_module
import harness.workspaces as workspace_module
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


def register_workspace(
    client: TestClient,
    project_id: str,
    root: str,
    *,
    name: str = "target",
    kind: str = "windows_local",
    distro: str = "",
) -> dict[str, object]:
    response = client.post(
        "/api/workspaces",
        json={
            "project_id": project_id,
            "name": name,
            "kind": kind,
            "root": root,
            "distro": distro,
        },
    )
    assert response.status_code == 201, response.text
    return response.json()


def create_workspace_run(
    client: TestClient,
    workspace_id: str,
) -> str:
    run = client.post(
        "/api/runs",
        json={"title": "workspace action", "workspace_id": workspace_id},
    ).json()
    assert client.patch(
        f"/api/runs/{run['id']}", json={"status": "running"}
    ).status_code == 200
    return str(run["id"])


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
    assert [item["name"] for item in tools.json()] == [
        "run_command",
        "list_files",
        "read_file",
    ]
    assert all(item["approval_required"] is True for item in tools.json())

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


def _windows_pid_alive(pid: int) -> bool:
    import ctypes

    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    open_process = kernel32.OpenProcess
    open_process.argtypes = [ctypes.c_uint32, ctypes.c_bool, ctypes.c_uint32]
    open_process.restype = ctypes.c_void_p
    handle = open_process(0x00100000, False, pid)
    if not handle:
        return False
    try:
        wait = kernel32.WaitForSingleObject
        wait.argtypes = [ctypes.c_void_p, ctypes.c_uint32]
        wait.restype = ctypes.c_uint32
        return wait(handle, 0) == 0x102
    finally:
        close = kernel32.CloseHandle
        close.argtypes = [ctypes.c_void_p]
        close.restype = ctypes.c_bool
        close(handle)


@pytest.mark.skipif(
    sys.platform != "win32",
    reason="Windows Job Object process-tree test",
)
def test_cancel_terminates_windows_process_tree(
    client: TestClient,
    tmp_path: Path,
) -> None:
    root = tmp_path / "workspace"
    root.mkdir()
    project = register_project(client, root)
    run_id = create_running_run(client, str(project["name"]))
    code = (
        "import subprocess, sys, time\n"
        "child = subprocess.Popen("
        "[sys.executable, '-c', 'import time; time.sleep(60)'])\n"
        "open('child.pid', 'w').write(str(child.pid))\n"
        "time.sleep(60)\n"
    )
    action = create_action(
        client,
        run_id,
        str(project["id"]),
        [sys.executable, "-c", code],
        timeout_seconds=30,
    )
    approve(client, str(action["id"]))
    assert client.post(f"/api/actions/{action['id']}/execute").status_code == 202
    pid_file = root / "child.pid"
    deadline = time.monotonic() + 10.0
    while time.monotonic() < deadline and not pid_file.exists():
        time.sleep(0.05)
    assert pid_file.exists(), "父进程未写出子进程 pid"
    child_pid = int(pid_file.read_text(encoding="utf-8"))
    assert _windows_pid_alive(child_pid)

    response = client.post(
        f"/api/actions/{action['id']}/cancel",
        json={"note": "验证 Windows Job Object 终止进程树"},
    )
    assert response.status_code == 200
    finished = wait_terminal(client, str(action["id"]))
    assert finished["status"] == "cancelled"
    assert finished["stop_result"] == "process_tree_terminated"
    assert "已确认终止整棵进程树" in str(finished["error_detail"])
    assert not _windows_pid_alive(child_pid)


def _posix_pid_alive(pid: int) -> bool:
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    return True


@pytest.mark.skipif(
    sys.platform == "win32",
    reason="POSIX process-group test",
)
def test_cancel_terminates_posix_process_tree(
    client: TestClient,
    tmp_path: Path,
) -> None:
    root = tmp_path / "workspace"
    root.mkdir()
    project = register_project(client, root)
    run_id = create_running_run(client, str(project["name"]))
    code = (
        "import subprocess, sys, time\n"
        "child = subprocess.Popen("
        "[sys.executable, '-c', 'import time; time.sleep(60)'])\n"
        "open('child.pid', 'w').write(str(child.pid))\n"
        "time.sleep(60)\n"
    )
    action = create_action(
        client,
        run_id,
        str(project["id"]),
        [sys.executable, "-c", code],
        timeout_seconds=30,
    )
    approve(client, str(action["id"]))
    assert client.post(f"/api/actions/{action['id']}/execute").status_code == 202
    pid_file = root / "child.pid"
    deadline = time.monotonic() + 10.0
    while time.monotonic() < deadline and not pid_file.exists():
        time.sleep(0.05)
    assert pid_file.exists(), "父进程未写出子进程 pid"
    child_pid = int(pid_file.read_text(encoding="utf-8"))
    assert _posix_pid_alive(child_pid)

    response = client.post(
        f"/api/actions/{action['id']}/cancel",
        json={"note": "验证 POSIX 进程组终止"},
    )
    assert response.status_code == 200
    finished = wait_terminal(client, str(action["id"]))
    assert finished["status"] == "cancelled"
    assert finished["stop_result"] == "process_tree_terminated"
    assert "已确认终止整棵进程树" in str(finished["error_detail"])
    deadline = time.monotonic() + 5.0
    while time.monotonic() < deadline and _posix_pid_alive(child_pid):
        time.sleep(0.05)
    assert not _posix_pid_alive(child_pid)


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


class _FakePopen:
    """Minimal Popen replacement for WSL bridge tests."""

    finish_immediately = True
    stdout_data = b""
    stderr_data = b""
    exit_code = 0
    instances: list[_FakePopen] = []

    def __init__(self, argv: list[str], **kwargs: object) -> None:
        self.argv = argv
        self.kwargs = kwargs
        self.pid = 4242
        self.returncode: int | None = None
        self.stdout = io.BytesIO(type(self).stdout_data)
        self.stderr = io.BytesIO(type(self).stderr_data)
        self._done = threading.Event()
        type(self).instances.append(self)
        if type(self).finish_immediately:
            self.returncode = type(self).exit_code
            self._done.set()

    @classmethod
    def reset(
        cls,
        *,
        finish_immediately: bool = True,
        stdout_data: bytes = b"",
        stderr_data: bytes = b"",
        exit_code: int = 0,
    ) -> None:
        cls.finish_immediately = finish_immediately
        cls.stdout_data = stdout_data
        cls.stderr_data = stderr_data
        cls.exit_code = exit_code
        cls.instances = []

    def wait(self, timeout: float | None = None) -> int | None:
        if not self._done.wait(timeout):
            raise subprocess.TimeoutExpired(cmd=self.argv, timeout=timeout)
        return self.returncode

    def poll(self) -> int | None:
        return self.returncode

    def terminate(self) -> None:
        if self.returncode is None:
            self.returncode = -15
        self._done.set()

    def kill(self) -> None:
        if self.returncode is None:
            self.returncode = -9
        self._done.set()


@pytest.mark.skipif(
    sys.platform != "win32",
    reason="Windows Job Object binding fallback",
)
def test_windows_job_binding_failure_falls_back_to_direct_child() -> None:
    class _InvalidHandlePopen(_FakePopen):
        def __init__(self, argv: list[str], **kwargs: object) -> None:
            super().__init__(argv, **kwargs)
            self._handle = 0x1234

    process = _InvalidHandlePopen(["cmd.exe", "/c", "echo", "x"])
    target = actions_module._TargetCommand(
        workspace_id="",
        workspace_name="",
        target_kind="windows_local",
        target_root=".",
        target_distro="",
        cwd=".",
        resolved_executable="cmd.exe",
        spawn_argv=["cmd.exe", "/c", "echo", "x"],
        spawn_cwd=None,
        pid_scope="process",
    )
    guard = actions_module._ProcessGuard(process, target, wsl_path=None)
    assert guard.scope == "direct_child"
    assert guard.terminate() == "direct_child_terminated"
    guard.finish()


def _patch_wsl(
    monkeypatch: pytest.MonkeyPatch,
    *,
    resolved: str = "/usr/bin/python3",
    stop_ok: bool = True,
) -> tuple[list[list[str]], list[list[str]]]:
    calls: list[list[str]] = []
    stop_calls: list[list[str]] = []

    def fake_resolve(
        wsl_path: str,
        distro: str,
        cwd: str,
        executable: str,
    ) -> str:
        calls.append([wsl_path, distro, cwd, executable])
        return resolved

    def fake_stop(wsl_path: str, distro: str, pgid_path: str) -> bool:
        stop_calls.append([wsl_path, distro, pgid_path])
        return stop_ok

    monkeypatch.setattr(actions_module, "_resolve_wsl_executable", fake_resolve)
    monkeypatch.setattr(
        actions_module, "_terminate_wsl_process_group", fake_stop
    )
    monkeypatch.setattr(actions_module.subprocess, "Popen", _FakePopen)
    return calls, stop_calls


class _FakeSshTransport(workspace_module.SshTransport):
    """Return a fixed preflight result without opening a network connection."""

    def __init__(self, result: workspace_module._CommandResult) -> None:
        super().__init__(ssh_path="ssh.exe", sftp_path="sftp.exe")
        self.result = result
        self.preflight_calls: list[str] = []

    def ssh(
        self,
        workspace: workspace_module.Workspace,
        remote_command: str,
        *,
        timeout: float,
    ) -> workspace_module._CommandResult:
        self.preflight_calls.append(remote_command)
        return self.result


def register_ssh_workspace(
    client: TestClient,
    project_id: str,
    root: str,
    known_hosts: Path,
    *,
    name: str = "SSH 目标",
) -> dict[str, object]:
    response = client.post(
        "/api/workspaces",
        json={
            "project_id": project_id,
            "name": name,
            "kind": "ssh_remote",
            "root": root,
            "distro": "",
            "ssh": {
                "host": "lab.example",
                "port": 2222,
                "user": "researcher",
                "known_hosts": str(known_hosts),
            },
        },
    )
    assert response.status_code == 201, response.text
    return response.json()


def test_local_workspace_routes_action_to_workspace_root(
    client: TestClient,
    settings: Settings,
    tmp_path: Path,
) -> None:
    project_root = tmp_path / "project"
    project_root.mkdir()
    target_root = tmp_path / "target"
    target_root.mkdir()
    project = register_project(client, project_root)
    workspace = register_workspace(
        client,
        str(project["id"]),
        str(target_root),
        name="本机目标",
    )
    run_id = create_workspace_run(client, str(workspace["id"]))
    action = create_action(
        client,
        run_id,
        str(project["id"]),
        [
            sys.executable,
            "-c",
            (
                "import os, pathlib; print(os.getcwd()); "
                "pathlib.Path('marker.txt').write_text('ok')"
            ),
            "ARGV_MARKER",
        ],
    )
    assert action["workspace_id"] == workspace["id"]
    assert action["workspace_name"] == "本机目标"
    assert action["target_kind"] == "windows_local"
    assert action["target_root"] == str(target_root.resolve())
    assert action["target_distro"] == ""
    assert action["pid_scope"] == "process"
    assert action["cwd"] == str(target_root.resolve())

    approve(client, str(action["id"]))
    started = client.post(f"/api/actions/{action['id']}/execute")
    assert started.status_code == 202, started.text
    finished = wait_terminal(client, str(action["id"]))
    assert finished["status"] == "succeeded"
    assert finished["stop_result"] == ""
    assert (target_root / "marker.txt").read_text(encoding="utf-8") == "ok"
    assert not (project_root / "marker.txt").exists()
    assert finished["stdout_preview"].strip() == str(target_root.resolve())

    events = client.get(f"/api/runs/{run_id}/events").json()
    requested = next(event for event in events if event["type"] == "action.requested")
    assert requested["payload"]["workspace_id"] == workspace["id"]
    assert requested["payload"]["target_kind"] == "windows_local"
    started_event = next(event for event in events if event["type"] == "action.started")
    assert started_event["payload"]["target_root"] == str(target_root.resolve())
    finished_event = event = events[-1]
    assert event["type"] == "action.succeeded"
    assert finished_event["payload"]["workspace_id"] == workspace["id"]

    audit_records = [
        json.loads(line)
        for line in settings.audit_path.read_text(encoding="utf-8").splitlines()
    ]
    commands = [
        record for record in audit_records if record["action"] == "workspace.command"
    ]
    assert [record["phase"] for record in commands] == ["started", "finished"]
    assert commands[0]["result"] == "ok"
    assert commands[1]["result"] == "succeeded"
    assert all("ARGV_MARKER" not in json.dumps(record) for record in commands)
    assert all(record["workspace_id"] == workspace["id"] for record in commands)


def test_deleted_workspace_blocks_execute_after_approval(
    client: TestClient,
    tmp_path: Path,
) -> None:
    root = tmp_path / "project"
    root.mkdir()
    project = register_project(client, root)
    workspace = register_workspace(client, str(project["id"]), str(root))
    run_id = create_workspace_run(client, str(workspace["id"]))
    action = create_action(
        client,
        run_id,
        str(project["id"]),
        [sys.executable, "-c", "print(1)"],
    )
    approve(client, str(action["id"]))
    assert client.delete(f"/api/workspaces/{workspace['id']}").status_code == 200

    response = client.post(f"/api/actions/{action['id']}/execute")
    assert response.status_code == 404
    failed = wait_terminal(client, str(action["id"]))
    assert failed["status"] == "failed"
    assert failed["error_type"] == "workspace_not_found"


def test_wsl_workspace_uses_wrapper_and_terminates_process_group(
    settings: Settings,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    calls, stop_calls = _patch_wsl(monkeypatch)
    _FakePopen.reset(stdout_data=b"WSL output\n")
    app = create_app(settings, wsl_path="wsl.exe")
    with authenticated(app) as client:
        root = tmp_path / "project"
        root.mkdir()
        project = register_project(client, root)
        workspace = register_workspace(
            client,
            str(project["id"]),
            "/home/dev/project",
            name="WSL 目标",
            kind="wsl2",
            distro="Ubuntu-26.04",
        )
        run_id = create_workspace_run(client, str(workspace["id"]))
        action = create_action(
            client,
            run_id,
            str(project["id"]),
            ["python3", "-V"],
            cwd="sub",
        )
        assert action["target_kind"] == "wsl2"
        assert action["target_root"] == "/home/dev/project"
        assert action["target_distro"] == "Ubuntu-26.04"
        assert action["cwd"] == "/home/dev/project/sub"
        assert action["resolved_executable"] == "/usr/bin/python3"
        assert action["pid_scope"] == "wsl_bridge"

        approve(client, str(action["id"]))
        started = client.post(f"/api/actions/{action['id']}/execute")
        assert started.status_code == 202, started.text
        finished = wait_terminal(client, str(action["id"]))
        assert finished["status"] == "succeeded"
        assert finished["stdout_preview"] == "WSL output\n"

        assert len(_FakePopen.instances) == 1
        process = _FakePopen.instances[0]
        pgid_path = f"/tmp/harness-action-{action['id']}.pgid"
        assert process.argv == [
            "wsl.exe",
            "-d",
            "Ubuntu-26.04",
            "--cd",
            "/home/dev/project/sub",
            "--exec",
            "python3",
            "-I",
            "-c",
            actions_module._WSL_WRAPPER,
            pgid_path,
            "/usr/bin/python3",
            "-V",
        ]
        assert process.kwargs["cwd"] is None
        assert process.kwargs["shell"] is False
        environment = process.kwargs["env"]
        assert isinstance(environment, dict)
        assert environment["HARNESS_WORKSPACE_ID"] == workspace["id"]
        assert "HARNESS_RUN_ID/u" in environment["WSLENV"]
        assert calls[0] == [
            "wsl.exe",
            "Ubuntu-26.04",
            "/home/dev/project/sub",
            "python3",
        ]
        assert calls[1][3] == "/usr/bin/python3"

        events = client.get(f"/api/runs/{run_id}/events").json()
        started_event = next(
            event for event in events if event["type"] == "action.started"
        )
        assert started_event["payload"]["pid_scope"] == "wsl_bridge"
        assert started_event["payload"]["target_kind"] == "wsl2"
        assert started_event["payload"]["process_guard"] == "wsl_group"

        audit_records = [
            json.loads(line)
            for line in settings.audit_path.read_text(encoding="utf-8").splitlines()
        ]
        commands = [
            record
            for record in audit_records
            if record["action"] == "workspace.command"
        ]
        assert [record["phase"] for record in commands] == ["started", "finished"]
        assert commands[0]["kind"] == "wsl2"

        _FakePopen.reset(finish_immediately=False)
        cancel_action = create_action(
            client,
            run_id,
            str(project["id"]),
            ["python3", "-c", "import time; time.sleep(60)"],
        )
        approve(client, str(cancel_action["id"]))
        assert (
            client.post(f"/api/actions/{cancel_action['id']}/execute").status_code
            == 202
        )
        time.sleep(0.1)
        response = client.post(
            f"/api/actions/{cancel_action['id']}/cancel",
            json={"note": "测试取消 WSL 桥接"},
        )
        assert response.status_code == 200
        cancelled = wait_terminal(client, str(cancel_action["id"]))
        assert cancelled["status"] == "cancelled"
        assert cancelled["stop_result"] == "process_tree_terminated"
        assert "已确认终止 WSL 进程组" in str(cancelled["error_detail"])
        assert cancelled["pid_scope"] == "wsl_bridge"
        assert stop_calls == [
            [
                "wsl.exe",
                "Ubuntu-26.04",
                f"/tmp/harness-action-{cancel_action['id']}.pgid",
            ]
        ]

        events = client.get(f"/api/runs/{run_id}/events").json()
        assert events[-1]["type"] == "action.cancelled"
        assert events[-1]["payload"]["stop_result"] == "process_tree_terminated"
        audit_records = [
            json.loads(line)
            for line in settings.audit_path.read_text(encoding="utf-8").splitlines()
        ]
        finished_commands = [
            record
            for record in audit_records
            if record["action"] == "workspace.command"
            and record["phase"] == "finished"
        ]
        assert finished_commands[-1]["result"] == "cancelled"
        assert (
            finished_commands[-1]["stop_result"] == "process_tree_terminated"
        )


def test_wsl_workspace_rejects_bad_cwd_and_missing_wsl(
    settings: Settings,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _patch_wsl(monkeypatch)
    app = create_app(settings, wsl_path="wsl.exe")
    with authenticated(app) as client:
        root = tmp_path / "project"
        root.mkdir()
        project = register_project(client, root)
        workspace = register_workspace(
            client,
            str(project["id"]),
            "/home/dev/project",
            name="WSL 目标",
            kind="wsl2",
            distro="Ubuntu-26.04",
        )
        run_id = create_workspace_run(client, str(workspace["id"]))
        for cwd in ("..", "/etc", "\\home\\dev"):
            response = client.post(
                f"/api/runs/{run_id}/actions",
                json={
                    "project_id": project["id"],
                    "argv": ["python3", "-V"],
                    "cwd": cwd,
                    "purpose": "非法工作目录",
                },
            )
            assert response.status_code == 400, cwd

    unavailable = create_app(settings, wsl_path="")
    with authenticated(unavailable) as client:
        runs = client.get("/api/runs").json()
        run_id = next(
            item["id"] for item in runs if item["workspace_id"]
        )
        response = client.post(
            f"/api/runs/{run_id}/actions",
            json={
                "project_id": project["id"],
                "argv": ["python3", "-V"],
                "purpose": "WSL 不可用",
            },
        )
        assert response.status_code == 409
        assert "wsl.exe" in response.json()["detail"]


def test_wsl_timeout_marks_stop_result_unknown(
    settings: Settings,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _patch_wsl(monkeypatch, stop_ok=False)
    _FakePopen.reset(finish_immediately=False)
    app = create_app(settings, wsl_path="wsl.exe")
    with authenticated(app) as client:
        root = tmp_path / "project"
        root.mkdir()
        project = register_project(client, root)
        workspace = register_workspace(
            client,
            str(project["id"]),
            "/home/dev/project",
            name="WSL 目标",
            kind="wsl2",
            distro="Ubuntu-26.04",
        )
        run_id = create_workspace_run(client, str(workspace["id"]))
        action = create_action(
            client,
            run_id,
            str(project["id"]),
            ["python3", "-c", "import time; time.sleep(60)"],
            timeout_seconds=1,
        )
        approve(client, str(action["id"]))
        assert client.post(f"/api/actions/{action['id']}/execute").status_code == 202
        finished = wait_terminal(client, str(action["id"]))
        assert finished["status"] == "timed_out"
        assert finished["timed_out"] is True
        assert finished["stop_result"] == "unknown"
        assert "停止结果未知" in finished["error_detail"]


def test_ssh_workspace_preflights_then_runs_quoted_argv(
    settings: Settings,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(actions_module.subprocess, "Popen", _FakePopen)
    _FakePopen.reset(stdout_data=b"remote ok\n")
    transport = _FakeSshTransport(
        workspace_module._CommandResult(
            0,
            "cwd=/srv/app/sub\nroot=/srv/app\nexecutable=/usr/bin/python3\n",
            "",
        )
    )
    app = create_app(settings, ssh_transport=transport)
    with authenticated(app) as client:
        root = tmp_path / "project"
        root.mkdir()
        known_hosts = tmp_path / "known_hosts"
        known_hosts.write_text("lab.example ssh-ed25519 AAAA\n", encoding="utf-8")
        project = register_project(client, root)
        workspace = register_ssh_workspace(
            client,
            str(project["id"]),
            "/srv/app",
            known_hosts,
        )
        run_id = create_workspace_run(client, str(workspace["id"]))
        action = create_action(
            client,
            run_id,
            str(project["id"]),
            ["python3", "-V", "x; touch /tmp/pwn", "with space"],
            cwd="sub",
        )
        assert action["target_kind"] == "ssh_remote"
        assert action["target_root"] == "/srv/app"
        assert action["cwd"] == "/srv/app/sub"
        assert action["resolved_executable"] == "python3"
        assert action["pid_scope"] == "ssh_client"
        assert transport.preflight_calls == []

        approve(client, str(action["id"]))
        started = client.post(f"/api/actions/{action['id']}/execute")
        assert started.status_code == 202, started.text
        finished = wait_terminal(client, str(action["id"]))
        assert finished["status"] == "succeeded"
        assert finished["cwd"] == "/srv/app/sub"
        assert finished["resolved_executable"] == "/usr/bin/python3"
        assert finished["stdout_preview"] == "remote ok\n"

        assert len(transport.preflight_calls) == 1
        preflight = transport.preflight_calls[0]
        assert "'/srv/app/sub'" in preflight
        assert "'/srv/app'" in preflight
        assert "'python3'" in preflight

        assert len(_FakePopen.instances) == 1
        process = _FakePopen.instances[0]
        assert process.argv[0] == "ssh.exe"
        assert "StrictHostKeyChecking=yes" in process.argv
        assert "StrictHostKeyChecking=no" not in process.argv
        assert "-i" not in process.argv
        assert process.argv[process.argv.index("-p") + 1] == "2222"
        assert process.argv[process.argv.index("-l") + 1] == "researcher"
        remote = process.argv[-1]
        assert remote.startswith("/bin/sh -c ")
        assert "'/srv/app/sub'" in remote
        assert "'/usr/bin/python3'" in remote
        assert "'x; touch /tmp/pwn'" in remote
        assert "'with space'" in remote
        assert process.kwargs["cwd"] is None
        assert process.kwargs["shell"] is False
        environment = process.kwargs["env"]
        assert isinstance(environment, dict)
        assert environment["HARNESS_WORKSPACE_ID"] == workspace["id"]

        events = client.get(f"/api/runs/{run_id}/events").json()
        started_event = next(
            event for event in events if event["type"] == "action.started"
        )
        assert started_event["payload"]["pid_scope"] == "ssh_client"
        assert started_event["payload"]["target_kind"] == "ssh_remote"
        assert started_event["payload"]["process_guard"] == "ssh_client"

        audit_records = [
            json.loads(line)
            for line in settings.audit_path.read_text(encoding="utf-8").splitlines()
        ]
        commands = [
            record
            for record in audit_records
            if record["action"] == "workspace.command"
        ]
        assert [record["phase"] for record in commands] == ["started", "finished"]
        assert commands[0]["kind"] == "ssh_remote"
        assert all("touch /tmp/pwn" not in json.dumps(record) for record in commands)


def test_ssh_connection_loss_after_start_marks_remote_stop_unknown(
    settings: Settings,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(actions_module.subprocess, "Popen", _FakePopen)
    _FakePopen.reset(
        stderr_data=b"Connection to lab.example closed by remote host.\n",
        exit_code=255,
    )
    transport = _FakeSshTransport(
        workspace_module._CommandResult(
            0,
            "cwd=/srv/app\nroot=/srv/app\nexecutable=/usr/bin/python3\n",
            "",
        )
    )
    app = create_app(settings, ssh_transport=transport)
    with authenticated(app) as client:
        root = tmp_path / "project"
        root.mkdir()
        known_hosts = tmp_path / "known_hosts"
        known_hosts.write_text("lab.example ssh-ed25519 AAAA\n", encoding="utf-8")
        project = register_project(client, root)
        workspace = register_ssh_workspace(
            client, str(project["id"]), "/srv/app", known_hosts
        )
        run_id = create_workspace_run(client, str(workspace["id"]))
        action = create_action(
            client,
            run_id,
            str(project["id"]),
            ["python3", "-c", "print('slow')"],
        )
        approve(client, str(action["id"]))
        assert client.post(f"/api/actions/{action['id']}/execute").status_code == 202
        finished = wait_terminal(client, str(action["id"]))
        assert finished["status"] == "failed"
        assert finished["error_type"] == "ssh_unreachable"
        assert finished["stop_result"] == "unknown"
        assert "没有自动重连" in finished["error_detail"]


@pytest.mark.parametrize(
    ("returncode", "stderr", "expected_status", "error_type"),
    [
        (2, "", 400, "workspace_cwd_invalid"),
        (
            255,
            "researcher@lab.example: Permission denied (publickey).\n",
            502,
            "ssh_auth_failed",
        ),
        (255, "Host key verification failed.\n", 502, "ssh_host_key_mismatch"),
    ],
)
def test_ssh_preflight_failures_do_not_start_a_process(
    settings: Settings,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    returncode: int,
    stderr: str,
    expected_status: int,
    error_type: str,
) -> None:
    monkeypatch.setattr(actions_module.subprocess, "Popen", _FakePopen)
    _FakePopen.reset()
    transport = _FakeSshTransport(
        workspace_module._CommandResult(returncode, "", stderr)
    )
    app = create_app(settings, ssh_transport=transport)
    with authenticated(app) as client:
        root = tmp_path / "project"
        root.mkdir()
        known_hosts = tmp_path / "known_hosts"
        known_hosts.write_text("lab.example ssh-ed25519 AAAA\n", encoding="utf-8")
        project = register_project(client, root)
        workspace = register_ssh_workspace(
            client, str(project["id"]), "/srv/app", known_hosts
        )
        run_id = create_workspace_run(client, str(workspace["id"]))
        action = create_action(
            client,
            run_id,
            str(project["id"]),
            ["python3", "-V"],
        )
        approve(client, str(action["id"]))
        response = client.post(f"/api/actions/{action['id']}/execute")
        assert response.status_code == expected_status, response.text
        failed = wait_terminal(client, str(action["id"]))
        assert failed["status"] == "failed"
        assert failed["error_type"] == error_type
        assert _FakePopen.instances == []

        audit_records = [
            json.loads(line)
            for line in settings.audit_path.read_text(encoding="utf-8").splitlines()
        ]
        commands = [
            record
            for record in audit_records
            if record["action"] == "workspace.command"
        ]
        assert [record["phase"] for record in commands] == ["preflight"]
        assert commands[0]["result"] == "failed"


def test_ssh_cancel_terminates_local_client_and_marks_remote_unknown(
    settings: Settings,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(actions_module.subprocess, "Popen", _FakePopen)
    _FakePopen.reset(finish_immediately=False)
    transport = _FakeSshTransport(
        workspace_module._CommandResult(
            0,
            "cwd=/srv/app\nroot=/srv/app\nexecutable=/usr/bin/python3\n",
            "",
        )
    )
    app = create_app(settings, ssh_transport=transport)
    with authenticated(app) as client:
        root = tmp_path / "project"
        root.mkdir()
        known_hosts = tmp_path / "known_hosts"
        known_hosts.write_text("lab.example ssh-ed25519 AAAA\n", encoding="utf-8")
        project = register_project(client, root)
        workspace = register_ssh_workspace(
            client, str(project["id"]), "/srv/app", known_hosts
        )
        run_id = create_workspace_run(client, str(workspace["id"]))
        action = create_action(
            client,
            run_id,
            str(project["id"]),
            ["python3", "-c", "import time; time.sleep(60)"],
        )
        approve(client, str(action["id"]))
        assert client.post(f"/api/actions/{action['id']}/execute").status_code == 202
        time.sleep(0.1)
        response = client.post(
            f"/api/actions/{action['id']}/cancel",
            json={"note": "测试取消 SSH 客户端"},
        )
        assert response.status_code == 200
        cancelled = wait_terminal(client, str(action["id"]))
        assert cancelled["status"] == "cancelled"
        assert cancelled["pid_scope"] == "ssh_client"
        assert cancelled["stop_result"] == "unknown"
        assert "远端进程可能仍在运行" in cancelled["error_detail"]


def create_file_action(
    client: TestClient,
    run_id: str,
    project_id: str,
    tool: str,
    path: str,
) -> dict[str, object]:
    response = client.post(
        f"/api/runs/{run_id}/actions",
        json={
            "project_id": project_id,
            "tool": tool,
            "path": path,
            "purpose": "T-018 只读文件工具",
        },
    )
    assert response.status_code == 201, response.text
    return response.json()


def execute_file_action(
    client: TestClient,
    action_id: str,
) -> dict[str, object]:
    approve(client, action_id)
    response = client.post(f"/api/actions/{action_id}/execute")
    assert response.status_code == 202, response.text
    return wait_terminal(client, action_id)


def test_file_tool_actions_list_read_and_deny_secrets(
    client: TestClient,
    tmp_path: Path,
    settings: Settings,
) -> None:
    root = tmp_path / "read-workspace"
    (root / "notes").mkdir(parents=True)
    (root / "notes" / "a.txt").write_bytes(b"hello file\n")
    (root / "top.txt").write_bytes(b"top\n")
    (root / ".env").write_bytes(b"TOKEN=secret\n")
    (root / ".git").mkdir()
    (root / ".git" / "config").write_bytes(b"[core]\n")
    project = register_project(
        client,
        root,
        name="只读项目",
        tools=["list_files", "read_file"],
    )
    workspace = register_workspace(
        client, str(project["id"]), str(root.resolve())
    )
    run_id = create_workspace_run(client, str(workspace["id"]))

    listing_action = create_file_action(
        client, run_id, str(project["id"]), "list_files", "."
    )
    assert listing_action["tool"] == "list_files"
    assert listing_action["path"] == "."
    assert listing_action["argv"] == []
    assert listing_action["status"] == "pending_approval"
    listing = execute_file_action(client, str(listing_action["id"]))
    assert listing["status"] == "succeeded"
    assert listing["exit_code"] == 0
    assert listing["file_artifact"] is not None
    assert listing["file_artifact"]["name"].endswith("listing.json")
    names = [entry["name"] for entry in listing["file_entries"]]
    assert "notes" in names
    assert "top.txt" in names
    assert ".git" not in names
    assert "entries" in str(listing["file_preview"])

    read_action = create_file_action(
        client, run_id, str(project["id"]), "read_file", "notes/a.txt"
    )
    read = execute_file_action(client, str(read_action["id"]))
    assert read["status"] == "succeeded"
    assert read["file_preview"] == "hello file\n"
    assert read["file_size"] == len(b"hello file\n")
    assert read["file_sha256"] == hashlib.sha256(b"hello file\n").hexdigest()
    assert str(read["resolved_path"]).endswith("a.txt")
    assert read["file_artifact"] is not None
    artifact = client.get(f"/api/artifacts/{read['file_artifact']['sha256']}")
    assert artifact.status_code == 200
    assert artifact.content == b"hello file\n"

    denied_action = create_file_action(
        client, run_id, str(project["id"]), "read_file", ".env"
    )
    denied = execute_file_action(client, str(denied_action["id"]))
    assert denied["status"] == "failed"
    assert denied["error_type"] == "workspace_file_sensitive"
    assert denied["file_artifact"] is None

    records = [
        json.loads(line)
        for line in settings.audit_path.read_text(encoding="utf-8").splitlines()
    ]
    transfers = [
        record for record in records if record["action"] == "workspace.transfer"
    ]
    assert transfers
    assert all(
        record["authorization"] == "action_approved" for record in transfers
    )
    assert "hello file" not in json.dumps(records, ensure_ascii=False)


def test_file_action_requires_bound_workspace_and_enabled_tool(
    client: TestClient,
    tmp_path: Path,
) -> None:
    root = tmp_path / "read-workspace"
    root.mkdir()
    project = register_project(
        client,
        root,
        name="只读项目",
        tools=["list_files", "read_file"],
    )
    run_id = create_running_run(client, str(project["name"]))
    response = client.post(
        f"/api/runs/{run_id}/actions",
        json={
            "project_id": project["id"],
            "tool": "list_files",
            "path": ".",
            "purpose": "没有绑定工作区",
        },
    )
    assert response.status_code == 409
    assert "工作区" in response.json()["detail"]

    command_root = tmp_path / "command-workspace"
    command_root.mkdir()
    command_project = register_project(
        client,
        command_root,
        name="仅命令项目",
        tools=["run_command"],
    )
    workspace = register_workspace(
        client,
        str(command_project["id"]),
        str(command_root.resolve()),
        name="命令目标",
    )
    command_run = create_workspace_run(client, str(workspace["id"]))
    rejected = client.post(
        f"/api/runs/{command_run}/actions",
        json={
            "project_id": command_project["id"],
            "tool": "read_file",
            "path": "top.txt",
            "purpose": "未启用工具",
        },
    )
    assert rejected.status_code == 403
    assert "tool_not_allowed" in rejected.json()["detail"] or "未启用" in rejected.json()["detail"]


def test_file_action_fails_when_workspace_was_removed(
    client: TestClient,
    tmp_path: Path,
) -> None:
    root = tmp_path / "read-workspace"
    root.mkdir()
    (root / "top.txt").write_bytes(b"top\n")
    project = register_project(
        client,
        root,
        name="只读项目",
        tools=["read_file"],
    )
    workspace = register_workspace(
        client, str(project["id"]), str(root.resolve())
    )
    run_id = create_workspace_run(client, str(workspace["id"]))
    action = create_file_action(
        client, run_id, str(project["id"]), "read_file", "top.txt"
    )
    approve(client, str(action["id"]))
    assert (
        client.delete(f"/api/workspaces/{workspace['id']}").status_code == 200
    )
    response = client.post(f"/api/actions/{action['id']}/execute")
    assert response.status_code == 404
    fetched = client.get(f"/api/actions/{action['id']}").json()
    assert fetched["status"] == "failed"
    assert fetched["error_type"] == "workspace_not_found"
