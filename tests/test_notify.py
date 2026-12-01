from __future__ import annotations

from types import SimpleNamespace

from harness import notify


def test_message_box_is_noop_off_windows(monkeypatch) -> None:
    calls: list[object] = []
    monkeypatch.setattr(
        notify,
        "_windows_message_box",
        lambda *args, **kwargs: calls.append((args, kwargs)) or True,
    )

    assert notify.message_box("title", "message", platform="posix") is False
    assert calls == []


def test_message_box_delegates_on_windows(monkeypatch) -> None:
    monkeypatch.setattr(
        notify,
        "_windows_message_box",
        lambda title, message: title == "title" and message == "message",
    )

    assert notify.message_box("title", "message", platform="nt") is True


def test_windows_message_box_calls_user32() -> None:
    calls: list[tuple[int, str, str, int]] = []

    def box(hwnd: int, message: str, title: str, flags: int) -> int:
        calls.append((hwnd, message, title, flags))
        return 1

    windll = SimpleNamespace(user32=SimpleNamespace(MessageBoxW=box))

    assert notify._windows_message_box("标题", "正文", windll=windll) is True
    assert calls == [(0, "正文", "标题", 0x40 | 0x10000)]


def test_windows_message_box_without_user32_is_noop() -> None:
    assert notify._windows_message_box("标题", "正文", windll=SimpleNamespace()) is False
