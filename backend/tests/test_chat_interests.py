"""P4-02 / #102：兴趣画像接入 RAG（候选抽取 + 推荐融合）测试。

分层：

- 纯函数单测（无数据库）：词表命中顺序、候选=命中−已确认、融合的问题优先与去重；
- 接口集成（固定种子导师 1–13，`keyword_rag` 强制关键词检索 + 模板重排，结果确定）：
  两份不同画像对同一宽泛问题的不同推荐、空画像基线、问题方向覆盖画像、无候选、
  兴趣读取失败不影响问答（JSON 与流式 `done.degraded`）、JSON/流式字段一致。
"""

from __future__ import annotations

import json
from typing import List, Optional, Tuple
from uuid import uuid4

import pytest
from sqlalchemy.exc import OperationalError

from app.routers import chat as chat_module
from app.services import interest_hints
from app.services import llm as llm_service
from conftest import ORIGIN_HEADERS, auth_env, login_user  # noqa: F401

# 固定种子对照（seed_data：5–8 为人工智能方向，11 为计算机图形学方向）
AI_MENTOR_IDS = {5, 6, 7, 8}
GRAPHICS_MENTOR_ID = 11
BROAD_QUESTION = "帮我推荐一些导师"


# ---------------------------------------------------------------------------
# 纯函数单测（无数据库）


def test_directions_in_text_orders_by_appearance():
    assert interest_hints.directions_in_text("先看计算机图形学，再看人工智能") == [
        "计算机图形学",
        "人工智能",
    ]
    assert interest_hints.directions_in_text("随便聊聊，没有方向") == []
    assert interest_hints.directions_in_text("") == []


def test_suggest_interests_excludes_confirmed_tags():
    message = "我对人工智能和理论方向感兴趣"
    assert interest_hints.suggest_interests(message, []) == ["人工智能", "理论"]
    # 已确认的标签不再作为候选重复出现
    assert interest_hints.suggest_interests(message, ["人工智能"]) == ["理论"]
    assert interest_hints.suggest_interests("量子玄学", ["人工智能"]) == []


def test_fuse_interests_question_priority_and_dedup():
    fused = interest_hints.fuse_interests("推荐导师", "帮我推荐", ["人工智能"])
    assert "人工智能" in fused and fused.startswith("推荐导师")

    # 当前问题已指明方向：不融合（问题优先，即使与画像冲突）
    assert (
        interest_hints.fuse_interests("推荐导师", "计算机图形学有哪些", ["人工智能"])
        == "推荐导师"
    )
    # 检索串已含兴趣（LLM 改写已写入）：不重复追加
    assert (
        interest_hints.fuse_interests("人工智能 导师", "帮我推荐", ["人工智能"])
        == "人工智能 导师"
    )
    # 无兴趣/空兴趣：原样返回
    assert interest_hints.fuse_interests("推荐导师", "帮我推荐", []) == "推荐导师"


def test_interests_reach_decision_llm_prompt(monkeypatch):
    """LLM 可用路径：已确认兴趣必须真正进入回复决策的请求 prompt。

    拦截 `llm.chat_completion` 的入参（不依赖真实 API）：
    - 兴趣非空 → user 消息含【用户画像·已确认兴趣】与标签本身；
    - 系统提示含「当前问题明确指明方向时以问题为准」约束；
    - 兴趣为空 → 不出现画像段。
    """
    import asyncio

    from app.services import reply_decision

    captured = {}

    async def fake_chat_completion(messages, *, temperature, max_tokens):
        captured["messages"] = messages
        return (
            '{"mode":"mentor_search","intent_summary":"宽泛推荐","constraints":[],'
            '"search_query":"导师推荐"}'
        )

    monkeypatch.setattr(reply_decision.llm, "chat_completion", fake_chat_completion)
    monkeypatch.setattr(reply_decision.llm, "llm_configured", lambda: True)

    result = asyncio.run(
        reply_decision.decide(
            "帮我推荐一些导师", [], interests=["人工智能", "理论"]
        )
    )

    assert result.degraded is False
    assert result.mode == "mentor_search"
    assert result.search_query == "导师推荐"
    system_prompt = captured["messages"][0]["content"]
    user_content = captured["messages"][1]["content"]
    assert "【用户画像·已确认兴趣】" in user_content
    assert "人工智能" in user_content and "理论" in user_content
    assert "以问题为准" in system_prompt  # 问题优先约束随请求下发

    asyncio.run(reply_decision.decide("帮我推荐一些导师"))
    assert "【用户画像·已确认兴趣】" not in captured["messages"][1]["content"]


# ---------------------------------------------------------------------------
# 接口集成（需测试库）


class _NoEmbedding:
    """embedding 不可用的桩：强制走关键词检索，保证固定数据可复现。"""

    available = False


@pytest.fixture()
def keyword_rag(monkeypatch):
    """LLM 与 embedding 均不可用：关键词检索 + 模板重排 + Mock 生成。"""
    monkeypatch.setattr(llm_service, "llm_configured", lambda: False)
    monkeypatch.setattr(chat_module, "get_embedding_provider", lambda: _NoEmbedding())


@pytest.fixture()
def user_client(client, auth_env):
    login_user(client, f"int-{uuid4().hex[:10]}@stu.pku.edu.cn")
    yield client
    client.cookies.clear()


def _put_interests(client, tags: List[str]) -> None:
    response = client.put(
        "/api/me/interests", json={"tags": tags}, headers=ORIGIN_HEADERS
    )
    assert response.status_code == 200, response.text
    assert response.json()["data"]["tags"] == tags


def _post_chat(client, message: str, session_id: Optional[str] = None) -> dict:
    payload = {"message": message}
    if session_id:
        payload["session_id"] = session_id
    response = client.post("/api/chat", json=payload, headers=ORIGIN_HEADERS)
    assert response.status_code == 200, response.text
    return response.json()["data"]


def _parse_stream(text: str) -> List[Tuple[Optional[str], dict]]:
    events: List[Tuple[Optional[str], dict]] = []
    for raw in text.split("\n\n"):
        name: Optional[str] = None
        data_line: Optional[str] = None
        for line in raw.split("\n"):
            if line.startswith("event:"):
                name = line[len("event:") :].strip()
            elif line.startswith("data:"):
                data_line = line[len("data:") :].strip()
        if data_line:
            events.append((name, json.loads(data_line)))
    return events


def _post_stream(client, message: str) -> List[Tuple[Optional[str], dict]]:
    response = client.post(
        "/api/chat/stream", json={"message": message}, headers=ORIGIN_HEADERS
    )
    assert response.status_code == 200, response.text
    assert response.headers["content-type"].startswith("text/event-stream")
    return _parse_stream(response.text)


def _done(events: List[Tuple[Optional[str], dict]]) -> dict:
    return [data for name, data in events if name == "done"][-1]


# ---------------------------------------------------------------- 画像影响推荐


def test_two_profiles_change_broad_recommendation(user_client, db_ops, keyword_rag):
    """同一宽泛问题：画像=人工智能 → 人工智能导师；画像=计算机图形学 → 图形学导师。"""
    _put_interests(user_client, ["人工智能"])
    first = _post_chat(user_client, BROAD_QUESTION)
    ids_a = {ref["mentor_id"] for ref in first["references"]}
    assert ids_a, "画像应使宽泛推荐命中导师"
    assert GRAPHICS_MENTOR_ID not in ids_a
    assert ids_a & AI_MENTOR_IDS

    # 换账号换画像（跨会话画像生效，同一问题）
    login_user(user_client, f"int-{uuid4().hex[:10]}@stu.pku.edu.cn")
    _put_interests(user_client, ["计算机图形学"])
    second = _post_chat(user_client, BROAD_QUESTION)
    ids_b = {ref["mentor_id"] for ref in second["references"]}
    assert ids_b == {GRAPHICS_MENTOR_ID}
    assert not (ids_b & AI_MENTOR_IDS)

    db_ops.cleanup(user_client, first["session_id"], second["session_id"])


def test_empty_profile_keeps_baseline_behavior(user_client, db_ops, keyword_rag):
    """空画像：宽泛问题维持无候选基线；消息自含方向时照常检索并给候选。"""
    baseline = _post_chat(user_client, BROAD_QUESTION)
    assert baseline["no_relevant_info"] is True
    assert baseline["references"] == []
    assert baseline["interest_suggestions"] == []

    asked = _post_chat(user_client, "我对人工智能感兴趣，有推荐的导师吗")
    assert asked["no_relevant_info"] is False
    assert asked["interest_suggestions"] == ["人工智能"]
    assert {ref["mentor_id"] for ref in asked["references"]} & AI_MENTOR_IDS

    db_ops.cleanup(user_client, baseline["session_id"], asked["session_id"])


def test_question_direction_overrides_profile(user_client, db_ops, keyword_rag):
    """画像=人工智能但明确问图形学：按当前问题回答，画像不参与检索串。"""
    _put_interests(user_client, ["人工智能"])
    data = _post_chat(user_client, "计算机图形学方向有哪些导师")

    ids = {ref["mentor_id"] for ref in data["references"]}
    assert ids == {GRAPHICS_MENTOR_ID}
    assert not (ids & AI_MENTOR_IDS)
    # 消息中的新方向仍会作为候选建议（不自动写入画像）
    assert data["interest_suggestions"] == ["计算机图形学"]

    # 画像未被本次对话改动
    saved = user_client.get("/api/me/interests", headers=ORIGIN_HEADERS).json()["data"]
    assert saved["tags"] == ["人工智能"]

    db_ops.cleanup(user_client, data["session_id"])


def test_no_candidates_keeps_fixed_reply(user_client, db_ops, keyword_rag):
    data = _post_chat(user_client, "量子玄学方向有哪些导师")

    assert data["no_relevant_info"] is True
    assert data["references"] == []
    # #132：无 LLM 时无结果走固定澄清引导（含资料不足说明 + 建议问题）
    assert data["reply"].startswith("知识库中暂无相关信息")
    assert data["answer_basis"] == "clarification"
    assert data["suggested_replies"]
    assert "interest_suggestions" in data and data["interest_suggestions"] == []
    db_ops.cleanup(user_client, data["session_id"])


# ---------------------------------------------------------------- 提取失败隔离


def _break_interest_read(monkeypatch) -> None:
    async def boom(_session, _user_id):
        raise OperationalError("SELECT user_interests", {}, Exception("lost"))

    monkeypatch.setattr(chat_module, "read_interests", boom)


def test_interest_read_failure_does_not_break_json_chat(
    user_client, db_ops, keyword_rag, monkeypatch
):
    _break_interest_read(monkeypatch)

    data = _post_chat(user_client, "人工智能方向有哪些导师")

    assert data["interest_suggestions"] == []
    assert data["no_relevant_info"] is False  # 问答主链路不受提取失败影响
    assert {ref["mentor_id"] for ref in data["references"]} & AI_MENTOR_IDS
    db_ops.cleanup(user_client, data["session_id"])


def test_stream_interest_read_failure_marks_degraded(
    user_client, db_ops, keyword_rag, monkeypatch
):
    _break_interest_read(monkeypatch)

    done = _done(_post_stream(user_client, "人工智能方向有哪些导师"))

    assert "interests" in done["degraded"]
    assert done["interest_suggestions"] == []
    assert done["no_relevant_info"] is False
    db_ops.cleanup(user_client, done["session_id"])


# ---------------------------------------------------------------- JSON/流式一致


def test_stream_done_matches_json_suggestions(user_client, db_ops, keyword_rag):
    _put_interests(user_client, ["人工智能"])
    message = "我想了解人工智能和理论方向"

    json_data = _post_chat(user_client, message)
    done = _done(_post_stream(user_client, message))

    assert "interest_suggestions" in json_data
    assert done["interest_suggestions"] == json_data["interest_suggestions"] == ["理论"]
    db_ops.cleanup(user_client, json_data["session_id"], done["session_id"])


def test_stream_profile_influences_broad_recommendation(
    user_client, db_ops, keyword_rag
):
    _put_interests(user_client, ["计算机图形学"])

    done = _done(_post_stream(user_client, BROAD_QUESTION))

    ids = {ref["mentor_id"] for ref in done["references"]}
    assert ids == {GRAPHICS_MENTOR_ID}
    assert done["interest_suggestions"] == []
    db_ops.cleanup(user_client, done["session_id"])
