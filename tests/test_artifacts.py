from __future__ import annotations

import base64
from pathlib import Path

import pytest

from harness.artifacts import ArtifactError, ArtifactStore


def test_put_bytes_is_content_addressed(tmp_path: Path) -> None:
    store = ArtifactStore(tmp_path / "artifacts")
    artifact = store.put_bytes(b"hello", name="hello.txt", media_type="text/plain")

    assert artifact.size == 5
    path = store.data_path(artifact.sha256)
    assert path is not None
    assert path.read_bytes() == b"hello"
    assert store.get_meta(artifact.sha256) == artifact


def test_identical_bytes_are_deduplicated(tmp_path: Path) -> None:
    store = ArtifactStore(tmp_path / "artifacts")
    first = store.put_bytes(b"same", name="a.bin", media_type="application/octet-stream")
    second = store.put_bytes(b"same", name="b.bin", media_type="application/octet-stream")

    assert first.sha256 == second.sha256
    assert second.name == "a.bin"
    files = [path for path in (tmp_path / "artifacts").rglob("*") if path.is_file()]
    assert len(files) == 2


def test_put_base64_accepts_whitespace(tmp_path: Path) -> None:
    store = ArtifactStore(tmp_path / "artifacts")
    encoded = base64.b64encode(b"metrics").decode("ascii")
    artifact = store.put_base64(f"  {encoded}\n", name="m.csv", media_type="text/csv")
    assert store.data_path(artifact.sha256).read_bytes() == b"metrics"  # type: ignore[union-attr]


def test_invalid_base64_is_rejected(tmp_path: Path) -> None:
    store = ArtifactStore(tmp_path / "artifacts")
    with pytest.raises(ArtifactError):
        store.put_base64("!!!", name="x.bin", media_type="application/octet-stream")


def test_invalid_sha_is_rejected(tmp_path: Path) -> None:
    store = ArtifactStore(tmp_path / "artifacts")
    with pytest.raises(ArtifactError):
        store.get_meta("../../etc/passwd")
    with pytest.raises(ArtifactError):
        store.data_path("0" * 63)
