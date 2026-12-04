from __future__ import annotations

import json
import sys
from collections.abc import Callable
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from harness import __main__ as backend_main
from harness import picker
from harness.picker import DirectoryPick, PickerBusyError, PickerTimeoutError


def _writer_command(target: str | None, *, error: str = "") -> str:
    path_literal = json.dumps(target or "")
    error_literal = json.dumps(error)
    cancelled_literal = "True" if target is None else "False"
    return (
        "import json, pathlib, sys\n"
        f"pathlib.Path(sys.argv[1]).write_text("
        f"json.dumps({{'version': 1, 'path': {path_literal}, "
        f"'cancelled': {cancelled_literal}, 'error': {error_literal}}}, "
        "ensure_ascii=False), encoding='utf-8')\n"
    )


def _factory_for(
    target: str | None,
    *,
    error: str = "",
) -> Callable[[Path], list[str]]:
    def factory(output: Path) -> list[str]:
        return [
            sys.executable,
            "-c",
            _writer_command(target, error=error),
            str(output),
        ]

    return factory


def test_pick_directory_returns_existing_directory(tmp_path: Path) -> None:
    selected = tmp_path / "实验"
    selected.mkdir()

    result = picker.pick_directory(
        timeout=10,
        command_factory=_factory_for(str(selected)),
    )

    assert result == DirectoryPick(path=str(selected.resolve()), cancelled=False)


def test_pick_directory_reports_cancellation(tmp_path: Path) -> None:
    result = picker.pick_directory(
        timeout=10,
        command_factory=_factory_for(None),
    )

    assert result == DirectoryPick(path=None, cancelled=True)


def test_pick_directory_rejects_missing_directory(tmp_path: Path) -> None:
    with pytest.raises(picker.PickerFailedError):
        picker.pick_directory(
            timeout=10,
            command_factory=_factory_for(str(tmp_path / "missing")),
        )


def test_pick_directory_reports_unavailable(tmp_path: Path) -> None:
    with pytest.raises(picker.PickerUnavailableError):
        picker.pick_directory(
            timeout=10,
            command_factory=_factory_for(None, error="unavailable"),
        )


def test_pick_directory_times_out(tmp_path: Path) -> None:
    def factory(output: Path) -> list[str]:
        return [sys.executable, "-c", "import time; time.sleep(30)", str(output)]

    with pytest.raises(PickerTimeoutError):
        picker.pick_directory(timeout=0.2, command_factory=factory)


def test_child_main_writes_one_result(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    selected = tmp_path / "项目"
    selected.mkdir()
    monkeypatch.setattr(
        picker,
        "_dialog_result",
        lambda: {"path": str(selected), "cancelled": False},
    )
    output = tmp_path / "result.json"

    assert picker.child_main(output) == 0
    payload = json.loads(output.read_text(encoding="utf-8"))
    assert payload == {
        "version": 1,
        "path": str(selected),
        "cancelled": False,
        "error": "",
    }


def test_pick_directory_endpoint_returns_path(
    client: TestClient,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    selected = tmp_path / "实验"
    selected.mkdir()
    monkeypatch.setattr(
        picker,
        "pick_directory",
        lambda **kwargs: DirectoryPick(path=str(selected), cancelled=False),
    )

    response = client.post("/api/system/pick-directory")

    assert response.status_code == 200
    assert response.json() == {"path": str(selected), "cancelled": False}


def test_pick_directory_endpoint_reports_cancellation(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(
        picker,
        "pick_directory",
        lambda **kwargs: DirectoryPick(path=None, cancelled=True),
    )

    response = client.post("/api/system/pick-directory")

    assert response.status_code == 200
    assert response.json() == {"path": "", "cancelled": True}


def test_pick_directory_endpoint_requires_session(anon_client: TestClient) -> None:
    response = anon_client.post("/api/system/pick-directory")

    assert response.status_code == 401


def test_pick_directory_endpoint_maps_busy(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def busy(**kwargs: object) -> DirectoryPick:
        raise PickerBusyError()

    monkeypatch.setattr(picker, "pick_directory", busy)

    response = client.post("/api/system/pick-directory")

    assert response.status_code == 409


def test_pick_directory_endpoint_maps_unavailable(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def unavailable(**kwargs: object) -> DirectoryPick:
        raise picker.PickerUnavailableError()

    monkeypatch.setattr(picker, "pick_directory", unavailable)

    response = client.post("/api/system/pick-directory")

    assert response.status_code == 501


def test_pick_directory_cli_short_circuits(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    calls: list[Path] = []
    output = tmp_path / "picker.json"

    def fake_child(path: Path) -> int:
        calls.append(path)
        return 0

    monkeypatch.setattr(backend_main, "picker_child_main", fake_child)

    assert (
        backend_main.main(["--pick-directory", "--picker-output", str(output)])
        == 0
    )
    assert calls == [output]


def test_pick_directory_cli_requires_output(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    called: list[Path] = []
    monkeypatch.setattr(
        backend_main,
        "picker_child_main",
        lambda path: called.append(path) or 0,
    )

    assert backend_main.main(["--pick-directory"]) == 2
    assert called == []
