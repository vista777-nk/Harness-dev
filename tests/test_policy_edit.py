from __future__ import annotations

import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from harness.config import Settings
from harness.models import PolicyUpdateRequest
from harness.policy import load_policies
from harness.policy_edit import PolicyEditError, PolicyEditor

SEED = """
[projects."alpha"]
mode = "local_only"
notes = "内部资料"

[projects."beta"]
mode = "local_only"
"""

CLOUD_DRAFT = {
    "project": "beta",
    "mode": "cloud_allowed",
    "allowed_models": ["deepseek-chat"],
    "allowed_data": ["metadata", "logs"],
    "authorized_by": "owner",
    "authorized_at": "2026-12-04",
    "notes": "只发送运行元数据与日志",
}

NEW_DRAFT = {
    "project": "gamma",
    "mode": "local_only",
    "allowed_models": [],
    "allowed_data": [],
    "authorized_by": "",
    "authorized_at": "",
    "notes": "新项目",
}


def write_policy(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def read_audit(path: Path) -> list[dict[str, object]]:
    if not path.exists():
        return []
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]


def test_preview_returns_toml_and_diff_for_new_policy(client: TestClient) -> None:
    response = client.post("/api/policies/preview", json=NEW_DRAFT)

    assert response.status_code == 200
    body = response.json()
    assert body["valid"] is True
    assert body["fingerprint"] == ""
    assert '[projects."gamma"]' in body["toml"]
    assert 'mode = "local_only"' in body["toml"]
    assert "+" in body["diff"]


def test_preview_reports_validation_issues(client: TestClient) -> None:
    draft = {**CLOUD_DRAFT, "allowed_models": [], "authorized_at": "not-a-date"}

    response = client.post("/api/policies/preview", json=draft)

    assert response.status_code == 200
    body = response.json()
    assert body["valid"] is False
    assert body["toml"] == ""
    assert any("allowed_models" in issue for issue in body["issues"])
    assert any("authorized_at" in issue for issue in body["issues"])


def test_save_creates_missing_policy_file(
    client: TestClient,
    settings: Settings,
) -> None:
    response = client.post(
        "/api/policies",
        json={"expected_fingerprint": "", **NEW_DRAFT},
    )

    assert response.status_code == 200
    body = response.json()
    assert body["backup"] is None
    assert body["summary"]["exists"] is True
    assert body["summary"]["issues"] == []
    assert body["summary"]["projects"][0]["project"] == "gamma"
    document = load_policies(settings.policies_path)
    assert document.exists is True
    assert document.issues == ()
    assert document.policies["gamma"].mode == "local_only"
    audit = read_audit(settings.audit_path)
    assert audit[-1]["action"] == "policy.updated"
    assert audit[-1]["project"] == "gamma"
    assert audit[-1]["source"] == "ui"
    assert audit[-1]["policy_fingerprint_after"] == body["summary"]["fingerprint"]
    assert audit[-1]["backup"] is None


def test_save_existing_policy_backs_up_and_preserves_other_projects(
    client: TestClient,
    settings: Settings,
) -> None:
    write_policy(settings.policies_path, SEED)
    fingerprint = client.get("/api/policies").json()["fingerprint"]

    response = client.post(
        "/api/policies",
        json={"expected_fingerprint": fingerprint, **CLOUD_DRAFT},
    )

    assert response.status_code == 200
    body = response.json()
    assert body["backup"].endswith(".bak")
    backup = settings.policies_path.with_name(body["backup"])
    assert backup.read_text(encoding="utf-8") == SEED
    modes = {
        policy["project"]: policy["mode"] for policy in body["summary"]["projects"]
    }
    assert modes == {"alpha": "local_only", "beta": "cloud_allowed"}
    document = load_policies(settings.policies_path)
    assert document.issues == ()
    assert document.policies["beta"].allowed_models == ("deepseek-chat",)
    audit = read_audit(settings.audit_path)
    assert audit[-1]["policy_fingerprint_before"] == fingerprint
    assert audit[-1]["backup"] == body["backup"]


def test_save_rejects_stale_fingerprint(
    client: TestClient,
    settings: Settings,
) -> None:
    write_policy(settings.policies_path, SEED)
    stale = client.get("/api/policies").json()["fingerprint"]
    write_policy(settings.policies_path, SEED + '\n[projects."delta"]\nmode = "local_only"\n')
    changed = settings.policies_path.read_text(encoding="utf-8")

    response = client.post(
        "/api/policies",
        json={"expected_fingerprint": stale, **CLOUD_DRAFT},
    )

    assert response.status_code == 409
    assert "外部修改" in response.json()["detail"]
    assert settings.policies_path.read_text(encoding="utf-8") == changed


def test_save_refuses_to_overwrite_invalid_file(
    client: TestClient,
    settings: Settings,
) -> None:
    broken = 'not = [valid\n'
    write_policy(settings.policies_path, broken)
    fingerprint = client.get("/api/policies").json()["fingerprint"]

    response = client.post(
        "/api/policies",
        json={"expected_fingerprint": fingerprint, **CLOUD_DRAFT},
    )

    assert response.status_code == 409
    assert "手工修复" in response.json()["detail"]
    assert settings.policies_path.read_text(encoding="utf-8") == broken


def test_save_rejects_invalid_cloud_form(client: TestClient) -> None:
    draft = {**CLOUD_DRAFT, "allowed_models": [], "authorized_by": ""}

    response = client.post(
        "/api/policies",
        json={"expected_fingerprint": "", **draft},
    )

    assert response.status_code == 422
    detail = response.json()["detail"]
    assert "allowed_models" in detail
    assert "authorized_by" in detail


def test_save_rejects_cloud_fields_on_local_only(client: TestClient) -> None:
    draft = {**NEW_DRAFT, "allowed_models": ["deepseek-chat"]}

    response = client.post(
        "/api/policies",
        json={"expected_fingerprint": "", **draft},
    )

    assert response.status_code == 422
    assert "local_only" in response.json()["detail"]


def test_save_rejects_duplicate_models(client: TestClient) -> None:
    draft = {**CLOUD_DRAFT, "allowed_models": ["deepseek-chat", "deepseek-chat"]}

    response = client.post(
        "/api/policies",
        json={"expected_fingerprint": "", **draft},
    )

    assert response.status_code == 422
    assert "重复" in response.json()["detail"]


def test_save_rejects_unknown_data_class(client: TestClient) -> None:
    draft = {**CLOUD_DRAFT, "allowed_data": ["bogus"]}

    response = client.post(
        "/api/policies",
        json={"expected_fingerprint": "", **draft},
    )

    assert response.status_code == 422


def test_policy_editing_requires_session(anon_client: TestClient) -> None:
    preview = anon_client.post("/api/policies/preview", json=NEW_DRAFT)
    save = anon_client.post(
        "/api/policies",
        json={"expected_fingerprint": "", **NEW_DRAFT},
    )

    assert preview.status_code == 401
    assert save.status_code == 401


def test_audit_failure_rolls_back_policy_file(
    settings: Settings,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    write_policy(settings.policies_path, SEED)
    fingerprint = load_policies(settings.policies_path).fingerprint
    editor = PolicyEditor(settings.policies_path, settings.audit_path)

    def fail_append(action: str, **fields: object) -> None:
        raise OSError("disk full")

    monkeypatch.setattr(editor.audit, "append", fail_append)
    request = PolicyUpdateRequest(expected_fingerprint=fingerprint, **CLOUD_DRAFT)

    with pytest.raises(PolicyEditError) as caught:
        editor.save(request)

    assert caught.value.http_status == 500
    assert "审计" in caught.value.message
    assert settings.policies_path.read_text(encoding="utf-8") == SEED
    backups = list(settings.policies_path.parent.glob("policies.toml.*.bak"))
    assert len(backups) == 1
    assert backups[0].read_text(encoding="utf-8") == SEED
