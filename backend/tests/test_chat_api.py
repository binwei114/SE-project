"""`POST /api/chat` 接口测试（鉴权、会话生命周期、错误码、频控、服务失败）。

覆盖（P2-06 第 5 项 + P3-B2 接入）：

- 鉴权：未登录 401（身份优先于来源校验）；来源校验 403；
- 正常多轮：首次建会话、后续复用、消息成对落库、输入去空白；
- 过期 / 未知 / 非法 `session_id` → 410；
- 输入错误：空白 400、超长 400、类型不符 422、未知字段忽略；
- 频控 → 429（可关闭）；
- 服务失败（数据库异常）→ 503。

会话归属（他人/旧匿名 403、副作用断言）见 `test_authz_business.py`。
"""

from __future__ import annotations

import uuid
from uuid import uuid4

import pytest
from sqlalchemy.exc import OperationalError

from app.core.config import settings
from app.services import conversation
from conftest import ORIGIN_HEADERS, auth_env, login_user  # noqa: F401

pytestmark = pytest.mark.usefixtures("db_ready")

NO_INFO_REPLY = "知识库中暂无相关信息"


@pytest.fixture()
def user_client(client, auth_env):
    """已登录普通用户（console 验证码登录；auth_env 负责测试前后清 Cookie）。"""
    login_user(client, f"chat-{uuid4().hex[:10]}@stu.pku.edu.cn")
    yield client
    client.cookies.clear()


def post_chat(client, message, session_id=None, **extra):
    payload = {"message": message}
    if session_id is not None:
        payload["session_id"] = session_id
    payload.update(extra)
    return client.post("/api/chat", json=payload, headers=ORIGIN_HEADERS)


# --------------------------------------------------------------------------- 鉴权


def test_unauthenticated_request_returns_401(client, auth_env):
    """未登录但参数格式合法的受保护请求稳定返回 401。"""
    response = post_chat(client, "你好")

    assert response.status_code == 401
    body = response.json()
    assert body["code"] == 401
    assert body["message"] == "登录已失效，请重新登录"
    assert body["data"] == {}


def test_identity_check_precedes_origin_check(client, auth_env):
    """无 Cookie 的访客即使不带 Origin 也先返回 401（先认证、再来源）。"""
    response = client.post("/api/chat", json={"message": "你好"})

    assert response.status_code == 401


def test_missing_origin_returns_403(user_client):
    """已登录但 Origin 缺失 → 403（契约 A.2.3）。"""
    response = user_client.post("/api/chat", json={"message": "你好"})

    assert response.status_code == 403
    body = response.json()
    assert body["code"] == 403
    assert body["message"] == "请求来源不受信任"


# --------------------------------------------------------------------------- 正常路径


def test_first_request_creates_session_and_persists_reply(user_client, db_ops):
    response = post_chat(user_client, "  你好，帮我了解科研方向  ")

    assert response.status_code == 200
    body = response.json()
    assert body["code"] == 0 and body["message"] == "ok"

    data = body["data"]
    assert uuid.UUID(data["session_id"])                 # 后端签发的合法 UUID
    assert isinstance(data["reply"], str) and data["reply"]  # Full RAG may return matches
    # #132：no_relevant_info 仅在执行了导师检索且无相关资料时为 true；
    # references 为空不再推出该标志（通用/澄清轮引用为空且 no_info=false）
    if data["no_relevant_info"]:
        assert data["references"] == []
    assert data["answer_basis"] in ("knowledge_base", "general", "mixed", "clarification")
    assert isinstance(data["suggested_replies"], list)

    rows = db_ops.messages(user_client, data["session_id"])
    assert [role for role, _ in rows] == ["user", "assistant"]
    assert rows[0][1] == "你好，帮我了解科研方向"         # 输入已去首尾空白
    assert rows[1][1] == data["reply"]

    db_ops.cleanup(user_client, data["session_id"])


def test_multi_turn_reuses_session_and_appends_messages(user_client, db_ops):
    first = post_chat(user_client, "我想做体系结构方向的研究").json()["data"]
    session_id = first["session_id"]

    second = post_chat(user_client, "那他的课题是什么？", session_id=session_id)

    assert second.status_code == 200
    assert second.json()["data"]["session_id"] == session_id      # 会话复用
    rows = db_ops.messages(user_client, session_id)
    assert [role for role, _ in rows] == ["user", "assistant", "user", "assistant"]
    assert rows[2][1] == "那他的课题是什么？"

    db_ops.cleanup(user_client, session_id)


def test_blank_session_id_is_treated_as_new_session(user_client, db_ops):
    response = post_chat(user_client, "你好", session_id="   ")

    assert response.status_code == 200
    session_id = response.json()["data"]["session_id"]
    assert uuid.UUID(session_id)

    db_ops.cleanup(user_client, session_id)


def test_unknown_fields_are_ignored(user_client, db_ops):
    response = post_chat(user_client, "你好", history=[{"role": "user", "content": "旧历史"}])

    assert response.status_code == 200
    assert response.json()["code"] == 0

    db_ops.cleanup(user_client, response.json()["data"]["session_id"])


# --------------------------------------------------------------------------- 会话失效


def test_unknown_session_returns_410(user_client):
    response = post_chat(user_client, "你好", session_id=str(uuid.uuid4()))

    assert response.status_code == 410
    body = response.json()
    assert body["code"] == 410
    assert body["message"] == "会话已失效，请开启新会话"
    assert body["data"] == {}


def test_malformed_session_id_returns_410(user_client):
    response = post_chat(user_client, "你好", session_id="not-a-uuid")

    assert response.status_code == 410
    assert response.json()["code"] == 410


def test_expired_session_returns_410(user_client, db_ops):
    session_id = post_chat(user_client, "第一轮").json()["data"]["session_id"]
    db_ops.expire(user_client, session_id)

    response = post_chat(user_client, "第二轮", session_id=session_id)

    assert response.status_code == 410
    assert response.json()["message"] == "会话已失效，请开启新会话"

    db_ops.cleanup(user_client, session_id)


# --------------------------------------------------------------------------- 输入错误


@pytest.mark.parametrize("message", ["", "   ", "\n\t "])
def test_blank_message_returns_400(user_client, message):
    response = post_chat(user_client, message)

    assert response.status_code == 400
    body = response.json()
    assert body["code"] == 400
    assert body["message"] == "message 不能为空"
    assert body["data"] == {}


def test_too_long_message_returns_400(user_client):
    limit = settings.CHAT_MAX_INPUT_CHARS
    response = post_chat(user_client, "甲" * (limit + 1))

    assert response.status_code == 400
    body = response.json()
    assert body["code"] == 400
    assert body["message"] == f"message 超过 {limit} 字上限"


def test_message_at_limit_is_accepted(user_client, db_ops):
    limit = settings.CHAT_MAX_INPUT_CHARS
    response = post_chat(user_client, "甲" * limit)

    assert response.status_code == 200
    db_ops.cleanup(user_client, response.json()["data"]["session_id"])


def test_wrong_field_type_returns_422(user_client):
    response = post_chat(user_client, 12345)      # message 必须是字符串

    assert response.status_code == 422
    assert response.json()["code"] == 422


def test_missing_message_returns_422(user_client):
    response = user_client.post("/api/chat", json={"session_id": None}, headers=ORIGIN_HEADERS)

    assert response.status_code == 422
    assert response.json()["code"] == 422


# --------------------------------------------------------------------------- 频控


def test_rate_limit_returns_429(user_client, db_ops, monkeypatch):
    monkeypatch.setattr(settings, "CHAT_RATE_LIMIT_PER_MINUTE", 1)

    first = post_chat(user_client, "第一次")
    assert first.status_code == 200

    second = post_chat(user_client, "第二次")
    assert second.status_code == 429
    body = second.json()
    assert body["code"] == 429
    assert body["message"] == "请求过于频繁，请稍后再试"
    assert body["data"] == {}

    db_ops.cleanup(user_client, first.json()["data"]["session_id"])


def test_rate_limit_can_be_disabled(user_client, db_ops, monkeypatch):
    monkeypatch.setattr(settings, "CHAT_RATE_LIMIT_PER_MINUTE", 0)

    session_ids = []
    for _ in range(3):
        response = post_chat(user_client, "不限流")
        assert response.status_code == 200
        session_ids.append(response.json()["data"]["session_id"])

    db_ops.cleanup(user_client, *session_ids)


# --------------------------------------------------------------------------- 服务失败


def test_database_failure_returns_503(user_client, monkeypatch):
    async def boom(_session, _user_id):
        raise OperationalError("INSERT INTO sessions", {}, Exception("connection lost"))

    monkeypatch.setattr(conversation, "create_session", boom)

    response = post_chat(user_client, "你好")

    assert response.status_code == 503
    body = response.json()
    assert body["code"] == 503
    assert body["message"] == "知识库暂时不可用，请稍后再试"
    assert body["data"] == {}
