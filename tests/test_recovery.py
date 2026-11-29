from __future__ import annotations

from fastapi import FastAPI
from fastapi.testclient import TestClient

from harness.app import create_app
from harness.config import Settings
from tests.conftest import TEST_BASE_URL, TEST_TOKEN


def authenticated(app: FastAPI) -> TestClient:
    client = TestClient(app, base_url=TEST_BASE_URL)
    client.headers.update({"Authorization": f"Bearer {TEST_TOKEN}"})
    return client


def test_running_runs_become_interrupted_on_restart(settings: Settings) -> None:
    app = create_app(settings)
    with authenticated(app) as client:
        run = client.post("/api/runs", json={"title": "long task"}).json()
        client.patch(f"/api/runs/{run['id']}", json={"status": "running"})

        finished = client.post("/api/runs", json={"title": "finished"}).json()
        client.patch(f"/api/runs/{finished['id']}", json={"status": "succeeded"})

    app = create_app(settings)
    with authenticated(app) as client:
        fetched = client.get(f"/api/runs/{run['id']}")
        assert fetched.status_code == 200
        assert fetched.json()["status"] == "interrupted"

        events = client.get(f"/api/runs/{run['id']}/events").json()
        assert [event["type"] for event in events] == [
            "run.created",
            "run.status_changed",
            "run.interrupted",
        ]
        assert events[-1]["payload"]["reason"] == "backend_restart"
        assert events[-1]["payload"]["previous_status"] == "running"

        untouched = client.get(f"/api/runs/{finished['id']}").json()
        assert untouched["status"] == "succeeded"

    assert app.state.recovered_run_ids == [run["id"]]

    app = create_app(settings)
    with authenticated(app) as client:
        events = client.get(f"/api/runs/{run['id']}/events").json()
        assert len(events) == 3
        assert [event["type"] for event in events].count("run.interrupted") == 1


def test_checkpoints_and_resume_require_latest_verified_state(
    settings: Settings,
) -> None:
    with authenticated(create_app(settings)) as client:
        run = client.post("/api/runs", json={"title": "checkpoint task"}).json()
        first = client.post(
            f"/api/runs/{run['id']}/checkpoints",
            json={
                "label": "数据预处理完成",
                "note": "train/ 与 test/ 已写入",
                "external_state": "completed",
            },
        )
        assert first.status_code == 201
        first_checkpoint = first.json()
        assert len(first_checkpoint["id"]) == 32
        assert first_checkpoint["seq"] == 2

        second = client.post(
            f"/api/runs/{run['id']}/checkpoints",
            json={
                "label": "训练中断点",
                "note": "第 8 轮之后",
                "external_state": "not_running",
            },
        )
        assert second.status_code == 201
        latest = second.json()

        listed = client.get(f"/api/runs/{run['id']}/checkpoints")
        assert listed.status_code == 200
        assert [item["id"] for item in listed.json()] == [
            first_checkpoint["id"],
            latest["id"],
        ]

        not_interrupted = client.post(
            f"/api/runs/{run['id']}/resume",
            json={
                "checkpoint_id": latest["id"],
                "external_state": "not_running",
                "note": "进程已退出",
            },
        )
        assert not_interrupted.status_code == 409

        client.patch(f"/api/runs/{run['id']}", json={"status": "interrupted"})

        bypass = client.patch(
            f"/api/runs/{run['id']}",
            json={"status": "running"},
        )
        assert bypass.status_code == 409
        assert "resume" in bypass.json()["detail"]

        old_checkpoint = client.post(
            f"/api/runs/{run['id']}/resume",
            json={
                "checkpoint_id": first_checkpoint["id"],
                "external_state": "completed",
                "note": "只选旧检查点",
            },
        )
        assert old_checkpoint.status_code == 409
        assert "latest" in old_checkpoint.json()["detail"]

        unverified = client.post(
            f"/api/runs/{run['id']}/resume",
            json={
                "checkpoint_id": latest["id"],
                "external_state": "unknown",
                "note": "没有核实",
            },
        )
        assert unverified.status_code == 422

        blank_note = client.post(
            f"/api/runs/{run['id']}/resume",
            json={
                "checkpoint_id": latest["id"],
                "external_state": "not_running",
                "note": "   ",
            },
        )
        assert blank_note.status_code == 422

        resumed = client.post(
            f"/api/runs/{run['id']}/resume",
            json={
                "checkpoint_id": latest["id"],
                "external_state": "not_running",
                "note": "进程 4242 已退出；metrics.csv 已写完",
            },
        )
        assert resumed.status_code == 200
        assert resumed.json()["status"] == "running"

        events = client.get(f"/api/runs/{run['id']}/events").json()
        assert events[-1]["type"] == "run.resumed"
        assert events[-1]["payload"]["checkpoint_id"] == latest["id"]
        assert events[-1]["payload"]["external_state"] == "not_running"
        assert events[-1]["payload"]["from"] == "interrupted"
        assert events[-1]["payload"]["to"] == "running"

        repeated = client.post(
            f"/api/runs/{run['id']}/resume",
            json={
                "checkpoint_id": latest["id"],
                "external_state": "not_running",
                "note": "再次恢复",
            },
        )
        assert repeated.status_code == 409


def test_resume_without_checkpoint_is_rejected(settings: Settings) -> None:
    with authenticated(create_app(settings)) as client:
        run = client.post("/api/runs", json={"title": "no checkpoint"}).json()
        client.patch(f"/api/runs/{run['id']}", json={"status": "interrupted"})
        response = client.post(
            f"/api/runs/{run['id']}/resume",
            json={
                "checkpoint_id": "0" * 32,
                "external_state": "completed",
                "note": "外部已完成",
            },
        )
        assert response.status_code == 409
        assert "checkpoint" in response.json()["detail"]


def test_malformed_checkpoint_event_is_reported(settings: Settings) -> None:
    with authenticated(create_app(settings)) as client:
        run = client.post("/api/runs", json={"title": "bad checkpoint"}).json()
        client.post(
            f"/api/runs/{run['id']}/events",
            json={
                "type": "run.checkpoint",
                "payload": {"checkpoint_id": "not-a-real-id"},
            },
        )
        response = client.get(f"/api/runs/{run['id']}/checkpoints")
        assert response.status_code == 500
        assert "checkpoint" in response.json()["detail"]


def test_checkpoint_routes_require_a_known_run(settings: Settings) -> None:
    missing = "0" * 32
    with authenticated(create_app(settings)) as client:
        assert client.get(f"/api/runs/{missing}/checkpoints").status_code == 404
        assert (
            client.post(
                f"/api/runs/{missing}/checkpoints",
                json={"label": "x"},
            ).status_code
            == 404
        )
        assert (
            client.post(
                f"/api/runs/{missing}/resume",
                json={
                    "checkpoint_id": "0" * 32,
                    "external_state": "not_running",
                    "note": "x",
                },
            ).status_code
            == 404
        )
