from __future__ import annotations

import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from harness.config import Settings
from harness.policy import CloudEgressGate, PolicyDocument, load_policies

LOCAL_POLICY = """
[projects."BITONE - dev"]
mode = "local_only"
notes = "内部资料，禁止云模型出机"
"""

CLOUD_POLICY = """
[projects."University studies/机器学习/实验作业2"]
mode = "cloud_allowed"
allowed_models = ["deepseek-chat"]
allowed_data = ["metadata", "metrics"]
authorized_by = "owner"
authorized_at = "2026-11-29"
notes = "只发送运行元数据与指标"
"""


def write_policy(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def read_audit(path: Path) -> list[dict[str, object]]:
    if not path.exists():
        return []
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]


@pytest.fixture
def policy_path(tmp_path: Path) -> Path:
    return tmp_path / "home" / "policies.toml"


@pytest.fixture
def gate(policy_path: Path) -> CloudEgressGate:
    return CloudEgressGate(policy_path, policy_path.parent / "data" / "audit.jsonl")


def test_missing_policy_file_denies_cloud_egress(gate: CloudEgressGate) -> None:
    decision = gate.check("BITONE - dev", "deepseek-chat", ["metadata"])

    assert decision.allowed is False
    assert decision.reasons == ("project_not_configured",)
    assert decision.mode == "none"
    assert decision.policy_fingerprint == ""
    audit = read_audit(gate.audit.path)
    assert len(audit) == 1
    assert audit[0]["action"] == "egress.blocked"
    assert audit[0]["project"] == "BITONE - dev"
    assert audit[0]["model"] == "deepseek-chat"
    assert audit[0]["data_classes"] == ["metadata"]


def test_local_only_project_blocks_cloud_even_with_data_labels(
    gate: CloudEgressGate,
    policy_path: Path,
) -> None:
    write_policy(policy_path, LOCAL_POLICY)
    decision = gate.check("BITONE - dev", "deepseek-chat", ["metadata", "code"])

    assert decision.allowed is False
    assert decision.reasons == ("local_only",)
    assert decision.mode == "local_only"
    assert "仅本地" in decision.detail
    audit = read_audit(gate.audit.path)
    assert audit[-1]["action"] == "egress.blocked"
    assert audit[-1]["reasons"] == ["local_only"]


def test_cloud_allowed_matching_model_and_data(
    gate: CloudEgressGate,
    policy_path: Path,
) -> None:
    write_policy(policy_path, CLOUD_POLICY)
    decision = gate.check(
        "University studies/机器学习/实验作业2",
        "deepseek-chat",
        ["metadata", "metrics"],
    )

    assert decision.allowed is True
    assert decision.reasons == ()
    assert decision.mode == "cloud_allowed"
    assert len(decision.policy_fingerprint) == 12
    audit = read_audit(gate.audit.path)
    assert audit[-1]["action"] == "egress.allowed"
    assert audit[-1]["data_classes"] == ["metadata", "metrics"]
    assert audit[-1]["policy_fingerprint"] == decision.policy_fingerprint


def test_unlisted_model_and_data_class_are_denied(
    gate: CloudEgressGate,
    policy_path: Path,
) -> None:
    write_policy(policy_path, CLOUD_POLICY)

    model_denied = gate.check(
        "University studies/机器学习/实验作业2",
        "deepseek-reasoner",
        ["metadata"],
    )
    assert model_denied.allowed is False
    assert "model_not_allowed" in model_denied.reasons

    data_denied = gate.check(
        "University studies/机器学习/实验作业2",
        "deepseek-chat",
        ["metadata", "logs"],
    )
    assert data_denied.allowed is False
    assert "data_class_not_allowed" in data_denied.reasons
    assert "logs" in data_denied.detail

    unknown = gate.check(
        "University studies/机器学习/实验作业2",
        "deepseek-chat",
        ["secrets"],
    )
    assert unknown.allowed is False
    assert "unknown_data_class" in unknown.reasons


@pytest.mark.parametrize(
    ("text", "expected_project", "expected_issue"),
    [
        ("[projects", "", "无法解析"),
        ("[projects.\"x\"]\nmode = \"local_only\"\nextra = 1\n", "x", "未知字段"),
        (
            '[projects."x"]\nmode = "cloud_allowed"\n'
            'allowed_models = ["m"]\nallowed_data = ["metadata"]\n'
            'authorized_by = "owner"\n',
            "x",
            "authorized_at",
        ),
        (
            '[projects."x"]\nmode = "cloud_allowed"\n'
            'allowed_models = ["m"]\nallowed_data = ["secrets"]\n'
            'authorized_by = "owner"\nauthorized_at = "2026-11-29"\n',
            "x",
            "未知数据类别",
        ),
        (
            '[projects."x"]\nmode = "local_only"\nallowed_models = ["m"]\n',
            "x",
            "local_only 不允许字段",
        ),
        ("[project]\n", "", "未知顶层字段"),
    ],
)
def test_invalid_policy_is_reported_not_ignored(
    text: str,
    expected_project: str,
    expected_issue: str,
    tmp_path: Path,
) -> None:
    path = tmp_path / "policies.toml"
    write_policy(path, text)
    document = load_policies(path)

    assert document.policies == {}
    assert document.issues
    assert any(expected_project == issue.project for issue in document.issues)
    assert any(expected_issue in issue.message for issue in document.issues)


def test_invalid_policy_fails_closed_and_is_audited(
    gate: CloudEgressGate,
    policy_path: Path,
) -> None:
    write_policy(policy_path, "[projects.\"x\"]\nmode = \"local_only\"\nextra = 1\n")
    decision = gate.check("x", "deepseek-chat", ["metadata"])

    assert decision.allowed is False
    assert decision.reasons == ("policy_invalid",)
    assert any("未知字段" in issue.message for issue in load_policies(policy_path).issues)
    audit = read_audit(gate.audit.path)
    assert audit[-1]["action"] == "egress.blocked"
    assert audit[-1]["reasons"] == ["policy_invalid"]


def test_audit_failure_turns_allowed_into_blocked(
    gate: CloudEgressGate,
    policy_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    write_policy(policy_path, CLOUD_POLICY)

    def explode(*_: object, **__: object) -> None:
        raise OSError("disk full")

    monkeypatch.setattr(gate.audit, "append", explode)
    decision = gate.check(
        "University studies/机器学习/实验作业2",
        "deepseek-chat",
        ["metadata"],
    )

    assert decision.allowed is False
    assert "audit_write_failed" in decision.reasons
    assert "disk full" in decision.detail


def test_policy_summary_and_egress_api(
    client: TestClient,
    settings: Settings,
) -> None:
    write_policy(settings.policies_path, LOCAL_POLICY + CLOUD_POLICY)

    summary = client.get("/api/policies")
    assert summary.status_code == 200
    body = summary.json()
    assert body["exists"] is True
    assert body["default_decision"] == "deny"
    assert len(body["fingerprint"]) == 12
    assert [item["project"] for item in body["projects"]] == [
        "BITONE - dev",
        "University studies/机器学习/实验作业2",
    ]
    assert body["projects"][0]["mode"] == "local_only"
    assert body["issues"] == []

    allowed = client.post(
        "/api/egress/check",
        json={
            "project": "University studies/机器学习/实验作业2",
            "model": "deepseek-chat",
            "data_classes": ["metadata"],
        },
    )
    assert allowed.status_code == 200
    assert allowed.json()["allowed"] is True

    blocked = client.post(
        "/api/egress/check",
        json={
            "project": "BITONE - dev",
            "model": "deepseek-chat",
            "data_classes": ["metadata"],
        },
    )
    assert blocked.status_code == 403
    assert blocked.json()["allowed"] is False
    assert blocked.json()["reasons"] == ["local_only"]

    audit = read_audit(settings.audit_path)
    assert [item["action"] for item in audit] == ["egress.allowed", "egress.blocked"]


def test_egress_api_requires_session_and_rejects_unknown_data(
    anon_client: TestClient,
    client: TestClient,
    settings: Settings,
) -> None:
    assert anon_client.get("/api/policies").status_code == 401
    assert (
        anon_client.post(
            "/api/egress/check",
            json={"project": "x", "model": "m", "data_classes": ["metadata"]},
        ).status_code
        == 401
    )

    unknown = client.post(
        "/api/egress/check",
        json={"project": "x", "model": "m", "data_classes": ["secrets"]},
    )
    assert unknown.status_code == 422
    assert all("input" not in error for error in unknown.json()["detail"])

    rejected = client.post(
        "/api/egress/check",
        json={"project": "x", "model": "m", "data_classes": ["metadata"]},
        headers={"Origin": "http://evil.example"},
    )
    assert rejected.status_code == 403
    assert read_audit(settings.audit_path) == []


def test_invalid_policy_summary_has_issues_without_raising(
    client: TestClient,
    settings: Settings,
) -> None:
    write_policy(settings.policies_path, "[projects")
    summary = client.get("/api/policies")

    assert summary.status_code == 200
    body = summary.json()
    assert body["projects"] == []
    assert body["issues"][0]["project"] == ""
    assert "无法解析" in body["issues"][0]["message"]


def test_policy_document_missing_path_is_not_an_error(tmp_path: Path) -> None:
    document: PolicyDocument = load_policies(tmp_path / "absent.toml")
    assert document.exists is False
    assert document.fingerprint == ""
    assert document.policies == {}
    assert document.issues == ()
    assert document.path.name == "absent.toml"
