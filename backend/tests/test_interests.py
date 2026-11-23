from uuid import uuid4

import pytest

from app.core.config import settings
from app.services.interests import normalize_tags
from conftest import ORIGIN_HEADERS, login_user

PATH = "/api/me/interests"
FIRST = "人工智能"
SECOND = "计算机体系结构与工程"


def test_normalize_interest_tags():
    assert normalize_tags([]) == []
    assert normalize_tags([f" {SECOND} ", FIRST, SECOND]) == [SECOND, FIRST]


def assert_tags(response, tags):
    assert response.status_code == 200
    assert response.headers["cache-control"] == "no-store"
    assert response.json() == {"code": 0, "message": "ok", "data": {"tags": tags}}


def assert_error(response, status):
    assert response.status_code == status
    assert response.headers["cache-control"] == "no-store"
    assert response.json()["code"] == status
    assert response.json()["data"] == {}


def account_cookie(client):
    login_user(client, f"interests-{uuid4().hex}@stu.pku.edu.cn")
    cookie = client.cookies[settings.AUTH_COOKIE_NAME]
    client.cookies.clear()
    return {"Cookie": f"{settings.AUTH_COOKIE_NAME}={cookie}"}


def test_guest_and_untrusted_origin(client, auth_env):
    assert_error(client.get(PATH), 401)
    assert_error(client.put(PATH, json={"tags": [FIRST]}), 401)
    auth = account_cookie(client)
    trusted = auth | ORIGIN_HEADERS
    assert_tags(client.put(PATH, json={"tags": [FIRST]}, headers=trusted), [FIRST])

    for origin in ({}, {"Origin": "null"}, {"Origin": "https://other.test"}):
        assert_error(client.put(PATH, json={"tags": []}, headers=auth | origin), 403)
    assert_tags(client.get(PATH, headers=auth), [FIRST])


def test_replace_validation_and_account_isolation(client, auth_env):
    a = account_cookie(client)
    b = account_cookie(client)
    write_a = a | ORIGIN_HEADERS
    write_b = b | ORIGIN_HEADERS

    assert_tags(client.get(PATH, headers=a), [])
    assert_tags(client.get(PATH, headers=b), [])

    assert_tags(
        client.put(PATH, json={"tags": [f" {SECOND} ", FIRST, SECOND]}, headers=write_a),
        [SECOND, FIRST],
    )
    assert_tags(client.get(PATH, headers=b), [])
    assert_tags(client.put(PATH, json={"tags": [FIRST]}, headers=write_b), [FIRST])

    for invalid in ("不存在的研究方向", ""):
        assert_error(client.put(PATH, json={"tags": [FIRST, invalid]}, headers=write_a), 400)
    for malformed in ({}, {"tags": None}, {"tags": [10]}, {"tags": [], "user_id": str(uuid4())}):
        assert_error(client.put(PATH, json=malformed, headers=write_a), 422)

    assert_tags(client.get(PATH, headers=a), [SECOND, FIRST])
    assert_tags(client.put(PATH, json={"tags": [SECOND]}, headers=write_a), [SECOND])
    assert_tags(client.put(PATH, json={"tags": []}, headers=write_a), [])
    assert_tags(client.put(PATH, json={"tags": []}, headers=write_a), [])
    assert_tags(client.get(PATH, headers=a), [])
    assert_tags(client.get(PATH, headers=b), [FIRST])
