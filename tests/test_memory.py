from __future__ import annotations

import base64

from fastapi import FastAPI
from fastapi.testclient import TestClient

from harness.memory import build_resume_summary, summarize_event
from harness.models import Event, Run


def _create_run(
    client: TestClient,
    title: str,
    *,
    project: str | None = None,
    model: str | None = None,
    metadata: dict[str, object] | None = None,
) -> dict[str, object]:
    response = client.post(
        "/api/runs",
        json={
            "title": title,
            "project": project,
            "model": model,
            "metadata": metadata or {},
        },
    )
    assert response.status_code == 201
    payload: dict[str, object] = response.json()
    return payload


def test_memory_endpoints_require_session(anon_client: TestClient) -> None:
    assert anon_client.get("/api/memory/status").status_code == 401
    assert anon_client.get("/api/memory/search", params={"q": "实验"}).status_code == 401
    assert anon_client.get("/api/memory/timeline").status_code == 401
    assert anon_client.post("/api/memory/rebuild").status_code == 401
    assert anon_client.get("/api/runs/abc/resume-summary").status_code == 401


def test_memory_status_reports_fts5(client: TestClient) -> None:
    response = client.get("/api/memory/status")
    assert response.status_code == 200
    body = response.json()
    assert body["available"] is True
    assert body["tokenizer"] == "trigram"
    assert body["docs"] >= 0


def test_search_finds_run_checkpoint_and_artifact(client: TestClient) -> None:
    run = _create_run(
        client,
        "实验作业2 · 基线复跑",
        project="研究/实验作业2",
        model="deepseek-flash",
    )
    run_id = str(run["id"])

    checkpoint = client.post(
        f"/api/runs/{run_id}/checkpoints",
        json={
            "label": "baseline-verified",
            "note": "SECRET-CHECKPOINT-NOTE",
            "external_state": "completed",
        },
    )
    assert checkpoint.status_code == 201

    content = base64.b64encode(b"verify numbers output").decode("ascii")
    artifact = client.post(
        f"/api/runs/{run_id}/artifacts",
        json={
            "name": "verify-output.txt",
            "media_type": "text/plain",
            "content_base64": content,
        },
    )
    assert artifact.status_code == 201

    title_hits = client.get("/api/memory/search", params={"q": "实验作业"}).json()
    assert title_hits["total"] >= 1
    assert any(
        hit["kind"] == "run" and hit["run_id"] == run_id for hit in title_hits["hits"]
    )

    checkpoint_hits = client.get(
        "/api/memory/search", params={"q": "baseline-verified"}
    ).json()
    assert checkpoint_hits["total"] >= 1
    assert any(hit["kind"] == "event" for hit in checkpoint_hits["hits"])

    artifact_hits = client.get(
        "/api/memory/search", params={"q": "verify-output"}
    ).json()
    assert artifact_hits["total"] >= 1
    assert any(
        hit["kind"] == "artifact" and hit["title"] == "verify-output.txt"
        for hit in artifact_hits["hits"]
    )


def test_two_character_query_falls_back_to_like(client: TestClient) -> None:
    _create_run(client, "实验作业2 续跑", project="研究/实验作业2")

    response = client.get("/api/memory/search", params={"q": "实验"})

    assert response.status_code == 200
    body = response.json()
    assert body["total"] >= 1
    assert all(hit["rank"] is None for hit in body["hits"])


def test_search_filters_project_run_and_kind(client: TestClient) -> None:
    first = _create_run(client, "项目甲 基线", project="研究/甲")
    second = _create_run(client, "项目乙 基线", project="研究/乙")
    first_id = str(first["id"])

    by_project = client.get(
        "/api/memory/search", params={"q": "基线", "project": "研究/甲"}
    ).json()
    assert {hit["run_id"] for hit in by_project["hits"]} == {first_id}

    by_run = client.get(
        "/api/memory/search", params={"q": "基线", "run_id": str(second["id"])}
    ).json()
    assert {hit["run_id"] for hit in by_run["hits"]} == {str(second["id"])}

    runs_only = client.get(
        "/api/memory/search", params={"q": "基线", "kind": "run"}
    ).json()
    assert runs_only["total"] >= 2
    assert all(hit["kind"] == "run" for hit in runs_only["hits"])


def test_free_form_payloads_are_not_indexed(client: TestClient) -> None:
    run = _create_run(
        client,
        "索引边界",
        metadata={"secret": "META-SECRET-MARKER"},
    )
    run_id = str(run["id"])
    event = client.post(
        f"/api/runs/{run_id}/events",
        json={
            "type": "custom.note",
            "payload": {
                "secret_marker": "ZZZ-UNIQUE-PAYLOAD",
                "prompt": "hidden content",
            },
        },
    )
    assert event.status_code == 201

    for query in ("META-SECRET-MARKER", "ZZZ-UNIQUE-PAYLOAD", "hidden content"):
        body = client.get("/api/memory/search", params={"q": query}).json()
        assert body["total"] == 0, query

    # The checkpoint note is deliberately excluded even though the label is indexed.
    client.post(
        f"/api/runs/{run_id}/checkpoints",
        json={
            "label": "public-label",
            "note": "SECRET-CHECKPOINT-NOTE",
            "external_state": "unknown",
        },
    )
    note_hits = client.get(
        "/api/memory/search", params={"q": "SECRET-CHECKPOINT-NOTE"}
    ).json()
    assert note_hits["total"] == 0
    label_hits = client.get("/api/memory/search", params={"q": "public-label"}).json()
    assert label_hits["total"] >= 1


def test_sync_and_rebuild_are_idempotent(client: TestClient, app: FastAPI) -> None:
    run = _create_run(client, "幂等性检查", project="研究/幂等")
    run_id = str(run["id"])
    client.post(
        f"/api/runs/{run_id}/events",
        json={"type": "note.added", "payload": {"body": "不对索引产生正文"}},
    )

    memory = app.state.memory
    store = app.state.store
    event_log = app.state.event_log
    memory.sync(store, event_log)
    first = memory.status()
    memory.sync(store, event_log)
    second = memory.status()

    assert first.docs == second.docs
    assert first.runs_indexed == 1
    assert first.events_indexed == 2

    rebuilt = client.post("/api/memory/rebuild")
    assert rebuilt.status_code == 200
    assert rebuilt.json()["docs"] == first.docs
    assert client.get("/api/memory/search", params={"q": "幂等性"}).json()["total"] >= 1


def test_timeline_lists_runs_by_project_newest_first(client: TestClient) -> None:
    older = _create_run(client, "时间线旧任务", project="研究/时间线")
    newer = _create_run(client, "时间线新任务", project="研究/时间线")
    _create_run(client, "其他项目", project="研究/其他")

    response = client.get("/api/memory/timeline", params={"project": "研究/时间线"})

    assert response.status_code == 200
    body = response.json()
    assert [entry["run_id"] for entry in body["entries"]] == [
        str(newer["id"]),
        str(older["id"]),
    ]
    assert body["project"] == "研究/时间线"
    assert all(entry["event_count"] >= 1 for entry in body["entries"])
    assert all(entry["workspace_id"] == "" for entry in body["entries"])


def test_resume_summary_is_deterministic_and_scoped(client: TestClient) -> None:
    run = _create_run(
        client,
        "续跑摘要任务",
        project="研究/摘要",
        model="deepseek-flash",
    )
    run_id = str(run["id"])
    checkpoint = client.post(
        f"/api/runs/{run_id}/checkpoints",
        json={
            "label": "阶段完成",
            "note": "已完成数据准备",
            "external_state": "completed",
        },
    ).json()
    client.post(
        f"/api/runs/{run_id}/events",
        json={
            "type": "action.requested",
            "payload": {
                "action_id": "a" * 32,
                "tool": "run_command",
                "argv": ["python", "verify.py"],
                "purpose": "运行数值校验",
            },
        },
    )
    client.post(
        f"/api/runs/{run_id}/events",
        json={
            "type": "model.requested",
            "payload": {
                "provider": "deepseek",
                "model": "deepseek-flash",
                "prompt_chars": 120,
            },
        },
    )

    response = client.get(f"/api/runs/{run_id}/resume-summary")

    assert response.status_code == 200
    body = response.json()
    assert body["run_id"] == run_id
    assert body["source"] == "deterministic_rules"
    assert body["model_calls_made"] == 0
    assert body["checkpoints"][0]["id"] == checkpoint["id"]
    assert body["checkpoints"][0]["label"] == "阶段完成"
    assert body["actions"][0]["purpose"] == "运行数值校验"
    assert body["recent_model_calls"][0]["model"] == "deepseek-flash"
    assert body["latest_events"][-1]["type"] == "model.requested"
    assert body["workspace_id"] == ""
    assert any("未调用模型" in step for step in body["next_steps"])
    assert client.get("/api/runs/" + "f" * 32 + "/resume-summary").status_code == 404


def test_resume_summary_interrupted_without_checkpoint(client: TestClient) -> None:
    run = _create_run(client, "中断无检查点", project="研究/中断")
    run_id = str(run["id"])
    assert client.patch(f"/api/runs/{run_id}", json={"status": "running"}).status_code == 200
    assert (
        client.patch(f"/api/runs/{run_id}", json={"status": "interrupted"}).status_code
        == 200
    )

    body = client.get(f"/api/runs/{run_id}/resume-summary").json()

    assert any("没有可用检查点" in step for step in body["next_steps"])


def test_memory_unavailable_returns_503(client: TestClient, app: FastAPI) -> None:
    app.state.memory.fts_available = False
    app.state.memory.fts_detail = "FTS5 trigram 不可用：测试"

    search = client.get("/api/memory/search", params={"q": "实验"})
    assert search.status_code == 503
    assert "FTS5" in search.json()["detail"]

    status = client.get("/api/memory/status")
    assert status.status_code == 200
    assert status.json()["available"] is False


def test_summarize_event_excludes_free_text() -> None:
    requested = Event(
        seq=1,
        run_id="a" * 32,
        ts="2026-12-04T00:00:00.000+00:00",
        type="action.requested",
        payload={
            "action_id": "b" * 32,
            "tool": "run_command",
            "argv": ["python", "secret-token"],
            "purpose": "运行校验",
        },
    )
    title, body = summarize_event(requested)
    assert "动作请求" in title
    assert "运行校验" in body
    assert "secret-token" not in body

    approved = Event(
        seq=2,
        run_id="a" * 32,
        ts="2026-12-04T00:00:01.000+00:00",
        type="action.approved",
        payload={"action_id": "b" * 32, "approval_note": "审批私密备注"},
    )
    _, approved_body = summarize_event(approved)
    assert "审批私密备注" not in approved_body


def test_build_resume_summary_without_events() -> None:
    run = Run(
        id="c" * 32,
        title="空任务",
        project=None,
        model=None,
        metadata={},
        status="created",
        created_at="2026-12-04T00:00:00.000+00:00",
        updated_at="2026-12-04T00:00:00.000+00:00",
    )

    summary = build_resume_summary(run, [], [])

    assert summary.event_count == 0
    assert any("还没有事件" in step for step in summary.next_steps)
