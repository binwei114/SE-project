"""会话与消息服务：`sessions` / `messages` 的**唯一**读写入口。

约定（见 `docs/spec/phase2/conversation_and_chat_backend_1.md` §3/§5，
以及 `docs/spec/phase3/auth_contract.md` §4.2/A.4.2）：

- 所有方法接收调用方传入的 `AsyncSession`，**不自行开事务、不 commit**——提交点由路由控制；
- 其他模块（含 RAG 各服务）不得直接建/改会话，持久化职责集中在这里；
- 会话不存在、已过期或 `session_id` 非法 → 统一抛 `SessionExpired`，由路由映射为 410；
- 归属校验失败（他人或历史匿名会话）→ 抛 `SessionForbidden`，由路由映射为 403；
  归属检查先于续期、上下文读取与消息追加；被拒绝的请求不产生任何写入。
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from typing import Any, Iterable, List, Optional, Sequence
from uuid import UUID

from sqlalchemy import delete, func, select, text, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.db.models import MESSAGE_ROLES, ChatSession, Message

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class ContextMessage:
    """截断后的上下文（不绑定 ORM 对象，便于纯函数单测）。"""

    role: str
    content: str
    citations: List[dict] = field(default_factory=list)


class SessionExpired(Exception):
    """会话不存在 / 已过期 / id 非法 → 路由映射为 410。"""

    def __init__(self, session_id: Any) -> None:
        self.session_id = session_id
        super().__init__(f"session_id={session_id} 不存在或已过期")


class SessionForbidden(Exception):
    """会话归属校验失败（他人或历史匿名会话）→ 路由映射为 403。"""

    def __init__(self, session_id: Any) -> None:
        self.session_id = session_id
        super().__init__(f"session_id={session_id} 不属于当前用户")


def _ttl_interval() -> Any:
    """`now() + interval 'N days'`（N 取配置整数，不拼接外部输入）。"""
    days = int(settings.SESSION_TTL_DAYS)
    return text(f"now() + interval '{days} days'")


async def create_session(session: AsyncSession, user_id: Any) -> UUID:
    """为当前用户新建会话并返回 `session_id`（未提交；调用方负责 commit）。"""
    stmt = (
        ChatSession.__table__.insert()
        .values(user_id=UUID(str(user_id)), expires_at=_ttl_interval())
        .returning(ChatSession.__table__.c.session_id)
    )
    session_id = (await session.execute(stmt)).scalar_one()
    logger.info("conversation.session_created session_id=%s", session_id)
    return session_id


async def _require_owner(
    session: AsyncSession, session_id: Any, user_id: Any
) -> UUID:
    """只读归属校验（契约 §4.2/A.4.2）：先归属、再有效期，不续期不写入。

    - id 非法或会话不存在 → `SessionExpired`（410）；
    - 归属为他人或 NULL（历史匿名会话，不可认领）→ `SessionForbidden`（403）。
    """
    try:
        sid = UUID(str(session_id))
        uid = UUID(str(user_id))
    except (ValueError, AttributeError, TypeError):
        raise SessionExpired(session_id) from None

    row = (
        await session.execute(
            select(ChatSession.user_id).where(ChatSession.session_id == sid)
        )
    ).first()
    if row is None:
        logger.info("conversation.session_not_found session_id=%s", sid)
        raise SessionExpired(session_id)
    owner = row[0]
    if owner is None or owner != uid:
        logger.info("conversation.session_forbidden session_id=%s", sid)
        raise SessionForbidden(session_id)
    return sid


async def touch_session(
    session: AsyncSession, session_id: Any, user_id: Any
) -> UUID:
    """校验归属与有效期并续期；不存在/过期/非法 id → `SessionExpired`；他人 → `SessionForbidden`。"""
    sid = await _require_owner(session, session_id, user_id)

    stmt = (
        update(ChatSession)
        .where(
            ChatSession.session_id == sid,
            ChatSession.user_id == UUID(str(user_id)),
            ChatSession.expires_at > func.now(),
        )
        .values(last_active_at=func.now(), expires_at=_ttl_interval())
        .returning(ChatSession.session_id)
    )
    touched = (await session.execute(stmt)).scalar_one_or_none()
    if touched is None:
        logger.info("conversation.session_expired session_id=%s", sid)
        raise SessionExpired(session_id)
    return sid


async def append_message(
    session: AsyncSession,
    session_id: Any,
    role: str,
    content: str,
    user_id: Any,
    citations: Optional[Sequence[dict]] = None,
) -> int:
    """校验归属后追加一条消息，返回自增 id（未提交）。"""
    sid = await _require_owner(session, session_id, user_id)
    if role not in MESSAGE_ROLES:
        raise ValueError(f"role 只能是 {MESSAGE_ROLES}，收到 {role!r}")
    message = Message(
        session_id=sid,
        role=role,
        content=content,
        citations=list(citations) if citations else [],
    )
    session.add(message)
    await session.flush()
    return int(message.id)


async def load_context(
    session: AsyncSession,
    session_id: Any,
    user_id: Any,
    limit: Optional[int] = None,
) -> List[ContextMessage]:
    """校验归属后读取会话历史（`id` 升序，最多 `limit` 条最新消息）；**不续期、不截断**。

    返回完整历史；截断由 `truncate_context()` 负责，二者职责分离。
    """
    sid = await _require_owner(session, session_id, user_id)
    stmt = (
        select(Message)
        .where(Message.session_id == sid)
        .order_by(Message.id.desc())
        .limit(limit or settings.CONTEXT_MAX_TURNS * 2 * 5)
    )
    rows = (await session.execute(stmt)).scalars().all()
    return [
        ContextMessage(role=row.role, content=row.content, citations=list(row.citations or []))
        for row in reversed(rows)
    ]


async def prune_expired(session: AsyncSession) -> int:
    """删除过期会话（`messages` 级联删除），返回删除条数（未提交）。"""
    result = await session.execute(
        delete(ChatSession)
        .where(ChatSession.expires_at < func.now())
        .returning(ChatSession.session_id)
    )
    deleted = len(result.all())
    if deleted:
        logger.info("conversation.pruned_expired count=%s", deleted)
    return deleted


def estimate_tokens(text_value: Optional[str]) -> int:
    """token 估算：按字符数（中文 1 字≈1 token；英文属保守高估）。"""
    return len(text_value or "")


def truncate_context(
    messages: Sequence[ContextMessage],
    max_turns: Optional[int] = None,
    max_tokens: Optional[int] = None,
) -> List[ContextMessage]:
    """按「最近 N 轮 / N token，先到者为准」截断上下文。

    规则（与文档 §6 一致）：

    1. 从最新消息向前取，输出仍为旧→新（`id` 升序）；
    2. **至少保留最新一整轮**（user+assistant）：token 上限在已保留 ≥1 轮后才开始生效；
    3. 按整条丢弃，不切半条；轮数按 `user` 消息计数；
    4. 结果不以 `assistant` 开头（无配对的孤立 assistant 丢弃）。
    """
    turns_limit = settings.CONTEXT_MAX_TURNS if max_turns is None else max_turns
    tokens_limit = settings.CONTEXT_MAX_TOKENS if max_tokens is None else max_tokens

    selected: List[ContextMessage] = []
    tokens = 0
    turns = 0
    for message in reversed(list(messages)):
        if turns_limit > 0 and turns >= turns_limit:
            break
        cost = estimate_tokens(message.content)
        # 已保留至少一轮后，token 上限才生效（保证最新一轮完整）
        if turns >= 1 and tokens_limit > 0 and tokens + cost > tokens_limit:
            break
        selected.append(message)
        tokens += cost
        if message.role == "user":
            turns += 1

    selected.reverse()
    while selected and selected[0].role != "user":
        selected.pop(0)
    return selected


def to_llm_messages(messages: Iterable[ContextMessage]) -> List[dict]:
    """转成 RAG/LLM 侧常用的 `[{"role","content"}]` 形式（预留：RAG 接入时使用）。"""
    return [{"role": m.role, "content": m.content} for m in messages]


def describe(messages: Sequence[ContextMessage]) -> str:
    """上下文摘要（日志用，不含完整正文）。"""
    return f"msgs={len(messages)} chars={sum(estimate_tokens(m.content) for m in messages)}"


__all__ = [
    "ContextMessage",
    "SessionExpired",
    "SessionForbidden",
    "create_session",
    "touch_session",
    "append_message",
    "load_context",
    "prune_expired",
    "estimate_tokens",
    "truncate_context",
    "to_llm_messages",
    "describe",
]
