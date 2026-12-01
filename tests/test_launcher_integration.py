from __future__ import annotations

import contextlib
import os
import signal
import subprocess
import sys
import time
from pathlib import Path

import pytest

from harness.runtime import check_health, pid_alive, read_runtime, wait_for_runtime

REPO_ROOT = Path(__file__).resolve().parents[1]
SRC = REPO_ROOT / "src"


def _subprocess_env() -> dict[str, str]:
    env = os.environ.copy()
    existing = env.get("PYTHONPATH")
    env["PYTHONPATH"] = (
        f"{SRC}{os.pathsep}{existing}" if existing else str(SRC)
    )
    env["PYTHONUTF8"] = "1"
    return env


def _run_launcher(home: Path) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [
            sys.executable,
            "-m",
            "harness.launcher",
            "--home",
            str(home),
            "--port",
            "0",
            "--no-browser",
            "--timeout",
            "20",
        ],
        cwd=REPO_ROOT,
        env=_subprocess_env(),
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=45,
    )


def _run_stop(home: Path) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [
            sys.executable,
            "-m",
            "harness.launcher",
            "--home",
            str(home),
            "--stop",
            "--timeout",
            "20",
        ],
        cwd=REPO_ROOT,
        env=_subprocess_env(),
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=45,
    )


def _kill(pid: int) -> None:
    if os.name == "nt":
        subprocess.run(
            ["taskkill", "/PID", str(pid), "/F"],
            capture_output=True,
            text=True,
        )
        return
    with contextlib.suppress(ProcessLookupError):
        os.kill(pid, signal.SIGKILL)


def _wait_dead(pid: int, timeout: float = 10.0) -> None:
    deadline = time.monotonic() + timeout
    while pid_alive(pid):
        if time.monotonic() >= deadline:
            raise AssertionError(f"process {pid} is still alive")
        time.sleep(0.1)


@pytest.mark.integration
def test_launcher_starts_reuses_and_recovers_from_stale_runtime(
    tmp_path: Path,
) -> None:
    home = tmp_path / "home"
    first = _run_launcher(home)
    assert first.returncode == 0, first.stderr
    runtime = read_runtime(home / "runtime.json")
    assert runtime is not None

    try:
        assert check_health(runtime)
        second = _run_launcher(home)
        assert second.returncode == 0, second.stderr
        same = read_runtime(home / "runtime.json")
        assert same is not None
        assert same.pid == runtime.pid
    finally:
        _kill(runtime.pid)
        _wait_dead(runtime.pid)

    assert (home / "runtime.json").exists()
    third = _run_launcher(home)
    assert third.returncode == 0, third.stderr
    fresh = read_runtime(home / "runtime.json")
    assert fresh is not None
    assert fresh.pid != runtime.pid
    try:
        assert check_health(fresh)
    finally:
        _kill(fresh.pid)
        _wait_dead(fresh.pid)


@pytest.mark.integration
def test_launcher_stop_requests_graceful_shutdown(tmp_path: Path) -> None:
    home = tmp_path / "home"
    first = _run_launcher(home)
    assert first.returncode == 0, first.stderr
    runtime = read_runtime(home / "runtime.json")
    assert runtime is not None

    try:
        assert check_health(runtime)
        stopped = _run_stop(home)
        assert stopped.returncode == 0, stopped.stderr
        assert "Harness 已停止" in stopped.stdout
        _wait_dead(runtime.pid)
        assert not (home / "runtime.json").exists()
    finally:
        if pid_alive(runtime.pid):
            _kill(runtime.pid)
            _wait_dead(runtime.pid)


@pytest.mark.integration
def test_simultaneous_launchers_share_one_backend(tmp_path: Path) -> None:
    home = tmp_path / "home"
    command = [
        sys.executable,
        "-m",
        "harness.launcher",
        "--home",
        str(home),
        "--port",
        "0",
        "--no-browser",
        "--timeout",
        "20",
    ]
    launchers = [
        subprocess.Popen(
            command,
            cwd=REPO_ROOT,
            env=_subprocess_env(),
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            encoding="utf-8",
        )
        for _ in range(2)
    ]
    results = [launcher.communicate(timeout=60) for launcher in launchers]
    runtime = read_runtime(home / "runtime.json")
    assert runtime is not None
    try:
        for launcher, (_, stderr) in zip(launchers, results, strict=True):
            assert launcher.returncode == 0, stderr
        assert check_health(runtime)
        outputs = "".join(stdout for stdout, _ in results)
        assert outputs.count("Harness 已启动") == 1
        assert outputs.count("Harness 已在运行") == 1
    finally:
        _kill(runtime.pid)
        _wait_dead(runtime.pid)


@pytest.mark.integration
def test_second_backend_refuses_same_home(tmp_path: Path) -> None:
    home = tmp_path / "home"
    runtime = None
    first = subprocess.Popen(
        [
            sys.executable,
            "-m",
            "harness",
            "--home",
            str(home),
            "--port",
            "0",
            "--no-browser",
        ],
        cwd=REPO_ROOT,
        env=_subprocess_env(),
        stdin=subprocess.DEVNULL,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    try:
        runtime = wait_for_runtime(home / "runtime.json", timeout=20)
        assert runtime is not None

        second = subprocess.run(
            [
                sys.executable,
                "-m",
                "harness",
                "--home",
                str(home),
                "--port",
                "0",
                "--no-browser",
            ],
            cwd=REPO_ROOT,
            env=_subprocess_env(),
            capture_output=True,
            text=True,
            encoding="utf-8",
            timeout=20,
        )
        assert second.returncode == 2
        assert "already running" in second.stderr.lower()
        still = read_runtime(home / "runtime.json")
        assert still is not None
        assert still.pid == runtime.pid
    finally:
        leftover = runtime or read_runtime(home / "runtime.json")
        if leftover is not None:
            _kill(leftover.pid)
            _wait_dead(leftover.pid)
        _kill(first.pid)
        _wait_dead(first.pid)
