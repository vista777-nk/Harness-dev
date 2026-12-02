from __future__ import annotations

import contextlib
import subprocess
from collections.abc import Iterator
from pathlib import Path

import httpx
from fastapi.testclient import TestClient

from harness.app import create_app
from harness.config import Settings
from tests.conftest import TEST_BASE_URL, TEST_TOKEN

GITEA_TOKEN = "synthetic-gitea-write-token-015b"
PROJECT_NAME = "pilot sandbox"
REMOTE_URL = "http://127.0.0.1:13000/RZTL/pilot-sandbox.git"

STATUS_DIRTY = """# branch.oid 1111111111111111111111111111111111111111
# branch.head main
# branch.upstream origin/main
# branch.ab +2 -1
1 .M N... 100644 100644 100644 abc abc docs/readme.md
? notes.txt
"""

STATUS_CLEAN = """# branch.oid 1111111111111111111111111111111111111111
# branch.head main
# branch.upstream origin/main
# branch.ab +0 -0
"""

LOG_LINE = (
    "abc1234\x00Initial import\x00Lab Researcher\x00"
    "2026-12-02T09:00:00+08:00"
)

DIFFSTAT = " docs/readme.md | 2 +-\n 1 file changed, 1 insertion(+), 1 deletion(-)\n"
DIFF_TEXT = "diff --git a/docs/readme.md b/docs/readme.md\n-old\n+new\n"


class MemoryBackend:
    def __init__(self) -> None:
        self.values: dict[str, str] = {}

    def get(self, credential_id: str) -> str | None:
        return self.values.get(credential_id)

    def set(self, credential_id: str, secret: str) -> None:
        self.values[credential_id] = secret

    def delete(self, credential_id: str) -> bool:
        return self.values.pop(credential_id, None) is not None


class FakeGit:
    def __init__(self) -> None:
        self.calls: list[tuple[list[str], Path, dict[str, str], float]] = []
        self.remote_url = REMOTE_URL
        self.status_text = STATUS_DIRTY
        self.clean = False
        self.unsafe_config = ""
        self.clone_creates = True

    def __call__(
        self,
        argv: list[str],
        cwd: Path,
        env: dict[str, str],
        timeout: float,
    ) -> subprocess.CompletedProcess[str]:
        self.calls.append((list(argv), cwd, dict(env), timeout))
        args = self._subcommand(argv)
        command = args[0] if args else ""
        if command == "clone":
            destination = Path(args[-1])
            if self.clone_creates:
                destination.mkdir(parents=True, exist_ok=True)
                (destination / ".git").mkdir(exist_ok=True)
            return self._result(argv, 0, "", f"Cloning into '{destination}'...\n")
        if command == "config":
            if "--local" in args:
                return self._result(argv, 0, self.unsafe_config, "")
            if "--get-all" in args:
                return self._result(argv, 0, self.remote_url + "\n", "")
            return self._result(argv, 1, "", "")
        if command == "status":
            return self._result(argv, 0, STATUS_CLEAN if self.clean else self.status_text, "")
        if command == "log":
            return self._result(argv, 0, LOG_LINE + "\n", "")
        if command == "diff":
            if self.clean:
                return self._result(argv, 0, "", "")
            if "--stat" in args:
                return self._result(argv, 0, DIFFSTAT, "")
            if any(arg in args for arg in ("--no-color",)):
                return self._result(argv, 0, DIFF_TEXT, "")
            return self._result(argv, 0, "", "")
        if command == "fetch":
            return self._result(argv, 0, "", "From 127.0.0.1:13000\n")
        if command == "merge":
            return self._result(argv, 0, "Updating abc..def\nFast-forward\n", "")
        return self._result(argv, 1, "", f"unexpected command: {args}\n")

    @staticmethod
    def _subcommand(argv: list[str]) -> list[str]:
        index = 1
        while index < len(argv):
            if argv[index] == "-c":
                index += 2
                continue
            return argv[index:]
        return []

    @staticmethod
    def _result(
        argv: list[str],
        returncode: int,
        stdout: str,
        stderr: str,
    ) -> subprocess.CompletedProcess[str]:
        return subprocess.CompletedProcess(
            argv,
            returncode,
            stdout=stdout,
            stderr=stderr,
        )

    def command(self, name: str) -> list[list[str]]:
        return [
            argv
            for argv, _, _, _ in self.calls
            if self._subcommand(argv)[:1] == [name]
        ]


@contextlib.contextmanager
def client_for(
    settings: Settings,
    fake: FakeGit,
    backend: MemoryBackend,
) -> Iterator[TestClient]:
    app = create_app(
        settings,
        credential_backend=backend,
        gitea_transport=httpx.MockTransport(
            lambda _: httpx.Response(500, json={"message": "unused"})
        ),
        git_runner=fake,
    )
    with TestClient(app, base_url=TEST_BASE_URL) as client:
        client.headers.update({"Authorization": f"Bearer {TEST_TOKEN}"})
        yield client


def register_project(client: TestClient, tmp_path: Path) -> dict[str, object]:
    root = tmp_path / "pilot-sandbox"
    root.mkdir()
    (root / ".git").mkdir()
    response = client.post(
        "/api/projects",
        json={
            "name": PROJECT_NAME,
            "root": str(root),
            "allowed_tools": [],
        },
    )
    assert response.status_code == 201
    return response.json()


def save_token(client: TestClient) -> None:
    client.app.state.credentials.save("gitea", "lab", GITEA_TOKEN, "Lab Gitea")


def test_workspace_routes_require_session(settings: Settings) -> None:
    fake = FakeGit()
    app = create_app(
        settings,
        credential_backend=MemoryBackend(),
        git_runner=fake,
    )
    with TestClient(app, base_url=TEST_BASE_URL) as anon:
        assert anon.get("/api/gitea/workspaces").status_code == 401
        assert anon.get(f"/api/gitea/workspaces/{'a' * 32}").status_code == 401
        assert anon.post(f"/api/gitea/workspaces/{'a' * 32}/fetch").status_code == 401
        assert anon.post(f"/api/gitea/workspaces/{'a' * 32}/pull").status_code == 401
        assert (
            anon.post(
                "/api/gitea/repos/RZTL/pilot-sandbox/clone",
                json={
                    "destination": str(settings.home / "clone"),
                    "project_name": "clone",
                },
            ).status_code
            == 401
        )


def test_list_status_and_diff_are_redacted(settings: Settings) -> None:
    fake = FakeGit()
    backend = MemoryBackend()
    with client_for(settings, fake, backend) as client:
        project = register_project(client, settings.home)
        save_token(client)

        listed = client.get("/api/gitea/workspaces")
        assert listed.status_code == 200
        body = listed.json()
        assert body["warnings"] == []
        assert len(body["workspaces"]) == 1
        summary = body["workspaces"][0]
        assert summary["project_id"] == project["id"]
        assert summary["full_name"] == "RZTL/pilot-sandbox"
        assert summary["remote_url"] == REMOTE_URL
        assert summary["branch"] == "main"
        assert summary["ahead"] == 2
        assert summary["behind"] == 1
        assert summary["dirty"] is True
        assert summary["change_count"] == 2
        assert summary["last_commit"] == "abc1234"

        status = client.get(f"/api/gitea/workspaces/{project['id']}")
        assert status.status_code == 200
        detail = status.json()
        assert [item["path"] for item in detail["changes"]] == [
            "docs/readme.md",
            "notes.txt",
        ]
        assert detail["changes"][0]["code"] == ".M"
        assert detail["changes"][1]["kind"] == "untracked"
        assert "docs/readme.md" in detail["diffstat"]
        assert detail["changes_truncated"] is False

        diff = client.get(f"/api/gitea/workspaces/{project['id']}/diff")
        assert diff.status_code == 200
        expected_diff = DIFF_TEXT.rstrip() + "\n" + DIFF_TEXT.rstrip()
        assert diff.json()["diff"] == expected_diff
        assert GITEA_TOKEN not in listed.text + status.text + diff.text


def test_clone_injects_token_only_into_child_environment(
    settings: Settings,
    tmp_path: Path,
) -> None:
    fake = FakeGit()
    backend = MemoryBackend()
    destination = tmp_path / "checkout" / "pilot-sandbox"
    destination.parent.mkdir()
    with client_for(settings, fake, backend) as client:
        save_token(client)
        response = client.post(
            "/api/gitea/repos/RZTL/pilot-sandbox/clone",
            json={
                "destination": str(destination),
                "project_name": "cloned pilot",
                "allow_run_command": True,
            },
        )

    assert response.status_code == 201
    assert GITEA_TOKEN not in response.text
    body = response.json()
    assert body["project"]["name"] == "cloned pilot"
    assert body["project"]["allowed_tools"] == ["run_command"]
    assert Path(body["project"]["root"]) == destination.resolve()
    assert body["workspace"]["full_name"] == "RZTL/pilot-sandbox"

    clone_calls = fake.command("clone")
    assert len(clone_calls) == 1
    clone_argv = clone_calls[0]
    assert GITEA_TOKEN not in " ".join(clone_argv)
    assert clone_argv[-2] == REMOTE_URL
    assert clone_argv[-1] == str(destination.resolve())
    _, _, clone_env, _ = next(
        call
        for call in fake.calls
        if fake._subcommand(call[0])[:1] == ["clone"]
    )
    assert clone_env["GIT_CONFIG_VALUE_0"] == f"Authorization: token {GITEA_TOKEN}"
    assert clone_env["GIT_TERMINAL_PROMPT"] == "0"
    assert clone_env["GIT_CONFIG_NOSYSTEM"] == "1"
    assert not (destination / ".git" / "config").exists()


def test_clone_refuses_existing_destination_and_relative_path(
    settings: Settings,
    tmp_path: Path,
) -> None:
    fake = FakeGit()
    backend = MemoryBackend()
    existing = tmp_path / "existing"
    existing.mkdir()
    with client_for(settings, fake, backend) as client:
        save_token(client)
        refused = client.post(
            "/api/gitea/repos/RZTL/pilot-sandbox/clone",
            json={
                "destination": str(existing),
                "project_name": "existing",
            },
        )
        relative = client.post(
            "/api/gitea/repos/RZTL/pilot-sandbox/clone",
            json={
                "destination": "relative/path",
                "project_name": "relative",
            },
        )
        missing_parent = client.post(
            "/api/gitea/repos/RZTL/pilot-sandbox/clone",
            json={
                "destination": str(tmp_path / "missing" / "repo"),
                "project_name": "missing",
            },
        )

    assert refused.status_code == 409
    assert "拒绝覆盖" in refused.json()["detail"]
    assert relative.status_code == 400
    assert "绝对路径" in relative.json()["detail"]
    assert missing_parent.status_code == 400
    assert fake.command("clone") == []


def test_clone_without_token_does_not_run_git(
    settings: Settings,
    tmp_path: Path,
) -> None:
    fake = FakeGit()
    destination = tmp_path / "checkout"
    with client_for(settings, fake, MemoryBackend()) as client:
        response = client.post(
            "/api/gitea/repos/RZTL/pilot-sandbox/clone",
            json={
                "destination": str(destination),
                "project_name": "no token",
            },
        )

    assert response.status_code == 400
    assert "gitea" in response.json()["detail"]
    assert fake.calls == []


def test_fetch_and_pull_use_remote_url_without_token_in_argv(
    settings: Settings,
) -> None:
    fake = FakeGit()
    fake.clean = True
    backend = MemoryBackend()
    with client_for(settings, fake, backend) as client:
        project = register_project(client, settings.home)
        save_token(client)

        fetched = client.post(f"/api/gitea/workspaces/{project['id']}/fetch")
        pulled = client.post(f"/api/gitea/workspaces/{project['id']}/pull")

    assert fetched.status_code == 200
    assert pulled.status_code == 200
    assert "Fast-forward" in pulled.json()["output"]
    for name in ("fetch", "merge"):
        calls = fake.command(name)
        assert calls, name
        for argv in calls:
            assert GITEA_TOKEN not in " ".join(argv)
            if name == "fetch":
                assert argv[argv.index("fetch") + 1 :][0] == "--prune"
                assert REMOTE_URL in argv
            else:
                assert argv[-1] == "refs/remotes/origin/main"
    fetch_env = next(
        env for argv, _, env, _ in fake.calls if fake._subcommand(argv)[:1] == ["fetch"]
    )
    assert fetch_env["GIT_CONFIG_VALUE_0"] == f"Authorization: token {GITEA_TOKEN}"
    merge_env = next(
        env for argv, _, env, _ in fake.calls if fake._subcommand(argv)[:1] == ["merge"]
    )
    assert "GIT_CONFIG_VALUE_0" not in merge_env


def test_pull_refuses_dirty_worktree(settings: Settings) -> None:
    fake = FakeGit()
    backend = MemoryBackend()
    with client_for(settings, fake, backend) as client:
        project = register_project(client, settings.home)
        save_token(client)
        response = client.post(f"/api/gitea/workspaces/{project['id']}/pull")

    assert response.status_code == 409
    assert "不会自动" in response.json()["detail"]
    assert fake.command("fetch") == []
    assert fake.command("merge") == []


def test_network_config_guard_rejects_url_rewrite(settings: Settings) -> None:
    fake = FakeGit()
    fake.clean = True
    fake.unsafe_config = (
        "url.http://attacker.invalid/.insteadof "
        "http://127.0.0.1:13000/\n"
    )
    backend = MemoryBackend()
    with client_for(settings, fake, backend) as client:
        project = register_project(client, settings.home)
        save_token(client)
        response = client.post(f"/api/gitea/workspaces/{project['id']}/fetch")

    assert response.status_code == 409
    assert "拒绝执行网络操作" in response.json()["detail"]
    assert fake.command("fetch") == []


def test_non_gitea_remote_is_not_listed_or_opened(settings: Settings) -> None:
    fake = FakeGit()
    fake.remote_url = "https://github.com/RZTL/pilot-sandbox.git"
    backend = MemoryBackend()
    with client_for(settings, fake, backend) as client:
        project = register_project(client, settings.home)
        save_token(client)
        listed = client.get("/api/gitea/workspaces")
        status = client.get(f"/api/gitea/workspaces/{project['id']}")

    assert listed.status_code == 200
    assert listed.json()["workspaces"] == []
    assert status.status_code == 404


def test_embedded_remote_credentials_are_reported_without_leaking(
    settings: Settings,
) -> None:
    fake = FakeGit()
    fake.remote_url = (
        "http://user:embedded-secret@127.0.0.1:13000/RZTL/pilot-sandbox.git"
    )
    backend = MemoryBackend()
    with client_for(settings, fake, backend) as client:
        register_project(client, settings.home)
        save_token(client)
        listed = client.get("/api/gitea/workspaces")

    assert listed.status_code == 200
    body = listed.json()
    assert body["workspaces"] == []
    assert any("内嵌凭据" in warning for warning in body["warnings"])
    assert "embedded-secret" not in listed.text


def test_invalid_project_id_is_not_found(settings: Settings) -> None:
    fake = FakeGit()
    with client_for(settings, fake, MemoryBackend()) as client:
        response = client.get(f"/api/gitea/workspaces/{'a' * 32}/diff")

    assert response.status_code == 404
