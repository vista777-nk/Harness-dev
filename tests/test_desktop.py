from __future__ import annotations

import pytest

from harness import desktop


def test_backend_switch_dispatches_to_backend(monkeypatch: pytest.MonkeyPatch) -> None:
    calls: list[tuple[str, list[str]]] = []

    def backend(argv: list[str]) -> int:
        calls.append(("backend", argv))
        return 7

    def launcher(argv: list[str]) -> int:
        calls.append(("launcher", argv))
        return 8

    monkeypatch.setattr(desktop, "backend_main", backend)
    monkeypatch.setattr(desktop, "launcher_main", launcher)

    assert desktop.main(["--backend", "--home", "example"]) == 7
    assert calls == [("backend", ["--home", "example"])]


def test_picker_switch_dispatches_to_backend(monkeypatch: pytest.MonkeyPatch) -> None:
    calls: list[tuple[str, list[str]]] = []

    def backend(argv: list[str]) -> int:
        calls.append(("backend", argv))
        return 7

    def launcher(argv: list[str]) -> int:
        calls.append(("launcher", argv))
        return 8

    monkeypatch.setattr(desktop, "backend_main", backend)
    monkeypatch.setattr(desktop, "launcher_main", launcher)

    assert (
        desktop.main(["--pick-directory", "--picker-output", "result.json"]) == 7
    )
    assert calls == [
        ("backend", ["--pick-directory", "--picker-output", "result.json"])
    ]


def test_default_switch_dispatches_to_launcher(monkeypatch: pytest.MonkeyPatch) -> None:
    calls: list[tuple[str, list[str]]] = []

    def backend(argv: list[str]) -> int:
        calls.append(("backend", argv))
        return 7

    def launcher(argv: list[str]) -> int:
        calls.append(("launcher", argv))
        return 8

    monkeypatch.setattr(desktop, "backend_main", backend)
    monkeypatch.setattr(desktop, "launcher_main", launcher)

    assert desktop.main(["--home", "example", "--no-browser"]) == 8
    assert calls == [("launcher", ["--home", "example", "--no-browser"])]
