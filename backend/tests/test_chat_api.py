"""`POST /api/chat` 接口测试（会话生命周期、错误码、频控、服务失败）。

覆盖（`[P2-06]` 第 5 项）：

- 正常多轮：首次建会话、后续复用、消息成对落库、输入去空白；
- 过期 / 未知 / 非法 `session_id` → 410；
- 输入错误：空白 400、超长 400、类型不符 422、未知字段忽略；
- 频控 → 429（可关闭）；
- 服务失败（数据库异常）→ 503。

RAG 为**空位实现**：`reply` 固定 `知识库中暂无相关信息`、`references=[]`、
`no_relevant_info=true`（见 `app/routers/chat.py::_rag_placeholder`）。
"""

from __future__ import annotations

import uuid

import pytest
from sqlalchemy.exc import OperationalError

from app.core.config import settings
from app.services import conversation

pytestmark = pytest.mark.usefixtures("db_ready")

NO_INFO_REPLY = "知识库中暂无相关信息"


def post_chat(client, message, session_id=None, **extra):
    payload = {"message": message}
    if session_id is not None:
        payload["session_id"] = session_id
    payload.update(extra)
    return client.post("/api/chat", json=payload)


# --------------------------------------------------------------------------- 正常路径


def test_first_request_creates_session_and_persists_reply(client, db_ops):
    response = post_chat(client, "  你好，帮我了解科研方向  ")

    assert response.status_code == 200
    body = response.json()
    assert body["code"] == 0 and body["message"] == "ok"

    data = body["data"]
    assert uuid.UUID(data["session_id"])                 # 后端签发的合法 UUID
    assert isinstance(data["reply"], str) and data["reply"]  # Full RAG may return matches
    assert data["no_relevant_info"] == (not data["references"])

    rows = db_ops.messages(client, data["session_id"])
    assert [role for role, _ in rows] == ["user", "assistant"]
    assert rows[0][1] == "你好，帮我了解科研方向"         # 输入已去首尾空白
    assert rows[1][1] == data["reply"]

    db_ops.cleanup(client, data["session_id"])


def test_multi_turn_reuses_session_and_appends_messages(client, db_ops):
    first = post_chat(client, "我想做体系结构方向的研究").json()["data"]
    session_id = first["session_id"]

    second = post_chat(client, "那他的课题是什么？", session_id=session_id)

    assert second.status_code == 200
    assert second.json()["data"]["session_id"] == session_id      # 会话复用
    rows = db_ops.messages(client, session_id)
    assert [role for role, _ in rows] == ["user", "assistant", "user", "assistant"]
    assert rows[2][1] == "那他的课题是什么？"

    db_ops.cleanup(client, session_id)


def test_blank_session_id_is_treated_as_new_session(client, db_ops):
    response = post_chat(client, "你好", session_id="   ")

    assert response.status_code == 200
    session_id = response.json()["data"]["session_id"]
    assert uuid.UUID(session_id)

    db_ops.cleanup(client, session_id)


def test_unknown_fields_are_ignored(client, db_ops):
    response = post_chat(client, "你好", history=[{"role": "user", "content": "旧历史"}])

    assert response.status_code == 200
    assert response.json()["code"] == 0

    db_ops.cleanup(client, response.json()["data"]["session_id"])


# --------------------------------------------------------------------------- 会话失效


def test_unknown_session_returns_410(client):
    response = post_chat(client, "你好", session_id=str(uuid.uuid4()))

    assert response.status_code == 410
    body = response.json()
    assert body["code"] == 410
    assert body["message"] == "会话已失效，请开启新会话"
    assert body["data"] == {}


def test_malformed_session_id_returns_410(client):
    response = post_chat(client, "你好", session_id="not-a-uuid")

    assert response.status_code == 410
    assert response.json()["code"] == 410


def test_expired_session_returns_410(client, db_ops):
    session_id = post_chat(client, "第一轮").json()["data"]["session_id"]
    db_ops.expire(client, session_id)

    response = post_chat(client, "第二轮", session_id=session_id)

    assert response.status_code == 410
    assert response.json()["message"] == "会话已失效，请开启新会话"

    db_ops.cleanup(client, session_id)


# --------------------------------------------------------------------------- 输入错误


@pytest.mark.parametrize("message", ["", "   ", "\n\t "])
def test_blank_message_returns_400(client, message):
    response = post_chat(client, message)

    assert response.status_code == 400
    body = response.json()
    assert body["code"] == 400
    assert body["message"] == "message 不能为空"
    assert body["data"] == {}


def test_too_long_message_returns_400(client):
    limit = settings.CHAT_MAX_INPUT_CHARS
    response = post_chat(client, "甲" * (limit + 1))

    assert response.status_code == 400
    body = response.json()
    assert body["code"] == 400
    assert body["message"] == f"message 超过 {limit} 字上限"


def test_message_at_limit_is_accepted(client, db_ops):
    limit = settings.CHAT_MAX_INPUT_CHARS
    response = post_chat(client, "甲" * limit)

    assert response.status_code == 200
    db_ops.cleanup(client, response.json()["data"]["session_id"])


def test_wrong_field_type_returns_422(client):
    response = post_chat(client, 12345)      # message 必须是字符串

    assert response.status_code == 422
    assert response.json()["code"] == 422


def test_missing_message_returns_422(client):
    response = client.post("/api/chat", json={"session_id": None})

    assert response.status_code == 422
    assert response.json()["code"] == 422


# --------------------------------------------------------------------------- 频控


def test_rate_limit_returns_429(client, db_ops, monkeypatch):
    monkeypatch.setattr(settings, "CHAT_RATE_LIMIT_PER_MINUTE", 1)

    first = post_chat(client, "第一次")
    assert first.status_code == 200

    second = post_chat(client, "第二次")
    assert second.status_code == 429
    body = second.json()
    assert body["code"] == 429
    assert body["message"] == "请求过于频繁，请稍后再试"
    assert body["data"] == {}

    db_ops.cleanup(client, first.json()["data"]["session_id"])


def test_rate_limit_can_be_disabled(client, db_ops, monkeypatch):
    monkeypatch.setattr(settings, "CHAT_RATE_LIMIT_PER_MINUTE", 0)

    session_ids = []
    for _ in range(3):
        response = post_chat(client, "不限流")
        assert response.status_code == 200
        session_ids.append(response.json()["data"]["session_id"])

    db_ops.cleanup(client, *session_ids)


# --------------------------------------------------------------------------- 服务失败


def test_database_failure_returns_503(client, monkeypatch):
    async def boom(_session):
        raise OperationalError("INSERT INTO sessions", {}, Exception("connection lost"))

    monkeypatch.setattr(conversation, "create_session", boom)

    response = post_chat(client, "你好")

    assert response.status_code == 503
    body = response.json()
    assert body["code"] == 503
    assert body["message"] == "知识库暂时不可用，请稍后再试"
    assert body["data"] == {}
