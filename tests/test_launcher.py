from __future__ import annotations

import os
from pathlib import Path

import pytest

from harness import launcher
from harness.config import new_settings
from harness.runtime import RuntimeInfo

STARTED_AT = "2026-11-29T00:00:00.000+00:00"


def _runtime(*, pid: int = 12345) -> RuntimeInfo:
    return RuntimeInfo(
        app="Harness",
        version="0.0.1",
        pid=pid,
        host="127.0.0.1",
        port=4276,
        token="test-token",
        started_at=STARTED_AT,
    )


def test_backend_command_source_uses_module(tmp_path: Path) -> None:
    settings = new_settings(home=tmp_path)
    command = launcher._backend_command(
        settings,
        port=4280,
        frozen=False,
        executable=r"C:\Python\python.exe",
    )
    assert command == [
        r"C:\Python\python.exe",
        "-m",
        "harness",
        "--home",
        str(tmp_path),
        "--no-browser",
        "--port",
        "4280",
    ]


def test_backend_command_frozen_reuses_executable(tmp_path: Path) -> None:
    settings = new_settings(home=tmp_path)
    command = launcher._backend_command(
        settings,
        port=4280,
        frozen=True,
        executable=r"C:\Harness\Harness.exe",
    )
    assert command == [
        r"C:\Harness\Harness.exe",
        "--backend",
        "--home",
        str(tmp_path),
        "--no-browser",
        "--port",
        "4280",
    ]


def test_backend_env_source_keeps_environment() -> None:
    env = launcher._backend_env(frozen=False)
    assert "PYINSTALLER_RESET_ENVIRONMENT" not in env


def test_backend_env_frozen_resets_pyinstaller_environment() -> None:
    env = launcher._backend_env(frozen=True)
    assert env["PYINSTALLER_RESET_ENVIRONMENT"] == "1"


def test_main_reuses_healthy_backend(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    runtime = _runtime(pid=os.getpid())
    monkeypatch.setattr(launcher, "read_runtime", lambda path: runtime)
    monkeypatch.setattr(launcher, "runtime_is_healthy", lambda value, **kwargs: True)
    opened: list[str] = []
    monkeypatch.setattr(
        launcher, "open_browser", lambda url: opened.append(url) or True
    )
    boxes: list[tuple[str, str]] = []
    monkeypatch.setattr(
        launcher,
        "message_box",
        lambda title, message: boxes.append((title, message)) or True,
    )

    def fail_start(settings: object, **kwargs: object) -> RuntimeInfo:
        raise AssertionError("should not start a second backend")

    monkeypatch.setattr(launcher, "_start_backend", fail_start)

    assert launcher.main(["--home", str(tmp_path), "--timeout", "1"]) == 0
    assert opened == [runtime.bootstrap_url]
    assert len(boxes) == 1
    assert boxes[0][0] == "Harness 已在运行"
    assert runtime.base_url in boxes[0][1]


def test_main_replaces_stale_runtime(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    stale = _runtime(pid=999999)
    fresh = _runtime(pid=os.getpid())
    monkeypatch.setattr(launcher, "read_runtime", lambda path: stale)
    monkeypatch.setattr(launcher, "runtime_is_healthy", lambda value, **kwargs: False)
    removed: list[Path] = []
    monkeypatch.setattr(
        launcher,
        "remove_runtime",
        lambda path: removed.append(path) or True,
    )
    monkeypatch.setattr(
        launcher,
        "_start_backend",
        lambda settings, **kwargs: fresh,
    )
    opened: list[str] = []
    monkeypatch.setattr(
        launcher, "open_browser", lambda url: opened.append(url) or True
    )
    boxes: list[tuple[str, str]] = []
    monkeypatch.setattr(
        launcher,
        "message_box",
        lambda title, message: boxes.append((title, message)) or True,
    )

    assert launcher.main(["--home", str(tmp_path), "--timeout", "1"]) == 0
    assert removed == [tmp_path / "runtime.json"]
    assert opened == [fresh.bootstrap_url]
    assert boxes == []


def test_main_stops_when_stale_runtime_cannot_be_removed(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    stale = _runtime(pid=999999)
    (tmp_path / "runtime.json").write_text("stale\n", encoding="utf-8")
    monkeypatch.setattr(launcher, "read_runtime", lambda path: stale)
    monkeypatch.setattr(launcher, "runtime_is_healthy", lambda value, **kwargs: False)
    monkeypatch.setattr(launcher, "remove_runtime", lambda path: False)

    def fail_start(settings: object, **kwargs: object) -> RuntimeInfo:
        raise AssertionError("must not start with an unclean stale manifest")

    monkeypatch.setattr(launcher, "_start_backend", fail_start)

    assert launcher.main(["--home", str(tmp_path), "--timeout", "1"]) == 1


def test_main_no_browser_does_not_open(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    runtime = _runtime(pid=os.getpid())
    monkeypatch.setattr(launcher, "read_runtime", lambda path: runtime)
    monkeypatch.setattr(launcher, "runtime_is_healthy", lambda value, **kwargs: True)
    opened: list[str] = []
    monkeypatch.setattr(
        launcher, "open_browser", lambda url: opened.append(url) or True
    )

    assert (
        launcher.main(
            ["--home", str(tmp_path), "--timeout", "1", "--no-browser"]
        )
        == 0
    )
    assert opened == []


def test_main_stop_flag_delegates_without_starting(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    calls: list[float] = []
    monkeypatch.setattr(
        launcher,
        "_stop_backend",
        lambda settings, *, timeout: calls.append(timeout) or 0,
    )

    def fail_start(*args: object, **kwargs: object) -> RuntimeInfo:
        raise AssertionError("--stop must not start a backend")

    monkeypatch.setattr(launcher, "_start_backend", fail_start)

    assert (
        launcher.main(["--home", str(tmp_path), "--stop", "--timeout", "3"])
        == 0
    )
    assert calls == [3.0]


def test_stop_backend_requests_shutdown_and_removes_runtime(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    runtime = _runtime()
    (tmp_path / "runtime.json").write_text("placeholder\n", encoding="utf-8")
    monkeypatch.setattr(launcher, "read_runtime", lambda path: runtime)
    monkeypatch.setattr(launcher, "runtime_is_healthy", lambda value, **kwargs: True)
    requested: list[RuntimeInfo] = []
    monkeypatch.setattr(
        launcher,
        "_request_shutdown",
        lambda value, **kwargs: requested.append(value) or True,
    )
    monkeypatch.setattr(launcher, "pid_alive", lambda pid: False)

    assert launcher._stop_backend(launcher.new_settings(home=tmp_path), timeout=1) == 0
    assert requested == [runtime]
    assert not (tmp_path / "runtime.json").exists()


def test_stop_backend_does_not_kill_unhealthy_live_pid(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    runtime = _runtime()
    monkeypatch.setattr(launcher, "read_runtime", lambda path: runtime)
    monkeypatch.setattr(launcher, "runtime_is_healthy", lambda value, **kwargs: False)
    monkeypatch.setattr(launcher, "pid_alive", lambda pid: True)

    def fail_shutdown(*args: object, **kwargs: object) -> bool:
        raise AssertionError("must not request shutdown for an unhealthy backend")

    monkeypatch.setattr(launcher, "_request_shutdown", fail_shutdown)

    assert launcher._stop_backend(launcher.new_settings(home=tmp_path), timeout=1) == 1
