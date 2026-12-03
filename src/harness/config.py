"""Runtime settings, local paths, and loopback socket binding."""

from __future__ import annotations

import contextlib
import json
import os
import secrets
import socket
from collections.abc import Iterable
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path

from . import __version__

APP_NAME = "Harness"
HOST = "127.0.0.1"
SESSION_COOKIE = "harness_session"

# 4276 == "HARN" on a phone keypad. Keep the first four candidates stable;
# the operating system picks the port only as a last resort.
PREFERRED_PORTS: tuple[int, ...] = (4276, 4277, 4278, 4279)


def utc_now() -> str:
    """Return a sortable UTC timestamp with second precision."""
    return datetime.now(UTC).isoformat(timespec="milliseconds")


def default_home() -> Path:
    """Return the per-user state directory, overridable for tests."""
    override = os.environ.get("HARNESS_HOME")
    if override:
        return Path(override).expanduser()
    local_appdata = os.environ.get("LOCALAPPDATA")
    if local_appdata:
        return Path(local_appdata) / APP_NAME
    return Path.home() / f".{APP_NAME.lower()}"


@dataclass(frozen=True)
class Settings:
    """Immutable runtime configuration shared by the app and the launcher."""

    home: Path
    host: str
    port: int
    token: str
    started_at: str
    open_browser: bool = False
    allowed_hosts: tuple[str, ...] = ("127.0.0.1", "localhost")
    preferred_ports: tuple[int, ...] = field(default=PREFERRED_PORTS)

    @property
    def data_dir(self) -> Path:
        return self.home / "data"

    @property
    def runs_dir(self) -> Path:
        return self.data_dir / "runs"

    @property
    def artifacts_dir(self) -> Path:
        return self.data_dir / "artifacts"

    @property
    def db_path(self) -> Path:
        return self.data_dir / "harness.db"

    @property
    def memory_db_path(self) -> Path:
        """Derived FTS index; safe to delete and rebuild from run logs."""
        return self.data_dir / "memory.db"

    @property
    def audit_path(self) -> Path:
        return self.data_dir / "audit.jsonl"

    @property
    def policies_path(self) -> Path:
        return self.home / "policies.toml"

    @property
    def projects_path(self) -> Path:
        return self.home / "projects.json"

    @property
    def workspaces_path(self) -> Path:
        return self.home / "workspaces.json"

    @property
    def runtime_path(self) -> Path:
        return self.home / "runtime.json"

    @property
    def base_url(self) -> str:
        return f"http://{self.host}:{self.port}"

    @property
    def allowed_origins(self) -> tuple[str, ...]:
        return (self.base_url, f"http://localhost:{self.port}")

    def ensure_dirs(self) -> None:
        for directory in (self.home, self.data_dir, self.runs_dir, self.artifacts_dir):
            directory.mkdir(parents=True, exist_ok=True)


def new_settings(
    *,
    home: Path | None = None,
    port: int = 0,
    open_browser: bool = False,
    token: str | None = None,
    allowed_hosts: tuple[str, ...] = ("127.0.0.1", "localhost"),
) -> Settings:
    settings = Settings(
        home=home or default_home(),
        host=HOST,
        port=port,
        token=token or secrets.token_urlsafe(32),
        started_at=utc_now(),
        open_browser=open_browser,
        allowed_hosts=allowed_hosts,
    )
    settings.ensure_dirs()
    return settings


def _new_socket() -> socket.socket:
    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    if os.name == "nt" and hasattr(socket, "SO_EXCLUSIVEADDRUSE"):
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
    return sock


def bind_server_socket(
    ports: Iterable[int],
    host: str = HOST,
    *,
    allow_ephemeral: bool = True,
) -> tuple[socket.socket, int]:
    """Bind the first available candidate port.

    The socket is bound but not listening; uvicorn owns the accept loop.
    With ``allow_ephemeral`` the OS assigns a free port after all candidate
    ports fail, which keeps the launcher working when 4276-4279 are occupied.
    """
    candidates = list(dict.fromkeys(port for port in ports if 0 <= port <= 65535))
    failures: list[str] = []

    for port in candidates:
        sock = _new_socket()
        try:
            sock.bind((host, port))
        except OSError as exc:
            failures.append(f"{port}: {exc}")
            sock.close()
            continue
        return sock, sock.getsockname()[1]

    if not allow_ephemeral:
        detail = "; ".join(failures) or "no candidate ports"
        raise OSError(f"no available loopback port ({detail})")

    sock = _new_socket()
    try:
        sock.bind((host, 0))
    except OSError:
        sock.close()
        raise
    return sock, sock.getsockname()[1]


def write_runtime(settings: Settings) -> None:
    """Atomically publish the live port and session token for the launcher."""
    payload = {
        "app": APP_NAME,
        "version": __version__,
        "pid": os.getpid(),
        "host": settings.host,
        "port": settings.port,
        "token": settings.token,
        "started_at": settings.started_at,
    }
    runtime_path = settings.runtime_path
    runtime_path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = runtime_path.with_name(runtime_path.name + ".tmp")
    tmp_path.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    os.replace(tmp_path, runtime_path)


def clear_runtime(settings: Settings) -> None:
    """Remove the runtime file only when it belongs to this process."""
    try:
        payload = json.loads(settings.runtime_path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return
    if payload.get("pid") == os.getpid():
        with contextlib.suppress(OSError):
            settings.runtime_path.unlink(missing_ok=True)
