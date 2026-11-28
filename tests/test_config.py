from __future__ import annotations

import json
import socket
from dataclasses import replace
from pathlib import Path

import pytest

from harness.config import bind_server_socket, clear_runtime, new_settings, write_runtime


def _free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(("127.0.0.1", 0))
        return int(sock.getsockname()[1])


def _occupied_socket() -> tuple[socket.socket, int]:
    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    sock.bind(("127.0.0.1", 0))
    sock.listen(1)
    return sock, int(sock.getsockname()[1])


def test_bind_prefers_candidate_port() -> None:
    candidate = _free_port()
    bound, port = bind_server_socket([candidate], "127.0.0.1")
    try:
        assert port == candidate
    finally:
        bound.close()


def test_bind_skips_occupied_port() -> None:
    occupied, busy_port = _occupied_socket()
    try:
        bound, port = bind_server_socket([busy_port, 0], "127.0.0.1")
        try:
            assert port != busy_port
        finally:
            bound.close()
    finally:
        occupied.close()


def test_explicit_port_fails_loudly() -> None:
    occupied, busy_port = _occupied_socket()
    try:
        with pytest.raises(OSError):
            bind_server_socket([busy_port], "127.0.0.1", allow_ephemeral=False)
    finally:
        occupied.close()


def test_runtime_file_roundtrip(tmp_path: Path) -> None:
    settings = replace(new_settings(home=tmp_path / "home"), port=4276)
    write_runtime(settings)

    payload = json.loads(settings.runtime_path.read_text(encoding="utf-8"))
    assert payload["port"] == 4276
    assert payload["token"] == settings.token
    assert payload["pid"] > 0

    clear_runtime(settings)
    assert not settings.runtime_path.exists()
