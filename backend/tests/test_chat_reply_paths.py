"""#132 回复决策三路径与协议字段测试（JSON 与 SSE 共用入口）。

覆盖：

- general_reply / clarify：不检索、不附引用、`no_relevant_info=false`、建议问题透传；
- mentor_search 检索无相关结果：`no_relevant_info=true` + 资料不足说明（general 续答）；
- 决策失败：JSON 503 信封、SSE 开流前信封、不落 assistant（不回退原始 RAG）；
- 短输入「。」：决策为 clarify，不重复上一轮完整推荐；
- mixed：导师检索正文含通用建议分节标记 → `answer_basis=mixed`；
- JSON 与 SSE 的 `done` 字段一致。

LLM 均打桩（决策与生成共用 `chat_completion`，按 system 提示区分），不触真实 API。
"""

from __future__ import annotations

import json
from typing import List, Tuple
from uuid import uuid4

import pytest
from app.routers import chat as chat_module
from app.services import llm as llm_service
from app.services.generator import GENERAL_ADVICE_MARKER
from conftest import ORIGIN_HEADERS, auth_env, login_user  # noqa: F401

from test_chat_stream import (  # noqa: F401
    _approved_mentor,
    _fake_retrieval,
    _patch_retrieval,
    _rows,
    _stream_events,
)

DECISION_MARKER = "回复决策器"
GENERAL_MARKER = "以下为通用建议"
CLARIFY_MARKER = "聚焦的澄清问题"
AI_MENTOR_IDS = {5, 6, 7, 8}


class _NoEmbedding:
    """embedding 不可用桩：mentor_search 走关键词检索，结果确定。"""

    available = False


@pytest.fixture()
def no_embedding(monkeypatch):
    monkeypatch.setattr(chat_module, "get_embedding_provider", lambda: _NoEmbedding())


@pytest.fixture()
def user_client(client, auth_env):
    login_user(client, f"reply-{uuid4().hex[:10]}@stu.pku.edu.cn")
    yield client
    client.cookies.clear()


def _decision_json(mode: str, query: str = "", suggested=()) -> str:
    return json.dumps(
        {
            "mode": mode,
            "search_query": query,
            "intent_summary": "测试意图",
            "constraints": [],
            "suggested_replies": list(suggested),
        },
        ensure_ascii=False,
    )


def _patch_llm(
    monkeypatch,
    decision_mode: str,
    decision_query: str = "",
    suggested=(),
    general_reply: str = "以下为通用建议，非知识库内容。\n可以先说明你想了解的方向。",
    clarify_reply: str = "你想优先了解哪个方向的导师？",
):
    """按 system 提示分流：决策调用返回决策 JSON，通用/澄清生成返回固定正文。"""

    async def fake_chat(messages, **_kwargs):
        system = messages[0]["content"]
        if DECISION_MARKER in system:
            return _decision_json(decision_mode, decision_query, suggested)
        if CLARIFY_MARKER in system:
            return clarify_reply
        return general_reply

    monkeypatch.setattr(llm_service, "llm_configured", lambda: True)
    monkeypatch.setattr(llm_service, "chat_completion", fake_chat)


def _patch_stream(monkeypatch, chunks: List[str]):
    async def fake_stream(_messages):
        for chunk in chunks:
            yield chunk

    monkeypatch.setattr(llm_service, "stream_chat_completion", fake_stream)


def _post_chat(client, message: str) -> dict:
    response = client.post("/api/chat", json={"message": message}, headers=ORIGIN_HEADERS)
    assert response.status_code == 200, response.text
    return response.json()["data"]


def _post_stream_events(client, message: str) -> List[Tuple]:
    from test_chat_stream import _post_stream

    return _stream_events(_post_stream(client, message))


# ---------------------------------------------------------------- 通用/澄清路径


def test_json_general_reply_skips_retrieval(user_client, db_ops, no_embedding, monkeypatch):
    """通用问题：不执行导师检索、不附引用、no_relevant_info=false、建议问题透传。"""
    async def retrieve_must_not_run(*_args, **_kwargs):
        raise AssertionError("general_reply 路径不应执行导师检索")

    monkeypatch.setattr(chat_module, "_retrieve", retrieve_must_not_run)
    _patch_llm(
        monkeypatch,
        "general_reply",
        suggested=("人工智能方向有哪些导师", "怎么给导师写套磁邮件"),
    )

    data = _post_chat(user_client, "你是谁？你能做什么？")

    assert data["answer_basis"] == "general"
    assert data["no_relevant_info"] is False
    assert data["references"] == []
    assert data["suggested_replies"] == ["人工智能方向有哪些导师", "怎么给导师写套磁邮件"]
    assert GENERAL_MARKER in data["reply"]

    rows = _rows(user_client, data["session_id"])
    assert [r["role"] for r in rows] == ["user", "assistant"]
    assert rows[1]["citations"] == []
    db_ops.cleanup(user_client, data["session_id"])


def test_json_clarify_path_persists_assistant(user_client, db_ops, no_embedding, monkeypatch):
    """澄清路径：聚焦澄清问题 + 建议问题，照常建会话、落 user 与 assistant。"""
    _patch_llm(
        monkeypatch, "clarify", suggested=("继续上一轮推荐", "换个方向", "查看导师库")
    )

    data = _post_chat(user_client, "。")

    assert data["answer_basis"] == "clarification"
    assert data["no_relevant_info"] is False
    assert data["references"] == []
    assert data["suggested_replies"] == ["继续上一轮推荐", "换个方向", "查看导师库"]
    assert data["reply"] == "你想优先了解哪个方向的导师？"

    rows = _rows(user_client, data["session_id"])
    assert [r["role"] for r in rows] == ["user", "assistant"]
    db_ops.cleanup(user_client, data["session_id"])


def test_short_input_does_not_repeat_previous_recommendation(
    user_client, db_ops, no_embedding, monkeypatch
):
    """上一轮推荐后输入「。」：决策为 clarify，不重复上一轮完整推荐。"""

    calls = {"count": 0}

    async def fake_chat(messages, **_kwargs):
        system = messages[0]["content"]
        if DECISION_MARKER in system:
            calls["count"] += 1
            # 第一问 → 导师检索；「。」→ 澄清（模型结合上下文判断）
            if calls["count"] == 1:
                return _decision_json("mentor_search", "人工智能 导师")
            return _decision_json("clarify", suggested=("继续上一轮推荐", "换个方向"))
        return "以下为通用建议，非知识库内容。\n可以先说明你想了解的方向。"

    monkeypatch.setattr(llm_service, "llm_configured", lambda: True)
    monkeypatch.setattr(llm_service, "chat_completion", fake_chat)

    class _StubGenerator:
        def __init__(self, *_args, **_kwargs):
            pass

        def generate(self, query, references, history=""):
            return f"根据知识库，推荐 {len(references)} 位人工智能方向导师。"

    monkeypatch.setattr(chat_module, "LLMGenerator", _StubGenerator)

    first = _post_chat(user_client, "人工智能方向有哪些导师")
    assert {ref["mentor_id"] for ref in first["references"]} & AI_MENTOR_IDS
    assert first["answer_basis"] == "knowledge_base"

    second = _post_chat(user_client, "。")
    assert second["references"] == []
    assert second["answer_basis"] == "clarification"
    assert second["no_relevant_info"] is False
    assert second["reply"]

    db_ops.cleanup(user_client, first["session_id"], second["session_id"])


def test_mentor_search_no_result_gives_general_continuation(
    user_client, db_ops, no_embedding, monkeypatch
):
    """检索执行但无相关资料：no_relevant_info=true + 资料不足说明，不编造导师。"""

    async def fake_chat(messages, **_kwargs):
        system = messages[0]["content"]
        if DECISION_MARKER in system:
            return _decision_json("mentor_search", "量子玄学")
        return "知识库中暂无相关信息。以下为通用建议，非知识库内容。\n建议换个方向。"

    monkeypatch.setattr(llm_service, "llm_configured", lambda: True)
    monkeypatch.setattr(llm_service, "chat_completion", fake_chat)

    data = _post_chat(user_client, "量子玄学方向的导师")

    assert data["no_relevant_info"] is True
    assert data["references"] == []
    assert data["answer_basis"] == "general"
    assert "知识库中暂无相关信息" in data["reply"]
    db_ops.cleanup(user_client, data["session_id"])


# ---------------------------------------------------------------- 决策失败


def _patch_broken_decision(monkeypatch):
    async def broken_chat(messages, **_kwargs):
        raise llm_service.LLMError("决策服务不可用（测试注入）")

    monkeypatch.setattr(llm_service, "llm_configured", lambda: True)
    monkeypatch.setattr(llm_service, "chat_completion", broken_chat)


def test_json_decision_failure_returns_503_envelope(
    user_client, db_ops, no_embedding, monkeypatch
):
    """决策失败：按服务失败返回信封，不回退原始 RAG，不落 assistant。"""
    _patch_broken_decision(monkeypatch)

    response = user_client.post(
        "/api/chat", json={"message": "随便聊聊课程安排"}, headers=ORIGIN_HEADERS
    )

    assert response.status_code == 503
    body = response.json()
    assert body["code"] == 503
    assert body["message"] == "暂时无法理解你的问题，请换个说法或重试"
    assert body["data"] == {}


def test_json_decision_failure_keeps_user_message_only(
    user_client, db_ops, no_embedding, monkeypatch
):
    """决策失败时 user 消息已落库（可追溯），但不产生半截 assistant。"""
    _patch_broken_decision(monkeypatch)

    response = user_client.post(
        "/api/chat", json={"message": "随便聊聊课程安排"}, headers=ORIGIN_HEADERS
    )
    assert response.status_code == 503

    # 会话已创建（user 消息已落库可追溯）；查该用户最新会话验证无 assistant
    from sqlalchemy import select
    from app.db.models import ChatSession, Message
    from app.db.session import session_scope

    async def _check():
        async with session_scope() as db:
            sid = (
                await db.execute(
                    select(ChatSession.session_id)
                    .order_by(ChatSession.last_active_at.desc())
                    .limit(1)
                )
            ).scalar_one_or_none()
            if sid is None:
                return None
            roles = (
                await db.execute(
                    select(Message.role).where(Message.session_id == sid)
                )
            ).scalars().all()
            return str(sid), list(roles)

    sid, roles = user_client.portal.call(_check)
    assert roles == ["user"]  # 决策失败不落 assistant
    db_ops.cleanup(user_client, sid)


def test_stream_decision_failure_returns_json_envelope_pre_stream(
    user_client, db_ops, no_embedding, monkeypatch
):
    """SSE：决策失败发生在开流前，按 JSON 信封返回，不发成功流。"""
    _patch_broken_decision(monkeypatch)

    response = user_client.post(
        "/api/chat/stream", json={"message": "随便聊聊课程安排"}, headers=ORIGIN_HEADERS
    )

    assert response.status_code == 503
    assert response.headers["content-type"].startswith("application/json")
    assert response.json()["message"] == "暂时无法理解你的问题，请换个说法或重试"


# ---------------------------------------------------------------- 流式路径


def test_stream_general_reply_done_fields(user_client, db_ops, no_embedding, monkeypatch):
    _patch_llm(
        monkeypatch,
        "general_reply",
        suggested=("怎么写自我介绍", "查看导师库"),
    )
    _patch_stream(monkeypatch, ["以下为通用建议，", "非知识库内容。"])

    events = _post_stream_events(user_client, "怎么给导师写套磁邮件")

    names = [name for name, _ in events]
    assert names[0] == "meta"
    assert names[-1] == "done"
    deltas = "".join(data["text"] for name, data in events if name == "delta")
    done = events[-1][1]
    assert done["answer_basis"] == "general"
    assert done["no_relevant_info"] is False
    assert done["references"] == []
    assert done["suggested_replies"] == ["怎么写自我介绍", "查看导师库"]
    assert deltas == "以下为通用建议，非知识库内容。"

    rows = _rows(user_client, done["session_id"])
    assert [r["role"] for r in rows] == ["user", "assistant"]
    db_ops.cleanup(user_client, done["session_id"])


def test_stream_mixed_marker_upgrades_answer_basis(
    user_client, db_ops, no_embedding, monkeypatch
):
    """导师检索正文含通用建议分节标记 → answer_basis=mixed，引用照常附带。"""
    mentor = _approved_mentor(user_client)
    _patch_retrieval(monkeypatch, _fake_retrieval(mentor))
    _patch_llm(monkeypatch, "mentor_search", decision_query="测试检索")
    reply = f"根据知识库，推荐 {mentor.name}。\n{GENERAL_ADVICE_MARKER}\n建议提前读课题论文。"
    _patch_stream(monkeypatch, [reply])

    events = _post_stream_events(user_client, "推荐一位导师")

    done = events[-1][1]
    assert done["answer_basis"] == "mixed"
    assert done["no_relevant_info"] is False
    assert [ref["mentor_id"] for ref in done["references"]] == [mentor.id]

    rows = _rows(user_client, done["session_id"])
    assert rows[1]["citations"] == done["references"]
    db_ops.cleanup(user_client, done["session_id"])


def test_json_and_stream_field_parity(user_client, db_ops, no_embedding, monkeypatch):
    """同一问题走两个入口：answer_basis / suggested_replies 语义一致。"""
    suggested = ["人工智能方向有哪些导师", "怎么写自我介绍"]
    _patch_llm(monkeypatch, "general_reply", suggested=suggested)

    json_data = _post_chat(user_client, "你是谁")

    _patch_stream(monkeypatch, ["以下为通用建议，非知识库内容。"])
    done = _post_stream_events(user_client, "你是谁")[-1][1]

    assert json_data["answer_basis"] == done["answer_basis"] == "general"
    assert json_data["suggested_replies"] == done["suggested_replies"] == suggested
    assert json_data["no_relevant_info"] == done["no_relevant_info"] is False
    db_ops.cleanup(user_client, json_data["session_id"], done["session_id"])


# ---------------------------------------------------------------- 协议一致性回归


def test_json_visibility_all_removed_is_clarification(
    user_client, db_ops, no_embedding, monkeypatch
):
    """生成后引用被全部下架：无知识库依据，answer_basis 必须与空引用一致。"""
    from types import SimpleNamespace

    from app.services.reranker import Candidate, RerankedPick

    monkeypatch.setattr(llm_service, "llm_configured", lambda: False)
    mentor = SimpleNamespace(
        name="虚构下架导师",
        title="教授",
        college="测试学院",
        major="测试专业",
        research_directions=["人工智能"],
        topics=[],
        description="",
    )
    retrieval = chat_module.RagRetrieval(
        search_query="人工智能",
        by_id={987654321: Candidate(mentor_id=987654321, mentor=mentor)},
        chosen=[
            RerankedPick(
                mentor_id=987654321,
                reason="研究方向命中",
                matched_fields=("research_directions",),
            )
        ],
        references=[
            chat_module.Reference(
                mentor_id=987654321,
                mentor_name="虚构下架导师",
                field="research_directions",
                snippet="研究方向：人工智能",
                url="/mentors/987654321",
                reason="研究方向命中",
            )
        ],
        degraded=[],
        candidates=1,
        metrics={},
    )

    async def fake_retrieve(_session, _search_query):
        return retrieval

    monkeypatch.setattr(chat_module, "_retrieve", fake_retrieve)

    data = _post_chat(user_client, "人工智能方向有哪些导师")

    assert data["references"] == []
    assert data["no_relevant_info"] is True
    assert data["answer_basis"] == "clarification"
    assert data["suggested_replies"]
    db_ops.cleanup(user_client, data["session_id"])


def test_knowledge_gap_fallback_basis_parity(
    user_client, db_ops, no_embedding, monkeypatch
):
    """检索无结果且通用生成失败：JSON 与 SSE 的 answer_basis / 建议必须一致。"""
    _patch_retrieval(monkeypatch, None)

    async def fake_chat(messages, **_kwargs):
        if DECISION_MARKER in messages[0]["content"]:
            return _decision_json("mentor_search", "不存在的方向")
        raise llm_service.LLMError("生成失败（测试注入）")

    async def broken_stream(_messages):
        raise llm_service.LLMError("生成失败（测试注入）")
        yield  # pragma: no cover

    monkeypatch.setattr(llm_service, "llm_configured", lambda: True)
    monkeypatch.setattr(llm_service, "chat_completion", fake_chat)
    monkeypatch.setattr(llm_service, "stream_chat_completion", broken_stream)

    json_data = _post_chat(user_client, "不存在的方向有哪些导师")
    done = _post_stream_events(user_client, "不存在的方向有哪些导师")[-1][1]

    assert json_data["no_relevant_info"] is True
    assert done["no_relevant_info"] is True
    assert json_data["answer_basis"] == done["answer_basis"] == "clarification"
    assert json_data["suggested_replies"] == done["suggested_replies"]
    assert json_data["suggested_replies"]
    db_ops.cleanup(user_client, json_data["session_id"], done["session_id"])
