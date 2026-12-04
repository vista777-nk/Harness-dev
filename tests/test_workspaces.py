from __future__ import annotations

import json
import re
import sqlite3
from pathlib import Path

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

import harness.workspaces as workspace_module
from harness.audit import AuditLog
from harness.config import Settings, utc_now
from harness.models import (
    ProjectCreate,
    RunCreate,
    SshTarget,
    Workspace,
    WorkspaceCreate,
    WorkspaceFileRequest,
)
from harness.projects import ProjectRegistry
from harness.store import RunStore
from harness.workspaces import (
    WorkspaceError,
    WorkspaceProbeService,
    WorkspaceRegistry,
    WorkspaceService,
)


def _create_project(client: TestClient, tmp_path: Path) -> dict[str, object]:
    root = tmp_path / "project"
    root.mkdir(exist_ok=True)
    response = client.post(
        "/api/projects",
        json={"name": "研究", "root": str(root), "allowed_tools": []},
    )
    assert response.status_code == 201
    payload: dict[str, object] = response.json()
    return payload


def _create_workspace(
    client: TestClient,
    project_id: str,
    root: Path,
    *,
    name: str = "本机",
) -> dict[str, object]:
    response = client.post(
        "/api/workspaces",
        json={
            "project_id": project_id,
            "name": name,
            "kind": "windows_local",
            "root": str(root),
        },
    )
    assert response.status_code == 201, response.text
    payload: dict[str, object] = response.json()
    return payload


def test_workspace_endpoints_require_session(anon_client: TestClient) -> None:
    assert anon_client.get("/api/workspaces").status_code == 401
    assert (
        anon_client.post(
            "/api/workspaces",
            json={
                "project_id": "a" * 32,
                "name": "x",
                "kind": "windows_local",
                "root": "C:\\x",
            },
        ).status_code
        == 401
    )
    assert anon_client.get(f"/api/workspaces/{'a' * 32}").status_code == 401
    assert anon_client.delete(f"/api/workspaces/{'a' * 32}").status_code == 401
    assert (
        anon_client.post(f"/api/workspaces/{'a' * 32}/probe").status_code == 401
    )
    for suffix in ("files/list", "files/read"):
        assert (
            anon_client.post(
                f"/api/workspaces/{'a' * 32}/{suffix}",
                json={"path": ".", "authorize": True},
            ).status_code
            == 401
        )


def test_create_list_probe_and_delete_local_workspace(
    client: TestClient,
    tmp_path: Path,
    settings: Settings,
) -> None:
    project = _create_project(client, tmp_path)
    workspace = _create_workspace(client, str(project["id"]), tmp_path / "project")

    assert len(str(workspace["id"])) == 32
    assert workspace["kind"] == "windows_local"
    assert workspace["distro"] == ""
    assert workspace["root"] == str((tmp_path / "project").resolve())

    listed = client.get("/api/workspaces")
    assert listed.status_code == 200
    assert [item["id"] for item in listed.json()] == [workspace["id"]]
    filtered = client.get(
        "/api/workspaces",
        params={"project_id": str(project["id"])},
    )
    assert [item["id"] for item in filtered.json()] == [workspace["id"]]
    assert client.get("/api/workspaces", params={"project_id": "b" * 32}).json() == []

    fetched = client.get(f"/api/workspaces/{workspace['id']}")
    assert fetched.status_code == 200
    assert fetched.json()["name"] == "本机"

    probe = client.post(f"/api/workspaces/{workspace['id']}/probe")
    assert probe.status_code == 200
    body = probe.json()
    assert body["reachable"] is True
    assert body["root_exists"] is True
    assert body["error_type"] == ""
    assert body["os"]
    assert body["capabilities"]["probe"] is True
    assert body["capabilities"]["run"] is True
    assert body["capabilities"]["read"] is True
    assert body["capabilities"]["write"] is False

    audit_lines = [
        json.loads(line)
        for line in settings.audit_path.read_text(encoding="utf-8").splitlines()
    ]
    actions = [line["action"] for line in audit_lines]
    assert "workspace.added" in actions
    assert "workspace.probe" in actions
    assert all("token" not in json.dumps(line) for line in audit_lines)

    deleted = client.delete(f"/api/workspaces/{workspace['id']}")
    assert deleted.status_code == 200
    assert client.get("/api/workspaces").json() == []
    assert (tmp_path / "project").is_dir()
    removed_actions = [
        json.loads(line)["action"]
        for line in settings.audit_path.read_text(encoding="utf-8").splitlines()
    ]
    assert "workspace.removed" in removed_actions


def test_workspace_validation_errors(client: TestClient, tmp_path: Path) -> None:
    missing_project = client.post(
        "/api/workspaces",
        json={
            "project_id": "c" * 32,
            "name": "x",
            "kind": "windows_local",
            "root": str(tmp_path),
        },
    )
    assert missing_project.status_code == 404

    project = _create_project(client, tmp_path)
    project_id = str(project["id"])

    ssh = client.post(
        "/api/workspaces",
        json={
            "project_id": project_id,
            "name": "远端",
            "kind": "ssh_remote",
            "root": "/srv/project",
        },
    )
    assert ssh.status_code == 400

    relative = client.post(
        "/api/workspaces",
        json={
            "project_id": project_id,
            "name": "相对",
            "kind": "windows_local",
            "root": "relative/path",
        },
    )
    assert relative.status_code == 400

    local_distro = client.post(
        "/api/workspaces",
        json={
            "project_id": project_id,
            "name": "本机带发行版",
            "kind": "windows_local",
            "root": str(tmp_path),
            "distro": "Ubuntu",
        },
    )
    assert local_distro.status_code == 400

    wsl_without_distro = client.post(
        "/api/workspaces",
        json={
            "project_id": project_id,
            "name": "WSL 缺发行版",
            "kind": "wsl2",
            "root": "/home/dev/project",
        },
    )
    assert wsl_without_distro.status_code == 400

    for root in ("relative", "/", "/home/../etc", "\\home\\dev"):
        invalid = client.post(
            "/api/workspaces",
            json={
                "project_id": project_id,
                "name": f"WSL {root}",
                "kind": "wsl2",
                "root": root,
                "distro": "Ubuntu",
            },
        )
        assert invalid.status_code == 400, root

    first = _create_workspace(client, project_id, tmp_path)
    duplicate = client.post(
        "/api/workspaces",
        json={
            "project_id": project_id,
            "name": str(first["name"]).upper(),
            "kind": "windows_local",
            "root": str(tmp_path),
        },
    )
    assert duplicate.status_code == 409

    for response in (
        client.get(f"/api/workspaces/{'d' * 32}"),
        client.delete(f"/api/workspaces/{'d' * 32}"),
        client.post(f"/api/workspaces/{'d' * 32}/probe"),
    ):
        assert response.status_code == 404

    extra = client.post(
        "/api/workspaces",
        json={
            "project_id": project_id,
            "name": "多余字段",
            "kind": "windows_local",
            "root": str(tmp_path),
            "unknown": True,
        },
    )
    assert extra.status_code == 422


def test_wsl2_accepts_posix_root_without_requiring_it_to_exist(
    client: TestClient,
    tmp_path: Path,
) -> None:
    project = _create_project(client, tmp_path)
    response = client.post(
        "/api/workspaces",
        json={
            "project_id": project["id"],
            "name": "WSL 开发",
            "kind": "wsl2",
            "root": "/home/researcher/project",
            "distro": "Ubuntu-26.04",
        },
    )
    assert response.status_code == 201, response.text
    body = response.json()
    assert body["root"] == "/home/researcher/project"
    assert body["distro"] == "Ubuntu-26.04"


def test_registry_rejects_corrupt_files(settings: Settings) -> None:
    projects = ProjectRegistry(settings.projects_path)
    registry = WorkspaceRegistry(settings.workspaces_path, projects)
    for payload in (
        {"version": 3, "workspaces": []},
        {"version": 2, "workspaces": [], "extra": True},
        {"version": 2, "workspaces": {}},
    ):
        settings.workspaces_path.write_text(json.dumps(payload), encoding="utf-8")
        with pytest.raises(WorkspaceError) as excinfo:
            registry.list()
        assert excinfo.value.http_status == 500
        assert excinfo.value.error_type == "workspace_registry_invalid"


def test_registry_loads_version_1_workspaces(
    settings: Settings,
    tmp_path: Path,
) -> None:
    projects = ProjectRegistry(settings.projects_path)
    root = tmp_path / "project"
    root.mkdir()
    project = projects.create(
        ProjectCreate(name="旧版", root=str(root), allowed_tools=[])
    )
    now = utc_now()
    settings.workspaces_path.write_text(
        json.dumps(
            {
                "version": 1,
                "workspaces": [
                    {
                        "id": "e" * 32,
                        "project_id": project.id,
                        "name": "旧版本机",
                        "kind": "windows_local",
                        "root": str(root),
                        "distro": "",
                        "created_at": now,
                        "updated_at": now,
                    }
                ],
            }
        ),
        encoding="utf-8",
    )
    registry = WorkspaceRegistry(settings.workspaces_path, projects)
    workspaces = registry.list()
    assert len(workspaces) == 1
    assert workspaces[0].name == "旧版本机"
    assert workspaces[0].ssh is None


def _workspace(kind: str = "wsl2", root: str = "/home/dev/project") -> Workspace:
    now = utc_now()
    return Workspace(
        id="b" * 32,
        project_id="a" * 32,
        name="dev",
        kind=kind,  # type: ignore[arg-type]
        root=root,
        distro="Ubuntu-26.04",
        created_at=now,
        updated_at=now,
    )


def _ssh_workspace() -> Workspace:
    now = utc_now()
    return Workspace(
        id="c" * 32,
        project_id="a" * 32,
        name="lab",
        kind="ssh_remote",
        root="/srv/project",
        distro="",
        ssh=SshTarget(
            host="lab.example",
            port=2222,
            user="researcher",
            known_hosts="C:\\Users\\researcher\\.ssh\\known_hosts",
        ),
        created_at=now,
        updated_at=now,
    )


def test_wsl_probe_reports_missing_wsl() -> None:
    result = WorkspaceProbeService(wsl_path="").probe(_workspace())
    assert result.reachable is False
    assert result.root_exists is False
    assert result.error_type == "wsl_unavailable"
    assert result.capabilities.probe is False


def test_wsl_probe_parses_fixed_script_output(monkeypatch: pytest.MonkeyPatch) -> None:
    calls: list[list[str]] = []

    def fake_run(
        argv: list[str],
        *,
        timeout: float,
        cwd: Path | None = None,
    ) -> workspace_module._CommandResult:
        calls.append(argv)
        if argv[-1] == "/home/dev/project":
            return workspace_module._CommandResult(0, "", "")
        return workspace_module._CommandResult(
            0,
            "\n".join(
                [
                    "os=Linux",
                    "arch=x86_64",
                    "shell=/bin/bash",
                    "distro=Ubuntu 26.04 LTS",
                    "python=Python 3.13.7",
                    "git=git version 2.43.0",
                ]
            ),
            "",
        )

    monkeypatch.setattr(workspace_module, "_run_command", fake_run)
    result = WorkspaceProbeService(wsl_path="wsl.exe").probe(_workspace())

    assert result.reachable is True
    assert result.root_exists is True
    assert result.os == "Linux"
    assert result.arch == "x86_64"
    assert result.distro == "Ubuntu 26.04 LTS"
    assert result.python == "Python 3.13.7"
    assert result.git == "git version 2.43.0"
    assert result.capabilities.probe is True
    assert result.capabilities.git is True
    assert len(calls) == 2


def test_wsl_probe_failure_paths(monkeypatch: pytest.MonkeyPatch) -> None:
    def failed(
        argv: list[str],
        *,
        timeout: float,
        cwd: Path | None = None,
    ) -> workspace_module._CommandResult:
        return workspace_module._CommandResult(1, "", "distribution not found")

    monkeypatch.setattr(workspace_module, "_run_command", failed)
    result = WorkspaceProbeService(wsl_path="wsl.exe").probe(_workspace())
    assert result.error_type == "wsl_probe_failed"
    assert "distribution not found" in result.error_detail

    def timed_out(
        argv: list[str],
        *,
        timeout: float,
        cwd: Path | None = None,
    ) -> workspace_module._CommandResult:
        return workspace_module._CommandResult(None, "", "", timed_out=True)

    monkeypatch.setattr(workspace_module, "_run_command", timed_out)
    timeout_result = WorkspaceProbeService(wsl_path="wsl.exe").probe(_workspace())
    assert timeout_result.error_type == "workspace_probe_timeout"

    def missing_root(
        argv: list[str],
        *,
        timeout: float,
        cwd: Path | None = None,
    ) -> workspace_module._CommandResult:
        if argv[-1] == "/home/dev/project":
            return workspace_module._CommandResult(1, "", "")
        return workspace_module._CommandResult(0, "os=Linux\n", "")

    monkeypatch.setattr(workspace_module, "_run_command", missing_root)
    root_result = WorkspaceProbeService(wsl_path="wsl.exe").probe(_workspace())
    assert root_result.reachable is False
    assert root_result.root_exists is False
    assert root_result.error_type == "workspace_root_not_found"


def test_ssh_quoting_handles_spaces_and_quotes() -> None:
    assert workspace_module._sh_quote("a'b c") == "'a'\\''b c'"
    assert (
        workspace_module._sftp_quote('a"b\\c d')
        == '"a\\"b\\\\c d"'
    )


def test_ssh_transfer_errors_distinguish_auth_from_path_permission() -> None:
    auth = workspace_module._CommandResult(
        255,
        "",
        "researcher@lab.example: Permission denied (publickey,password).",
    )
    with pytest.raises(WorkspaceError) as auth_error:
        WorkspaceService._raise_sftp_failure(auth, "远端目录读取")
    assert auth_error.value.error_type == "ssh_auth_failed"

    denied = workspace_module._CommandResult(
        1,
        "",
        "Couldn't canonicalize: Permission denied",
    )
    with pytest.raises(WorkspaceError) as path_error:
        WorkspaceService._raise_sftp_failure(denied, "远端目录读取")
    assert path_error.value.error_type == "workspace_permission_denied"


def test_ssh_probe_uses_strict_host_keys_and_reports_read(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    calls: list[tuple[list[str], str | None]] = []

    def fake_run(
        argv: list[str],
        *,
        timeout: float,
        cwd: Path | None = None,
        stdin_text: str | None = None,
    ) -> workspace_module._CommandResult:
        calls.append((argv, stdin_text))
        if argv[0] == "sftp.exe":
            return workspace_module._CommandResult(0, "/home/researcher\n", "")
        return workspace_module._CommandResult(
            0,
            "\n".join(
                [
                    "os=Linux",
                    "arch=x86_64",
                    "shell=/bin/bash",
                    "distro=Ubuntu 24.04 LTS",
                    "python=Python 3.12.3",
                    "git=git version 2.43.0",
                    "root_exists=1",
                ]
            ),
            "",
        )

    monkeypatch.setattr(workspace_module, "_run_command", fake_run)
    service = WorkspaceProbeService(
        ssh_path="ssh.exe",
        sftp_path="sftp.exe",
    )
    result = service.probe(_ssh_workspace())

    assert result.reachable is True
    assert result.root_exists is True
    assert result.error_type == ""
    assert result.distro == "Ubuntu 24.04 LTS"
    assert result.capabilities.probe is True
    assert result.capabilities.read is True
    assert result.capabilities.run is True
    assert result.capabilities.git is True

    ssh_argv = calls[0][0]
    joined = " ".join(ssh_argv)
    assert "StrictHostKeyChecking=yes" in joined
    assert "BatchMode=yes" in joined
    assert "PreferredAuthentications=publickey" in joined
    assert "StrictHostKeyChecking=no" not in joined
    assert "UserKnownHostsFile=C:\\Users\\researcher\\.ssh\\known_hosts" in joined
    assert ssh_argv[-2] == "lab.example"
    assert ssh_argv[ssh_argv.index("-l") + 1] == "researcher"
    assert "uname -s" in ssh_argv[-1]
    assert calls[1][1] == 'cd "/srv/project"\npwd\n'


def test_ssh_run_argv_quotes_each_remote_word() -> None:
    transport = workspace_module.SshTransport(ssh_path="ssh.exe")
    argv = transport.run_argv(
        _ssh_workspace(),
        cwd="/srv/project/sub",
        executable="/usr/bin/python3",
        argv=[
            "/usr/bin/python3",
            "-c",
            "print('a b')",
            "x; rm -rf /tmp/x",
        ],
    )
    remote = argv[-1]
    assert argv[0] == "ssh.exe"
    assert remote.startswith("/bin/sh -c ")
    assert "sh '/srv/project/sub' '/usr/bin/python3' '-c'" in remote
    assert "'x; rm -rf /tmp/x'" in remote
    assert "'print('\\''a b'\\'')'" in remote
    assert "StrictHostKeyChecking=yes" in argv
    assert "BatchMode=yes" in argv
    assert "-i" not in argv


def test_ssh_probe_failure_paths(monkeypatch: pytest.MonkeyPatch) -> None:
    def host_key_failure(
        argv: list[str],
        *,
        timeout: float,
        cwd: Path | None = None,
        stdin_text: str | None = None,
    ) -> workspace_module._CommandResult:
        return workspace_module._CommandResult(
            255,
            "",
            "Host key verification failed.",
        )

    monkeypatch.setattr(workspace_module, "_run_command", host_key_failure)
    result = WorkspaceProbeService(
        ssh_path="ssh.exe",
        sftp_path="sftp.exe",
    ).probe(_ssh_workspace())
    assert result.reachable is False
    assert result.error_type == "ssh_host_key_mismatch"

    def auth_failure(
        argv: list[str],
        *,
        timeout: float,
        cwd: Path | None = None,
        stdin_text: str | None = None,
    ) -> workspace_module._CommandResult:
        return workspace_module._CommandResult(
            255,
            "",
            "researcher@lab.example: Permission denied (publickey).",
        )

    monkeypatch.setattr(workspace_module, "_run_command", auth_failure)
    auth_result = WorkspaceProbeService(
        ssh_path="ssh.exe",
        sftp_path="sftp.exe",
    ).probe(_ssh_workspace())
    assert auth_result.error_type == "ssh_auth_failed"

    def sftp_failure(
        argv: list[str],
        *,
        timeout: float,
        cwd: Path | None = None,
        stdin_text: str | None = None,
    ) -> workspace_module._CommandResult:
        if argv[0] == "sftp.exe":
            return workspace_module._CommandResult(1, "", "subsystem request failed")
        return workspace_module._CommandResult(0, "os=Linux\nroot_exists=1\n", "")

    monkeypatch.setattr(workspace_module, "_run_command", sftp_failure)
    sftp_result = WorkspaceProbeService(
        ssh_path="ssh.exe",
        sftp_path="sftp.exe",
    ).probe(_ssh_workspace())
    assert sftp_result.reachable is True
    assert sftp_result.root_exists is True
    assert sftp_result.error_type == "sftp_unavailable"
    assert sftp_result.capabilities.read is False

    missing = WorkspaceProbeService(ssh_path="", sftp_path="sftp.exe").probe(
        _ssh_workspace()
    )
    assert missing.error_type == "ssh_unavailable"


def test_ssh_workspace_registration_validates_known_hosts(
    client: TestClient,
    tmp_path: Path,
) -> None:
    project = _create_project(client, tmp_path)
    project_id = str(project["id"])
    known_hosts = tmp_path / "known_hosts"
    known_hosts.write_text("lab.example ssh-ed25519 AAAA\n", encoding="utf-8")

    missing = client.post(
        "/api/workspaces",
        json={
            "project_id": project_id,
            "name": "远端缺配置",
            "kind": "ssh_remote",
            "root": "/srv/project",
        },
    )
    assert missing.status_code == 400
    assert missing.json()["detail"].startswith("SSH 工作区必须填写")

    missing_file = client.post(
        "/api/workspaces",
        json={
            "project_id": project_id,
            "name": "远端缺 known_hosts",
            "kind": "ssh_remote",
            "root": "/srv/project",
            "ssh": {
                "host": "lab.example",
                "port": 2222,
                "user": "researcher",
                "known_hosts": str(tmp_path / "missing"),
            },
        },
    )
    assert missing_file.status_code == 400

    created = client.post(
        "/api/workspaces",
        json={
            "project_id": project_id,
            "name": "实验室",
            "kind": "ssh_remote",
            "root": "/srv/project",
            "ssh": {
                "host": "lab.example",
                "port": 2222,
                "user": "researcher",
                "known_hosts": str(known_hosts),
            },
        },
    )
    assert created.status_code == 201, created.text
    body = created.json()
    assert body["kind"] == "ssh_remote"
    assert body["root"] == "/srv/project"
    assert body["ssh"]["host"] == "lab.example"
    assert body["ssh"]["port"] == 2222
    assert body["ssh"]["user"] == "researcher"
    assert body["ssh"]["known_hosts"] == str(known_hosts.resolve())


def _ssh_service(
    settings: Settings,
    tmp_path: Path,
) -> tuple[WorkspaceService, Workspace]:
    projects = ProjectRegistry(settings.projects_path)
    root = tmp_path / "project"
    root.mkdir(exist_ok=True)
    project = projects.create(
        ProjectCreate(name="远端项目", root=str(root), allowed_tools=[])
    )
    known_hosts = tmp_path / "known_hosts"
    known_hosts.write_text("lab.example ssh-ed25519 AAAA\n", encoding="utf-8")
    service = WorkspaceService(
        WorkspaceRegistry(settings.workspaces_path, projects),
        WorkspaceProbeService(ssh_path="ssh.exe", sftp_path="sftp.exe"),
        AuditLog(settings.audit_path),
    )
    workspace = service.create(
        WorkspaceCreate(
            project_id=project.id,
            name="远端",
            kind="ssh_remote",
            root="/srv/project",
            ssh=SshTarget(
                host="lab.example",
                port=2222,
                user="researcher",
                known_hosts=str(known_hosts),
            ),
        )
    )
    return service, workspace


def test_ssh_list_files_is_bounded_and_audited(
    settings: Settings,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    calls: list[list[str]] = []

    def fake_run(
        argv: list[str],
        *,
        timeout: float,
        cwd: Path | None = None,
        stdin_text: str | None = None,
    ) -> workspace_module._CommandResult:
        if argv[0] == "ssh.exe":
            return workspace_module._CommandResult(0, "/srv/project/sub\n", "")
        commands = (stdin_text or "").splitlines()
        calls.append(commands)
        if commands == ['cd "/srv/project/sub"']:
            return workspace_module._CommandResult(0, "", "")
        if commands == ['ls -l "/srv/project/sub"']:
            return workspace_module._CommandResult(
                0,
                "\n".join(
                    [
                        "drwxr-xr-x    2 researcher researchers     4096 Dec  4 10:00 raw",
                        "-rw-r--r--    1 researcher researchers        5 Dec  4 10:00 data.txt",
                        (
                            "lrwxrwxrwx    1 researcher researchers"
                            "        4 Dec  4 10:00 link -> data.txt"
                        ),
                    ]
                ),
                "",
            )
        return workspace_module._CommandResult(1, "", "unexpected")

    monkeypatch.setattr(workspace_module, "_run_command", fake_run)
    service, workspace = _ssh_service(settings, tmp_path)
    listing = service.list_files(
        workspace.id,
        WorkspaceFileRequest(path="sub", authorize=True),
    )

    assert listing.path == "/srv/project/sub"
    assert [entry.name for entry in listing.entries] == [
        "raw",
        "data.txt",
        "link",
    ]
    assert listing.entries[0].kind == "directory"
    assert listing.entries[1].size == 5
    assert listing.entries[2].kind == "symlink"
    assert listing.truncated is False

    records = [
        json.loads(line)
        for line in settings.audit_path.read_text(encoding="utf-8").splitlines()
    ]
    transfer = [record for record in records if record["action"] == "workspace.transfer"]
    assert transfer[-1]["operation"] == "list"
    assert transfer[-1]["result"] == "ok"
    assert transfer[-1]["host"] == "lab.example"
    assert transfer[-1]["path"] == "/srv/project/sub"
    assert "content" not in transfer[-1]
    assert "secret" not in transfer[-1]


def test_ssh_file_operations_require_authorization_and_stay_in_root(
    settings: Settings,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    calls: list[list[str]] = []

    def fake_run(
        argv: list[str],
        *,
        timeout: float,
        cwd: Path | None = None,
        stdin_text: str | None = None,
    ) -> workspace_module._CommandResult:
        calls.append((stdin_text or "").splitlines())
        if argv[0] == "ssh.exe":
            return workspace_module._CommandResult(0, "/etc/passwd\n", "")
        return workspace_module._CommandResult(0, "", "")

    monkeypatch.setattr(workspace_module, "_run_command", fake_run)
    service, workspace = _ssh_service(settings, tmp_path)

    with pytest.raises(WorkspaceError) as denied:
        service.list_files(
            workspace.id,
            WorkspaceFileRequest(path="sub", authorize=False),
        )
    assert denied.value.error_type == "workspace_authorization_required"
    assert calls == []

    with pytest.raises(WorkspaceError) as escaped:
        service.list_files(
            workspace.id,
            WorkspaceFileRequest(path="/etc", authorize=True),
        )
    assert escaped.value.error_type == "workspace_path_outside_root"
    assert calls == []

    with pytest.raises(WorkspaceError) as symlink:
        service.list_files(
            workspace.id,
            WorkspaceFileRequest(path="sub/link", authorize=True),
        )
    assert symlink.value.error_type == "workspace_path_outside_root"

    records = [
        json.loads(line)
        for line in settings.audit_path.read_text(encoding="utf-8").splitlines()
    ]
    transfer = [record for record in records if record["action"] == "workspace.transfer"]
    assert transfer[-1]["operation"] == "list"
    assert transfer[-1]["result"] == "failed"
    assert transfer[-1]["error_type"] == "workspace_path_outside_root"


def test_sftp_list_parser_accepts_masked_permission_bits() -> None:
    entries = workspace_module._parse_sftp_entries(
        "-rw-******    ? 1000     1000        29068 Oct 10 10:37 00-导论讲义.md\r\n",
        "/srv/project/学习笔记",
    )
    assert len(entries) == 1
    assert entries[0].name == "00-导论讲义.md"
    assert entries[0].path == "/srv/project/学习笔记/00-导论讲义.md"
    assert entries[0].kind == "file"
    assert entries[0].size == 29068


def test_ssh_read_file_enforces_text_and_size_limits(
    settings: Settings,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    payload = b"hello"
    downloaded: list[Path] = []

    def fake_run(
        argv: list[str],
        *,
        timeout: float,
        cwd: Path | None = None,
        stdin_text: str | None = None,
    ) -> workspace_module._CommandResult:
        if argv[0] == "ssh.exe":
            remote = argv[-1]
            if "/srv/project/data.txt" in remote:
                return workspace_module._CommandResult(0, "/srv/project/data.txt\n", "")
            if "/srv/project/big.bin" in remote:
                return workspace_module._CommandResult(0, "/srv/project/big.bin\n", "")
            return workspace_module._CommandResult(0, "/srv/project/binary.txt\n", "")
        commands = (stdin_text or "").splitlines()
        if commands == ['cd "/srv/project/data.txt"']:
            return workspace_module._CommandResult(1, "", "not a directory")
        if commands == ['cd "/srv/project/big.bin"']:
            return workspace_module._CommandResult(1, "", "not a directory")
        if commands == ['cd "/srv/project/binary.txt"']:
            return workspace_module._CommandResult(1, "", "not a directory")
        if commands == ['cd "/srv/project"', 'ls -l "data.txt"']:
            return workspace_module._CommandResult(
                0,
                "-rw-r--r-- 1 researcher researchers 5 Dec 4 10:00 data.txt\n",
                "",
            )
        if commands == ['cd "/srv/project"', 'ls -l "big.bin"']:
            return workspace_module._CommandResult(
                0,
                f"-rw-r--r-- 1 researcher researchers {300000} Dec 4 10:00 big.bin\n",
                "",
            )
        if commands == ['cd "/srv/project"', 'ls -l "binary.txt"']:
            return workspace_module._CommandResult(
                0,
                "-rw-r--r-- 1 researcher researchers 5 Dec 4 10:00 binary.txt\n",
                "",
            )
        if commands and commands[0].startswith("get "):
            match = re.fullmatch(r'get ".*" "(.*)"', commands[0])
            assert match is not None
            target = Path(match.group(1))
            downloaded.append(target)
            target.write_bytes(b"\x00abc" if "binary" in commands[0] else payload)
            return workspace_module._CommandResult(0, "", "")
        return workspace_module._CommandResult(1, "", "unexpected")

    monkeypatch.setattr(workspace_module, "_run_command", fake_run)
    service, workspace = _ssh_service(settings, tmp_path)

    content = service.read_file(
        workspace.id,
        WorkspaceFileRequest(path="data.txt", authorize=True),
    )
    assert content.content == "hello"
    assert content.size == 5
    assert len(content.sha256) == 64
    assert downloaded and not downloaded[0].exists()

    with pytest.raises(WorkspaceError) as too_large:
        service.read_file(
            workspace.id,
            WorkspaceFileRequest(path="big.bin", authorize=True),
        )
    assert too_large.value.error_type == "workspace_file_too_large"

    with pytest.raises(WorkspaceError) as binary:
        service.read_file(
            workspace.id,
            WorkspaceFileRequest(path="binary.txt", authorize=True),
        )
    assert binary.value.error_type == "workspace_file_binary"


def test_service_audits_without_secrets(settings: Settings, tmp_path: Path) -> None:
    projects = ProjectRegistry(settings.projects_path)
    root = tmp_path / "project"
    root.mkdir()
    project = projects.create(
        ProjectCreate(name="审计", root=str(root), allowed_tools=[])
    )
    service = WorkspaceService(
        WorkspaceRegistry(settings.workspaces_path, projects),
        WorkspaceProbeService(wsl_path=""),
        AuditLog(settings.audit_path),
    )
    workspace = service.create(
        WorkspaceCreate(
            project_id=project.id,
            name="本机",
            kind="windows_local",
            root=str(root),
        )
    )
    service.delete(workspace.id)
    records = [
        json.loads(line)
        for line in settings.audit_path.read_text(encoding="utf-8").splitlines()
    ]
    assert [record["action"] for record in records] == [
        "workspace.added",
        "workspace.removed",
    ]
    for record in records:
        assert record["workspace_id"] == workspace.id
        assert record["project_id"] == project.id
        assert "secret" not in record
        assert "passphrase" not in record


def test_runs_record_workspace_and_inherit_project(
    client: TestClient,
    app: FastAPI,
    tmp_path: Path,
) -> None:
    project = _create_project(client, tmp_path)
    workspace = _create_workspace(client, str(project["id"]), tmp_path / "project")

    created = client.post(
        "/api/runs",
        json={
            "title": "workspace task 工作区任务",
            "workspace_id": workspace["id"],
        },
    )
    assert created.status_code == 201, created.text
    run = created.json()
    assert run["workspace_id"] == workspace["id"]
    assert run["project"] == project["name"]

    fetched = client.get(f"/api/runs/{run['id']}")
    assert fetched.status_code == 200
    assert fetched.json()["workspace_id"] == workspace["id"]

    mismatch = client.post(
        "/api/runs",
        json={
            "title": "冲突项目",
            "project": "另一个项目",
            "workspace_id": workspace["id"],
        },
    )
    assert mismatch.status_code == 409

    unknown = client.post(
        "/api/runs",
        json={"title": "未知工作区", "workspace_id": "e" * 32},
    )
    assert unknown.status_code == 404

    app.state.memory.sync(app.state.store, app.state.event_log)
    search = client.get("/api/memory/search", params={"q": "workspace"})
    assert search.status_code == 200
    hits = search.json()["hits"]
    run_hits = [hit for hit in hits if hit["run_id"] == run["id"]]
    assert run_hits
    assert all(hit["workspace_id"] == workspace["id"] for hit in run_hits)

    timeline = client.get("/api/memory/timeline")
    entries = [entry for entry in timeline.json()["entries"] if entry["run_id"] == run["id"]]
    assert entries[0]["workspace_id"] == workspace["id"]


def test_store_migrates_old_runs_table(tmp_path: Path) -> None:
    db_path = tmp_path / "old.db"
    connection = sqlite3.connect(db_path)
    connection.execute(
        """
        CREATE TABLE runs (
            id TEXT PRIMARY KEY,
            title TEXT NOT NULL,
            project TEXT,
            model TEXT,
            status TEXT NOT NULL,
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL,
            metadata TEXT NOT NULL DEFAULT '{}'
        )
        """
    )
    connection.commit()
    connection.close()

    store = RunStore(db_path)
    run = store.create_run(
        RunCreate(title="迁移后任务", workspace_id="f" * 32)
    )
    assert run.workspace_id == "f" * 32
    fetched = store.get_run(run.id)
    assert fetched is not None
    assert fetched.workspace_id == "f" * 32


def _local_service(
    settings: Settings,
    tmp_path: Path,
) -> tuple[WorkspaceService, Workspace, Path]:
    projects = ProjectRegistry(settings.projects_path)
    root = tmp_path / "project"
    root.mkdir(exist_ok=True)
    project = projects.create(
        ProjectCreate(name="本机项目", root=str(root), allowed_tools=[])
    )
    service = WorkspaceService(
        WorkspaceRegistry(settings.workspaces_path, projects),
        WorkspaceProbeService(),
        AuditLog(settings.audit_path),
    )
    workspace = service.create(
        WorkspaceCreate(
            project_id=project.id,
            name="本机只读",
            kind="windows_local",
            root=str(root),
        )
    )
    return service, workspace, root


def test_local_list_and_read_apply_exclusions_and_sensitive_rules(
    settings: Settings,
    tmp_path: Path,
) -> None:
    service, workspace, root = _local_service(settings, tmp_path)
    (root / "notes").mkdir()
    (root / "notes" / "a.txt").write_bytes("hello 本地\n".encode())
    (root / ".env").write_text("TOKEN=secret\n", encoding="utf-8")
    (root / "id_rsa").write_text("PRIVATE\n", encoding="utf-8")
    (root / ".git").mkdir()
    (root / ".git" / "config").write_text("[core]\n", encoding="utf-8")
    (root / "node_modules").mkdir()
    (root / "node_modules" / "x.js").write_text("x\n", encoding="utf-8")
    (root / "binary.dat").write_bytes(b"\x00\x01\x02")
    (root / "big.txt").write_text("a" * (256 * 1024 + 1), encoding="utf-8")
    (tmp_path / "outside.txt").write_text("outside\n", encoding="utf-8")

    listing = service.list_files(
        workspace.id,
        WorkspaceFileRequest(path=".", authorize=True),
    )
    names = [entry.name for entry in listing.entries]
    assert "notes" in names
    assert ".env" in names
    assert ".git" not in names
    assert "node_modules" not in names

    content = service.read_file(
        workspace.id,
        WorkspaceFileRequest(path="notes/a.txt", authorize=True),
    )
    assert content.content == "hello 本地\n"
    assert content.size == len(content.content.encode("utf-8"))
    assert re.fullmatch(r"[a-f0-9]{64}", content.sha256)

    for path, code in [
        (".env", "workspace_file_sensitive"),
        ("id_rsa", "workspace_file_sensitive"),
        (".git/config", "workspace_path_excluded"),
        ("node_modules/x.js", "workspace_path_excluded"),
        ("../outside.txt", "workspace_path_outside_root"),
        ("binary.dat", "workspace_file_binary"),
        ("big.txt", "workspace_file_too_large"),
    ]:
        with pytest.raises(WorkspaceError) as excinfo:
            service.read_file(
                workspace.id,
                WorkspaceFileRequest(path=path, authorize=True),
            )
        assert excinfo.value.error_type == code, path

    records = [
        json.loads(line)
        for line in settings.audit_path.read_text(encoding="utf-8").splitlines()
    ]
    transfer = [
        record for record in records if record["action"] == "workspace.transfer"
    ]
    assert transfer[-1]["operation"] == "read"
    assert transfer[-1]["result"] == "failed"
    assert transfer[-1]["error_type"] == "workspace_file_too_large"
    assert "content" not in transfer[-1]
    assert "TOKEN=secret" not in json.dumps(records, ensure_ascii=False)


def _wsl_service(
    settings: Settings,
    tmp_path: Path,
) -> tuple[WorkspaceService, Workspace]:
    projects = ProjectRegistry(settings.projects_path)
    root = tmp_path / "project"
    root.mkdir(exist_ok=True)
    project = projects.create(
        ProjectCreate(name="WSL 项目", root=str(root), allowed_tools=[])
    )
    service = WorkspaceService(
        WorkspaceRegistry(settings.workspaces_path, projects),
        WorkspaceProbeService(wsl_path="wsl.exe"),
        AuditLog(settings.audit_path),
    )
    workspace = service.create(
        WorkspaceCreate(
            project_id=project.id,
            name="WSL 只读",
            kind="wsl2",
            root="/home/dev/project",
            distro="Ubuntu-26.04",
        )
    )
    return service, workspace


def test_wsl_file_operations_use_fixed_script_and_parse_json(
    settings: Settings,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    calls: list[list[str]] = []

    def fake_run(
        argv: list[str],
        *,
        timeout: float,
        cwd: Path | None = None,
        stdin_text: str | None = None,
    ) -> workspace_module._CommandResult:
        calls.append(argv)
        mode = argv[-2]
        if mode == "list":
            return workspace_module._CommandResult(
                0,
                json.dumps(
                    {
                        "path": "/home/dev/project",
                        "entries": [
                            {
                                "name": "a.txt",
                                "path": "/home/dev/project/a.txt",
                                "kind": "file",
                                "size": 1,
                            }
                        ],
                        "truncated": False,
                    }
                ),
                "",
            )
        return workspace_module._CommandResult(
            0,
            json.dumps(
                {
                    "path": "/home/dev/project/a.txt",
                    "size": 1,
                    "sha256": "a" * 64,
                    "content": "x",
                }
            ),
            "",
        )

    monkeypatch.setattr(workspace_module, "_run_command", fake_run)
    service, workspace = _wsl_service(settings, tmp_path)

    listing = service.list_files(
        workspace.id,
        WorkspaceFileRequest(path=".", authorize=True),
    )
    assert listing.path == "/home/dev/project"
    assert [entry.name for entry in listing.entries] == ["a.txt"]

    content = service.read_file(
        workspace.id,
        WorkspaceFileRequest(path="a.txt", authorize=True),
    )
    assert content.content == "x"
    assert content.size == 1

    assert calls[0][0] == "wsl.exe"
    assert calls[0][1:5] == [
        "-d",
        "Ubuntu-26.04",
        "--exec",
        "/usr/bin/python3",
    ]
    assert calls[0][-3:] == ["/home/dev/project", "list", "."]
    assert calls[1][-3:] == ["/home/dev/project", "read", "a.txt"]
    assert "realpath" in calls[0][-4]
    assert "workspace_file_sensitive" in calls[0][-4]


def test_wsl_file_operations_reject_malformed_payloads(
    settings: Settings,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def fake_run(
        argv: list[str],
        *,
        timeout: float,
        cwd: Path | None = None,
        stdin_text: str | None = None,
    ) -> workspace_module._CommandResult:
        return workspace_module._CommandResult(
            0,
            json.dumps(
                {
                    "path": "/home/dev/project",
                    "entries": [{"name": "a.txt"}],
                }
            ),
            "",
        )

    monkeypatch.setattr(workspace_module, "_run_command", fake_run)
    service, workspace = _wsl_service(settings, tmp_path)
    with pytest.raises(WorkspaceError) as excinfo:
        service.list_files(
            workspace.id,
            WorkspaceFileRequest(path=".", authorize=True),
        )
    assert excinfo.value.error_type == "workspace_transfer_failed"

    def fake_error(
        argv: list[str],
        *,
        timeout: float,
        cwd: Path | None = None,
        stdin_text: str | None = None,
    ) -> workspace_module._CommandResult:
        return workspace_module._CommandResult(
            0,
            json.dumps(
                {
                    "error": "workspace_path_excluded",
                    "detail": "路径位于默认排除目录内。",
                }
            ),
            "",
        )

    monkeypatch.setattr(workspace_module, "_run_command", fake_error)
    with pytest.raises(WorkspaceError) as excluded:
        service.read_file(
            workspace.id,
            WorkspaceFileRequest(path=".git/config", authorize=True),
        )
    assert excluded.value.error_type == "workspace_path_excluded"

    records = [
        json.loads(line)
        for line in settings.audit_path.read_text(encoding="utf-8").splitlines()
    ]
    transfers = [
        record for record in records if record["action"] == "workspace.transfer"
    ]
    assert transfers[-1]["result"] == "failed"
    assert transfers[-1]["error_type"] == "workspace_path_excluded"
