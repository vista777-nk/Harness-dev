from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest

from harness.events import EventLog, EventLogError
from harness.models import EventIn

RUN_ID = "a" * 32


def test_append_and_read_events(tmp_path: Path) -> None:
    log = EventLog(tmp_path / "runs")
    first = log.append(RUN_ID, EventIn(type="run.created", payload={"title": "t"}))
    second = log.append(RUN_ID, EventIn(type="note", payload={"text": "hello"}))

    assert first.seq == 1
    assert second.seq == 2
    events = log.read(RUN_ID)
    assert [event.type for event in events] == ["run.created", "note"]
    assert events[1].payload == {"text": "hello"}


def test_read_after_sequence(tmp_path: Path) -> None:
    log = EventLog(tmp_path / "runs")
    for index in range(3):
        log.append(RUN_ID, EventIn(type="note", payload={"index": index}))

    tail = log.read(RUN_ID, after=2)
    assert [event.seq for event in tail] == [3]
    assert tail[0].payload["index"] == 2


def test_invalid_run_id_is_rejected(tmp_path: Path) -> None:
    log = EventLog(tmp_path / "runs")
    with pytest.raises(ValueError):
        log.append("../../escape", EventIn(type="note"))


def test_corrupt_line_is_reported(tmp_path: Path) -> None:
    log = EventLog(tmp_path / "runs")
    path = tmp_path / "runs" / RUN_ID / "events.jsonl"
    path.parent.mkdir(parents=True)
    path.write_text(
        '{"ts": "2026-01-01", "type": "ok", "payload": {}}\nnot-json\n',
        encoding="utf-8",
    )

    with pytest.raises(EventLogError):
        log.read(RUN_ID)


def test_concurrent_appends_get_unique_sequences(tmp_path: Path) -> None:
    log = EventLog(tmp_path / "runs")

    def write(index: int) -> int:
        return log.append(RUN_ID, EventIn(type="note", payload={"index": index})).seq

    with ThreadPoolExecutor(max_workers=8) as pool:
        sequences = list(pool.map(write, range(20)))

    assert sorted(sequences) == list(range(1, 21))
    assert len(log.read(RUN_ID)) == 20
