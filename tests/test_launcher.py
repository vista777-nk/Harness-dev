from __future__ import annotations

import os
from pathlib import Path

import pytest

from harness import launcher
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

    def fail_start(settings: object, **kwargs: object) -> RuntimeInfo:
        raise AssertionError("should not start a second backend")

    monkeypatch.setattr(launcher, "_start_backend", fail_start)

    assert launcher.main(["--home", str(tmp_path), "--timeout", "1"]) == 0
    assert opened == [runtime.bootstrap_url]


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

    assert launcher.main(["--home", str(tmp_path), "--timeout", "1"]) == 0
    assert removed == [tmp_path / "runtime.json"]
    assert opened == [fresh.bootstrap_url]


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
