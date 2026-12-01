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
import urllib.request
import webbrowser
from pathlib import Path

from .config import Settings, new_settings
from .instance import InstanceLock, InstanceLockError
from .notify import message_box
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
        help="seconds to wait for startup or shutdown (default: 20)",
    )
    parser.add_argument(
        "--stop",
        action="store_true",
        help="stop the backend for this home and release its port",
    )
    return parser


def open_browser(url: str) -> bool:
    """Open the bootstrap URL in the system browser."""
    return webbrowser.open(url, new=2)


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    settings = new_settings(home=args.home)
    if args.stop:
        return _stop_backend(settings, timeout=args.timeout)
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
        return _attach(runtime, no_browser=args.no_browser, already_running=True)

    try:
        outcome = _ensure_backend(
            settings,
            port=args.port,
            timeout=args.timeout,
        )
    finally:
        launcher_lock.release()

    if outcome is None:
        return 1
    runtime, already_running = outcome
    return _attach(
        runtime,
        no_browser=args.no_browser,
        already_running=already_running,
    )


def _ensure_backend(
    settings: Settings,
    *,
    port: int | None,
    timeout: float,
) -> tuple[RuntimeInfo, bool] | None:
    existing = read_runtime(settings.runtime_path)
    if existing is not None:
        if runtime_is_healthy(existing):
            print(f"Harness 已在运行：{existing.base_url}")
            return existing, True
        print(f"发现过期 runtime.json（PID {existing.pid}），清理后重启。")
        if not remove_runtime(settings.runtime_path) and settings.runtime_path.exists():
            print(
                f"无法清理过期运行时文件：{settings.runtime_path}",
                file=sys.stderr,
            )
            return None
    elif settings.runtime_path.exists():
        print("runtime.json 无法解析，按过期文件清理。")
        if not remove_runtime(settings.runtime_path) and settings.runtime_path.exists():
            print(
                f"无法清理损坏的运行时文件：{settings.runtime_path}",
                file=sys.stderr,
            )
            return None

    runtime = _start_backend(settings, port=port, timeout=timeout)
    if runtime is None:
        return None
    print(f"Harness 已启动：{runtime.base_url}")
    print(f"运行时文件：{settings.runtime_path}")
    return runtime, False


def _backend_command(
    settings: Settings,
    *,
    port: int | None,
    frozen: bool | None = None,
    executable: str | None = None,
) -> list[str]:
    """Build the backend command for source and frozen launchers.

    A frozen launcher cannot use ``-m harness`` because it is already the
    executable. It re-launches itself with the internal ``--backend`` switch;
    ``desktop.main`` dispatches that switch to the backend entry point.
    """
    is_frozen = bool(getattr(sys, "frozen", False)) if frozen is None else frozen
    exe = executable or sys.executable
    if is_frozen:
        command = [exe, "--backend", "--home", str(settings.home), "--no-browser"]
    else:
        command = [exe, "-m", "harness", "--home", str(settings.home), "--no-browser"]
    if port is not None:
        command.extend(["--port", str(port)])
    return command


def _backend_env(frozen: bool | None = None) -> dict[str, str]:
    """Environment for the detached backend process.

    A one-file frozen launcher spawns itself via ``sys.executable``. Without
    ``PYINSTALLER_RESET_ENVIRONMENT`` the child would inherit the parent's
    extraction directory and reuse it; when the parent exits, PyInstaller
    removes that directory and the still-running backend loses its bundled
    ``harness/web`` assets. The variable (PyInstaller >= 6.13) makes the child
    extract its own independent copy.
    """
    env = os.environ.copy()
    is_frozen = bool(getattr(sys, "frozen", False)) if frozen is None else frozen
    if is_frozen:
        env["PYINSTALLER_RESET_ENVIRONMENT"] = "1"
    return env


def _start_backend(
    settings: Settings,
    *,
    port: int | None,
    timeout: float,
) -> RuntimeInfo | None:
    log_path = settings.home / "logs" / "backend.log"
    log_path.parent.mkdir(parents=True, exist_ok=True)
    command = _backend_command(settings, port=port)
    env = _backend_env()

    creationflags = 0
    start_new_session = False
    if os.name == "nt":
        creationflags = getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0)
        # Keep the detached backend from holding a console window open after
        # the launcher exits. Its output is redirected to backend.log.
        creationflags |= getattr(subprocess, "CREATE_NO_WINDOW", 0)
    else:
        start_new_session = True

    with log_path.open("ab") as log:
        process = subprocess.Popen(
            command,
            stdin=subprocess.DEVNULL,
            stdout=log,
            stderr=subprocess.STDOUT,
            env=env,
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


def _request_shutdown(runtime: RuntimeInfo, *, timeout: float = 5.0) -> bool:
    """Ask the authenticated loopback backend to stop; never kill by PID here."""
    request = urllib.request.Request(
        f"{runtime.base_url}/api/shutdown",
        data=b"{}",
        method="POST",
        headers={
            "Authorization": f"Bearer {runtime.token}",
            "Content-Type": "application/json",
        },
    )
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    try:
        with opener.open(request, timeout=timeout) as response:  # noqa: S310
            return int(response.status) == 200
    except (OSError, ValueError):
        return False


def _stop_backend(settings: Settings, *, timeout: float) -> int:
    """Stop the backend for one home without guessing or killing other PIDs."""
    runtime = read_runtime(settings.runtime_path)
    if runtime is None:
        if settings.runtime_path.exists():
            print(
                f"runtime.json 无法解析；未结束任何进程：{settings.runtime_path}",
                file=sys.stderr,
            )
            return 1
        print("Harness 未在运行。")
        return 0

    if not runtime_is_healthy(runtime):
        if pid_alive(runtime.pid):
            print(
                f"后台 PID {runtime.pid} 存活但健康检查失败；未强制结束进程。",
                file=sys.stderr,
            )
            return 1
        if remove_runtime(settings.runtime_path) or not settings.runtime_path.exists():
            print(f"清理过期 runtime.json（PID {runtime.pid}）；后台未在运行。")
            return 0
        print(
            f"过期 runtime.json 清理失败：{settings.runtime_path}",
            file=sys.stderr,
        )
        return 1

    if not _request_shutdown(runtime):
        print("无法请求后台停止；未强制结束进程。", file=sys.stderr)
        return 1

    deadline = time.monotonic() + timeout
    while pid_alive(runtime.pid):
        if time.monotonic() >= deadline:
            print(
                f"后台停止超时（PID {runtime.pid}）：{runtime.base_url}",
                file=sys.stderr,
            )
            return 1
        time.sleep(0.1)

    leftover = read_runtime(settings.runtime_path)
    if (
        (leftover is None or leftover.pid == runtime.pid)
        and not remove_runtime(settings.runtime_path)
        and settings.runtime_path.exists()
    ):
        print(
            f"后台已停止，但运行时文件清理失败：{settings.runtime_path}",
            file=sys.stderr,
        )
        return 1
    print(f"Harness 已停止：{runtime.base_url}")
    return 0


def _attach(
    runtime: RuntimeInfo,
    *,
    no_browser: bool,
    already_running: bool = False,
) -> int:
    if no_browser:
        return 0
    opened = open_browser(runtime.bootstrap_url)
    if opened:
        # Do not echo the bootstrap token; the base URL is enough to confirm.
        print(f"已在系统浏览器打开：{runtime.base_url}")
        detail = "已在系统浏览器打开工作台。"
    else:
        print(
            "无法自动打开系统浏览器；请从启动器重试，或读取 runtime.json 手动打开。",
            file=sys.stderr,
        )
        detail = "无法自动打开系统浏览器；请从启动器重试，或读取 runtime.json 手动打开。"
    if already_running:
        # A double-click closes the console immediately; a modal dialog makes
        # the "reused existing backend" outcome visible on Windows.
        message_box(
            "Harness 已在运行",
            f"后台已在运行：{runtime.base_url}\n{detail}",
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
