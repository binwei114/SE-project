"""`POST /api/chat/stream` 测试（P4-03：SSE 帧分片、完成、失败、断开、越权、落库顺序）。

分层：

- 协议/纯逻辑单测（无数据库）：SSE 帧编码、跨网络分片重组、Mock 分片、
  LLM 流式解析（只透传 `delta.content`、非 200、首 token 后不重试）；
- 接口集成（需测试库，`db_ready` 不可用时 skip）：开流前错误按 JSON 信封返回、
  正常完成、无候选、首 token 前失败降级、已输出后失败终止、客户端断开、
  生成中下架终止、落库失败、`done` 事件先于其可见（提交点 C 完成后才发送）。
"""

from __future__ import annotations

import asyncio
import json
import uuid
from typing import List, Optional, Tuple
from uuid import uuid4

import httpx
import pytest
from sqlalchemy import select, update

from app.core.config import settings
from app.db.models import Mentor
from app.db.session import session_scope
from app.routers import chat as chat_module
from app.routers.chat import RagRetrieval, Reference, _chunk_text, _sse_event
from app.services import llm as llm_service
from app.services import reranker
from conftest import ORIGIN_HEADERS, auth_env, login_user  # noqa: F401

NO_INFO_REPLY = "知识库中暂无相关信息。可以换个说法描述你的问题，或从下面的建议继续。"


# ---------------------------------------------------------------------------
# 测试工具：SSE 解析（容忍任意字节边界分片）与伪造 LLM 流


def _parse_sse(chunks) -> List[Tuple[Optional[str], dict]]:
    """按 SSE 规范从（可能跨块断裂的）字节流重组事件。

    分片可能落在多字节 UTF-8 字符或 `\\n\\n` 帧分隔符中间，解析器必须按字节
    累积、按空行分帧、按 UTF-8 整体解码——这正是浏览器 EventSource 的行为。
    """
    buffer = b""
    events: List[Tuple[Optional[str], dict]] = []
    for chunk in chunks:
        buffer += chunk if isinstance(chunk, bytes) else chunk.encode("utf-8")
        while b"\n\n" in buffer:
            raw, buffer = buffer.split(b"\n\n", 1)
            event_name: Optional[str] = None
            data_line: Optional[str] = None
            for line in raw.decode("utf-8").split("\n"):
                if line.startswith("event:"):
                    event_name = line[len("event:") :].strip()
                elif line.startswith("data:"):
                    data_line = line[len("data:") :].strip()
            if data_line is not None:
                events.append((event_name, json.loads(data_line)))
    return events


def _post_stream(client, message, session_id=None, **extra):
    payload = {"message": message}
    if session_id is not None:
        payload["session_id"] = session_id
    payload.update(extra)
    return client.post(
        "/api/chat/stream", json=payload, headers=ORIGIN_HEADERS
    )


def _stream_events(response) -> List[Tuple[Optional[str], dict]]:
    assert response.status_code == 200
    return _parse_sse([response.content])


class _FakeStreamResponse:
    def __init__(self, lines, status_code=200):
        self._lines = lines
        self.status_code = status_code

    async def aiter_lines(self):
        for line in self._lines:
            if isinstance(line, Exception):
                raise line
            yield line

    async def aread(self):
        return b"server exploded"


class _FakeStreamCtx:
    def __init__(self, response):
        self._response = response

    async def __aenter__(self):
        return self._response

    async def __aexit__(self, *_exc):
        return False


class _FakeClient:
    """伪造 httpx.AsyncClient.stream()：返回预置 SSE 行或抛错。"""

    def __init__(self, lines, status_code=200):
        self._response = _FakeStreamResponse(lines, status_code)

    def stream(self, method, url, json=None):
        return _FakeStreamCtx(self._response)


def _patch_llm_stream(monkeypatch, lines, status_code=200, retries=0):
    """把 `llm.stream_chat_completion` 指到伪造传输上（无需真实 LLM）。"""
    monkeypatch.setattr(llm_service, "llm_configured", lambda: True)
    monkeypatch.setattr(
        llm_service, "_get_client", lambda: _FakeClient(lines, status_code)
    )
    monkeypatch.setattr(settings, "LLM_MAX_RETRIES", retries)


# ---------------------------------------------------------------------------
# 协议/纯逻辑单测（无数据库依赖）


def test_sse_event_encodes_single_line_frame_with_utf8():
    frame = _sse_event("delta", {"text": "根据知识库，体系结构方向\n有两位导师"})

    assert frame == (
        'event: delta\ndata: {"text":"根据知识库，体系结构方向\\n有两位导师"}\n\n'
    )
    # data 恒为单行：换行被 JSON 转义，事件不会被拆成两帧
    assert frame.count("\n\n") == 1
    for line in frame.strip("\n").split("\n"):
        assert not line.startswith("data:") or "\\n" in line or "\n" not in line


def test_sse_frames_reassemble_across_arbitrary_byte_boundaries():
    transcript = (
        _sse_event("meta", {"session_id": str(uuid4())})
        + _sse_event("delta", {"text": "根据知识库，"})
        + _sse_event("delta", {"text": "体系结构方向。"})
        + _sse_event("done", {"session_id": "x", "references": [], "no_relevant_info": False})
    )
    raw = transcript.encode("utf-8")
    events = _parse_sse([raw])
    expected = [
        ("meta", {"session_id": events[0][1]["session_id"]}),
        ("delta", {"text": "根据知识库，"}),
        ("delta", {"text": "体系结构方向。"}),
        ("done", {"session_id": "x", "references": [], "no_relevant_info": False}),
    ]
    assert events == expected

    # 任意字节位置一刀切两块（含多字节中文中间、\\n\\n 分隔符中间）都要能重组
    for cut in range(1, len(raw)):
        assert _parse_sse([raw[:cut], raw[cut:]]) == events, f"cut={cut}"

    # 三块随机切分同样成立
    assert _parse_sse([raw[:7], raw[7:50], raw[50:]]) == events


def test_chunk_text_splits_mock_reply_and_rejoins():
    text = "针对您的问题「体系结构」，知识库中找到以下相关导师：" + "x" * 61
    chunks = _chunk_text(text, size=40)

    assert len(chunks) >= 3
    assert all(len(c) <= 40 for c in chunks)
    assert "".join(chunks) == text
    assert _chunk_text("") == [""]


def test_llm_stream_only_relays_delta_content(monkeypatch):
    lines = [
        'data: {"choices":[{"delta":{"content":"你好"}}]}',
        ": keep-alive comment",
        "event: ping",
        'data: {"choices":[{"delta":{"reasoning_content":"内部思考"}}]}',
        'data: {"choices":[{"delta":{"content":"，世界"}}]}',
        "data: [DONE]",
    ]
    _patch_llm_stream(monkeypatch, lines)

    async def collect():
        return [
            chunk
            async for chunk in llm_service.stream_chat_completion(
                [{"role": "user", "content": "q"}]
            )
        ]

    # 只透传 delta.content：注释行、无 data 前缀行、reasoning_content 均不外发
    assert asyncio.run(collect()) == ["你好", "，世界"]


def test_llm_stream_server_error_raises(monkeypatch):
    _patch_llm_stream(monkeypatch, [], status_code=500, retries=0)

    async def collect():
        return [c async for c in llm_service.stream_chat_completion(
            [{"role": "user", "content": "q"}]
        )]

    with pytest.raises(llm_service.LLMError):
        asyncio.run(collect())


def test_llm_stream_does_not_retry_after_first_token(monkeypatch):
    lines = [
        'data: {"choices":[{"delta":{"content":"第一段"}}]}',
        httpx.ReadTimeout("connection reset mid-stream"),
    ]
    _patch_llm_stream(monkeypatch, lines, retries=3)

    async def collect():
        got = []
        with pytest.raises(llm_service.LLMError):
            async for chunk in llm_service.stream_chat_completion(
                [{"role": "user", "content": "q"}]
            ):
                got.append(chunk)
        return got

    # 已产出的内容原样交给上层（由其决定终止流），失败不触发重试
    assert asyncio.run(collect()) == ["第一段"]


# ---------------------------------------------------------------------------
# 接口集成（需测试库）


@pytest.fixture()
def user_client(client, auth_env):
    login_user(client, f"stream-{uuid4().hex[:10]}@stu.pku.edu.cn")
    yield client
    client.cookies.clear()


@pytest.fixture()
def mock_stream(monkeypatch):
    """未配置 LLM：强制走 Mock 分片流式，保证用例确定性。"""
    monkeypatch.setattr(llm_service, "llm_configured", lambda: False)


async def _approved_mentor_row() -> Optional[Mentor]:
    async with session_scope() as session:
        return (
            await session.execute(
                select(Mentor).where(Mentor.status == "approved").limit(1)
            )
        ).scalar_one_or_none()


def _approved_mentor(client) -> Mentor:
    row = client.portal.call(_approved_mentor_row)
    if row is None:
        pytest.skip("测试库无 approved 导师，无法构造带引用的流式用例")
    return row


def _fake_retrieval(mentor_row: Mentor) -> RagRetrieval:
    pick = reranker.RerankedPick(
        mentor_id=mentor_row.id,
        reason="研究方向与提问方向一致（测试构造）",
        matched_fields=("description",),
    )
    reference = Reference(
        mentor_id=mentor_row.id,
        mentor_name=mentor_row.name,
        field="description",
        snippet=f"简介：{mentor_row.description}"[:200],
        url=f"/mentors/{mentor_row.id}",
        reason=pick.reason,
    )
    return RagRetrieval(
        search_query="测试检索",
        by_id={
            mentor_row.id: reranker.Candidate(
                mentor_id=mentor_row.id, mentor=mentor_row
            )
        },
        chosen=[pick],
        references=[reference],
        degraded=[],
        candidates=1,
        metrics={"rewrite_ms": 0.0, "retrieve_ms": 0.0, "rerank_ms": 0.0},
    )


def _patch_retrieval(monkeypatch, retrieval: Optional[RagRetrieval]):
    async def fake_retrieve(_session, _search_query):
        return retrieval if retrieval is not None else RagRetrieval(
            search_query="测试检索",
            by_id={},
            chosen=[],
            references=[],
            degraded=[],
            candidates=0,
            metrics={"rewrite_ms": 0.0, "retrieve_ms": 0.0, "rerank_ms": 0.0},
        )

    monkeypatch.setattr(chat_module, "_retrieve", fake_retrieve)


def _patch_llm_generator(monkeypatch, chunks: List[str], fail_after: Optional[int] = None):
    """伪造 LLM 流式输出：先吐 chunks，fail_after 后抛 LLMError。

    同时伪造决策调用（chat_completion）：#132 起决策先于生成执行，
    保证 mentor_search 路径的确定性（不触真实 API）。
    """
    monkeypatch.setattr(llm_service, "llm_configured", lambda: True)

    async def fake_decision(messages, **_kwargs):
        return (
            '{"mode":"mentor_search","intent_summary":"测试检索",'
            '"constraints":[],"search_query":"测试检索"}'
        )

    monkeypatch.setattr(llm_service, "chat_completion", fake_decision)

    async def fake_stream(_messages):
        for index, chunk in enumerate(chunks):
            yield chunk
            if fail_after is not None and index >= fail_after:
                raise llm_service.LLMError("模型连接中断（测试注入）")

    monkeypatch.setattr(llm_service, "stream_chat_completion", fake_stream)


async def _messages_with_citations(session_id) -> List[dict]:
    from app.db.models import Message
    from uuid import UUID as _UUID

    async with session_scope() as session:
        rows = (
            await session.execute(
                select(Message)
                .where(Message.session_id == _UUID(str(session_id)))
                .order_by(Message.id)
            )
        ).scalars()
        return [
            {"role": r.role, "content": r.content, "citations": list(r.citations or [])}
            for r in rows
        ]


def _rows(client, session_id) -> List[dict]:
    return client.portal.call(_messages_with_citations, session_id)


async def _set_mentor_status(mentor_id: int, status: str) -> None:
    async with session_scope() as session:
        await session.execute(
            update(Mentor).where(Mentor.id == mentor_id).values(status=status)
        )


# ---------------------------------------------------------------- 开流前错误


def test_stream_unauthenticated_returns_401_json(client, auth_env):
    response = client.post(
        "/api/chat/stream", json={"message": "你好"}, headers=ORIGIN_HEADERS
    )

    assert response.status_code == 401
    assert response.headers["content-type"].startswith("application/json")
    assert response.json()["code"] == 401


def test_stream_missing_origin_returns_403_json(user_client):
    response = user_client.post("/api/chat/stream", json={"message": "你好"})

    assert response.status_code == 403
    assert response.headers["content-type"].startswith("application/json")
    assert response.json()["code"] == 403


def test_stream_blank_message_returns_400_json(user_client):
    response = _post_stream(user_client, "   ")

    assert response.status_code == 400
    assert response.json()["code"] == 400
    assert response.json()["message"] == "message 不能为空"


def test_stream_unknown_session_returns_410_json(user_client):
    response = _post_stream(user_client, "你好", session_id=str(uuid.uuid4()))

    assert response.status_code == 410
    assert response.headers["content-type"].startswith("application/json")
    assert response.json()["message"] == "会话已失效，请开启新会话"


def test_stream_foreign_session_returns_403_json(user_client, db_ops):
    first = _stream_events(_post_stream(user_client, "第一轮"))
    session_id = first[0][1]["session_id"]

    # 换一个账号：他人会话在开流前被拒（JSON 信封，不产生副作用）
    login_user(user_client, f"stream-{uuid4().hex[:10]}@stu.pku.edu.cn")
    response = _post_stream(user_client, "越权", session_id=session_id)

    assert response.status_code == 403
    assert response.headers["content-type"].startswith("application/json")
    assert response.json()["message"] == "无权访问该对话"
    db_ops.cleanup(user_client, session_id)


# ---------------------------------------------------------------- 正常路径


def test_stream_completes_and_persists_full_reply(user_client, db_ops, mock_stream, monkeypatch):
    mentor = _approved_mentor(user_client)
    _patch_retrieval(monkeypatch, _fake_retrieval(mentor))

    response = _post_stream(user_client, "我想了解这位导师")
    events = _stream_events(response)

    names = [name for name, _ in events]
    assert names[0] == "meta"
    assert names[-1] == "done"
    assert names.count("delta") >= 2  # Mock 分片：正文逐段到达
    assert "error" not in names

    session_id = events[0][1]["session_id"]
    deltas = "".join(data["text"] for name, data in events if name == "delta")
    done = events[-1][1]
    assert done["session_id"] == session_id
    assert done["no_relevant_info"] is False
    assert [ref["mentor_id"] for ref in done["references"]] == [mentor.id]

    rows = _rows(user_client, session_id)
    assert [r["role"] for r in rows] == ["user", "assistant"]
    assert rows[1]["content"] == deltas  # 历史正文 = 拼接后的完整 delta
    assert rows[1]["citations"] == done["references"]
    assert "generate" in done["degraded"]

    db_ops.cleanup(user_client, session_id)


def test_stream_done_arrives_after_assistant_row_visible(user_client, db_ops, mock_stream, monkeypatch):
    """`done` 只在提交点 C 之后发送：读到 done 时历史必须已可读完整正文。"""
    mentor = _approved_mentor(user_client)
    _patch_retrieval(monkeypatch, _fake_retrieval(mentor))

    session_id = None
    assistant_seen = False
    with user_client.stream(
        "POST", "/api/chat/stream", json={"message": "逐段确认"}, headers=ORIGIN_HEADERS
    ) as response:
        assert response.status_code == 200
        assert response.headers["content-type"].startswith("text/event-stream")
        current = None
        for line in response.iter_lines():
            if line.startswith("event: "):
                current = line[len("event: ") :].strip()
            elif line.startswith("data: ") and current == "meta":
                session_id = json.loads(line[len("data: ") :])["session_id"]
            elif line.startswith("data: ") and current == "done":
                rows = _rows(user_client, session_id)
                assistant_seen = any(r["role"] == "assistant" for r in rows)

    assert assistant_seen
    db_ops.cleanup(user_client, session_id)


def test_stream_no_candidates_streams_fixed_reply(user_client, db_ops, mock_stream, monkeypatch):
    _patch_retrieval(monkeypatch, None)

    events = _stream_events(_post_stream(user_client, "冷门问题"))

    names = [name for name, _ in events]
    assert names == ["meta", "delta", "done"]
    deltas = "".join(data["text"] for name, data in events if name == "delta")
    assert deltas == NO_INFO_REPLY
    done = events[-1][1]
    assert done["no_relevant_info"] is True
    assert done["references"] == []
    # #132：无 LLM 时无结果为澄清引导（资料不足说明 + 建议问题，无引用）
    assert done["answer_basis"] == "clarification"
    assert done["suggested_replies"]
    assert "general" in done["degraded"]

    rows = _rows(user_client, done["session_id"])
    assert [r["role"] for r in rows] == ["user", "assistant"]
    assert rows[1]["content"] == NO_INFO_REPLY
    assert rows[1]["citations"] == []
    db_ops.cleanup(user_client, done["session_id"])


# ---------------------------------------------------------------- 失败路径


def test_stream_failure_before_first_token_degrades_to_mock(user_client, db_ops, monkeypatch):
    mentor = _approved_mentor(user_client)
    _patch_retrieval(monkeypatch, _fake_retrieval(mentor))

    async def broken_stream(_messages):
        raise llm_service.LLMError("LLM 未就绪（测试注入）")
        yield  # pragma: no cover - 使其成为异步生成器

    monkeypatch.setattr(llm_service, "llm_configured", lambda: True)

    async def fake_decision(messages, **_kwargs):
        # #132：决策先于生成执行；伪造 mentor_search 保证走导师检索路径
        return (
            '{"mode":"mentor_search","intent_summary":"测试检索",'
            '"constraints":[],"search_query":"测试检索"}'
        )

    monkeypatch.setattr(llm_service, "chat_completion", fake_decision)
    monkeypatch.setattr(llm_service, "stream_chat_completion", broken_stream)

    events = _stream_events(_post_stream(user_client, "介绍一下导师"))

    names = [name for name, _ in events]
    assert "error" not in names
    assert names[-1] == "done"
    done = events[-1][1]
    assert "generate" in done["degraded"]  # 首 token 前失败：沿用冻结降级矩阵
    rows = _rows(user_client, done["session_id"])
    assert [r["role"] for r in rows] == ["user", "assistant"]
    db_ops.cleanup(user_client, done["session_id"])


def test_stream_failure_after_output_terminates_without_assistant(user_client, db_ops, monkeypatch):
    mentor = _approved_mentor(user_client)
    _patch_retrieval(monkeypatch, _fake_retrieval(mentor))
    _patch_llm_generator(monkeypatch, ["第一段完整句子", "第二段"], fail_after=0)

    events = _stream_events(_post_stream(user_client, "介绍一下导师"))

    names = [name for name, _ in events]
    assert "delta" in names
    assert "done" not in names  # 半截不得显示为成功
    error = [data for name, data in events if name == "error"][-1]
    assert error["code"] == "generation_failed"
    assert error["session_id"]

    rows = _rows(user_client, error["session_id"])
    assert [r["role"] for r in rows] == ["user"]  # 未完成正文不写成助手回复
    db_ops.cleanup(user_client, error["session_id"])


def test_stream_client_disconnect_skips_assistant(user_client, db_ops, mock_stream, monkeypatch):
    mentor = _approved_mentor(user_client)
    _patch_retrieval(monkeypatch, _fake_retrieval(mentor))

    calls = {"count": 0}

    async def fake_disconnected(_request):
        calls["count"] += 1
        return calls["count"] > 1  # 第一段 delta 之后视为客户端断开

    monkeypatch.setattr(chat_module, "_client_disconnected", fake_disconnected)

    events = _stream_events(_post_stream(user_client, "介绍一下导师"))

    names = [name for name, _ in events]
    assert names == ["meta", "delta"]  # 断开后不再有后续事件
    assert "done" not in names and "error" not in names

    rows = _rows(user_client, events[0][1]["session_id"])
    assert [r["role"] for r in rows] == ["user"]
    db_ops.cleanup(user_client, events[0][1]["session_id"])


def test_stream_visibility_change_terminates_without_assistant(user_client, db_ops, monkeypatch):
    mentor = _approved_mentor(user_client)
    _patch_retrieval(monkeypatch, _fake_retrieval(mentor))

    async def stream_then_withdraw(_messages):
        yield "生成中的第一段"
        # 模拟生成期间条目被下架
        await _set_mentor_status(mentor.id, "withdrawn")
        yield "生成中的第二段"

    async def fake_decision(messages, **_kwargs):
        # #132：决策先于生成执行；伪造 mentor_search 保证走导师检索路径
        return (
            '{"mode":"mentor_search","intent_summary":"测试检索",'
            '"constraints":[],"search_query":"测试检索"}'
        )

    monkeypatch.setattr(llm_service, "llm_configured", lambda: True)
    monkeypatch.setattr(llm_service, "chat_completion", fake_decision)
    monkeypatch.setattr(llm_service, "stream_chat_completion", stream_then_withdraw)

    try:
        events = _stream_events(_post_stream(user_client, "介绍一下导师"))
    finally:
        user_client.portal.call(_set_mentor_status, mentor.id, "approved")

    names = [name for name, _ in events]
    assert "delta" in names
    assert "done" not in names
    error = [data for name, data in events if name == "error"][-1]
    assert error["code"] == "visibility_changed"

    rows = _rows(user_client, error["session_id"])
    assert [r["role"] for r in rows] == ["user"]
    db_ops.cleanup(user_client, error["session_id"])


def test_stream_storage_failure_terminates_without_assistant(user_client, db_ops, mock_stream, monkeypatch):
    mentor = _approved_mentor(user_client)
    _patch_retrieval(monkeypatch, _fake_retrieval(mentor))

    from app.services import conversation
    from sqlalchemy.exc import OperationalError

    original_append = conversation.append_message

    async def fail_assistant_append(
        session, session_id, role, content, user_id, citations=None, interaction=None
    ):
        if role == "assistant":
            raise OperationalError("INSERT INTO messages", {}, Exception("lost"))
        return await original_append(
            session, session_id, role, content, user_id, citations=citations
        )

    monkeypatch.setattr(conversation, "append_message", fail_assistant_append)

    events = _stream_events(_post_stream(user_client, "介绍一下导师"))

    names = [name for name, _ in events]
    assert "delta" in names
    assert "done" not in names
    error = [data for name, data in events if name == "error"][-1]
    assert error["code"] == "storage_failed"

    rows = _rows(user_client, error["session_id"])
    assert [r["role"] for r in rows] == ["user"]  # 落库失败不假称成功
    db_ops.cleanup(user_client, error["session_id"])


def test_stream_unexpected_failure_emits_internal_error(
    user_client, db_ops, mock_stream, monkeypatch
):
    """未知异常（非已知失败路径）也必须显式终止：`error(internal_error)`，不落库。"""
    mentor = _approved_mentor(user_client)
    _patch_retrieval(monkeypatch, _fake_retrieval(mentor))

    original_check = chat_module._visible_reference_ids
    calls = {"count": 0}

    async def flaky_check(session, references):
        calls["count"] += 1
        if calls["count"] >= 2:  # 第二次调用 = 生成结束后的终检
            raise RuntimeError("意外故障（测试注入）")
        return await original_check(session, references)

    monkeypatch.setattr(chat_module, "_visible_reference_ids", flaky_check)

    events = _stream_events(_post_stream(user_client, "介绍一下导师"))

    names = [name for name, _ in events]
    assert "delta" in names
    assert "done" not in names
    error = [data for name, data in events if name == "error"][-1]
    assert error["code"] == "internal_error"

    rows = _rows(user_client, error["session_id"])
    assert [r["role"] for r in rows] == ["user"]
    db_ops.cleanup(user_client, error["session_id"])


# ---------------------------------------------- 真实检索（不 mock，回归脱管缺陷）


def test_stream_real_retrieval_completes_without_detached_error(
    user_client, db_ops, monkeypatch
):
    """不替换 `_retrieve`：真库真检索 + Mock 生成，走完整的"检索→释放→生成"链路。

    回归点：检索短事务 `rollback` 后 ORM 实例过期脱管，生成层若仍读 ORM 属性
    会抛 `DetachedInstanceError`，整条流以 `error(internal_error)` 结束
    （2026-11-30 真后端联调发现）。本用例保证该链路始终有覆盖。
    """
    mentor = _approved_mentor(user_client)
    monkeypatch.setattr(llm_service, "llm_configured", lambda: False)

    response = _post_stream(user_client, mentor.name)
    events = _stream_events(response)
    names = [name for name, _ in events]

    assert names[0] == "meta"
    assert "error" not in names
    assert names[-1] == "done"

    text = "".join(data.get("text", "") for name, data in events if name == "delta")
    assert text.strip(), "真实检索命中导师后应输出正文"

    done = dict(events)["done"]
    assert done["references"], "真实检索应命中 approved 导师并给出引用"
    assert done["no_relevant_info"] is False

    rows = _rows(user_client, done["session_id"])
    assistant = [row for row in rows if row["role"] == "assistant"]
    assert assistant and assistant[-1]["content"] == text
    db_ops.cleanup(user_client, done["session_id"])
