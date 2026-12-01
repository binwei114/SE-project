"""F6 收藏接口，使用真实认证 Cookie、数据库事务和独立并发请求。"""

from concurrent.futures import ThreadPoolExecutor
from uuid import uuid4

import pytest
from sqlalchemy import delete, update

from app.core.config import settings
from app.db.models import Mentor
from app.db.session import session_scope
from conftest import ORIGIN_HEADERS, login_user, logout_user

BASE = "/api/me/favorites"


@pytest.fixture
def mentors(client, monkeypatch):
    monkeypatch.setattr(settings, "USE_SEED_DATA", False)

    async def create():
        async with session_scope() as db:
            rows = [Mentor(name="收藏验收", title="教授", college="测试学院", research_directions=["人工智能"], status=status)
                    for status in ("approved", "approved", "pending")]
            db.add_all(rows)
            await db.flush()
            return [row.id for row in rows]

    ids = client.portal.call(create)
    yield ids

    async def cleanup():
        async with session_scope() as db:
            await db.execute(delete(Mentor).where(Mentor.id.in_(ids)))

    client.portal.call(cleanup)


def test_authentication_and_origin(client, auth_env, mentors):
    url = f"{BASE}/{mentors[0]}"
    for method, path in (("GET", BASE), ("GET", url), ("PUT", url), ("DELETE", url)):
        assert client.request(method, path).status_code == 401
    login_user(client, f"fav-{uuid4().hex[:10]}@stu.pku.edu.cn")
    for method in ("PUT", "DELETE"):
        assert client.request(method, url).status_code == 403
        assert client.request(method, url, headers={"Origin": "https://invalid.example"}).status_code == 403


def test_persistence_isolation_and_pagination(client, auth_env, mentors):
    first, second, _ = mentors
    url = f"{BASE}/{first}"
    owner = f"fav-{uuid4().hex[:10]}@stu.pku.edu.cn"
    login_user(client, owner)
    assert client.get(url).json()["data"]["is_favorite"] is False
    with ThreadPoolExecutor(max_workers=4) as pool:
        responses = list(pool.map(lambda _: client.put(url, headers=ORIGIN_HEADERS), range(4)))
    for response in responses:
        assert response.status_code == 200, response.text
        assert response.json()["data"] == {"mentor_id": first, "is_favorite": True}
    client.put(f"{BASE}/{second}", headers=ORIGIN_HEADERS).raise_for_status()
    for page, mentor_id in enumerate((first, second), start=1):
        data = client.get(BASE, params={"page_size": 1, "page": page}).json()["data"]
        assert data["total"] == 2
        assert data["items"] == [client.get(f"/api/mentors/{mentor_id}").json()["data"]]
    assert client.get(BASE, params={"page": 0}).status_code == 400
    assert client.get(BASE, params={"page_size": 0}).status_code == 400
    assert client.get(BASE, params={"page_size": 101}).status_code == 400
    assert client.get(BASE, params={"page_size": 100}).status_code == 200
    logout_user(client)
    login_user(client, f"fav-{uuid4().hex[:10]}@stu.pku.edu.cn")
    assert client.get(BASE).json()["data"]["total"] == 0
    assert client.get(url).json()["data"]["is_favorite"] is False
    client.delete(url, headers=ORIGIN_HEADERS).raise_for_status()
    logout_user(client)
    login_user(client, owner)
    assert client.get(url).json()["data"]["is_favorite"] is True
    for _ in range(2):
        assert client.delete(url, headers=ORIGIN_HEADERS).json()["data"]["is_favorite"] is False
    assert client.get(BASE).json()["data"]["total"] == 1


def test_unpublished_and_missing(client, auth_env, mentors):
    first, _, pending = mentors
    login_user(client, f"fav-{uuid4().hex[:10]}@stu.pku.edu.cn")
    client.put(f"{BASE}/{first}", headers=ORIGIN_HEADERS).raise_for_status()

    async def withdraw():
        async with session_scope() as db:
            await db.execute(update(Mentor).where(Mentor.id == first).values(status="withdrawn"))

    client.portal.call(withdraw)
    data = client.get(BASE).json()["data"]
    assert data["total"] == 0 and data["items"] == []
    url = f"{BASE}/{first}"
    assert client.get(url).status_code == 404
    assert client.put(url, headers=ORIGIN_HEADERS).status_code == 404
    for mentor_id in (pending, -1):
        assert client.delete(f"{BASE}/{mentor_id}", headers=ORIGIN_HEADERS).json()["data"]["is_favorite"] is False

    async def restore():
        async with session_scope() as db:
            await db.execute(update(Mentor).where(Mentor.id == first).values(status="approved"))

    client.portal.call(restore)
    restored = client.get(BASE).json()["data"]
    assert restored["total"] == 1 and [item["id"] for item in restored["items"]] == [first]
    assert client.get(f"{BASE}/{first}").json()["data"]["is_favorite"] is True


def test_seed_mode_requires_database(client, auth_env, mentors, monkeypatch):
    login_user(client, f"fav-{uuid4().hex[:10]}@stu.pku.edu.cn")
    monkeypatch.setattr(settings, "USE_SEED_DATA", True)
    assert client.get(BASE).status_code == 503
    assert client.put(f"{BASE}/{mentors[0]}", headers=ORIGIN_HEADERS).status_code == 503
    logout_user(client)
    assert client.get(BASE).status_code == 401
