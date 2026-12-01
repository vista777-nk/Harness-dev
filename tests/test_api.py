from __future__ import annotations

import base64
import json
import re

from fastapi.testclient import TestClient

from harness.config import SESSION_COOKIE
from tests.conftest import TEST_BASE_URL, TEST_TOKEN


def test_health_is_public(anon_client: TestClient) -> None:
    response = anon_client.get("/api/health")
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "ok"
    assert body["port"] == 4276


def test_runs_require_session(anon_client: TestClient) -> None:
    assert anon_client.get("/api/runs").status_code == 401


def test_bootstrap_sets_cookie(anon_client: TestClient) -> None:
    response = anon_client.get(
        "/bootstrap",
        params={"token": TEST_TOKEN},
        follow_redirects=False,
    )
    assert response.status_code == 303
    assert response.cookies.get(SESSION_COOKIE) == TEST_TOKEN
    assert anon_client.get("/api/runs").status_code == 200


def test_bootstrap_rejects_bad_token(anon_client: TestClient) -> None:
    response = anon_client.get(
        "/bootstrap",
        params={"token": "wrong"},
        follow_redirects=False,
    )
    assert response.status_code == 401


def test_shutdown_requires_session(anon_client: TestClient) -> None:
    assert anon_client.post("/api/shutdown").status_code == 401


def test_shutdown_requests_server_stop(client: TestClient) -> None:
    stopped: list[bool] = []
    client.app.state.stop_server = lambda: stopped.append(True)

    response = client.post("/api/shutdown")

    assert response.status_code == 200
    assert response.json() == {"status": "stopping"}
    assert stopped == [True]


def test_shutdown_unavailable_without_server_callback(client: TestClient) -> None:
    assert client.post("/api/shutdown").status_code == 503


def test_run_lifecycle(client: TestClient) -> None:
    created = client.post(
        "/api/runs",
        json={
            "title": "实验作业2 · 基线复跑",
            "project": "University studies/机器学习/实验作业2",
            "model": "deepseek-chat",
            "metadata": {"seed": 7},
        },
    )
    assert created.status_code == 201
    run = created.json()
    assert len(run["id"]) == 32
    assert run["status"] == "created"
    assert run["metadata"] == {"seed": 7}

    listed = client.get("/api/runs")
    assert listed.status_code == 200
    assert [item["id"] for item in listed.json()] == [run["id"]]

    fetched = client.get(f"/api/runs/{run['id']}")
    assert fetched.status_code == 200
    assert fetched.json()["title"] == run["title"]

    updated = client.patch(f"/api/runs/{run['id']}", json={"status": "succeeded"})
    assert updated.status_code == 200
    assert updated.json()["status"] == "succeeded"

    events = client.get(f"/api/runs/{run['id']}/events").json()
    assert [event["type"] for event in events] == ["run.created", "run.status_changed"]
    assert events[1]["payload"] == {"from": "created", "to": "succeeded"}


def test_append_event_and_read_after(client: TestClient) -> None:
    run = client.post("/api/runs", json={"title": "event test"}).json()
    first = client.post(
        f"/api/runs/{run['id']}/events",
        json={"type": "note", "payload": {"text": "hello"}},
    )
    assert first.status_code == 201
    assert first.json()["seq"] == 2

    second = client.post(
        f"/api/runs/{run['id']}/events",
        json={"type": "note", "payload": {"text": "world"}},
    )
    assert second.json()["seq"] == 3

    tail = client.get(f"/api/runs/{run['id']}/events", params={"after": 2}).json()
    assert [event["payload"]["text"] for event in tail] == ["world"]


def test_missing_run_returns_404(client: TestClient) -> None:
    missing = "0" * 32
    assert client.get(f"/api/runs/{missing}").status_code == 404
    assert client.get(f"/api/runs/{missing}/events").status_code == 404


def test_origin_guard(client: TestClient) -> None:
    rejected = client.post(
        "/api/runs",
        json={"title": "blocked"},
        headers={"Origin": "http://evil.example"},
    )
    assert rejected.status_code == 403

    accepted = client.post(
        "/api/runs",
        json={"title": "allowed"},
        headers={"Origin": TEST_BASE_URL},
    )
    assert accepted.status_code == 201


def test_static_assets_have_javascript_mime_type(anon_client: TestClient) -> None:
    index = anon_client.get("/")
    assert index.status_code == 200
    assert index.headers["content-type"].split(";")[0] == "text/html"

    script = re.search(r'<script[^>]*\bsrc="(/assets/[^"]+\.js)"', index.text)
    styles = re.search(r'<link[^>]*\bhref="(/assets/[^"]+\.css)"', index.text)
    assert script is not None, "built index must reference a hashed JS bundle"
    assert styles is not None, "built index must reference a hashed stylesheet"

    bundle = anon_client.get(script.group(1))
    assert bundle.status_code == 200
    assert bundle.headers["content-type"].split(";")[0] == "text/javascript"

    stylesheet = anon_client.get(styles.group(1))
    assert stylesheet.status_code == 200
    assert stylesheet.headers["content-type"].split(";")[0] == "text/css"


def test_artifact_upload_and_download(client: TestClient) -> None:
    run = client.post("/api/runs", json={"title": "artifact test"}).json()
    raw = b"metric,value\nloss,0.1\n"
    encoded = base64.b64encode(raw).decode("ascii")
    uploaded = client.post(
        f"/api/runs/{run['id']}/artifacts",
        json={
            "name": "metrics.csv",
            "media_type": "text/csv",
            "content_base64": encoded,
        },
    )
    assert uploaded.status_code == 201
    artifact = uploaded.json()
    assert len(artifact["sha256"]) == 64
    assert artifact["size"] == len(raw)

    duplicate = client.post(
        f"/api/runs/{run['id']}/artifacts",
        json={
            "name": "copy.csv",
            "media_type": "text/csv",
            "content_base64": encoded,
        },
    )
    assert duplicate.json()["sha256"] == artifact["sha256"]
    assert duplicate.json()["name"] == "metrics.csv"

    downloaded = client.get(f"/api/artifacts/{artifact['sha256']}")
    assert downloaded.status_code == 200
    assert downloaded.content == raw

    events = client.get(f"/api/runs/{run['id']}/events").json()
    assert events[-1]["type"] == "artifact.added"
    assert json.loads(json.dumps(events[-1]["payload"]))["name"] == "metrics.csv"


def test_invalid_base64_is_rejected(client: TestClient) -> None:
    run = client.post("/api/runs", json={"title": "bad artifact"}).json()
    response = client.post(
        f"/api/runs/{run['id']}/artifacts",
        json={"name": "x.bin", "media_type": "application/octet-stream", "content_base64": "!!!"},
    )
    assert response.status_code == 400
