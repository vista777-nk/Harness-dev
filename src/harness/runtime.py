"""Runtime manifest validation and health probing for the launcher."""

from __future__ import annotations

import ctypes
import json
import os
import time
import urllib.parse
import urllib.request
from dataclasses import dataclass
from pathlib import Path

from .config import APP_NAME, HOST


@dataclass(frozen=True)
class RuntimeInfo:
    """A validated ``runtime.json`` written by a live backend."""

    app: str
    version: str
    pid: int
    host: str
    port: int
    token: str
    started_at: str

    @property
    def base_url(self) -> str:
        return f"http://{self.host}:{self.port}"

    @property
    def bootstrap_url(self) -> str:
        token = urllib.parse.quote(self.token, safe="")
        return f"{self.base_url}/bootstrap?token={token}"


def parse_runtime(payload: object) -> RuntimeInfo | None:
    """Validate a decoded manifest; unknown or malformed files are rejected."""
    if not isinstance(payload, dict):
        return None
    app = payload.get("app")
    version = payload.get("version")
    pid = payload.get("pid")
    host = payload.get("host")
    port = payload.get("port")
    token = payload.get("token")
    started_at = payload.get("started_at")
    if app != APP_NAME:
        return None
    if not isinstance(version, str) or not version:
        return None
    if type(pid) is not int or pid <= 0:
        return None
    if host != HOST:
        return None
    if type(port) is not int or not 1 <= port <= 65535:
        return None
    if not isinstance(token, str) or not token:
        return None
    if not isinstance(started_at, str) or not started_at:
        return None
    return RuntimeInfo(
        app=app,
        version=version,
        pid=pid,
        host=host,
        port=port,
        token=token,
        started_at=started_at,
    )


def read_runtime(path: Path) -> RuntimeInfo | None:
    """Read a runtime file; missing or corrupt files return ``None``."""
    try:
        text = path.read_text(encoding="utf-8")
    except OSError:
        return None
    try:
        payload = json.loads(text)
    except ValueError:
        return None
    return parse_runtime(payload)


def pid_alive(pid: int) -> bool:
    """Return whether a process with this PID is still running."""
    if pid <= 0:
        return False
    if os.name == "nt":
        return _windows_pid_alive(pid)
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    return True


def _windows_pid_alive(pid: int) -> bool:
    process_query_limited_information = 0x1000
    still_active = 259
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    handle = kernel32.OpenProcess(process_query_limited_information, False, pid)
    if not handle:
        return False
    try:
        exit_code = ctypes.c_ulong()
        if not kernel32.GetExitCodeProcess(handle, ctypes.byref(exit_code)):
            return False
        return exit_code.value == still_active
    finally:
        kernel32.CloseHandle(handle)


def check_health(runtime: RuntimeInfo, *, timeout: float = 2.0) -> bool:
    """Probe ``/api/health`` and require the manifest's PID and start time."""
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    try:
        with opener.open(  # noqa: S310 - fixed loopback URL
            f"{runtime.base_url}/api/health", timeout=timeout
        ) as response:
            if response.status != 200:
                return False
            payload = json.loads(response.read(65536))
    except (OSError, ValueError):
        return False
    if not isinstance(payload, dict):
        return False
    return (
        payload.get("status") == "ok"
        and payload.get("pid") == runtime.pid
        and payload.get("port") == runtime.port
        and payload.get("started_at") == runtime.started_at
    )


def runtime_is_healthy(runtime: RuntimeInfo, *, timeout: float = 2.0) -> bool:
    """Check both process liveness and the authenticated-start identity."""
    return pid_alive(runtime.pid) and check_health(runtime, timeout=timeout)


def wait_for_runtime(
    path: Path,
    *,
    timeout: float = 20.0,
    expected_pid: int | None = None,
    poll_interval: float = 0.1,
) -> RuntimeInfo | None:
    """Wait until a live backend publishes a matching runtime manifest."""
    deadline = time.monotonic() + timeout
    while True:
        runtime = read_runtime(path)
        if (
            runtime is not None
            and (expected_pid is None or runtime.pid == expected_pid)
            and runtime_is_healthy(runtime)
        ):
            return runtime
        if time.monotonic() >= deadline:
            return None
        time.sleep(poll_interval)


def remove_runtime(path: Path) -> bool:
    """Remove a stale manifest; return whether a file was removed."""
    try:
        path.unlink()
    except FileNotFoundError:
        return False
    except OSError:
        return False
    return True
