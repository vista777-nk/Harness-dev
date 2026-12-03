from __future__ import annotations

import json
import sqlite3
from pathlib import Path

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

import harness.workspaces as workspace_module
from harness.audit import AuditLog
from harness.config import Settings, utc_now
from harness.models import ProjectCreate, RunCreate, Workspace, WorkspaceCreate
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
    assert body["capabilities"]["run"] is False
    assert body["capabilities"]["read"] is False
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
        {"version": 2, "workspaces": []},
        {"version": 1, "workspaces": [], "extra": True},
        {"version": 1, "workspaces": {}},
    ):
        settings.workspaces_path.write_text(json.dumps(payload), encoding="utf-8")
        with pytest.raises(WorkspaceError) as excinfo:
            registry.list()
        assert excinfo.value.http_status == 500
        assert excinfo.value.error_type == "workspace_registry_invalid"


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
