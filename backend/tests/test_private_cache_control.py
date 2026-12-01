import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.core.errors import ApiError, register_exception_handlers


@pytest.mark.parametrize(("path", "status"), [
    ("/api/me/interests", 401),
    ("/api/me/interests/", 307),
    ("/api/me", 404),
    ("/api/me/favorites", 404),
    ("/api/me/failure", 500),
    ("/api/mentors", 404),
])
def test_private_api_cache_policy(path, status):
    app = FastAPI()
    register_exception_handlers(app)

    @app.get("/api/me/interests")
    async def interests():
        raise ApiError(401, "需要登录")

    @app.get("/api/me/failure")
    async def failure():
        raise RuntimeError("test")

    with TestClient(app, raise_server_exceptions=False) as client:
        response = client.get(path, follow_redirects=False)
    assert response.status_code == status
    assert response.headers.get("cache-control") == (
        None if path == "/api/mentors" else "no-store"
    )
