from __future__ import annotations

import json
from pathlib import Path

from fastapi.testclient import TestClient

from harness.models import EventIn


def _prepare_run(
    client: TestClient,
    tmp_path: Path,
    *,
    project: str = "ledger-project",
) -> str:
    root = tmp_path / "root"
    root.mkdir(parents=True, exist_ok=True)
    registered = client.post(
        "/api/projects",
        json={"name": project, "root": str(root), "allowed_tools": []},
    )
    assert registered.status_code == 201, registered.text
    run = client.post(
        "/api/runs",
        json={
            "title": "分类台账",
            "project": project,
            "model": "deepseek-chat",
        },
    )
    assert run.status_code == 201, run.text
    return str(run.json()["id"])


def _append_model_events(client: TestClient, run_id: str) -> None:
    log = client.app.state.event_log  # type: ignore[attr-defined]
    loop_id = "a" * 32

    def requested(step: int, classes: list[str]) -> None:
        log.append(
            run_id,
            EventIn(
                type="model.requested",
                payload={
                    "provider": "deepseek",
                    "profile": "default",
                    "model": "deepseek-chat",
                    "data_classes": classes,
                    "loop_id": loop_id,
                    "step": step,
                    "tool_count": 1,
                },
            ),
        )

    def responded(
        step: int,
        usage: dict[str, int],
        latency: int,
    ) -> None:
        log.append(
            run_id,
            EventIn(
                type="model.responded",
                payload={
                    "response_model": "deepseek-chat",
                    "usage": usage,
                    "latency_ms": latency,
                    "loop_id": loop_id,
                    "step": step,
                },
            ),
        )

    requested(1, ["prompt"])
    log.append(
        run_id,
        EventIn(
            type="agent.tool_proposed",
            payload={
                "loop_id": loop_id,
                "step": 1,
                "tool": "read_file",
                "action_id": "b" * 32,
            },
        ),
    )
    responded(
        1,
        {"prompt_tokens": 10, "completion_tokens": 5, "total_tokens": 15},
        120,
    )

    requested(2, ["prompt", "logs", "code"])
    responded(
        2,
        {"prompt_tokens": 7, "completion_tokens": 3, "total_tokens": 10},
        80,
    )

    requested(3, ["prompt", "metadata"])
    responded(3, {}, 10)

    requested(4, ["prompt"])
    log.append(
        run_id,
        EventIn(
            type="model.failed",
            payload={
                "error_type": "timeout",
                "stage": "transport",
                "latency_ms": 30,
                "loop_id": loop_id,
                "step": 4,
            },
        ),
    )

    requested(5, ["prompt", "logs"])


def test_usage_ledger_pairs_calls_and_never_estimates_missing_tokens(
    client: TestClient,
    tmp_path: Path,
) -> None:
    run_id = _prepare_run(client, tmp_path)
    _append_model_events(client, run_id)

    response = client.get(f"/api/usage?run_id={run_id}")
    assert response.status_code == 200, response.text
    ledger = response.json()
    assert ledger["calls"] == 5
    assert ledger["known_usage_calls"] == 2
    assert ledger["unknown_usage_calls"] == 3
    assert ledger["failures"] == 1
    assert ledger["unresolved"] == 1
    assert ledger["prompt_tokens"] == 17
    assert ledger["completion_tokens"] == 8
    assert ledger["total_tokens"] == 25
    assert ledger["latency_ms"] == 240
    assert ledger["incomplete"] is True
    assert ledger["scanned_runs"] >= 1
    assert ledger["entries"][0]["tool"] == "read_file"
    assert any("没有对应结果" in issue for issue in ledger["issues"])
    unknown = [
        entry
        for entry in ledger["entries"]
        if entry["outcome"] == "ok" and entry["step"] == 3
    ]
    assert unknown[0]["total_tokens"] is None
    assert unknown[0]["usage_unknown"] is True

    by_tool = {bucket["key"]: bucket for bucket in ledger["by_tool"]}
    assert by_tool["read_file"]["calls"] == 1
    assert by_tool[""]["calls"] == 4
    by_class = {
        bucket["key"]: bucket for bucket in ledger["by_data_class"]
    }
    assert by_class["prompt"]["calls"] == 2
    assert by_class["code"]["calls"] == 1
    assert by_class["metadata"]["calls"] == 1
    assert by_class["logs"]["calls"] == 1
    by_model = {bucket["key"]: bucket for bucket in ledger["by_model"]}
    assert by_model["deepseek-chat"]["calls"] == 5
    assert by_model["deepseek-chat"]["failures"] == 1
    by_run = {bucket["key"]: bucket for bucket in ledger["by_run"]}
    assert by_run[run_id]["label"] == "分类台账"

    filtered = client.get(
        f"/api/usage?run_id={run_id}&tool=read_file"
    ).json()
    assert filtered["calls"] == 1
    assert filtered["total_tokens"] == 15
    filtered_class = client.get(
        f"/api/usage?run_id={run_id}&data_class=code"
    ).json()
    assert filtered_class["calls"] == 1
    assert filtered_class["total_tokens"] == 10
    none = client.get(f"/api/usage?run_id={run_id}&model=other").json()
    assert none["calls"] == 0
    assert none["incomplete"] is False
    serialized = json.dumps(ledger, ensure_ascii=False)
    assert "sk-" not in serialized


def test_usage_requires_session(
    anon_client: TestClient,
) -> None:
    response = anon_client.get("/api/usage")
    assert response.status_code == 401


def test_usage_rejects_unknown_data_class_filter(
    client: TestClient,
) -> None:
    response = client.get("/api/usage?data_class=unknown")
    assert response.status_code == 422
