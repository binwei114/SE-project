"""静态挂载与 SPA 回退（#39）：不依赖数据库。

通过 patch lifespan 中的清理任务，避免为纯静态路由测试创建连接池。
"""

from __future__ import annotations

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

import app.main as main_module
import app.routers.health as health_module


def _make_dist(root: Path) -> Path:
    dist = root / "dist"
    (dist / "assets").mkdir(parents=True)
    (dist / "index.html").write_text(
        '<!doctype html><title>static-test</title><div id="app">SPA</div>',
        encoding="utf-8",
    )
    (dist / "assets" / "app.js").write_text(
        'console.log("static-ok")', encoding="utf-8"
    )
    return dist


@pytest.fixture()
def app_client(monkeypatch):
    async def noop_cleanup() -> int:
        return 0

    async def health_ok(with_tables=True):
        return {"available": True}

    monkeypatch.setattr(main_module, "cleanup_expired_sessions", noop_cleanup)
    monkeypatch.setattr(main_module, "start_cleanup_task", lambda: None)
    monkeypatch.setattr(health_module, "check_database", health_ok)

    def _make_client(dist: Path | None) -> TestClient:
        if dist is None:
            monkeypatch.delenv("FRONTEND_DIST_DIR", raising=False)
        else:
            monkeypatch.setenv("FRONTEND_DIST_DIR", str(dist))
        return TestClient(main_module.create_app())

    return _make_client


def test_static_files_and_spa_fallback(tmp_path, app_client):
    dist = _make_dist(tmp_path)
    with app_client(dist) as client:
        assert client.get("/").text == (
            '<!doctype html><title>static-test</title><div id="app">SPA</div>'
        )
        assert "SPA" in client.get("/mentors/12").text
        assert "SPA" in client.get("/submit").text
        assert "SPA" in client.get("/interests").text
        assert client.get("/assets/app.js").text == 'console.log("static-ok")'
        assert "Swagger UI" in client.get("/docs").text
        assert client.get("/test/hello").json() == {"message": "hello world"}
        assert client.get("/health").json()["code"] == 0
        assert client.get("/api/not-found").json()["code"] == 404
        # 目录穿越不能读到 dist 之外的文件；未命中时回退 index.html。
        traversal = client.get("/%2e%2e/%2e%2e/etc/passwd")
        assert "root:" not in traversal.text
        assert "SPA" in traversal.text


def test_without_frontend_dist_root_stays_json(app_client):
    with app_client(None) as client:
        body = client.get("/").json()
        assert body["name"]
        assert client.get("/mentors/12").status_code == 404
