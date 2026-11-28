"""Content-addressed artifact storage.

Artifacts are stored by SHA-256 so identical outputs are written once and
can be referenced from event logs without copying bytes into the database.
"""

from __future__ import annotations

import base64
import binascii
import hashlib
import json
import os
import re
import uuid
from pathlib import Path

from .models import Artifact

_SHA_RE = re.compile(r"^[a-f0-9]{64}$")


class ArtifactError(RuntimeError):
    """Raised when artifact metadata or content is invalid."""


class ArtifactStore:
    def __init__(self, root: Path) -> None:
        self.root = root
        self.root.mkdir(parents=True, exist_ok=True)

    def _validate_sha(self, sha256: str) -> str:
        if not _SHA_RE.fullmatch(sha256):
            raise ArtifactError(f"invalid sha256: {sha256!r}")
        return sha256

    def _directory(self, sha256: str) -> Path:
        return self.root / sha256[:2]

    def _data_path(self, sha256: str) -> Path:
        return self._directory(sha256) / sha256

    def _meta_path(self, sha256: str) -> Path:
        return self._directory(sha256) / f"{sha256}.json"

    def put_bytes(self, data: bytes, *, name: str, media_type: str) -> Artifact:
        sha256 = hashlib.sha256(data).hexdigest()
        directory = self._directory(sha256)
        directory.mkdir(parents=True, exist_ok=True)
        data_path = self._data_path(sha256)
        meta_path = self._meta_path(sha256)

        if meta_path.exists():
            existing = self.get_meta(sha256)
            if existing is not None:
                return existing

        if not data_path.exists():
            tmp_path = data_path.with_name(f"{data_path.name}.{uuid.uuid4().hex}.tmp")
            tmp_path.write_bytes(data)
            os.replace(tmp_path, data_path)

        artifact = Artifact(
            sha256=sha256,
            size=len(data),
            media_type=media_type,
            name=name,
        )
        meta_path.write_text(
            json.dumps(artifact.model_dump(), ensure_ascii=False),
            encoding="utf-8",
        )
        return artifact

    def put_base64(self, content_base64: str, *, name: str, media_type: str) -> Artifact:
        compact = "".join(content_base64.split())
        try:
            data = base64.b64decode(compact, validate=True)
        except (binascii.Error, ValueError) as exc:
            raise ArtifactError("invalid base64 content") from exc
        return self.put_bytes(data, name=name, media_type=media_type)

    def get_meta(self, sha256: str) -> Artifact | None:
        self._validate_sha(sha256)
        meta_path = self._meta_path(sha256)
        if not meta_path.exists():
            return None
        try:
            payload = json.loads(meta_path.read_text(encoding="utf-8"))
            return Artifact.model_validate(payload)
        except (OSError, ValueError) as exc:
            raise ArtifactError(f"corrupt artifact metadata: {sha256}") from exc

    def data_path(self, sha256: str) -> Path | None:
        self._validate_sha(sha256)
        data_path = self._data_path(sha256)
        return data_path if data_path.exists() else None
