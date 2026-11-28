from __future__ import annotations

import json
import os
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

from harness.config import APP_NAME
from harness.runtime import (
    RuntimeInfo,
    check_health,
    parse_runtime,
    pid_alive,
    read_runtime,
    remove_runtime,
    runtime_is_healthy,
    wait_for_runtime,
)

TOKEN = "test-token"
STARTED_AT = "2026-11-29T00:00:00.000+00:00"


def _payload(**overrides: object) -> dict[str, object]:
    payload: dict[str, object] = {
        "app": APP_NAME,
        "version": "0.0.1",
        "pid": os.getpid(),
        "host": "127.0.0.1",
        "port": 4276,
        "token": TOKEN,
        "started_at": STARTED_AT,
    }
    payload.update(overrides)
    return payload


class _HealthHandler(BaseHTTPRequestHandler):
    payload: dict[str, Any] = {}

    def do_GET(self) -> None:  # noqa: N802 - stdlib handler name
        body = json.dumps(self.payload).encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *args: object) -> None:
        return


def test_parse_runtime_accepts_valid_payload() -> None:
    runtime = parse_runtime(_payload())
    assert runtime is not None
    assert runtime.pid == os.getpid()
    assert runtime.base_url == "http://127.0.0.1:4276"


def test_parse_runtime_rejects_non_loopback_and_bad_types() -> None:
    assert parse_runtime(_payload(host="0.0.0.0")) is None
    assert parse_runtime(_payload(pid="123")) is None
    assert parse_runtime(_payload(port=True)) is None
    assert parse_runtime({"app": APP_NAME}) is None


def test_read_runtime_handles_missing_and_corrupt_files(tmp_path: Path) -> None:
    path = tmp_path / "runtime.json"
    assert read_runtime(path) is None
    path.write_text("{not json", encoding="utf-8")
    assert read_runtime(path) is None
    path.write_text(json.dumps(_payload()), encoding="utf-8")
    assert read_runtime(path) is not None


def test_pid_alive_for_current_and_impossible_pid() -> None:
    assert pid_alive(os.getpid())
    assert not pid_alive(2_000_000_000)


def test_bootstrap_url_percent_encodes_token() -> None:
    runtime = RuntimeInfo(
        app=APP_NAME,
        version="0.0.1",
        pid=os.getpid(),
        host="127.0.0.1",
        port=4276,
        token="a+b/c=",
        started_at=STARTED_AT,
    )
    assert runtime.bootstrap_url == (
        "http://127.0.0.1:4276/bootstrap?token=a%2Bb%2Fc%3D"
    )


def test_health_requires_matching_pid_and_start_time() -> None:
    server = ThreadingHTTPServer(("127.0.0.1", 0), _HealthHandler)
    port = int(server.server_address[1])
    _HealthHandler.payload = {
        "status": "ok",
        "pid": os.getpid(),
        "port": port,
        "started_at": STARTED_AT,
    }
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        runtime = RuntimeInfo(
            app=APP_NAME,
            version="0.0.1",
            pid=os.getpid(),
            host="127.0.0.1",
            port=port,
            token=TOKEN,
            started_at=STARTED_AT,
        )
        assert check_health(runtime, timeout=1.0)
        assert runtime_is_healthy(runtime, timeout=1.0)

        wrong_pid = RuntimeInfo(
            app=runtime.app,
            version=runtime.version,
            pid=os.getpid() + 1,
            host=runtime.host,
            port=runtime.port,
            token=runtime.token,
            started_at=runtime.started_at,
        )
        assert not runtime_is_healthy(wrong_pid, timeout=1.0)

        wrong_start = RuntimeInfo(
            app=runtime.app,
            version=runtime.version,
            pid=runtime.pid,
            host=runtime.host,
            port=runtime.port,
            token=runtime.token,
            started_at="2026-11-29T00:00:01.000+00:00",
        )
        assert not check_health(wrong_start, timeout=1.0)
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=2)


def test_wait_for_runtime_and_remove(tmp_path: Path) -> None:
    server = ThreadingHTTPServer(("127.0.0.1", 0), _HealthHandler)
    port = int(server.server_address[1])
    _HealthHandler.payload = {
        "status": "ok",
        "pid": os.getpid(),
        "port": port,
        "started_at": STARTED_AT,
    }
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    path = tmp_path / "runtime.json"
    payload = _payload(port=port)
    path.write_text(json.dumps(payload), encoding="utf-8")
    try:
        runtime = wait_for_runtime(path, timeout=2.0)
        assert runtime is not None
        assert runtime.port == port
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=2)

    assert remove_runtime(path)
    assert not remove_runtime(path)
