"""OS credential storage with metadata-only persistence.

Secrets live in the operating system keyring (Windows Credential Manager or
Linux Secret Service). Harness stores only provider/profile, display name,
masked suffix, fingerprint prefix, and update time in SQLite, plus key-free
audit entries under ``data/audit.jsonl``. The core never imports a Windows
API directly; :class:`KeyringBackend` is the only keyring-aware class.
"""

from __future__ import annotations

import hashlib
import importlib
import json
import os
import re
import sqlite3
import threading
from collections.abc import Iterator
from contextlib import contextmanager, suppress
from dataclasses import dataclass
from pathlib import Path
from types import ModuleType
from typing import Protocol

from .config import utc_now
from .models import Credential

_ID_RE = re.compile(r"^[a-z0-9][a-z0-9._-]{0,63}$")
_KEYRING_USERNAME = "harness"
_MIN_KEY_LENGTH = 8
_MAX_KEY_LENGTH = 4096
_FINGERPRINT_LENGTH = 12


class CredentialError(RuntimeError):
    """Base error carrying a user-safe message."""


class CredentialValidationError(CredentialError):
    """Raised when provider, profile, key, or display name is invalid."""


class CredentialNotFoundError(CredentialError):
    """Raised when no metadata exists for the requested credential."""


class CredentialUnavailableError(CredentialError):
    """The OS keyring is missing or locked; callers must fail closed."""


class CredentialBackendError(CredentialError):
    """The OS keyring rejected a read, write, or delete."""


@dataclass(frozen=True)
class CredentialRecord:
    """Metadata safe to persist and return over HTTP."""

    provider: str
    profile: str
    display_name: str
    masked: str
    fingerprint: str
    updated_at: str


class CredentialBackend(Protocol):
    """Minimal secret store; tests inject an in-memory implementation."""

    def get(self, credential_id: str) -> str | None: ...

    def set(self, credential_id: str, secret: str) -> None: ...

    def delete(self, credential_id: str) -> bool:
        """Delete one entry; return ``False`` when it was already absent."""


class KeyringBackend:
    """Adapter over the ``keyring`` package; fails closed without a backend."""

    def __init__(self) -> None:
        try:
            self._keyring: ModuleType | None = importlib.import_module("keyring")
        except ImportError:
            self._keyring = None

    def _require(self) -> ModuleType:
        module = self._keyring
        if module is None:
            raise CredentialUnavailableError(
                "缺少 keyring 依赖，无法访问操作系统凭证库；请安装项目依赖。"
            )
        try:
            backend = module.get_keyring()
        except Exception as exc:
            raise CredentialUnavailableError(
                "操作系统凭证库初始化失败；请检查 Credential Manager 或 Secret Service。"
            ) from exc
        if type(backend).__module__ in {
            "keyring.backends.fail",
            "keyring.backends.null",
        }:
            raise CredentialUnavailableError(
                "未找到可用的操作系统凭证库。Windows 应启用 Credential Manager；"
                "Ubuntu 需要已解锁的 Secret Service（gnome-keyring 或 KWallet）。"
            )
        return module

    def get(self, credential_id: str) -> str | None:
        module = self._require()
        try:
            value = module.get_password(credential_id, _KEYRING_USERNAME)
        except Exception as exc:
            raise CredentialBackendError("读取操作系统凭证库失败") from exc
        return None if value is None else str(value)

    def set(self, credential_id: str, secret: str) -> None:
        module = self._require()
        try:
            module.set_password(credential_id, _KEYRING_USERNAME, secret)
        except Exception as exc:
            raise CredentialBackendError("写入操作系统凭证库失败") from exc

    def delete(self, credential_id: str) -> bool:
        module = self._require()
        try:
            module.delete_password(credential_id, _KEYRING_USERNAME)
        except Exception as exc:
            if type(exc).__name__ == "PasswordDeleteError":
                return False
            raise CredentialBackendError("删除操作系统凭证失败") from exc
        return True


class AuditLog:
    """Append-only audit trail that must never contain secret values."""

    def __init__(self, path: Path) -> None:
        self.path = path
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.Lock()

    def append(
        self,
        action: str,
        *,
        provider: str,
        profile: str,
        fingerprint: str = "",
        result: str = "ok",
        detail: str = "",
    ) -> None:
        record = {
            "ts": utc_now(),
            "action": action,
            "provider": provider,
            "profile": profile,
            "fingerprint": fingerprint,
            "result": result,
            "detail": detail,
        }
        line = json.dumps(record, ensure_ascii=False, separators=(",", ":")) + "\n"
        with self._lock, self.path.open("a", encoding="utf-8", newline="\n") as handle:
            handle.write(line)
            handle.flush()
            os.fsync(handle.fileno())


class CredentialIndex:
    """SQLite table for metadata; the secret is never stored here."""

    def __init__(self, db_path: Path) -> None:
        self.db_path = db_path
        db_path.parent.mkdir(parents=True, exist_ok=True)
        self._init_schema()

    @contextmanager
    def _connect(self) -> Iterator[sqlite3.Connection]:
        connection = sqlite3.connect(self.db_path, timeout=10)
        connection.row_factory = sqlite3.Row
        try:
            connection.execute("PRAGMA busy_timeout = 5000")
            yield connection
            connection.commit()
        finally:
            connection.close()

    def _init_schema(self) -> None:
        with self._connect() as connection:
            connection.execute("PRAGMA journal_mode=WAL")
            connection.execute(
                """
                CREATE TABLE IF NOT EXISTS credentials (
                    provider TEXT NOT NULL,
                    profile TEXT NOT NULL,
                    display_name TEXT NOT NULL,
                    masked TEXT NOT NULL,
                    fingerprint TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    PRIMARY KEY (provider, profile)
                )
                """
            )

    def list(self) -> list[CredentialRecord]:
        with self._connect() as connection:
            rows = connection.execute(
                "SELECT * FROM credentials ORDER BY provider, profile"
            ).fetchall()
        return [self._to_record(row) for row in rows]

    def get(self, provider: str, profile: str) -> CredentialRecord | None:
        with self._connect() as connection:
            row = connection.execute(
                "SELECT * FROM credentials WHERE provider = ? AND profile = ?",
                (provider, profile),
            ).fetchone()
        return self._to_record(row) if row is not None else None

    def upsert(self, record: CredentialRecord) -> None:
        with self._connect() as connection:
            connection.execute(
                """
                INSERT OR REPLACE INTO credentials (
                    provider, profile, display_name, masked, fingerprint, updated_at
                )
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (
                    record.provider,
                    record.profile,
                    record.display_name,
                    record.masked,
                    record.fingerprint,
                    record.updated_at,
                ),
            )

    def delete(self, provider: str, profile: str) -> bool:
        with self._connect() as connection:
            cursor = connection.execute(
                "DELETE FROM credentials WHERE provider = ? AND profile = ?",
                (provider, profile),
            )
            return cursor.rowcount > 0

    @staticmethod
    def _to_record(row: sqlite3.Row) -> CredentialRecord:
        return CredentialRecord(
            provider=row["provider"],
            profile=row["profile"],
            display_name=row["display_name"],
            masked=row["masked"],
            fingerprint=row["fingerprint"],
            updated_at=row["updated_at"],
        )


class CredentialStore:
    """Validate, store in the OS keyring, and index metadata only."""

    def __init__(
        self,
        db_path: Path,
        audit_path: Path,
        backend: CredentialBackend,
    ) -> None:
        self.index = CredentialIndex(db_path)
        self.audit = AuditLog(audit_path)
        self.backend = backend

    @staticmethod
    def validate_identity(provider: str, profile: str) -> None:
        if not _ID_RE.fullmatch(provider) or not _ID_RE.fullmatch(profile):
            raise CredentialValidationError(
                "provider 与 profile 只能使用小写字母、数字、点、下划线和连字符，"
                "长度不超过 64。"
            )

    def list(self) -> list[CredentialRecord]:
        return self.index.list()

    def save(
        self,
        provider: str,
        profile: str,
        key: str,
        display_name: str | None = None,
    ) -> CredentialRecord:
        self.validate_identity(provider, profile)
        key = key.strip()
        if not _MIN_KEY_LENGTH <= len(key) <= _MAX_KEY_LENGTH:
            raise CredentialValidationError(
                f"密钥长度必须在 {_MIN_KEY_LENGTH} 到 {_MAX_KEY_LENGTH} 个字符之间。"
            )
        if any(ord(char) < 32 or ord(char) == 127 for char in key):
            raise CredentialValidationError("密钥不能包含控制字符或换行。")

        existing = self.index.get(provider, profile)
        name = (display_name or "").strip()
        if not name:
            name = existing.display_name if existing is not None else provider
        if any(ord(char) < 32 for char in name):
            raise CredentialValidationError("显示名不能包含控制字符。")

        credential_id = f"harness:{provider}:{profile}"
        existed = existing is not None
        try:
            self.backend.set(credential_id, key)
        except CredentialUnavailableError as exc:
            with suppress(CredentialError):
                self.audit.append(
                    "credential.save",
                    provider=provider,
                    profile=profile,
                    result="unavailable",
                    detail=str(exc),
                )
            raise
        except CredentialBackendError as exc:
            with suppress(CredentialError):
                self.audit.append(
                    "credential.save",
                    provider=provider,
                    profile=profile,
                    result="error",
                    detail=str(exc),
                )
            raise

        record = CredentialRecord(
            provider=provider,
            profile=profile,
            display_name=name,
            masked="****" + key[-4:],
            fingerprint=hashlib.sha256(key.encode("utf-8")).hexdigest()[:_FINGERPRINT_LENGTH],
            updated_at=utc_now(),
        )
        try:
            self.index.upsert(record)
        except Exception as exc:
            with suppress(CredentialError):
                self.backend.delete(credential_id)
            raise CredentialError("凭证元数据写入失败。") from exc

        action = "credential.rotate" if existed else "credential.create"
        try:
            self.audit.append(
                action,
                provider=provider,
                profile=profile,
                fingerprint=record.fingerprint,
            )
        except OSError as exc:
            raise CredentialError("审计日志写入失败。") from exc
        return record

    def delete(self, provider: str, profile: str) -> None:
        self.validate_identity(provider, profile)
        existing = self.index.get(provider, profile)
        if existing is None:
            raise CredentialNotFoundError("凭证不存在。")

        credential_id = f"harness:{provider}:{profile}"
        try:
            removed = self.backend.delete(credential_id)
        except CredentialUnavailableError as exc:
            with suppress(CredentialError):
                self.audit.append(
                    "credential.delete",
                    provider=provider,
                    profile=profile,
                    fingerprint=existing.fingerprint,
                    result="unavailable",
                    detail=str(exc),
                )
            raise
        except CredentialBackendError as exc:
            with suppress(CredentialError):
                self.audit.append(
                    "credential.delete",
                    provider=provider,
                    profile=profile,
                    fingerprint=existing.fingerprint,
                    result="error",
                    detail=str(exc),
                )
            raise

        self.index.delete(provider, profile)
        try:
            self.audit.append(
                "credential.delete",
                provider=provider,
                profile=profile,
                fingerprint=existing.fingerprint,
                detail="" if removed else "keyring entry already absent",
            )
        except OSError as exc:
            raise CredentialError("审计日志写入失败。") from exc

    def to_model(self, record: CredentialRecord) -> Credential:
        return Credential.model_validate(record, from_attributes=True)
