from __future__ import annotations

import contextlib
import json
import subprocess
from collections.abc import Iterator
from pathlib import Path
from urllib.parse import unquote

import httpx
from fastapi.testclient import TestClient

from harness.app import create_app
from harness.config import Settings
from tests.conftest import TEST_BASE_URL, TEST_TOKEN

GITEA_TOKEN = "synthetic-gitea-write-token-015c"
REMOTE_URL = "http://127.0.0.1:13000/RZTL/pilot-sandbox.git"
BASE_PATH = "/api/v1/repos/RZTL/pilot-sandbox"

STATUS_MAIN_DIRTY = """# branch.oid 1111111111111111111111111111111111111111
# branch.head main
# branch.upstream origin/main
# branch.ab +0 -0
1 .M N... 100644 100644 100644 abc abc docs/readme.md
? notes.txt
"""

STATUS_FEATURE_CLEAN = """# branch.oid 2222222222222222222222222222222222222222
# branch.head feature-x
# branch.upstream origin/feature-x
# branch.ab +1 -0
"""

STATUS_FEATURE_DIRTY = """# branch.oid 2222222222222222222222222222222222222222
# branch.head feature-x
# branch.upstream origin/feature-x
# branch.ab +1 -0
1 .M N... 100644 100644 100644 abc abc docs/readme.md
? notes.txt
"""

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
        self.status_text = STATUS_MAIN_DIRTY
        self.local_branches = ["main"]
        self.user_name = "Lab Researcher"
        self.user_email = "researcher@example.invalid"
        self.staged = ""
        self.unsafe_config = ""
        self.invalid_branch = ""
        self.fail_commit = False
        self.push_code = 0
        self.push_stderr = ""
        self.commit_sha = "abc1234"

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
        if command == "config":
            if "--local" in args:
                return self._result(argv, 0, self.unsafe_config, "")
            if "--get-all" in args:
                return self._result(argv, 0, self.remote_url + "\n", "")
            if "user.name" in args:
                return self._result(argv, 0, self.user_name + "\n", "")
            if "user.email" in args:
                return self._result(argv, 0, self.user_email + "\n", "")
            return self._result(argv, 1, "", "")
        if command == "status":
            return self._result(argv, 0, self.status_text, "")
        if command == "log":
            return self._result(
                argv,
                0,
                f"{self.commit_sha}\x00Initial import\x00"
                "Lab Researcher\x002026-12-02T09:00:00+08:00\n",
                "",
            )
        if command == "diff":
            if "--cached" in args and "--name-only" in args:
                return self._result(argv, 0, self.staged, "")
            if "--stat" in args:
                return self._result(argv, 0, DIFFSTAT, "")
            if "--no-color" in args:
                return self._result(argv, 0, DIFF_TEXT, "")
            return self._result(argv, 0, "", "")
        if command == "for-each-ref":
            return self._result(
                argv,
                0,
                "\n".join(self.local_branches) + "\n",
                "",
            )
        if command == "check-ref-format":
            if self.invalid_branch and self.invalid_branch in args:
                return self._result(argv, 128, "", "fatal: invalid refspec\n")
            return self._result(argv, 0, args[-1] + "\n", "")
        if command == "checkout":
            if "-b" in args:
                index = args.index("-b")
                self.status_text = (
                    "# branch.oid 2222222222222222222222222222222222222222\n"
                    f"# branch.head {args[index + 1]}\n"
                    "# branch.upstream origin/main\n"
                    "# branch.ab +0 -0\n"
                )
                self.local_branches.append(args[index + 1])
                return self._result(argv, 0, "", "Switched to a new branch\n")
            return self._result(argv, 1, "", "unexpected checkout\n")
        if command == "add":
            return self._result(argv, 0, "", "")
        if command == "commit":
            if self.fail_commit:
                return self._result(argv, 1, "", "commit failed\n")
            self.status_text = (
                "# branch.oid 2222222222222222222222222222222222222222\n"
                "# branch.head feature-x\n"
                "# branch.upstream origin/feature-x\n"
                "# branch.ab +1 -0\n"
            )
            return self._result(
                argv,
                0,
                f"[feature-x {self.commit_sha}] test commit\n",
                "",
            )
        if command == "push":
            return self._result(argv, self.push_code, "", self.push_stderr)
        if command == "fetch":
            return self._result(argv, 0, "", "From 127.0.0.1:13000\n")
        if command == "merge":
            return self._result(argv, 0, "Already up to date.\n", "")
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


class FakeGitea:
    def __init__(self) -> None:
        self.branches: dict[str, bool] = {
            "main": True,
            "feature-x": False,
        }
        self.pulls: list[dict[str, object]] = []
        self.requests: list[httpx.Request] = []
        self.pr_status = 201

    def repo_payload(self) -> dict[str, object]:
        return {
            "id": 17,
            "owner": {"login": "RZTL"},
            "name": "pilot-sandbox",
            "full_name": "RZTL/pilot-sandbox",
            "private": True,
            "description": "integration sandbox",
            "default_branch": "main",
            "html_url": "http://127.0.0.1:13000/RZTL/pilot-sandbox",
            "updated_at": "2026-12-02T10:00:00+08:00",
        }

    def branch_payload(self, name: str) -> dict[str, object]:
        return {
            "name": name,
            "protected": self.branches[name],
            "commit": {"id": "a" * 40, "message": "branch work"},
        }

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        assert request.headers["authorization"] == f"token {GITEA_TOKEN}"
        if request.method == "GET" and request.url.path == BASE_PATH:
            return httpx.Response(200, json=self.repo_payload())
        if request.method == "GET" and request.url.path == f"{BASE_PATH}/branches":
            return httpx.Response(
                200,
                json=[self.branch_payload(name) for name in self.branches],
            )
        prefix = f"{BASE_PATH}/branches/"
        if request.method == "GET" and request.url.path.startswith(prefix):
            name = unquote(request.url.path[len(prefix) :])
            if name not in self.branches:
                return httpx.Response(404, json={"message": "branch not found"})
            return httpx.Response(200, json=self.branch_payload(name))
        if request.method == "POST" and request.url.path == f"{BASE_PATH}/pulls":
            if self.pr_status != 201:
                return httpx.Response(
                    self.pr_status,
                    json={"message": "pull request rejected"},
                )
            payload = json.loads(request.content)
            assert isinstance(payload, dict)
            number = len(self.pulls) + 1
            pull = {
                "number": number,
                "title": payload["title"],
                "state": "open",
                "user": {"login": "vista777-nk"},
                "head": {"ref": payload["head"]},
                "base": {"ref": payload["base"]},
                "updated_at": "2026-12-02T10:00:00Z",
                "html_url": f"http://127.0.0.1:13000/RZTL/pilot-sandbox/pulls/{number}",
            }
            self.pulls.append(pull)
            return httpx.Response(201, json=pull)
        return httpx.Response(404, json={"message": "missing"})


@contextlib.contextmanager
def client_for(
    settings: Settings,
    fake_git: FakeGit,
    fake_gitea: FakeGitea,
    backend: MemoryBackend,
) -> Iterator[TestClient]:
    app = create_app(
        settings,
        credential_backend=backend,
        gitea_transport=httpx.MockTransport(fake_gitea),
        git_runner=fake_git,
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
            "name": "pilot sandbox",
            "root": str(root),
            "allowed_tools": [],
        },
    )
    assert response.status_code == 201
    return response.json()


def save_token(client: TestClient) -> None:
    client.app.state.credentials.save("gitea", "lab", GITEA_TOKEN, "Lab Gitea")


def test_write_routes_require_session(settings: Settings) -> None:
    app = create_app(
        settings,
        credential_backend=MemoryBackend(),
        gitea_transport=httpx.MockTransport(FakeGitea()),
        git_runner=FakeGit(),
    )
    project_id = "a" * 32
    with TestClient(app, base_url=TEST_BASE_URL) as anon:
        assert (
            anon.get(f"/api/gitea/workspaces/{project_id}/write-context").status_code
            == 401
        )
        assert (
            anon.post(
                f"/api/gitea/workspaces/{project_id}/branches",
                json={"name": "feature-x", "base": "main"},
            ).status_code
            == 401
        )
        assert (
            anon.post(
                f"/api/gitea/workspaces/{project_id}/commit",
                json={"message": "work", "paths": ["notes.txt"]},
            ).status_code
            == 401
        )
        assert (
            anon.post(
                f"/api/gitea/workspaces/{project_id}/push",
                json={"confirm": True},
            ).status_code
            == 401
        )
        assert (
            anon.post(
                f"/api/gitea/workspaces/{project_id}/pull-requests",
                json={"title": "work", "base": "main", "confirm": True},
            ).status_code
            == 401
        )


def test_write_context_reports_protection_identity_and_branches(
    settings: Settings,
) -> None:
    fake_git = FakeGit()
    fake_git.status_text = STATUS_FEATURE_CLEAN
    fake_git.local_branches = ["feature-x", "main"]
    fake_gitea = FakeGitea()
    with client_for(settings, fake_git, fake_gitea, MemoryBackend()) as client:
        project = register_project(client, settings.home)
        save_token(client)
        response = client.get(
            f"/api/gitea/workspaces/{project['id']}/write-context"
        )

    assert response.status_code == 200
    body = response.json()
    assert body["current_branch"] == "feature-x"
    assert body["default_branch"] == "main"
    assert body["branch_protected"] is False
    assert body["branch_on_remote"] is True
    assert body["local_branches"] == ["feature-x", "main"]
    assert body["remote_branches"] == ["feature-x", "main"]
    assert body["protected_branches"] == ["main"]
    assert body["identity_name"] == "Lab Researcher"
    assert body["identity_email"] == "researcher@example.invalid"
    assert body["identity_detail"] == ""
    assert GITEA_TOKEN not in response.text


def test_branch_creation_requires_clean_worktree_and_explicit_base(
    settings: Settings,
) -> None:
    fake_git = FakeGit()
    fake_git.status_text = STATUS_MAIN_DIRTY
    fake_gitea = FakeGitea()
    with client_for(settings, fake_git, fake_gitea, MemoryBackend()) as client:
        project = register_project(client, settings.home)
        save_token(client)
        dirty = client.post(
            f"/api/gitea/workspaces/{project['id']}/branches",
            json={"name": "feature-x", "base": "main"},
        )
        missing = client.post(
            f"/api/gitea/workspaces/{project['id']}/branches",
            json={"name": "feature-x", "base": "missing"},
        )

    assert dirty.status_code == 409
    assert "未提交变更" in dirty.json()["detail"]
    assert missing.status_code == 409
    assert fake_git.command("checkout") == []


def test_branch_creation_switches_from_selected_base_without_token(
    settings: Settings,
) -> None:
    fake_git = FakeGit()
    fake_git.status_text = """# branch.oid 1111111111111111111111111111111111111111
# branch.head main
# branch.ab +0 -0
"""
    fake_gitea = FakeGitea()
    with client_for(settings, fake_git, fake_gitea, MemoryBackend()) as client:
        project = register_project(client, settings.home)
        save_token(client)
        response = client.post(
            f"/api/gitea/workspaces/{project['id']}/branches",
            json={"name": "feature-x", "base": "main"},
        )

    assert response.status_code == 201
    assert response.json()["branch"] == "feature-x"
    assert response.json()["base"] == "main"
    checkout = fake_git.command("checkout")[0]
    assert checkout[-3:] == ["-b", "feature-x", "main"]
    _, _, env, _ = next(
        call
        for call in fake_git.calls
        if fake_git._subcommand(call[0])[:1] == ["checkout"]
    )
    assert "GIT_CONFIG_VALUE_0" not in env


def test_commit_rejects_default_branch_and_unknown_paths(
    settings: Settings,
) -> None:
    fake_git = FakeGit()
    fake_git.status_text = STATUS_MAIN_DIRTY
    fake_gitea = FakeGitea()
    with client_for(settings, fake_git, fake_gitea, MemoryBackend()) as client:
        project = register_project(client, settings.home)
        save_token(client)
        protected = client.post(
            f"/api/gitea/workspaces/{project['id']}/commit",
            json={"message": "work", "paths": ["docs/readme.md"]},
        )
        fake_git.status_text = STATUS_FEATURE_DIRTY
        unknown = client.post(
            f"/api/gitea/workspaces/{project['id']}/commit",
            json={"message": "work", "paths": ["secret.txt"]},
        )

    assert protected.status_code == 409
    assert "默认分支" in protected.json()["detail"]
    assert unknown.status_code == 400
    assert "不在当前变更列表" in unknown.json()["detail"]
    assert fake_git.command("add") == []


def test_commit_uses_user_identity_and_leaves_token_out(
    settings: Settings,
) -> None:
    fake_git = FakeGit()
    fake_git.status_text = STATUS_FEATURE_DIRTY
    fake_git.local_branches = ["feature-x", "main"]
    fake_gitea = FakeGitea()
    with client_for(settings, fake_git, fake_gitea, MemoryBackend()) as client:
        project = register_project(client, settings.home)
        save_token(client)
        response = client.post(
            f"/api/gitea/workspaces/{project['id']}/commit",
            json={"message": "提交说明", "paths": ["docs/readme.md"]},
        )

    assert response.status_code == 200
    body = response.json()
    assert body["commit"] == "abc1234"
    assert body["author"] == "Lab Researcher"
    add = fake_git.command("add")[0]
    assert add[-3:] == ["add", "--", "docs/readme.md"]
    commit_call = next(
        call
        for call in fake_git.calls
        if fake_git._subcommand(call[0])[:1] == ["commit"]
    )
    _, _, env, _ = commit_call
    assert env["GIT_AUTHOR_NAME"] == "Lab Researcher"
    assert env["GIT_AUTHOR_EMAIL"] == "researcher@example.invalid"
    assert env["GIT_COMMITTER_NAME"] == "Lab Researcher"
    assert "GIT_CONFIG_VALUE_0" not in env
    assert GITEA_TOKEN not in response.text


def test_commit_refuses_staged_or_missing_identity(
    settings: Settings,
) -> None:
    fake_git = FakeGit()
    fake_git.status_text = STATUS_FEATURE_DIRTY
    fake_git.local_branches = ["feature-x", "main"]
    fake_git.staged = "existing.txt\n"
    fake_gitea = FakeGitea()
    with client_for(settings, fake_git, fake_gitea, MemoryBackend()) as client:
        project = register_project(client, settings.home)
        save_token(client)
        staged = client.post(
            f"/api/gitea/workspaces/{project['id']}/commit",
            json={"message": "work", "paths": ["docs/readme.md"]},
        )
        fake_git.staged = ""
        fake_git.user_name = ""
        missing = client.post(
            f"/api/gitea/workspaces/{project['id']}/commit",
            json={"message": "work", "paths": ["docs/readme.md"]},
        )

    assert staged.status_code == 409
    assert "索引中已有暂存" in staged.json()["detail"]
    assert missing.status_code == 409
    assert "user.name" in missing.json()["detail"]
    assert fake_git.command("commit") == []


def test_push_requires_confirmation_and_is_audited(
    settings: Settings,
) -> None:
    fake_git = FakeGit()
    fake_git.status_text = STATUS_FEATURE_CLEAN
    fake_git.local_branches = ["feature-x", "main"]
    fake_gitea = FakeGitea()
    with client_for(settings, fake_git, fake_gitea, MemoryBackend()) as client:
        project = register_project(client, settings.home)
        save_token(client)
        refused = client.post(
            f"/api/gitea/workspaces/{project['id']}/push",
            json={"confirm": False},
        )
        pushed = client.post(
            f"/api/gitea/workspaces/{project['id']}/push",
            json={"confirm": True},
        )

    assert refused.status_code == 400
    assert "显式确认" in refused.json()["detail"]
    assert pushed.status_code == 200
    assert pushed.json()["branch"] == "feature-x"
    push = fake_git.command("push")[0]
    assert push[push.index("push") :][:3] == ["push", "--porcelain", "--no-tags"]
    assert REMOTE_URL in push
    assert "refs/heads/feature-x:refs/heads/feature-x" in push
    assert GITEA_TOKEN not in " ".join(push)
    _, _, env, _ = next(
        call
        for call in fake_git.calls
        if fake_git._subcommand(call[0])[:1] == ["push"]
    )
    assert env["GIT_CONFIG_VALUE_0"] == f"Authorization: token {GITEA_TOKEN}"
    audit = (settings.home / "data" / "audit.jsonl").read_text(encoding="utf-8")
    records = [
        json.loads(line)
        for line in audit.splitlines()
        if '"action":"gitea.push"' in line
    ]
    assert [item["action"] for item in records] == ["gitea.push", "gitea.push"]
    assert [item["result"] for item in records] == ["attempt", "ok"]
    assert records[1]["branch"] == "feature-x"
    assert GITEA_TOKEN not in audit


def test_push_refuses_default_protected_branch(
    settings: Settings,
) -> None:
    fake_git = FakeGit()
    fake_git.status_text = STATUS_MAIN_DIRTY
    fake_gitea = FakeGitea()
    with client_for(settings, fake_git, fake_gitea, MemoryBackend()) as client:
        project = register_project(client, settings.home)
        save_token(client)
        response = client.post(
            f"/api/gitea/workspaces/{project['id']}/push",
            json={"confirm": True},
        )

    assert response.status_code == 409
    assert "默认分支" in response.json()["detail"]
    assert fake_git.command("push") == []


def test_push_rejection_is_audited_without_token(
    settings: Settings,
) -> None:
    fake_git = FakeGit()
    fake_git.status_text = STATUS_FEATURE_CLEAN
    fake_git.local_branches = ["feature-x", "main"]
    fake_git.push_code = 1
    fake_git.push_stderr = "remote: protected branch hook declined\n"
    fake_gitea = FakeGitea()
    with client_for(settings, fake_git, fake_gitea, MemoryBackend()) as client:
        project = register_project(client, settings.home)
        save_token(client)
        response = client.post(
            f"/api/gitea/workspaces/{project['id']}/push",
            json={"confirm": True},
        )

    assert response.status_code == 409
    assert "受保护" in response.json()["detail"]
    audit = (settings.home / "data" / "audit.jsonl").read_text(encoding="utf-8")
    assert "gitea.push" in audit
    assert '"result":"failed"' in audit
    assert GITEA_TOKEN not in audit


def test_pull_request_requires_pushed_branch_and_confirmation(
    settings: Settings,
) -> None:
    fake_git = FakeGit()
    fake_git.status_text = STATUS_FEATURE_CLEAN
    fake_git.local_branches = ["feature-x", "main"]
    fake_gitea = FakeGitea()
    with client_for(settings, fake_git, fake_gitea, MemoryBackend()) as client:
        project = register_project(client, settings.home)
        save_token(client)
        refused = client.post(
            f"/api/gitea/workspaces/{project['id']}/pull-requests",
            json={"title": "work", "base": "main", "confirm": False},
        )
        same = client.post(
            f"/api/gitea/workspaces/{project['id']}/pull-requests",
            json={"title": "work", "base": "feature-x", "confirm": True},
        )
        fake_git.status_text = STATUS_FEATURE_CLEAN.replace(
            "feature-x",
            "local-only",
        )
        unpushed = client.post(
            f"/api/gitea/workspaces/{project['id']}/pull-requests",
            json={"title": "work", "base": "main", "confirm": True},
        )

    assert refused.status_code == 400
    assert same.status_code == 400
    assert unpushed.status_code == 409
    assert "尚未推送" in unpushed.json()["detail"]
    assert fake_gitea.pulls == []


def test_pull_request_creates_only_a_pr_and_audits(
    settings: Settings,
) -> None:
    fake_git = FakeGit()
    fake_git.status_text = STATUS_FEATURE_CLEAN
    fake_git.local_branches = ["feature-x", "main"]
    fake_gitea = FakeGitea()
    with client_for(settings, fake_git, fake_gitea, MemoryBackend()) as client:
        project = register_project(client, settings.home)
        save_token(client)
        response = client.post(
            f"/api/gitea/workspaces/{project['id']}/pull-requests",
            json={
                "title": "Add workspace writes",
                "body": "T-015C disposable branch",
                "base": "main",
                "confirm": True,
            },
        )

    assert response.status_code == 201
    pull = response.json()["pull"]
    assert pull["number"] == 1
    assert pull["head"] == "feature-x"
    assert pull["base"] == "main"
    assert fake_gitea.pulls[0]["title"] == "Add workspace writes"
    assert not any(
        request.method == "PUT" for request in fake_gitea.requests
    )
    audit = (settings.home / "data" / "audit.jsonl").read_text(encoding="utf-8")
    records = [
        json.loads(line)
        for line in audit.splitlines()
        if '"action":"gitea.pull_request"' in line
    ]
    assert [item["action"] for item in records] == [
        "gitea.pull_request",
        "gitea.pull_request",
    ]
    assert [item["result"] for item in records] == ["attempt", "ok"]
    assert records[1]["base"] == "main"
    assert GITEA_TOKEN not in audit
