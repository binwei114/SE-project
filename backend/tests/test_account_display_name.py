"""#147：当前登录用户修改显示名（PATCH /api/me）。"""

from __future__ import annotations

from uuid import uuid4

import pytest
from sqlalchemy import select, text, update

from app.core.config import settings
from app.core.errors import ApiError
from app.db.models import User
from app.db.session import session_scope
from app.routers.account import (
    MSG_DISPLAY_NAME_CHARS,
    MSG_DISPLAY_NAME_CONTROL,
    MSG_DISPLAY_NAME_EMPTY,
    MSG_DISPLAY_NAME_TOO_LONG,
    normalize_display_name,
)
from conftest import ORIGIN_HEADERS, login_user

PATH = "/api/me"


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        (" 张三 ", "张三"),
        ("Alice 2024", "Alice 2024"),
        ("张三-测试_01", "张三-测试_01"),
        ("张" * 20, "张" * 20),
        ("𠮷" * 20, "𠮷" * 20),
    ],
)
def test_normalize_display_name_accepts_allowed_names(raw, expected):
    assert normalize_display_name(raw) == expected


@pytest.mark.parametrize(
    ("raw", "message"),
    [
        ("", MSG_DISPLAY_NAME_EMPTY),
        ("   ", MSG_DISPLAY_NAME_EMPTY),
        ("张" * 21, MSG_DISPLAY_NAME_TOO_LONG),
        ("张\n三", MSG_DISPLAY_NAME_CONTROL),
        ("张\t三", MSG_DISPLAY_NAME_CONTROL),
        ("\n张三", MSG_DISPLAY_NAME_CONTROL),
        ("张三\x00", MSG_DISPLAY_NAME_CONTROL),
        ("张三\u200b", MSG_DISPLAY_NAME_CONTROL),
        ("😀", MSG_DISPLAY_NAME_CHARS),
        ("𐐷", MSG_DISPLAY_NAME_CHARS),
    ],
)
def test_normalize_display_name_rejects_invalid_names(raw, message):
    with pytest.raises(ApiError) as caught:
        normalize_display_name(raw)
    assert caught.value.status_code == 400
    assert caught.value.message == message


def _email(prefix: str) -> str:
    return f"{prefix}-{uuid4().hex[:10]}@stu.pku.edu.cn"


def assert_error(response, status: int) -> None:
    assert response.status_code == status
    assert response.headers["cache-control"] == "no-store"
    body = response.json()
    assert body["code"] == status
    assert body["data"] == {}
    assert isinstance(body["message"], str) and body["message"]
    assert "Traceback" not in body["message"]


def account_cookie(client, email: str) -> dict[str, str]:
    login_user(client, email)
    cookie = client.cookies[settings.AUTH_COOKIE_NAME]
    client.cookies.clear()
    return {"Cookie": f"{settings.AUTH_COOKIE_NAME}={cookie}"}


async def _user_row(email: str):
    async with session_scope() as session:
        return (
            await session.execute(
                select(
                    User.id,
                    User.email,
                    User.display_name,
                    User.updated_at,
                ).where(User.email == email)
            )
        ).one()


def user_row(client, email: str):
    return client.portal.call(_user_row, email)


async def _age_updated_at(email: str) -> None:
    async with session_scope() as session:
        await session.execute(
            update(User)
            .where(User.email == email)
            .values(updated_at=text("clock_timestamp() - interval '1 day'"))
        )


def test_patch_requires_login_and_trusted_origin(client, auth_env):
    # 未登录（无论是否带 Origin）先返回 401。
    assert_error(client.patch(PATH, json={"display_name": "新名字"}), 401)
    assert_error(
        client.patch(PATH, json={"display_name": "新名字"}, headers=ORIGIN_HEADERS),
        401,
    )

    email = _email("display-origin")
    auth = account_cookie(client, email)
    assert_error(client.patch(PATH, json={"display_name": "新名字"}, headers=auth), 403)
    for origin in ("null", "https://other.test"):
        assert_error(
            client.patch(
                PATH,
                json={"display_name": "新名字"},
                headers=auth | {"Origin": origin},
            ),
            403,
        )

    response = client.patch(
        PATH,
        json={"display_name": "新名字"},
        headers=auth | ORIGIN_HEADERS,
    )
    assert response.status_code == 200, response.text


def test_update_persists_only_own_display_name_and_session_stays_valid(client, auth_env):
    email_a = _email("display-a")
    email_b = _email("display-b")
    auth_a = account_cookie(client, email_a)
    auth_b = account_cookie(client, email_b)

    other = user_row(client, email_b)
    client.portal.call(_age_updated_at, email_a)
    before = user_row(client, email_a)

    # 查询参数不能把修改目标改到别人。
    response = client.patch(
        f"{PATH}?user_id={other.id}",
        json={"display_name": "  张三  "},
        headers=auth_a | ORIGIN_HEADERS,
    )
    assert response.status_code == 200, response.text
    assert response.headers["cache-control"] == "no-store"
    assert response.json() == {
        "code": 0,
        "message": "ok",
        "data": {
            "id": str(before.id),
            "email": email_a,
            "display_name": "张三",
        },
    }

    after = user_row(client, email_a)
    assert after.display_name == "张三"
    assert after.updated_at > before.updated_at

    me_a = client.get("/api/auth/me", headers=auth_a)
    assert me_a.status_code == 200
    assert me_a.json()["data"]["user"] == {
        "id": str(before.id),
        "email": email_a,
        "display_name": "张三",
    }

    me_b = client.get("/api/auth/me", headers=auth_b)
    assert me_b.status_code == 200
    assert me_b.json()["data"]["user"]["id"] == str(other.id)
    assert me_b.json()["data"]["user"]["email"] == email_b
    assert me_b.json()["data"]["user"]["display_name"] != "张三"
    assert user_row(client, email_b).display_name == me_b.json()["data"]["user"]["display_name"]


def test_display_name_survives_relogin_and_is_not_unique(client, auth_env):
    email_a = _email("display-relogin")
    email_b = _email("display-duplicate")
    auth_a = account_cookie(client, email_a)
    auth_b = account_cookie(client, email_b)

    for auth in (auth_a, auth_b):
        response = client.patch(
            PATH,
            json={"display_name": "同名用户"},
            headers=auth | ORIGIN_HEADERS,
        )
        assert response.status_code == 200, response.text

    logout = client.post("/api/auth/logout", headers=auth_a | ORIGIN_HEADERS)
    assert logout.status_code == 200
    assert_error(client.get("/api/auth/me", headers=auth_a), 401)

    login_user(client, email_a)
    me = client.get("/api/auth/me")
    assert me.status_code == 200
    assert me.json()["data"]["user"]["display_name"] == "同名用户"


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        (" 张三 ", "张三"),
        ("Alice 2024", "Alice 2024"),
        ("张三-测试_01", "张三-测试_01"),
        ("AI 助理！", "AI 助理！"),
        ("张" * 20, "张" * 20),
        ("A.B,C: D?", "A.B,C: D?"),
    ],
)
def test_valid_display_names_are_trimmed_and_saved(client, auth_env, raw, expected):
    email = _email("display-valid")
    auth = account_cookie(client, email)
    response = client.patch(
        PATH,
        json={"display_name": raw},
        headers=auth | ORIGIN_HEADERS,
    )
    assert response.status_code == 200, response.text
    assert response.json()["data"]["display_name"] == expected
    assert user_row(client, email).display_name == expected


@pytest.mark.parametrize(
    "raw",
    [
        "",
        "   ",
        "张" * 21,
        "张\n三",
        "张\t三",
        "\n张三",
        "张三\x00",
        "张三\u200b",
        "😀",
    ],
)
def test_invalid_display_names_are_rejected_without_changing_original(
    client, auth_env, raw
):
    email = _email("display-invalid")
    auth = account_cookie(client, email)
    before = client.get("/api/auth/me", headers=auth).json()["data"]["user"]

    response = client.patch(
        PATH,
        json={"display_name": raw},
        headers=auth | ORIGIN_HEADERS,
    )
    assert_error(response, 400)

    after = client.get("/api/auth/me", headers=auth).json()["data"]["user"]
    assert after == before
    assert user_row(client, email).display_name == before["display_name"]


@pytest.mark.parametrize(
    "payload",
    [
        {},
        {"display_name": 123},
        {"display_name": None},
        {"display_name": "合法名", "email": "other@stu.pku.edu.cn"},
        {"display_name": "合法名", "user_id": "00000000-0000-4000-8000-000000000000"},
        {"display_name": "合法名", "id": "00000000-0000-4000-8000-000000000000"},
        {"display_name": "合法名", "extra": True},
    ],
)
def test_malformed_patch_payloads_use_422_envelope(client, auth_env, payload):
    email = _email("display-malformed")
    auth = account_cookie(client, email)
    assert_error(
        client.patch(PATH, json=payload, headers=auth | ORIGIN_HEADERS),
        422,
    )


def test_missing_origin_config_returns_503(client, auth_env, monkeypatch):
    email = _email("display-config")
    auth = account_cookie(client, email)
    monkeypatch.setattr(settings, "AUTH_ALLOWED_ORIGINS", "")
    assert_error(
        client.patch(
            PATH,
            json={"display_name": "新名字"},
            headers=auth | ORIGIN_HEADERS,
        ),
        503,
    )
