"""User-facing notifications with OS-specific adapters.

The launcher is usually started by double-click, so its console output is not
readable. Windows gets a modal message box; other platforms keep the console
message only until a native adapter is verified.
"""

from __future__ import annotations

import os
from typing import Any

_MB_ICONINFORMATION = 0x40
_MB_SETFOREGROUND = 0x10000


def message_box(
    title: str,
    message: str,
    *,
    platform: str | None = None,
) -> bool:
    """Show a modal informational dialog on Windows; return whether it opened.

    Non-Windows platforms return ``False`` and keep the caller's console
    output. The Windows call is isolated in this adapter so the core and the
    launcher stay free of direct Win32 dependencies.
    """
    current = os.name if platform is None else platform
    if current != "nt":
        return False
    return _windows_message_box(title, message)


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
