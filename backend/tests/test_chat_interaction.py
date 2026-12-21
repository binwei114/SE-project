"""#128 对话引导公共校验、消息读写与状态读取测试。

覆盖：

- `normalize_reply_options` / `normalize_interaction` / `default_guidance_state`
  的校验、默认值、独立性与版本规则；
- 公共样例 `docs/spec/phase4/chat_guidance_examples.json` 全部用例；
- `append_message` 的 user/assistant 存储、旧调用兼容与事务回滚；
- `get_session_messages` 的字段填充、分页与引用保留；
- `load_guidance_state` 的最新 assistant 规则、不回溯、归属/过期与只读语义。
"""

from __future__ import annotations

import functools
import json
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple
from uuid import UUID, uuid4

import pytest
from sqlalchemy import func, select, text

from app.db.models import ChatSession, Message
from app.db.session import get_session_factory, session_scope
from app.models.chat_interaction import (
    default_guidance_state,
    normalize_interaction,
    normalize_reply_options,
)
from app.services import conversation
from conftest import auth_env, login_user  # noqa: F401

pytestmark = pytest.mark.usefixtures("db_ready")

EXAMPLES_PATH = (
    Path(__file__).resolve().parents[2]
    / "docs"
    / "spec"
    / "phase4"
    / "chat_guidance_examples.json"
)
REQUIRED_SAMPLES = {
    "explore_multiple",
    "clarify_single",
    "no_options",
    "legacy_options",
    "single_valid_option",
    "five_valid_options",
    "trim_deduplicate",
    "invalid_item",
    "blank_item",
    "invalid_mode",
    "null_mode",
    "old_history",
    "ordinary_no_result",
    "state_reset",
    "pending_history",
    "answered_history",
}
SENTINEL = object()
DAY = 24 * 3600


def _call(client, fn, *args, **kwargs):
    """在 TestClient 的事件循环内调用协程（支持关键字参数）。"""
    return client.portal.call(functools.partial(fn, *args, **kwargs))


def me_id(client) -> str:
    return client.get("/api/auth/me").json()["data"]["user"]["id"]


def login_as(client, prefix: str) -> str:
    login_user(client, f"{prefix}-{uuid4().hex[:10]}@stu.pku.edu.cn")
    return me_id(client)


def _load_cases() -> Dict[str, dict]:
    payload = json.loads(EXAMPLES_PATH.read_text(encoding="utf-8"))
    assert set(payload) == {"cases"}
    cases = {case["name"]: case for case in payload["cases"]}
    assert len(cases) == len(payload["cases"]), "样例名称必须唯一"
    return cases


def _valid_interaction(state: Optional[dict]) -> dict:
    return {
        "schema_version": 1,
        "suggested_replies": ["选项一", "选项二"],
        "reply_selection_mode": "single",
        "no_relevant_info": False,
        "guidance_state": state,
    }


# --------------------------------------------------------------------------- 纯函数校验


def test_default_guidance_state_returns_fresh_object():
    first = default_guidance_state()
    second = default_guidance_state()

    assert first == {"phase": "explore", "summary": ""}
    assert first is not second
    first["summary"] = "被修改"
    first["phase"] = "recommend"
    assert second == {"phase": "explore", "summary": ""}


def test_normalize_reply_options_validation_rules():
    assert normalize_reply_options([" 人工智能 ", "人工智能", "计算机图形学"]) == (
        ["人工智能", "计算机图形学"],
        "single",
    )
    # 1 项与 5 项有效选项都保持可用；不按数量或文本长度拒绝
    assert normalize_reply_options(["先了解具体研究问题"], "single") == (
        ["先了解具体研究问题"],
        "single",
    )
    five = [f"选项{index}" for index in range(5)]
    assert normalize_reply_options(five, "multiple") == (five, "multiple")
    long_option = "长" * 500
    assert normalize_reply_options([long_option], "single") == ([long_option], "single")

    # 原始非数组 -> 整组为空，合法模式保留
    for bad in (None, "人工智能", {"a": 1}, 1, ("人工智能",)):
        assert normalize_reply_options(bad, "multiple") == ([], "multiple")

    # 任一元素非字符串或空白项 -> 整组选项归 []，合法模式保留
    for bad_options in (
        ["人工智能", 123],
        ["人工智能", None],
        ["人工智能", ["嵌套"]],
        ["人工智能", "   "],
        ["人工智能", ""],
    ):
        assert normalize_reply_options(bad_options, "multiple") == ([], "multiple")

    # 非法模式（含显式 null）-> 空选项 + single
    for bad_mode in ("multi", "", "SINGLE", None, 1, {}, []):
        assert normalize_reply_options(["看看导师"], bad_mode) == ([], "single")

    # 返回容器与原对象相互独立
    original = [" 人工智能 ", "计算机图形学"]
    normalized, mode = normalize_reply_options(original, "multiple")
    normalized.append("新增")
    assert mode == "multiple"
    assert original == [" 人工智能 ", "计算机图形学"]


def test_normalize_interaction_empty_and_version_rules():
    for empty in (None, {}, [], "x", 1, 1.0, True):
        assert normalize_interaction(empty) == {}

    for unsupported in (0, 2, -1, "1", None, True, 1.0, [1]):
        assert (
            normalize_interaction(
                {
                    "schema_version": unsupported,
                    "suggested_replies": ["人工智能"],
                    "guidance_state": {"phase": "explore", "summary": "不应保留"},
                }
            )
            == {}
        )

    # 缺失 schema_version 的非空对象按版本 1 处理
    result = normalize_interaction(
        {
            "suggested_replies": [" 人工智能 ", "人工智能"],
            "reply_selection_mode": "multiple",
        }
    )
    assert result == {
        "schema_version": 1,
        "suggested_replies": ["人工智能"],
        "reply_selection_mode": "multiple",
        "no_relevant_info": False,
        "guidance_state": None,
    }


def test_normalize_interaction_full_structure_defaults_and_independence():
    raw = {
        "schema_version": 1,
        "suggested_replies": [" 选项一 ", "选项一", "选项二"],
        "reply_selection_mode": "multiple",
        "no_relevant_info": True,
        "guidance_state": {
            "phase": "recommend",
            "summary": "已确认偏好",
            "unknown_inner": "忽略",
        },
        "unknown_outer": "忽略",
    }
    normalized = normalize_interaction(raw)
    assert normalized == {
        "schema_version": 1,
        "suggested_replies": ["选项一", "选项二"],
        "reply_selection_mode": "multiple",
        "no_relevant_info": True,
        "guidance_state": {"phase": "recommend", "summary": "已确认偏好"},
    }
    assert set(normalized) == {
        "schema_version",
        "suggested_replies",
        "reply_selection_mode",
        "no_relevant_info",
        "guidance_state",
    }

    # 修改归一结果不影响原对象
    normalized["suggested_replies"].append("新增")
    normalized["guidance_state"]["summary"] = "被修改"
    assert raw["suggested_replies"] == [" 选项一 ", "选项一", "选项二"]
    assert raw["guidance_state"]["summary"] == "已确认偏好"

    # 只有未知键的非空对象按版本 1 输出默认值
    defaults = normalize_interaction({"only_unknown": True})
    assert defaults == {
        "schema_version": 1,
        "suggested_replies": [],
        "reply_selection_mode": "single",
        "no_relevant_info": False,
        "guidance_state": None,
    }
    # 默认值容器相互独立
    defaults["suggested_replies"].append("泄露")
    assert normalize_interaction({"only_unknown": True})["suggested_replies"] == []

    # 显式 null 模式为非法模式；缺失模式按 single
    assert normalize_interaction(
        {"schema_version": 1, "suggested_replies": ["选项一"], "reply_selection_mode": None}
    )["suggested_replies"] == []
    assert normalize_interaction(
        {"schema_version": 1, "suggested_replies": ["选项一"], "reply_selection_mode": None}
    )["reply_selection_mode"] == "single"
    assert normalize_interaction(
        {"schema_version": 1, "suggested_replies": ["选项一"]}
    )["reply_selection_mode"] == "single"


def test_normalize_interaction_options_and_state_are_independent():
    valid_state = {"phase": "explore", "summary": "状态保留"}

    # 非法选项不影响合法状态与 no_relevant_info
    broken_options = normalize_interaction(
        {
            "schema_version": 1,
            "suggested_replies": ["有效选项", 1],
            "reply_selection_mode": "multiple",
            "no_relevant_info": True,
            "guidance_state": valid_state,
        }
    )
    assert broken_options["suggested_replies"] == []
    assert broken_options["reply_selection_mode"] == "multiple"
    assert broken_options["no_relevant_info"] is True
    assert broken_options["guidance_state"] == valid_state

    # 非法状态不影响合法选项
    broken_state = normalize_interaction(
        {
            "schema_version": 1,
            "suggested_replies": ["有效选项"],
            "reply_selection_mode": "single",
            "no_relevant_info": False,
            "guidance_state": {"phase": "unknown", "summary": "非法"},
        }
    )
    assert broken_state["suggested_replies"] == ["有效选项"]
    assert broken_state["guidance_state"] is None

    # no_relevant_info 非布尔值按 false 归一
    for bad_flag in (1, 0, "true", None, [], {}):
        normalized = normalize_interaction(
            {
                "schema_version": 1,
                "suggested_replies": ["有效选项"],
                "no_relevant_info": bad_flag,
            }
        )
        assert normalized["no_relevant_info"] is False
        assert normalized["suggested_replies"] == ["有效选项"]

    # 合法 phase 与 summary；不限制 summary 长度
    for phase in ("explore", "clarify", "recommend"):
        state = {"phase": phase, "summary": "长" * 2000}
        assert normalize_interaction({"guidance_state": state})["guidance_state"] == state

    # 缺失、null、非对象、缺字段或类型非法的状态 -> null
    for bad_state in (
        None,
        "explore",
        123,
        [],
        {},
        {"phase": "explore"},
        {"summary": "缺少 phase"},
        {"phase": "other", "summary": "未知阶段"},
        {"phase": "explore", "summary": 123},
        {"phase": None, "summary": ""},
    ):
        assert normalize_interaction({"guidance_state": bad_state})["guidance_state"] is None


# --------------------------------------------------------------------------- 公共样例


def test_public_examples_validation_and_reply_cases():
    cases = _load_cases()
    assert REQUIRED_SAMPLES <= set(cases)

    for name, case in cases.items():
        inp, expected = case["input"], case["expected"]
        if "options" in inp:
            if "mode" in inp:
                got = normalize_reply_options(inp["options"], inp["mode"])
            else:
                got = normalize_reply_options(inp["options"])
            assert got == (expected["options"], expected["mode"]), name
        elif "messages" not in inp:
            assert isinstance(expected["reply"], str) and expected["reply"].strip(), name
            assert expected["references"] == [], name
            assert expected["no_relevant_info"] is False, name
            assert expected["suggested_replies"], name
            options, mode = normalize_reply_options(
                expected["suggested_replies"], expected["reply_selection_mode"]
            )
            assert options == expected["suggested_replies"], name
            assert mode == expected["reply_selection_mode"], name
            for field in (
                "reply",
                "references",
                "no_relevant_info",
                "suggested_replies",
                "reply_selection_mode",
            ):
                assert inp[field] == expected[field], (name, field)

    assert len(cases["single_valid_option"]["expected"]["options"]) == 1
    assert len(cases["five_valid_options"]["expected"]["options"]) == 5


def test_public_examples_history_cases(client, auth_env, db_ops):
    uid = login_as(client, "p412-samples")
    cases = _load_cases()
    history_cases = [case for case in cases.values() if "messages" in case["input"]]
    assert {
        "old_history",
        "ordinary_no_result",
        "state_reset",
        "pending_history",
        "answered_history",
    } <= {case["name"] for case in history_cases}

    for case in history_cases:
        sid = _call(client, _create_session, uid)
        for message in case["input"]["messages"]:
            interaction = (
                message["interaction"] if "interaction" in message else SENTINEL
            )
            _call(
                client,
                _append_message,
                sid,
                message["role"],
                message["content"],
                uid,
                citations=message.get("citations"),
                interaction=interaction,
            )

        _info, history, total = _call(client, _history, sid, uid)
        expected_messages = case["expected"]["messages"]
        assert total == len(expected_messages), case["name"]
        assert len(history) == len(expected_messages), case["name"]
        last_index = len(history) - 1
        for index, (got, expected) in enumerate(zip(history, expected_messages)):
            assert got.role == expected["role"], case["name"]
            assert got.content == expected["content"], case["name"]
            assert got.citations == expected["citations"], case["name"]
            assert got.suggested_replies == expected["suggested_replies"], case["name"]
            assert (
                got.reply_selection_mode == expected["reply_selection_mode"]
            ), case["name"]
            assert got.no_relevant_info is expected["no_relevant_info"], case["name"]
            options_enabled = (
                got.role == "assistant"
                and bool(got.suggested_replies)
                and index == last_index
            )
            assert options_enabled is expected["options_enabled"], case["name"]

        state = _call(client, _state, sid, uid)
        assert state == case["expected"]["guidance_state"], case["name"]
        db_ops.cleanup(client, sid)


# --------------------------------------------------------------------------- DB 读写


async def _create_session(user_id: Any, expires_in_seconds: int = 7 * DAY) -> UUID:
    sid = uuid4()
    ttl = f"interval '{expires_in_seconds} seconds'"
    async with session_scope() as session:
        await session.execute(
            ChatSession.__table__.insert().values(
                session_id=sid,
                user_id=UUID(str(user_id)),
                expires_at=func.now() + text(ttl),
            )
        )
    return sid


async def _create_anonymous_session(expires_in_seconds: int = 7 * DAY) -> UUID:
    sid = uuid4()
    ttl = f"interval '{expires_in_seconds} seconds'"
    async with session_scope() as session:
        await session.execute(
            ChatSession.__table__.insert().values(
                session_id=sid,
                user_id=None,
                expires_at=func.now() + text(ttl),
            )
        )
    return sid


async def _append_message(
    session_id: UUID,
    role: str,
    content: str,
    user_id: Any,
    citations: Optional[List[dict]] = None,
    interaction: Any = SENTINEL,
) -> int:
    async with session_scope() as session:
        if interaction is SENTINEL:
            return await conversation.append_message(
                session, session_id, role, content, user_id, citations=citations
            )
        return await conversation.append_message(
            session,
            session_id,
            role,
            content,
            user_id,
            citations=citations,
            interaction=interaction,
        )


async def _insert_raw_message(
    session_id: UUID,
    role: str,
    content: str,
    interaction: Any,
    citations: Optional[List[dict]] = None,
) -> int:
    async with session_scope() as session:
        row = Message(
            session_id=session_id,
            role=role,
            content=content,
            citations=list(citations or []),
            interaction=interaction,
        )
        session.add(row)
        await session.flush()
        return int(row.id)


async def _history(
    session_id: UUID,
    user_id: Any,
    page: int = 1,
    page_size: int = 100,
) -> Tuple[conversation.SessionInfo, List[conversation.HistoryMessage], int]:
    async with session_scope() as session:
        return await conversation.get_session_messages(
            session, session_id, user_id, page=page, page_size=page_size
        )


async def _state(session_id: UUID, user_id: Any) -> Optional[dict]:
    async with session_scope() as session:
        return await conversation.load_guidance_state(session, session_id, user_id)


async def _read_with_commit_guard(
    session_id: UUID, user_id: Any
) -> Tuple[Optional[dict], int, int]:
    """在禁止 commit 的会话中调用两个只读服务，验证读取不提交。"""
    factory = get_session_factory()
    async with factory() as session:
        async def _forbidden_commit() -> None:
            raise AssertionError("读取服务不得提交事务")

        original_commit = session.commit
        session.commit = _forbidden_commit  # type: ignore[method-assign]
        try:
            state = await conversation.load_guidance_state(session, session_id, user_id)
            _info, messages, total = await conversation.get_session_messages(
                session, session_id, user_id
            )
            return state, len(messages), total
        finally:
            session.commit = original_commit  # type: ignore[method-assign]


async def _stored_interactions(session_id: UUID) -> List[Any]:
    async with session_scope() as session:
        rows = (
            await session.execute(
                select(Message.interaction)
                .where(Message.session_id == session_id)
                .order_by(Message.id)
            )
        ).scalars().all()
        return list(rows)


async def _message_contents(session_id: UUID) -> List[str]:
    async with session_scope() as session:
        rows = (
            await session.execute(
                select(Message.content)
                .where(Message.session_id == session_id)
                .order_by(Message.id)
            )
        ).scalars().all()
        return list(rows)


async def _session_times(session_id: UUID) -> Tuple[Any, Any]:
    async with session_scope() as session:
        row = (
            await session.execute(
                select(ChatSession.last_active_at, ChatSession.expires_at).where(
                    ChatSession.session_id == session_id
                )
            )
        ).first()
        return row[0], row[1]


async def _append_then_rollback(
    session_id: UUID, user_id: Any, interaction: dict
) -> Tuple[int, int]:
    factory = get_session_factory()
    async with factory() as session:
        new_id = await conversation.append_message(
            session,
            session_id,
            "assistant",
            "回滚正文",
            user_id,
            citations=[{"mentor_id": 99}],
            interaction=interaction,
        )
        assert isinstance(new_id, int) and new_id > 0
        row = (
            await session.execute(select(Message).where(Message.id == new_id))
        ).scalar_one()
        assert row.content == "回滚正文"
        assert row.interaction == interaction
        await session.rollback()

    async with session_scope() as check:
        count = int(
            (
                await check.execute(
                    select(func.count())
                    .select_from(Message)
                    .where(Message.session_id == session_id)
                )
            ).scalar_one()
        )
        return new_id, count


def test_append_message_storage_and_defaults(client, auth_env, db_ops):
    uid = login_as(client, "p412-store")
    sid = _call(client, _create_session, uid)
    raw_valid = {
        "schema_version": 1,
        "suggested_replies": [" 选项一 ", "选项一", "选项二"],
        "reply_selection_mode": "multiple",
        "no_relevant_info": True,
        "guidance_state": {"phase": "clarify", "summary": "已记录"},
        "unknown_key": "忽略",
    }
    full = {
        "schema_version": 1,
        "suggested_replies": ["选项一", "选项二"],
        "reply_selection_mode": "multiple",
        "no_relevant_info": True,
        "guidance_state": {"phase": "clarify", "summary": "已记录"},
    }

    user_message_id = _call(
        client, _append_message, sid, "user", "问题", uid, interaction=raw_valid
    )
    assistant_valid_id = _call(
        client,
        _append_message,
        sid,
        "assistant",
        "回答",
        uid,
        citations=[{"mentor_id": 12}],
        interaction=raw_valid,
    )
    omitted_id = _call(client, _append_message, sid, "assistant", "旧调用回答", uid)
    none_id = _call(
        client, _append_message, sid, "assistant", "空附加", uid, interaction=None
    )
    empty_id = _call(
        client, _append_message, sid, "assistant", "空对象", uid, interaction={}
    )
    unsupported_id = _call(
        client,
        _append_message,
        sid,
        "assistant",
        "不支持版本",
        uid,
        interaction={
            "schema_version": 2,
            "suggested_replies": ["不应保存"],
            "guidance_state": {"phase": "explore", "summary": "不应保存"},
        },
    )
    assert all(
        isinstance(message_id, int) and message_id > 0
        for message_id in (
            user_message_id,
            assistant_valid_id,
            omitted_id,
            none_id,
            empty_id,
            unsupported_id,
        )
    )

    stored = _call(client, _stored_interactions, sid)
    assert stored[0] == {}  # user 消息恒存 {}
    assert stored[1] == full
    assert stored[2:] == [{}, {}, {}, {}]

    _info, history, total = _call(client, _history, sid, uid)
    assert total == 6
    assert history[1].citations == [{"mentor_id": 12}]
    for message in history[2:]:
        assert message.suggested_replies == []
        assert message.reply_selection_mode == "single"
        assert message.no_relevant_info is False
    db_ops.cleanup(client, sid)


def test_append_message_flush_and_rollback_discards_all_fields(
    client, auth_env, db_ops
):
    uid = login_as(client, "p412-rollback")
    sid = _call(client, _create_session, uid)
    interaction = _valid_interaction({"phase": "explore", "summary": "回滚摘要"})

    new_id, remaining = _call(client, _append_then_rollback, sid, uid, interaction)
    assert new_id > 0
    assert remaining == 0
    assert _call(client, _message_contents, sid) == []
    assert _call(client, _stored_interactions, sid) == []
    db_ops.cleanup(client, sid)


def test_get_session_messages_fills_fields_and_keeps_shape(
    client, auth_env, db_ops
):
    uid = login_as(client, "p412-history")
    sid = _call(client, _create_session, uid)
    interaction = {
        "schema_version": 1,
        "suggested_replies": [" 调整条件 ", "看看其他候选"],
        "reply_selection_mode": "multiple",
        "no_relevant_info": True,
        "guidance_state": {"phase": "recommend", "summary": "推荐中"},
    }
    citations = [
        {
            "mentor_id": 12,
            "mentor_name": "秦朗",
            "field": "research_directions",
            "snippet": "研究方向：计算机体系结构与工程",
            "url": "/mentors/12",
            "reason": "方向一致",
        }
    ]
    ids = [
        _call(client, _append_message, sid, "user", "问题一", uid),
        _call(
            client,
            _append_message,
            sid,
            "assistant",
            "无结果回答",
            uid,
            citations=citations,
            interaction=interaction,
        ),
        _call(client, _append_message, sid, "user", "问题二", uid),
        _call(
            client,
            _append_message,
            sid,
            "assistant",
            "普通回答",
            uid,
            interaction={"schema_version": 1, "suggested_replies": []},
        ),
    ]

    info1, page1, total1 = _call(client, _history, sid, uid, page=1, page_size=2)
    info2, page2, total2 = _call(client, _history, sid, uid, page=2, page_size=2)
    assert isinstance(info1, conversation.SessionInfo)
    assert isinstance(info2, conversation.SessionInfo)
    assert total1 == total2 == 4
    assert [message.id for message in page1] == ids[:2]
    assert [message.id for message in page2] == ids[2:]
    assert [message.content for message in page1 + page2] == [
        "问题一",
        "无结果回答",
        "问题二",
        "普通回答",
    ]

    no_result = page1[1]
    assert isinstance(no_result, conversation.HistoryMessage)
    assert no_result.citations == citations
    assert no_result.suggested_replies == ["调整条件", "看看其他候选"]
    assert no_result.reply_selection_mode == "multiple"
    assert no_result.no_relevant_info is True
    assert page1[0].suggested_replies == []
    assert page1[0].reply_selection_mode == "single"
    assert page1[0].no_relevant_info is False
    db_ops.cleanup(client, sid)


# --------------------------------------------------------------------------- 引导状态读取


def test_load_guidance_state_latest_assistant_and_no_backtracking(
    client, auth_env, db_ops
):
    uid = login_as(client, "p412-state")
    sid = _call(client, _create_session, uid)
    state = {"phase": "explore", "summary": "探索中"}

    # 没有 assistant -> None；仅 user -> None
    _call(client, _append_message, sid, "user", "你好", uid)
    assert _call(client, _state, sid, uid) is None

    # 合法引导 assistant
    _call(
        client,
        _append_message,
        sid,
        "assistant",
        "引导问题",
        uid,
        interaction=_valid_interaction(state),
    )
    assert _call(client, _state, sid, uid) == state

    # 之后只有 user（尚未回答）时仍读取最新 assistant 的状态
    _call(client, _append_message, sid, "user", "回答", uid)
    assert _call(client, _state, sid, uid) == state

    # 普通 assistant 的 guidance_state 为 null -> None（不回溯旧引导）
    _call(
        client,
        _append_message,
        sid,
        "assistant",
        "普通回答",
        uid,
        interaction=_valid_interaction(None),
    )
    assert _call(client, _state, sid, uid) is None

    # 最新 assistant 为旧式空对象（省略 interaction）-> None，不回溯更早引导
    legacy = _call(client, _create_session, uid)
    _call(
        client,
        _append_message,
        legacy,
        "assistant",
        "旧引导",
        uid,
        interaction=_valid_interaction({"phase": "explore", "summary": "旧引导"}),
    )
    _call(client, _append_message, legacy, "assistant", "旧式空对象", uid)
    assert _call(client, _state, legacy, uid) is None

    # 最新 assistant 损坏状态 -> None，不回溯
    damaged = _call(client, _create_session, uid)
    _call(
        client,
        _append_message,
        damaged,
        "assistant",
        "旧引导",
        uid,
        interaction=_valid_interaction({"phase": "explore", "summary": "旧引导"}),
    )
    _call(
        client,
        _insert_raw_message,
        damaged,
        "assistant",
        "损坏状态",
        {
            "schema_version": 1,
            "suggested_replies": ["有效选项"],
            "reply_selection_mode": "multiple",
            "no_relevant_info": True,
            "guidance_state": {"phase": "invalid", "summary": "非法"},
        },
    )
    assert _call(client, _state, damaged, uid) is None

    # 最新 assistant 版本不支持 -> None，不回溯
    future = _call(client, _create_session, uid)
    _call(
        client,
        _append_message,
        future,
        "assistant",
        "旧引导",
        uid,
        interaction=_valid_interaction({"phase": "explore", "summary": "旧引导"}),
    )
    _call(
        client,
        _insert_raw_message,
        future,
        "assistant",
        "未来版本",
        {
            "schema_version": 2,
            "suggested_replies": ["选项"],
            "reply_selection_mode": "single",
            "no_relevant_info": False,
            "guidance_state": {"phase": "explore", "summary": "未来状态"},
        },
    )
    assert _call(client, _state, future, uid) is None

    # 非法选项不影响合法状态；读取时同规则归一
    mixed = _call(client, _create_session, uid)
    _call(
        client,
        _insert_raw_message,
        mixed,
        "assistant",
        "非法选项",
        {
            "schema_version": 1,
            "suggested_replies": "不是数组",
            "reply_selection_mode": "multiple",
            "no_relevant_info": "true",
            "guidance_state": {"phase": "clarify", "summary": "状态保留"},
        },
    )
    assert _call(client, _state, mixed, uid) == {
        "phase": "clarify",
        "summary": "状态保留",
    }
    _info, messages, _total = _call(client, _history, mixed, uid)
    assert messages[0].suggested_replies == []
    assert messages[0].reply_selection_mode == "multiple"
    assert messages[0].no_relevant_info is False

    db_ops.cleanup(client, sid, legacy, damaged, future, mixed)


def test_load_guidance_state_returns_independent_copy(client, auth_env, db_ops):
    uid = login_as(client, "p412-copy")
    sid = _call(client, _create_session, uid)
    state = {"phase": "explore", "summary": "原始摘要"}
    _call(
        client,
        _append_message,
        sid,
        "assistant",
        "引导",
        uid,
        interaction=_valid_interaction(state),
    )

    first = _call(client, _state, sid, uid)
    assert first == state
    first["summary"] = "被修改"
    first["phase"] = "recommend"

    second = _call(client, _state, sid, uid)
    assert second == state
    assert second is not first
    db_ops.cleanup(client, sid)


def test_load_guidance_state_auth_expiry_and_readonly(client, auth_env, db_ops):
    owner_email = f"p412-owner-{uuid4().hex[:10]}@stu.pku.edu.cn"
    login_user(client, owner_email)
    owner_uid = me_id(client)
    sid = _call(client, _create_session, owner_uid)
    state = {"phase": "explore", "summary": "只读状态"}
    _call(
        client,
        _append_message,
        sid,
        "assistant",
        "引导",
        owner_uid,
        interaction=_valid_interaction(state),
    )
    before = _call(client, _session_times, sid)

    # 读取不续期、不修改、不提交（commit 守卫 + 时间对比）
    read_state, read_count, read_total = _call(
        client, _read_with_commit_guard, sid, owner_uid
    )
    assert read_state == state
    assert (read_count, read_total) == (1, 1)
    after = _call(client, _session_times, sid)
    assert after == before

    # 越权（他人）→ SessionForbidden（路由 403）
    login_as(client, "p412-intruder")
    with pytest.raises(conversation.SessionForbidden):
        _call(client, _state, sid, me_id(client))

    # 历史匿名会话 → SessionForbidden
    anonymous = _call(client, _create_anonymous_session)
    with pytest.raises(conversation.SessionForbidden):
        _call(client, _state, anonymous, owner_uid)

    # 本人过期 / 不存在 / 非法 ID → SessionExpired（路由 410）
    login_user(client, owner_email)
    expired = _call(client, _create_session, owner_uid, -60)
    with pytest.raises(conversation.SessionExpired):
        _call(client, _state, expired, owner_uid)
    for bad in (uuid4(), "not-a-uuid"):
        with pytest.raises(conversation.SessionExpired):
            _call(client, _state, bad, owner_uid)

    # 他人已过期会话仍先判归属 → SessionForbidden
    again_other_uid = login_as(client, "p412-intruder-expired")
    expired_owned = _call(client, _create_session, again_other_uid, -60)
    login_user(client, owner_email)
    with pytest.raises(conversation.SessionForbidden):
        _call(client, _state, expired_owned, owner_uid)

    db_ops.cleanup(client, sid, anonymous, expired, expired_owned)


def test_latest_guidance_summary_survives_context_truncation(client, auth_env, db_ops):
    uid = login_as(client, "p412-truncate")
    sid = _call(client, _create_session, uid)
    latest_state = {"phase": "recommend", "summary": "摘要" + "内容" * 600}

    for index in range(12):
        _call(
            client,
            _append_message,
            sid,
            "user",
            f"第{index}轮问题" + "问" * 1000,
            uid,
        )
        state = (
            latest_state
            if index == 11
            else {"phase": "explore", "summary": f"旧摘要 {index}"}
        )
        _call(
            client,
            _append_message,
            sid,
            "assistant",
            f"第{index}轮回答" + "答" * 1000,
            uid,
            interaction=_valid_interaction(state),
        )

    async def _context_and_state():
        async with session_scope() as session:
            context = conversation.truncate_context(
                await conversation.load_context(session, sid, uid),
                max_turns=1,
                max_tokens=100,
            )
            state = await conversation.load_guidance_state(session, sid, uid)
            return context, state

    context, state = _call(client, _context_and_state)
    assert len(context) == 2  # 只保留最新一轮
    assert state == latest_state
    assert latest_state["summary"] not in context[-1].content
    db_ops.cleanup(client, sid)
