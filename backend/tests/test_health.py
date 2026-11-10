"""运维探活端点（#39）：不依赖数据库，只验证 HTTP 语义。"""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

import app.main as main_module
import app.routers.health as health_module


@pytest.fixture()
def client(monkeypatch):
    async def noop_cleanup() -> int:
        return 0

    monkeypatch.setattr(main_module, "cleanup_expired_sessions", noop_cleanup)
    monkeypatch.setattr(main_module, "start_cleanup_task", lambda: None)
    with TestClient(main_module.create_app()) as test_client:
        yield test_client


def test_health_ok(client, monkeypatch):
    async def available(with_tables=True):
        return {"available": True}

    monkeypatch.setattr(health_module, "check_database", available)
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json() == {
        "code": 0,
        "message": "ok",
        "data": {"status": "ok", "database": "ok"},
    }


def test_health_database_unavailable(client, monkeypatch):
    async def unavailable(with_tables=True):
        return {"available": False}

    monkeypatch.setattr(health_module, "check_database", unavailable)
    response = client.get("/health")
    assert response.status_code == 503
    body = response.json()
    assert body["code"] == 503
    assert body["data"] == {"status": "degraded", "database": "unavailable"}


def test_test_hello_stays_raw(client):
    response = client.get("/test/hello")
    assert response.status_code == 200
    assert response.json() == {"message": "hello world"}
