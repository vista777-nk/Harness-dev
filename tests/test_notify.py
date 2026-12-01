from __future__ import annotations

from types import SimpleNamespace

from harness import notify


def test_message_box_is_noop_on_unknown_platform(monkeypatch) -> None:
    calls: list[object] = []
    monkeypatch.setattr(
        notify,
        "_windows_message_box",
        lambda *args, **kwargs: calls.append((args, kwargs)) or True,
    )
    monkeypatch.setattr(
        notify,
        "_linux_message_box",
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


def test_message_box_delegates_on_linux(monkeypatch) -> None:
    monkeypatch.setattr(
        notify,
        "_linux_message_box",
        lambda title, message: title == "title" and message == "message",
    )

    assert notify.message_box("title", "message", platform="linux") is True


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


def test_linux_message_box_without_zenity_is_noop() -> None:
    calls: list[object] = []

    assert (
        notify._linux_message_box(
            "标题",
            "正文",
            which=lambda name: calls.append(name) or None,
            run=lambda *args, **kwargs: calls.append((args, kwargs)),
        )
        is False
    )
    assert calls == ["zenity"]


def test_linux_message_box_calls_zenity() -> None:
    calls: list[tuple[object, dict[str, object]]] = []

    def run(args: list[str], **kwargs: object) -> SimpleNamespace:
        calls.append((args, kwargs))
        return SimpleNamespace(returncode=0)

    assert (
        notify._linux_message_box(
            "标题",
            "正文",
            which=lambda name: "/usr/bin/zenity",
            run=run,
        )
        is True
    )
    assert calls == [
        (
            [
                "zenity",
                "--info",
                "--no-markup",
                "--title",
                "标题",
                "--text",
                "正文",
            ],
            {"check": False, "timeout": 600},
        )
    ]


def test_linux_message_box_reports_nonzero_exit() -> None:
    assert (
        notify._linux_message_box(
            "标题",
            "正文",
            which=lambda name: "/usr/bin/zenity",
            run=lambda *args, **kwargs: SimpleNamespace(returncode=1),
        )
        is False
    )


def test_linux_message_box_handles_oserror() -> None:
    def run(*args: object, **kwargs: object) -> object:
        raise OSError("no display")

    assert (
        notify._linux_message_box(
            "标题",
            "正文",
            which=lambda name: "/usr/bin/zenity",
            run=run,
        )
        is False
    )
