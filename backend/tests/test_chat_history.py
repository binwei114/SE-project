"""P4-10 会话历史读取接口测试（`api.md` §3.1）。

覆盖验收点：

- 列表：本人有效会话、最近活动倒序 + `session_id` 稳定兜底、分页、字段完整；
- 详情：消息按 `id` 升序、完整 `content` / `citations`、长会话翻页取全量；
- 隔离：双账号交叉 403、旧匿名会话 403、不存在/非法 ID 410、本人过期 410；
- TTL：边界判定；列表与详情只读，不续期；
- 续聊：历史读取后仍可用既有 `POST /api/chat` 继续原会话。

测试数据直接落库（会话时间可控），续聊用例才走真实接口。
"""

from __future__ import annotations

import functools
import uuid
from typing import Any, Dict, List, Sequence, Tuple
from uuid import UUID, uuid4

import pytest
from sqlalchemy import func, select, text, update

from app.db.models import ChatSession, Message
from app.db.session import session_scope
from conftest import ORIGIN_HEADERS, auth_env, login_user  # noqa: F401

pytestmark = pytest.mark.usefixtures("db_ready")

DAY = 24 * 3600


def _call(client, fn, *args, **kwargs):
    """在 TestClient 的事件循环内调用协程（支持关键字参数）。"""
    return client.portal.call(functools.partial(fn, *args, **kwargs))


def me_id(client) -> str:
    return client.get("/api/auth/me").json()["data"]["user"]["id"]


def login_as(client, prefix: str) -> str:
    login_user(client, f"{prefix}-{uuid4().hex[:10]}@stu.pku.edu.cn")
    return me_id(client)


def get_list(client, **params):
    return client.get("/api/chat/sessions", params=params)


def get_detail(client, session_id, **params):
    return client.get(f"/api/chat/sessions/{session_id}", params=params)


# --------------------------------------------------------------------------- DB 造数


async def _create_session(
    user_id: Any, *, last_active_seconds_ago: int = 0, expires_in_seconds: int = 7 * DAY
) -> UUID:
    """直接插入会话；时间由参数控制（负数表示过去）。"""
    sid = uuid4()
    ago = f"interval '{last_active_seconds_ago} seconds'"
    ttl = f"interval '{expires_in_seconds} seconds'"
    async with session_scope() as session:
        await session.execute(
            ChatSession.__table__.insert().values(
                session_id=sid,
                user_id=UUID(str(user_id)),
                created_at=func.now() - text(ago),
                last_active_at=func.now() - text(ago),
                expires_at=func.now() + text(ttl),
            )
        )
    return sid


async def _create_anonymous_session(*, expires_in_seconds: int = 7 * DAY) -> UUID:
    """历史匿名会话：`user_id IS NULL`，不可认领（契约 A.4.2）。"""
    sid = uuid4()
    async with session_scope() as session:
        await session.execute(
            ChatSession.__table__.insert().values(
                session_id=sid,
                user_id=None,
                created_at=func.now(),
                last_active_at=func.now(),
                expires_at=func.now() + text(f"interval '{expires_in_seconds} seconds'"),
            )
        )
    return sid


async def _insert_messages(
    session_id: UUID, messages: Sequence[Tuple[str, str, List[Dict[str, Any]]]]
) -> List[int]:
    ids: List[int] = []
    async with session_scope() as session:
        for role, content, citations in messages:
            row = Message(
                session_id=session_id, role=role, content=content, citations=list(citations)
            )
            session.add(row)
            await session.flush()
            ids.append(int(row.id))
    return ids


async def _set_last_active(session_ids: Sequence[UUID], seconds_ago: int) -> None:
    """把多条会话的 `last_active_at` 设为同一值，用于验证稳定排序兜底。"""
    async with session_scope() as session:
        await session.execute(
            update(ChatSession)
            .where(ChatSession.session_id.in_(list(session_ids)))
            .values(last_active_at=func.now() - text(f"interval '{seconds_ago} seconds'"))
        )


async def _session_state(session_id: UUID) -> Dict[str, Any]:
    async with session_scope() as session:
        row = (
            await session.execute(
                select(
                    ChatSession.created_at,
                    ChatSession.last_active_at,
                    ChatSession.expires_at,
                ).where(ChatSession.session_id == session_id)
            )
        ).first()
        return {"created_at": row[0], "last_active_at": row[1], "expires_at": row[2]}


# --------------------------------------------------------------------------- 鉴权


def test_history_requires_login(client, auth_env):
    """未登录：列表与详情均 401（信封结构）。"""
    for response in (
        get_list(client),
        get_detail(client, uuid4()),
    ):
        assert response.status_code == 401
        body = response.json()
        assert body["code"] == 401
        assert body["message"] == "登录已失效，请重新登录"
        assert body["data"] == {}


# --------------------------------------------------------------------------- 列表


def test_list_orders_by_recent_activity_then_session_id(client, auth_env, db_ops):
    """最近活动倒序；`last_active_at` 相同时按 `session_id` 倒序，排序稳定。"""
    uid = login_as(client, "p410-order")
    oldest = _call(client, _create_session, uid, last_active_seconds_ago=7200)
    newest = _call(client, _create_session, uid, last_active_seconds_ago=60)
    tie_a = _call(client, _create_session, uid, last_active_seconds_ago=0)
    tie_b = _call(client, _create_session, uid, last_active_seconds_ago=0)
    _call(client, _set_last_active, [tie_a, tie_b], 3600)

    body = get_list(client, page_size=100).json()
    assert body["code"] == 0 and body["data"]["total"] == 4
    ids = [item["session_id"] for item in body["data"]["items"]]
    first_tie, second_tie = sorted([str(tie_a), str(tie_b)], reverse=True)
    assert ids == [str(newest), first_tie, second_tie, str(oldest)]

    db_ops.cleanup(client, oldest, newest, tie_a, tie_b)


def test_list_pagination_and_item_fields(client, auth_env, db_ops):
    """分页不重不漏；列表项字段含条数与最后一条消息预览（≤100 字）。"""
    uid = login_as(client, "p410-page")
    first = _call(client, _create_session, uid, last_active_seconds_ago=10)
    second = _call(client, _create_session, uid, last_active_seconds_ago=20)
    third = _call(client, _create_session, uid, last_active_seconds_ago=30)
    _call(
        client,
        _insert_messages,
        first,
        [("user", "第一个问题", []), ("assistant", "长" * 150, [])],
    )
    _call(client, _insert_messages, second, [("user", "第二个问题", [])])

    page1 = get_list(client, page=1, page_size=2).json()["data"]
    page2 = get_list(client, page=2, page_size=2).json()["data"]

    assert (page1["total"], page2["total"]) == (3, 3)
    assert (page1["page"], page1["page_size"]) == (1, 2)
    ids = [item["session_id"] for item in page1["items"] + page2["items"]]
    assert ids == [str(first), str(second), str(third)]  # 不重不漏

    item = page1["items"][0]
    assert set(item) == {
        "session_id",
        "created_at",
        "last_active_at",
        "expires_at",
        "message_count",
        "title",
        "last_message",
    }
    assert item["message_count"] == 2
    assert item["title"] == "第一个问题"
    assert item["last_message"] == "长" * 100  # 截断至 100 字
    assert page1["items"][1]["message_count"] == 1
    assert page1["items"][1]["title"] == "第二个问题"
    assert page1["items"][1]["last_message"] == "第二个问题"
    assert item["created_at"].endswith("Z") and item["expires_at"].endswith("Z")

    db_ops.cleanup(client, first, second, third)


def test_list_excludes_expired_and_other_users_sessions(client, auth_env, db_ops):
    """本人过期会话与他人会话都不出现在列表里。"""
    email = f"p410-scope-a-{uuid4().hex[:10]}@stu.pku.edu.cn"
    login_user(client, email)
    uid = me_id(client)
    mine = _call(client, _create_session, uid)
    expired = _call(client, _create_session, uid, expires_in_seconds=-60)

    other_uid = login_as(client, "p410-scope-b")
    other = _call(client, _create_session, other_uid)
    login_user(client, email)  # 切回原账号：只应看到自己的有效会话

    body = get_list(client).json()["data"]
    assert body["total"] == 1
    assert [item["session_id"] for item in body["items"]] == [str(mine)]

    db_ops.cleanup(client, mine, expired, other)


# --------------------------------------------------------------------------- 列表标题


def test_list_title_uses_first_valid_user_message(client, auth_env, db_ops):
    """标题取首条有效用户消息：纯空白/标点/emoji 跳过，连续空白归一化。"""
    uid = login_as(client, "p131-title-first")
    first = _call(client, _create_session, uid, last_active_seconds_ago=10)
    second = _call(client, _create_session, uid, last_active_seconds_ago=20)
    _call(
        client,
        _insert_messages,
        first,
        [
            ("user", "   \n\t  ", []),
            ("user", "？？？", []),
            ("user", "👋👋", []),
            ("assistant", "请再具体一些", []),
            ("user", " 我想做\n\n体系结构\t方向  ", []),
            ("assistant", "好的", []),
        ],
    )
    _call(client, _insert_messages, second, [("user", "你好 👋", [])])

    items = {
        item["session_id"]: item for item in get_list(client).json()["data"]["items"]
    }
    assert items[str(first)]["title"] == "我想做 体系结构 方向"
    assert items[str(second)]["title"] == "你好 👋"

    db_ops.cleanup(client, first, second)


def test_list_title_empty_without_valid_user_message(client, auth_env, db_ops):
    """没有有效用户消息（纯标点/纯 emoji/无消息）→ 空字符串。"""
    uid = login_as(client, "p131-title-empty")
    punctuation = _call(client, _create_session, uid, last_active_seconds_ago=10)
    no_messages = _call(client, _create_session, uid, last_active_seconds_ago=20)
    _call(
        client,
        _insert_messages,
        punctuation,
        [("user", "！？。", []), ("assistant", "？", []), ("user", "🎉🎉🎉", [])],
    )

    data = get_list(client).json()["data"]
    items = {item["session_id"]: item for item in data["items"]}
    assert data["total"] == 2
    assert items[str(punctuation)]["title"] == ""
    assert items[str(no_messages)]["title"] == ""

    db_ops.cleanup(client, punctuation, no_messages)


def test_list_title_truncates_by_code_point(client, auth_env, db_ops):
    """码点截断：恰好 30 不加省略号，超出追加 `…`；中文/emoji 不产生非法字符。"""
    uid = login_as(client, "p131-title-cut")
    exact = _call(client, _create_session, uid, last_active_seconds_ago=10)
    longer = _call(client, _create_session, uid, last_active_seconds_ago=20)
    emoji_plain = _call(client, _create_session, uid, last_active_seconds_ago=30)
    emoji_zwj = _call(client, _create_session, uid, last_active_seconds_ago=40)
    _call(client, _insert_messages, exact, [("user", "中" * 30, [])])
    _call(client, _insert_messages, longer, [("user", "中" * 31, [])])
    # 纯 emoji 属无效首问，这里带一个有效字符以触发截断
    _call(client, _insert_messages, emoji_plain, [("user", "中" + "👍" * 35, [])])
    # ZWJ 序列（👩‍💻 为 3 个码点）：可能被按码点截断，但不崩溃、不产生非法字符
    _call(client, _insert_messages, emoji_zwj, [("user", "中" + "👩‍💻" * 20, [])])

    response = get_list(client, page_size=100)
    assert response.status_code == 200
    items = {item["session_id"]: item for item in response.json()["data"]["items"]}
    assert items[str(exact)]["title"] == "中" * 30
    assert items[str(longer)]["title"] == "中" * 30 + "…"
    assert items[str(emoji_plain)]["title"] == ("中" + "👍" * 35)[:30] + "…"
    zwj_title = items[str(emoji_zwj)]["title"]
    assert zwj_title.endswith("…") and len(zwj_title) == 31
    assert zwj_title == "中" + "👩‍💻" * 9 + "👩\u200d" + "…"

    db_ops.cleanup(client, exact, longer, emoji_plain, emoji_zwj)


def test_list_titles_are_fetched_in_batch(client, auth_env, db_ops):
    """标题批量取得：会话数增加不增加 `messages` 查询次数（禁止逐会话查询）。"""
    from sqlalchemy import event

    from app.db.session import get_engine

    uid = login_as(client, "p131-title-batch")
    session_ids = [
        _call(client, _create_session, uid, last_active_seconds_ago=index + 1)
        for index in range(5)
    ]
    for index, sid in enumerate(session_ids):
        _call(
            client,
            _insert_messages,
            sid,
            [
                ("user", "？？", []),
                ("user", f"有效问题 {index}", []),
                ("assistant", "回答", []),
            ],
        )

    statements: List[str] = []

    def _record(conn, cursor, statement, parameters, context, executemany):
        statements.append(statement)

    engine = get_engine().sync_engine
    event.listen(engine, "before_cursor_execute", _record)
    try:
        data = get_list(client, page_size=100).json()["data"]
    finally:
        event.remove(engine, "before_cursor_execute", _record)

    assert data["total"] == 5
    assert {item["title"] for item in data["items"]} == {
        f"有效问题 {index}" for index in range(5)
    }
    # 消息条数 / 预览 / 标题各至多一次；逐会话查询会随会话数增长
    message_queries = [sql for sql in statements if "FROM messages" in sql]
    assert len(message_queries) <= 3

    db_ops.cleanup(client, *session_ids)


def test_list_item_keeps_legacy_fields_when_title_added(client, auth_env, db_ops):
    """新增 `title` 不改旧字段：旧客户端忽略 title 即可，预览仍是最后一条消息。"""
    uid = login_as(client, "p131-title-compat")
    sid = _call(client, _create_session, uid)
    _call(
        client,
        _insert_messages,
        sid,
        [
            ("user", "第一个问题", []),
            ("assistant", "第一个回答", []),
            ("user", "第二个问题", []),
            ("assistant", "最后一个回答", []),
        ],
    )

    item = get_list(client).json()["data"]["items"][0]
    assert {
        "session_id",
        "created_at",
        "last_active_at",
        "expires_at",
        "message_count",
        "last_message",
    } <= set(item)
    assert item["message_count"] == 4
    assert item["last_message"] == "最后一个回答"  # 预览语义不变
    assert item["title"] == "第一个问题"  # 标题与预览分离
    assert "citations" not in item

    db_ops.cleanup(client, sid)


def test_list_and_detail_reject_foreign_and_anonymous(client, auth_env, db_ops):
    """双账号交叉 403；旧匿名会话 403（即使已过期也先 403）。"""
    owner_uid = login_as(client, "p410-owner")
    owned = _call(client, _create_session, owner_uid)
    anonymous = _call(client, _create_anonymous_session)
    expired_anonymous = _call(client, _create_anonymous_session, expires_in_seconds=-60)

    login_as(client, "p410-intruder")
    for sid in (owned, anonymous, expired_anonymous):
        response = get_detail(client, sid)
        assert response.status_code == 403
        body = response.json()
        assert body["code"] == 403 and body["message"] == "无权访问该对话"

    db_ops.cleanup(client, owned, anonymous, expired_anonymous)


def test_detail_unknown_invalid_or_expired_returns_410(client, auth_env, db_ops):
    """不存在 / 非法 UUID / 本人已过期 → 410。"""
    uid = login_as(client, "p410-410")
    expired = _call(client, _create_session, uid, expires_in_seconds=-1)

    for sid in (uuid4(), "not-a-uuid", expired):
        response = get_detail(client, sid)
        assert response.status_code == 410
        body = response.json()
        assert body["code"] == 410
        assert body["message"] == "会话已失效，请开启新会话"

    db_ops.cleanup(client, expired)


def test_detail_ttl_boundary(client, auth_env, db_ops):
    """`expires_at` 尚未到达可读；刚过期即 410 且从列表消失。"""
    uid = login_as(client, "p410-ttl")
    alive = _call(client, _create_session, uid, expires_in_seconds=60)
    dead = _call(client, _create_session, uid, expires_in_seconds=-1)

    assert get_detail(client, alive).status_code == 200
    assert get_detail(client, dead).status_code == 410
    listed = [item["session_id"] for item in get_list(client).json()["data"]["items"]]
    assert str(alive) in listed and str(dead) not in listed

    db_ops.cleanup(client, alive, dead)


# --------------------------------------------------------------------------- 详情


def test_detail_returns_messages_in_id_order_with_citations(client, auth_env, db_ops):
    """消息按 `id` 升序返回，`content` 与 `citations` 原样保留。"""
    uid = login_as(client, "p410-detail")
    sid = _call(client, _create_session, uid)
    citation = {
        "mentor_id": 12,
        "mentor_name": "秦朗",
        "field": "research_directions",
        "snippet": "研究方向：计算机体系结构与工程",
        "url": "/mentors/12",
        "reason": "研究方向与提问一致",
    }
    message_ids = _call(
        client,
        _insert_messages,
        sid,
        [
            ("user", "有哪些做体系结构的导师？", []),
            ("assistant", "根据知识库，这里有一位。", [citation]),
            ("user", "他的课题是什么？", []),
            ("assistant", "知识库中暂无相关信息", []),
        ],
    )

    body = get_detail(client, sid).json()
    assert body["code"] == 0
    data = body["data"]
    assert data["session_id"] == str(sid)
    assert data["total"] == 4 and data["page"] == 1
    assert [item["id"] for item in data["items"]] == message_ids
    assert [item["role"] for item in data["items"]] == [
        "user",
        "assistant",
        "user",
        "assistant",
    ]
    assert data["items"][1]["citations"] == [citation]
    assert data["items"][0]["citations"] == []

    db_ops.cleanup(client, sid)


def test_detail_pagination_recovers_full_history(client, auth_env, db_ops):
    """长会话按页翻取可拿回全部消息，顺序不重不漏。"""
    uid = login_as(client, "p410-long")
    sid = _call(client, _create_session, uid)
    contents = [(f"问题 {index}", f"回答 {index}") for index in range(1, 6)]
    messages = [("user", question, []) for question, _ in contents]
    messages += [("assistant", answer, []) for _, answer in contents]
    message_ids = _call(client, _insert_messages, sid, messages)

    seen: List[int] = []
    page = 1
    while True:
        data = get_detail(client, sid, page=page, page_size=4).json()["data"]
        assert data["total"] == len(message_ids)
        seen.extend(item["id"] for item in data["items"])
        if page * 4 >= data["total"]:
            break
        page += 1

    assert seen == message_ids
    # 超出末页返回空页，total 不变
    tail = get_detail(client, sid, page=page + 1, page_size=4).json()["data"]
    assert tail["items"] == [] and tail["total"] == len(message_ids)

    db_ops.cleanup(client, sid)


def test_paging_params_out_of_range_return_400(client, auth_env, db_ops):
    """`page`/`page_size` 越界 → 400 信封（列表与详情一致）。"""
    uid = login_as(client, "p410-param")
    sid = _call(client, _create_session, uid)

    for params in ({"page": 0}, {"page_size": 0}, {"page_size": 101}):
        for response in (get_list(client, **params), get_detail(client, sid, **params)):
            assert response.status_code == 400
            body = response.json()
            assert body["code"] == 400 and body["data"] == {}

    db_ops.cleanup(client, sid)


# --------------------------------------------------------------------------- 只读与续聊


def test_history_reads_do_not_extend_ttl(client, auth_env, db_ops):
    """列表与详情只读：`last_active_at` / `expires_at` 不变。"""
    uid = login_as(client, "p410-readonly")
    sid = _call(client, _create_session, uid, last_active_seconds_ago=3600)
    _call(client, _insert_messages, sid, [("user", "你好", [])])
    before = _call(client, _session_state, sid)

    assert get_list(client).status_code == 200
    assert get_detail(client, sid).status_code == 200

    after = _call(client, _session_state, sid)
    assert after == before

    db_ops.cleanup(client, sid)


def test_read_history_then_continue_chat_via_existing_api(client, auth_env, db_ops):
    """历史读取后，既有 `POST /api/chat` 仍可复用原会话续聊并刷新 TTL。"""
    uid = login_as(client, "p410-resume")
    sid = _call(client, _create_session, uid, last_active_seconds_ago=3600)
    _call(client, _insert_messages, sid, [("user", "旧问题", []), ("assistant", "旧回答", [])])
    before = _call(client, _session_state, sid)

    assert get_detail(client, sid).status_code == 200
    assert _call(client, _session_state, sid) == before  # 读取不续期

    response = client.post(
        "/api/chat", json={"message": "接着问", "session_id": str(sid)}, headers=ORIGIN_HEADERS
    )
    assert response.status_code == 200
    assert response.json()["data"]["session_id"] == str(sid)

    after = _call(client, _session_state, sid)
    assert after["expires_at"] > before["expires_at"]
    assert after["last_active_at"] > before["last_active_at"]

    detail = get_detail(client, sid).json()["data"]
    assert [item["content"] for item in detail["items"]][-2] == "接着问"
    assert detail["total"] == 4

    db_ops.cleanup(client, sid)
