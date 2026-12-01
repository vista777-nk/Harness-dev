"""User-facing notifications with OS-specific adapters.

The launcher is usually started by double-click, so its console output is not
readable. Windows gets a modal message box; Linux uses ``zenity`` when it is
available. Other platforms keep the console message only until a native
adapter is verified.
"""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
from typing import Any

_MB_ICONINFORMATION = 0x40
_MB_SETFOREGROUND = 0x10000


def _platform_name() -> str:
    """Return the adapter name for the current platform."""
    if os.name == "nt":
        return "nt"
    if sys.platform.startswith("linux"):
        return "linux"
    return os.name


def message_box(
    title: str,
    message: str,
    *,
    platform: str | None = None,
) -> bool:
    """Show a modal informational dialog; return whether it opened.

    Windows uses ``MessageBoxW``; Linux uses ``zenity`` when installed.
    Unsupported platforms return ``False`` and keep the caller's console
    output. The OS calls stay isolated in this adapter so the core and the
    launcher remain free of direct platform dependencies.
    """
    current = _platform_name() if platform is None else platform
    if current == "nt":
        return _windows_message_box(title, message)
    if current == "linux":
        return _linux_message_box(title, message)
    return False


def _windows_message_box(
    title: str,
    message: str,
    *,
    windll: Any = None,
) -> bool:
    """Show one MessageBoxW; ``windll`` is injectable for tests."""
    if windll is None:
        import ctypes

        windll = getattr(ctypes, "windll", None)
    if windll is None:
        return False
    try:
        windll.user32.MessageBoxW(
            0,
            message,
            title,
            _MB_ICONINFORMATION | _MB_SETFOREGROUND,
        )
    except (AttributeError, OSError):
        return False
    return True


def _linux_message_box(
    title: str,
    message: str,
    *,
    which: Any = None,
    run: Any = None,
) -> bool:
    """Show a zenity info dialog when available; injectable for tests."""
    finder = shutil.which if which is None else which
    if finder("zenity") is None:
        return False
    runner = subprocess.run if run is None else run
    try:
        result = runner(
            [
                "zenity",
                "--info",
                "--no-markup",
                "--title",
                title,
                "--text",
                message,
            ],
            check=False,
            timeout=600,
        )
    except (OSError, subprocess.SubprocessError):
        return False
    return int(result.returncode) == 0
