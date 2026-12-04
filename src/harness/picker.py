"""Native directory picker adapter for the local workbench.

Tk widgets must not be created in uvicorn's event-loop thread. The backend
spawns a short-lived copy of itself, which shows the OS dialog and writes the
selected path to a private JSON file. The parent process only reads that file
and validates the path.
"""

from __future__ import annotations

import contextlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
import threading
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

PICKER_TIMEOUT_SECONDS = 180.0
RESULT_VERSION = 1
MAX_RESULT_BYTES = 8192
MAX_PATH_LENGTH = 1000

_lock = threading.Lock()
_active_guard = threading.Lock()
_active_process: subprocess.Popen[bytes] | None = None


class PickerError(RuntimeError):
    """A picker failure with an explicit HTTP status and safe message."""

    def __init__(self, message: str, *, http_status: int) -> None:
        super().__init__(message)
        self.message = message
        self.http_status = http_status


class PickerBusyError(PickerError):
    def __init__(self) -> None:
        super().__init__(
            "已有目录选择窗口打开，请先完成或取消它。",
            http_status=409,
        )


class PickerTimeoutError(PickerError):
    def __init__(self) -> None:
        super().__init__("目录选择超时，请重试。", http_status=504)


class PickerUnavailableError(PickerError):
    def __init__(self) -> None:
        super().__init__(
            "当前环境无法打开原生目录选择窗口，请手动输入绝对路径。",
            http_status=501,
        )


class PickerFailedError(PickerError):
    def __init__(self) -> None:
        super().__init__("目录选择失败，请手动输入绝对路径。", http_status=500)


@dataclass(frozen=True)
class DirectoryPick:
    """A user-selected directory, or an explicit cancellation."""

    path: str | None
    cancelled: bool


def _picker_command(output: Path) -> list[str]:
    if getattr(sys, "frozen", False):
        return [sys.executable, "--pick-directory", "--picker-output", str(output)]
    return [
        sys.executable,
        "-m",
        "harness",
        "--pick-directory",
        "--picker-output",
        str(output),
    ]


def _creation_flags() -> int:
    if os.name == "nt":
        return int(getattr(subprocess, "CREATE_NO_WINDOW", 0))
    return 0


def _dialog_result() -> dict[str, object]:
    if os.name == "nt":
        return _windows_dialog()
    if sys.platform.startswith("linux"):
        return _linux_dialog()
    return {"error": "unavailable"}


def _windows_dialog() -> dict[str, object]:
    try:
        import tkinter as tk
        from tkinter import filedialog
    except Exception:
        return {"error": "unavailable"}

    root: Any | None = None
    try:
        root = tk.Tk()
        root.withdraw()
        root.attributes("-topmost", True)
        selected = filedialog.askdirectory(
            parent=root,
            title="选择 Harness 目录",
            mustexist=True,
        )
    except Exception:
        return {"error": "unavailable"}
    finally:
        if root is not None:
            with contextlib.suppress(Exception):
                root.destroy()
    if not selected:
        return {"path": "", "cancelled": True}
    return {"path": selected, "cancelled": False}


def _linux_dialog() -> dict[str, object]:
    if not (os.environ.get("DISPLAY") or os.environ.get("WAYLAND_DISPLAY")):
        return {"error": "unavailable"}
    zenity = shutil.which("zenity")
    if zenity is None:
        return {"error": "unavailable"}
    try:
        completed = subprocess.run(
            [
                zenity,
                "--file-selection",
                "--directory",
                "--title=选择 Harness 目录",
            ],
            capture_output=True,
            text=True,
            check=False,
        )
    except OSError:
        return {"error": "unavailable"}
    if completed.returncode == 1:
        return {"path": "", "cancelled": True}
    if completed.returncode != 0:
        return {"error": "unavailable"}
    return {"path": completed.stdout.strip(), "cancelled": False}


def _write_json(path: Path, payload: dict[str, object]) -> None:
    tmp_path = path.with_name(f"{path.name}.{os.getpid()}.tmp")
    try:
        tmp_path.write_text(
            json.dumps(payload, ensure_ascii=False),
            encoding="utf-8",
        )
        os.replace(tmp_path, path)
    finally:
        tmp_path.unlink(missing_ok=True)


def child_main(output: Path) -> int:
    """Run in the helper process: show the dialog and write one result file."""
    result = _dialog_result()
    payload = {
        "version": RESULT_VERSION,
        "path": result.get("path", ""),
        "cancelled": bool(result.get("cancelled", False)),
        "error": result.get("error", ""),
    }
    try:
        _write_json(output, payload)
    except OSError:
        return 1
    return 0


def _validated_path(raw: object) -> str:
    if not isinstance(raw, str):
        raise PickerFailedError()
    text = raw.strip()
    if (
        not text
        or len(text) > MAX_PATH_LENGTH
        or "\x00" in text
        or any(ord(char) < 32 for char in text)
    ):
        raise PickerFailedError()
    candidate = Path(text).expanduser()
    if not candidate.is_absolute():
        raise PickerFailedError()
    try:
        resolved = candidate.resolve(strict=True)
    except OSError as exc:
        raise PickerFailedError() from exc
    if not resolved.is_dir():
        raise PickerFailedError()
    result = str(resolved)
    if len(result) > MAX_PATH_LENGTH:
        raise PickerFailedError()
    return result


def _read_result(path: Path, returncode: int) -> DirectoryPick:
    try:
        data = path.read_bytes()
    except OSError as exc:
        raise PickerFailedError() from exc
    if len(data) > MAX_RESULT_BYTES:
        raise PickerFailedError()
    try:
        payload = json.loads(data.decode("utf-8"))
    except (UnicodeDecodeError, ValueError) as exc:
        raise PickerFailedError() from exc
    if not isinstance(payload, dict):
        raise PickerFailedError()
    if set(payload) != {"version", "path", "cancelled", "error"}:
        raise PickerFailedError()
    if payload.get("version") != RESULT_VERSION:
        raise PickerFailedError()
    error = payload.get("error", "")
    cancelled = payload.get("cancelled", False)
    selected = payload.get("path", "")
    if not isinstance(error, str) or not isinstance(cancelled, bool):
        raise PickerFailedError()
    if not isinstance(selected, str):
        raise PickerFailedError()
    if error:
        if error == "unavailable":
            raise PickerUnavailableError()
        raise PickerFailedError()
    if returncode != 0:
        raise PickerFailedError()
    if cancelled:
        return DirectoryPick(path=None, cancelled=True)
    return DirectoryPick(path=_validated_path(selected), cancelled=False)


def _set_active(process: subprocess.Popen[bytes] | None) -> None:
    global _active_process
    with _active_guard:
        _active_process = process


def _terminate(process: subprocess.Popen[bytes]) -> None:
    if process.poll() is not None:
        return
    process.terminate()
    try:
        process.wait(timeout=2)
        return
    except subprocess.TimeoutExpired:
        pass
    process.kill()
    with contextlib.suppress(subprocess.TimeoutExpired):
        process.wait(timeout=2)


def pick_directory(
    *,
    timeout: float = PICKER_TIMEOUT_SECONDS,
    command_factory: Callable[[Path], list[str]] = _picker_command,
) -> DirectoryPick:
    """Show one native directory dialog and return the explicit result."""
    if not _lock.acquire(blocking=False):
        raise PickerBusyError()

    handle, raw_path = tempfile.mkstemp(prefix="harness-picker-", suffix=".json")
    os.close(handle)
    output = Path(raw_path)
    output.unlink(missing_ok=True)
    try:
        try:
            command = command_factory(output)
        except OSError as exc:
            raise PickerUnavailableError() from exc
        try:
            process = subprocess.Popen(
                command,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                creationflags=_creation_flags(),
            )
        except OSError as exc:
            raise PickerUnavailableError() from exc
        _set_active(process)
        try:
            returncode = process.wait(timeout=timeout)
        except subprocess.TimeoutExpired as exc:
            _terminate(process)
            raise PickerTimeoutError() from exc
        finally:
            _set_active(None)
        return _read_result(output, returncode)
    finally:
        output.unlink(missing_ok=True)
        _lock.release()


def shutdown_picker() -> None:
    """Close an active dialog when the backend shuts down."""
    with _active_guard:
        process = _active_process
    if process is not None:
        _terminate(process)
