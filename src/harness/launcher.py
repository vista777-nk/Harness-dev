"""Start the backend, or attach to one that is already healthy.

This is the T-001 launcher skeleton. It deliberately stays a Python module so
the Windows ``.exe`` wrapper (T-008) can reuse exactly the same logic.
"""

from __future__ import annotations

import argparse
import contextlib
import os
import signal
import subprocess
import sys
import time
import webbrowser
from pathlib import Path

from .config import Settings, new_settings
from .instance import InstanceLock, InstanceLockError
from .runtime import (
    RuntimeInfo,
    pid_alive,
    read_runtime,
    remove_runtime,
    runtime_is_healthy,
    wait_for_runtime,
)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="harness-launcher",
        description="Start Harness, or open the workbench already running.",
    )
    parser.add_argument("--home", type=Path, default=None, help="override the state directory")
    parser.add_argument("--port", type=int, default=None, help="bind one explicit port")
    parser.add_argument(
        "--no-browser",
        action="store_true",
        help="do not open the system browser",
    )
    parser.add_argument(
        "--timeout",
        type=float,
        default=20.0,
        help="seconds to wait for a starting backend (default: 20)",
    )
    return parser


def open_browser(url: str) -> bool:
    """Open the bootstrap URL in the system browser."""
    return webbrowser.open(url, new=2)


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    settings = new_settings(home=args.home)
    launcher_lock = InstanceLock(settings.home / "launcher.lock", timeout=args.timeout)

    try:
        launcher_lock.acquire()
    except InstanceLockError:
        runtime = wait_for_runtime(settings.runtime_path, timeout=args.timeout)
        if runtime is None:
            print(
                "另一个启动器正在启动 Harness，但后台尚未就绪；请稍后重试。",
                file=sys.stderr,
            )
            return 2
        return _attach(runtime, no_browser=args.no_browser)

    try:
        return _ensure_backend(
            settings,
            port=args.port,
            no_browser=args.no_browser,
            timeout=args.timeout,
        )
    finally:
        launcher_lock.release()


def _ensure_backend(
    settings: Settings,
    *,
    port: int | None,
    no_browser: bool,
    timeout: float,
) -> int:
    existing = read_runtime(settings.runtime_path)
    if existing is not None:
        if runtime_is_healthy(existing):
            print(f"Harness 已在运行：{existing.base_url}")
            return _attach(existing, no_browser=no_browser)
        print(f"发现过期 runtime.json（PID {existing.pid}），清理后重启。")
        if not remove_runtime(settings.runtime_path) and settings.runtime_path.exists():
            print(
                f"无法清理过期运行时文件：{settings.runtime_path}",
                file=sys.stderr,
            )
            return 1
    elif settings.runtime_path.exists():
        print("runtime.json 无法解析，按过期文件清理。")
        if not remove_runtime(settings.runtime_path) and settings.runtime_path.exists():
            print(
                f"无法清理损坏的运行时文件：{settings.runtime_path}",
                file=sys.stderr,
            )
            return 1

    runtime = _start_backend(settings, port=port, timeout=timeout)
    if runtime is None:
        return 1
    print(f"Harness 已启动：{runtime.base_url}")
    print(f"运行时文件：{settings.runtime_path}")
    return _attach(runtime, no_browser=no_browser)


def _start_backend(
    settings: Settings,
    *,
    port: int | None,
    timeout: float,
) -> RuntimeInfo | None:
    log_path = settings.home / "logs" / "backend.log"
    log_path.parent.mkdir(parents=True, exist_ok=True)
    command = [
        sys.executable,
        "-m",
        "harness",
        "--home",
        str(settings.home),
        "--no-browser",
    ]
    if port is not None:
        command.extend(["--port", str(port)])

    creationflags = 0
    start_new_session = False
    if os.name == "nt":
        creationflags = getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0)
    else:
        start_new_session = True

    with log_path.open("ab") as log:
        process = subprocess.Popen(
            command,
            stdin=subprocess.DEVNULL,
            stdout=log,
            stderr=subprocess.STDOUT,
            creationflags=creationflags,
            start_new_session=start_new_session,
        )

    # The venv ``python.exe`` on Windows is a redirector that starts the real
    # interpreter as a child, so ``process.pid`` is not the backend PID.
    # A healthy manifest is enough: this launcher holds the launcher lock and
    # removed any stale manifest before spawning.
    runtime = wait_for_runtime(settings.runtime_path, timeout=timeout)
    if runtime is not None:
        return runtime

    _terminate(process)
    runtime = read_runtime(settings.runtime_path)
    if runtime is not None:
        _terminate_pid(runtime.pid)
    print("后台未在超时内就绪。最近日志：", file=sys.stderr)
    tail = _tail(log_path)
    if tail:
        print(tail, file=sys.stderr)
    else:
        print(f"（日志为空：{log_path}）", file=sys.stderr)
    return None


def _attach(runtime: RuntimeInfo, *, no_browser: bool) -> int:
    if not no_browser and not open_browser(runtime.bootstrap_url):
        print(
            "无法自动打开系统浏览器；请从启动器重试，或读取 runtime.json 手动打开。",
            file=sys.stderr,
        )
    return 0


def _terminate(process: subprocess.Popen[bytes]) -> None:
    if process.poll() is not None:
        return
    process.terminate()
    try:
        process.wait(timeout=5)
    except subprocess.TimeoutExpired:
        process.kill()
        with contextlib.suppress(subprocess.TimeoutExpired):
            process.wait(timeout=5)


def _terminate_pid(pid: int, *, timeout: float = 5.0) -> None:
    """Best-effort stop of the real backend PID after a failed startup."""
    try:
        os.kill(pid, signal.SIGTERM)
    except (OSError, ValueError):
        return
    deadline = time.monotonic() + timeout
    while pid_alive(pid):
        if time.monotonic() >= deadline:
            return
        time.sleep(0.1)


def _tail(path: Path, lines: int = 20) -> str:
    try:
        text = path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return ""
    return "\n".join(text.splitlines()[-lines:])


if __name__ == "__main__":  # pragma: no cover
    sys.exit(main())
