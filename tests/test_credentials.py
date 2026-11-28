from __future__ import annotations

import json
import sqlite3
from collections.abc import Iterator
from pathlib import Path

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from harness.app import create_app
from harness.config import Settings
from harness.credentials import (
    CredentialError,
    CredentialStore,
    CredentialUnavailableError,
    CredentialValidationError,
    KeyringBackend,
)
from tests.conftest import TEST_TOKEN

SYNTHETIC_KEY = "synthetic-test-key-0001"
ROTATED_KEY = "synthetic-test-key-0002"


class FakeBackend:
    """In-memory credential backend; never touches the OS keyring."""

    def __init__(self) -> None:
        self.values: dict[str, str] = {}
        self.unavailable = False
        self.fail_delete = False
        self.calls: list[tuple[str, str]] = []

    def _guard(self) -> None:
        if self.unavailable:
            raise CredentialUnavailableError("fake keyring unavailable")

    def get(self, credential_id: str) -> str | None:
        self._guard()
        self.calls.append(("get", credential_id))
        return self.values.get(credential_id)

    def set(self, credential_id: str, secret: str) -> None:
        self._guard()
        self.calls.append(("set", credential_id))
        self.values[credential_id] = secret

    def delete(self, credential_id: str) -> bool:
        self._guard()
        self.calls.append(("delete", credential_id))
        if self.fail_delete:
            return False
        return self.values.pop(credential_id, None) is not None


@pytest.fixture
def backend() -> FakeBackend:
    return FakeBackend()


@pytest.fixture
def credential_store(tmp_path: Path, backend: FakeBackend) -> CredentialStore:
    return CredentialStore(
        tmp_path / "data" / "harness.db",
        tmp_path / "data" / "audit.jsonl",
        backend,
    )


@pytest.fixture
def credential_client(settings: Settings, backend: FakeBackend) -> Iterator[TestClient]:
    app: FastAPI = create_app(settings, credential_backend=backend)
    with TestClient(app, base_url="http://127.0.0.1:4276") as test_client:
        test_client.headers.update({"Authorization": f"Bearer {TEST_TOKEN}"})
        yield test_client


def _read_audit(store: CredentialStore) -> list[dict[str, object]]:
    lines = store.audit.path.read_text(encoding="utf-8").splitlines()
    return [json.loads(line) for line in lines]


def test_save_rotate_delete_keeps_secret_out_of_audit(
    credential_store: CredentialStore,
    backend: FakeBackend,
) -> None:
    created = credential_store.save("deepseek", "default", SYNTHETIC_KEY, "DeepSeek")
    assert created.provider == "deepseek"
    assert created.profile == "default"
    assert created.display_name == "DeepSeek"
    assert created.masked == "****0001"
    assert len(created.fingerprint) == 12
    assert backend.values["harness:deepseek:default"] == SYNTHETIC_KEY

    rotated = credential_store.save("deepseek", "default", ROTATED_KEY)
    assert rotated.masked == "****0002"
    assert rotated.fingerprint != created.fingerprint
    assert rotated.display_name == "DeepSeek"
    assert [item.provider for item in credential_store.list()] == ["deepseek"]

    credential_store.delete("deepseek", "default")
    assert credential_store.list() == []
    assert "harness:deepseek:default" not in backend.values

    audit = _read_audit(credential_store)
    assert [entry["action"] for entry in audit] == [
        "credential.create",
        "credential.rotate",
        "credential.delete",
    ]
    audit_text = credential_store.audit.path.read_text(encoding="utf-8")
    assert SYNTHETIC_KEY not in audit_text
    assert ROTATED_KEY not in audit_text
    assert audit[0]["fingerprint"] == created.fingerprint


def test_new_credential_without_display_name_uses_provider(
    credential_store: CredentialStore,
) -> None:
    record = credential_store.save("openai", "default", SYNTHETIC_KEY)
    assert record.display_name == "openai"


def test_metadata_table_has_no_secret_column(
    credential_store: CredentialStore,
    tmp_path: Path,
) -> None:
    credential_store.save("openai", "default", SYNTHETIC_KEY)
    connection = sqlite3.connect(tmp_path / "data" / "harness.db")
    try:
        columns = {
            row[1] for row in connection.execute("PRAGMA table_info(credentials)").fetchall()
        }
    finally:
        connection.close()
    assert columns == {
        "provider",
        "profile",
        "display_name",
        "masked",
        "fingerprint",
        "updated_at",
    }


def test_invalid_identity_and_key_are_rejected(credential_store: CredentialStore) -> None:
    with pytest.raises(CredentialValidationError):
        credential_store.save("DeepSeek", "default", SYNTHETIC_KEY)
    with pytest.raises(CredentialValidationError):
        credential_store.save("deepseek", "bad/profile", SYNTHETIC_KEY)
    with pytest.raises(CredentialValidationError):
        credential_store.save("deepseek", "default", "  1234567  ")
    with pytest.raises(CredentialValidationError):
        credential_store.save("deepseek", "default", "good-key\nsecond-line")
    with pytest.raises(CredentialValidationError):
        credential_store.save("deepseek", "default", SYNTHETIC_KEY, "bad\nname")


def test_unavailable_keyring_fails_closed(
    credential_store: CredentialStore,
    backend: FakeBackend,
) -> None:
    backend.unavailable = True
    with pytest.raises(CredentialUnavailableError):
        credential_store.save("deepseek", "default", SYNTHETIC_KEY)
    assert credential_store.list() == []
    audit = _read_audit(credential_store)
    assert audit[-1]["action"] == "credential.save"
    assert audit[-1]["result"] == "unavailable"
    assert SYNTHETIC_KEY not in credential_store.audit.path.read_text(encoding="utf-8")


def test_delete_missing_metadata_raises(credential_store: CredentialStore) -> None:
    with pytest.raises(CredentialError):
        credential_store.delete("deepseek", "default")


def test_keyring_adapter_rejects_null_backend(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from keyring.backends.null import Keyring as NullKeyring

    backend = KeyringBackend()
    assert backend._keyring is not None
    monkeypatch.setattr(backend._keyring, "get_keyring", lambda: NullKeyring())
    with pytest.raises(CredentialUnavailableError):
        backend.set("harness:t009:live", SYNTHETIC_KEY)
    with pytest.raises(CredentialUnavailableError):
        backend.get("harness:t009:live")


def test_save_rolls_back_key_when_metadata_write_fails(
    credential_store: CredentialStore,
    backend: FakeBackend,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def explode(_: object) -> None:
        raise sqlite3.OperationalError("disk full")

    monkeypatch.setattr(credential_store.index, "upsert", explode)
    with pytest.raises(CredentialError):
        credential_store.save("deepseek", "default", SYNTHETIC_KEY)
    assert "harness:deepseek:default" not in backend.values


def test_credentials_api_never_returns_secret(credential_client: TestClient) -> None:
    response = credential_client.put(
        "/api/credentials/deepseek/default",
        json={"key": SYNTHETIC_KEY, "display_name": "DeepSeek"},
    )
    assert response.status_code == 200
    body = response.json()
    assert set(body) == {
        "provider",
        "profile",
        "display_name",
        "masked",
        "fingerprint",
        "updated_at",
    }
    assert body["masked"] == "****0001"
    assert SYNTHETIC_KEY not in response.text

    listed = credential_client.get("/api/credentials")
    assert listed.status_code == 200
    assert [item["provider"] for item in listed.json()] == ["deepseek"]
    assert SYNTHETIC_KEY not in listed.text

    deleted = credential_client.delete("/api/credentials/deepseek/default")
    assert deleted.status_code == 204
    assert credential_client.get("/api/credentials").json() == []
    assert credential_client.delete("/api/credentials/deepseek/default").status_code == 404


def test_credentials_require_session(settings: Settings, backend: FakeBackend) -> None:
    app = create_app(settings, credential_backend=backend)
    with TestClient(app, base_url="http://127.0.0.1:4276") as anonymous:
        assert anonymous.get("/api/credentials").status_code == 401
        assert (
            anonymous.put(
                "/api/credentials/deepseek/default",
                json={"key": SYNTHETIC_KEY},
            ).status_code
            == 401
        )


def test_credentials_api_validation_and_unavailable(
    credential_client: TestClient,
    backend: FakeBackend,
) -> None:
    bad_identity = credential_client.put(
        "/api/credentials/DeepSeek/default",
        json={"key": SYNTHETIC_KEY},
    )
    assert bad_identity.status_code == 400

    short_key = credential_client.put(
        "/api/credentials/deepseek/default",
        json={"key": "LEAK123"},
    )
    assert short_key.status_code == 422
    assert "LEAK123" not in short_key.text
    assert all("input" not in error for error in short_key.json()["detail"])

    control_key = credential_client.put(
        "/api/credentials/deepseek/default",
        json={"key": "LEAK-LINE1\nLEAK-LINE2"},
    )
    assert control_key.status_code == 422
    assert "LEAK-LINE1" not in control_key.text

    backend.unavailable = True
    unavailable = credential_client.put(
        "/api/credentials/deepseek/default",
        json={"key": SYNTHETIC_KEY},
    )
    assert unavailable.status_code == 503


def test_credentials_origin_guard(credential_client: TestClient) -> None:
    rejected = credential_client.put(
        "/api/credentials/deepseek/default",
        json={"key": SYNTHETIC_KEY},
        headers={"Origin": "http://evil.example"},
    )
    assert rejected.status_code == 403
