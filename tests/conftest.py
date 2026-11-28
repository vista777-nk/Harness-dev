from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from harness.app import create_app
from harness.config import Settings, new_settings

TEST_TOKEN = "test-token"
TEST_BASE_URL = "http://127.0.0.1:4276"


@pytest.fixture
def settings(tmp_path: Path) -> Settings:
    return new_settings(
        home=tmp_path / "home",
        port=4276,
        token=TEST_TOKEN,
        allowed_hosts=("127.0.0.1", "localhost"),
    )


@pytest.fixture
def app(settings: Settings) -> FastAPI:
    return create_app(settings)


@pytest.fixture
def client(app: FastAPI) -> Iterator[TestClient]:
    with TestClient(app, base_url=TEST_BASE_URL) as test_client:
        test_client.headers.update({"Authorization": f"Bearer {TEST_TOKEN}"})
        yield test_client


@pytest.fixture
def anon_client(app: FastAPI) -> Iterator[TestClient]:
    with TestClient(app, base_url=TEST_BASE_URL) as test_client:
        yield test_client
