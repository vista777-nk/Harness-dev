from __future__ import annotations

from pathlib import Path

from harness.models import RunCreate
from harness.store import RunStore


def test_create_and_read_run(tmp_path: Path) -> None:
    store = RunStore(tmp_path / "harness.db")
    run = store.create_run(
        RunCreate(
            title="实验作业2 · 基线复跑",
            project="University studies/机器学习/实验作业2",
            model="deepseek-chat",
            metadata={"seed": 7, "tags": ["baseline"]},
        )
    )

    assert len(run.id) == 32
    assert run.status == "created"
    assert store.get_run(run.id) == run


def test_list_runs_newest_first(tmp_path: Path) -> None:
    store = RunStore(tmp_path / "harness.db")
    first = store.create_run(RunCreate(title="first"))
    second = store.create_run(RunCreate(title="second"))

    assert [run.id for run in store.list_runs()] == [second.id, first.id]


def test_update_status(tmp_path: Path) -> None:
    store = RunStore(tmp_path / "harness.db")
    run = store.create_run(RunCreate(title="status"))

    updated = store.update_status(run.id, "succeeded")
    assert updated is not None
    assert updated.status == "succeeded"
    assert updated.updated_at >= run.updated_at
    assert store.get_run(run.id) == updated


def test_list_runs_by_status_oldest_first(tmp_path: Path) -> None:
    store = RunStore(tmp_path / "harness.db")
    first = store.create_run(RunCreate(title="first"))
    second = store.create_run(RunCreate(title="second"))
    store.create_run(RunCreate(title="created only"))
    store.update_status(first.id, "running")
    store.update_status(second.id, "running")

    assert [run.id for run in store.list_runs_by_status("running")] == [
        first.id,
        second.id,
    ]
    assert store.list_runs_by_status("interrupted") == []


def test_missing_run_returns_none(tmp_path: Path) -> None:
    store = RunStore(tmp_path / "harness.db")
    assert store.get_run("0" * 32) is None
    assert store.update_status("0" * 32, "failed") is None
