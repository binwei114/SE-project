"""会话与消息服务：`sessions` / `messages` 的**唯一**读写入口。

约定（见 `docs/spec/phase2/conversation_and_chat_backend_1.md` §3/§5，
以及 `docs/spec/phase3/auth_contract.md` §4.2/A.4.2）：

- 所有方法接收调用方传入的 `AsyncSession`，**不自行开事务、不 commit**——提交点由路由控制；
- 其他模块（含 RAG 各服务）不得直接建/改会话，持久化职责集中在这里；
- 会话不存在、已过期或 `session_id` 非法 → 统一抛 `SessionExpired`，由路由映射为 410；
- 归属校验失败（他人或历史匿名会话）→ 抛 `SessionForbidden`，由路由映射为 403；
  归属检查先于续期、上下文读取与消息追加；被拒绝的请求不产生任何写入。
- 历史读取（`list_sessions` / `get_session_messages`）为**只读**：先校验归属、再校验
  有效期，不续期、不修改 `expires_at` / `last_active_at`（P4-10）。
"""

from __future__ import annotations

import logging
import unicodedata
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, Dict, Iterable, List, Optional, Sequence, Tuple
from uuid import UUID

from sqlalchemy import delete, func, select, text, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.db.models import MESSAGE_ROLES, ChatSession, Message
from app.models.chat_interaction import normalize_interaction

logger = logging.getLogger(__name__)

# 列表项 `last_message` 预览长度上限（`api.md` §3.1）
HISTORY_PREVIEW_CHARS = 100
# 列表项 `title` 的码点截断长度（`api.md` §3.1.1）
HISTORY_TITLE_MAX_CHARS = 30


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


@dataclass(frozen=True)
class SessionInfo:
    """会话元数据（只读历史接口用，不绑定 ORM 对象）。"""

    session_id: UUID
    created_at: datetime
    last_active_at: datetime
    expires_at: datetime


@dataclass(frozen=True)
class SessionSummary(SessionInfo):
    """会话列表项：元数据 + 消息条数 + 标题 + 最后一条消息预览。"""

    message_count: int
    last_message: str
    title: str


@dataclass(frozen=True)
class HistoryMessage:
    """历史消息（完整内容与 `citations`，供详情接口按 id 升序返回）。

    对话引导附加字段从规范化后的 ``interaction`` 填充；旧消息缺省时为
    ``suggested_replies=[]``、``reply_selection_mode="single"``、
    ``no_relevant_info=False``（``api.md`` §3.1/§3.3）。
    """

    id: int
    role: str
    content: str
    citations: List[dict]
    created_at: datetime
    suggested_replies: List[str] = field(default_factory=list)
    reply_selection_mode: str = "single"
    no_relevant_info: bool = False


def _preview(content: Optional[str]) -> str:
    """最后一条消息预览：去首尾空白后截断至 `HISTORY_PREVIEW_CHARS` 字。"""
    return (content or "").strip()[:HISTORY_PREVIEW_CHARS]


def _normalize_title_source(content: Optional[str]) -> str:
    """标题来源归一化：去首尾空白，并把连续空白（含换行、制表符）整理为一个空格。"""
    return " ".join((content or "").split())


def _is_title_meaningful(text_value: str) -> bool:
    """整理后是否至少含一个 Unicode 字母、数字或 CJK 字符。

    按 Unicode 类别判断：`L*`（字母，CJK 属 `Lo`）与 `N*`（数字）算有效；
    纯标点（`P*`）、纯空白、纯符号/emoji（如 `So`）不算有效首问。
    """
    return any(unicodedata.category(char)[0] in ("L", "N") for char in text_value)


def build_session_title(contents: Iterable[Optional[str]]) -> str:
    """按消息 `id` 升序的首条有效用户消息生成会话标题（`api.md` §3.1.1）。

    - 先做空白归一化；纯标点、纯空白、纯符号/emoji 的消息跳过，继续看下一条；
    - 有效消息按 Unicode 码点截断至 `HISTORY_TITLE_MAX_CHARS`，超出追加 `…`；
    - 没有任何有效用户消息 → 空字符串。
    """
    for content in contents:
        normalized = _normalize_title_source(content)
        if not _is_title_meaningful(normalized):
            continue
        if len(normalized) > HISTORY_TITLE_MAX_CHARS:
            return normalized[:HISTORY_TITLE_MAX_CHARS] + "…"
        return normalized
    return ""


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


async def _require_active_owner(
    session: AsyncSession, session_id: Any, user_id: Any
) -> SessionInfo:
    """只读归属 + 有效期校验（P4-10）。

    顺序固定：id 非法/不存在 → `SessionExpired`；他人或历史匿名会话 →
    `SessionForbidden`（即使已过期也先 403）；本人已过期 → `SessionExpired`。
    有效期判定使用数据库时钟（`expires_at > now()`），与写路径一致；
    本函数**不续期、不写任何字段**。
    """
    try:
        sid = UUID(str(session_id))
        uid = UUID(str(user_id))
    except (ValueError, AttributeError, TypeError):
        raise SessionExpired(session_id) from None

    row = (
        await session.execute(
            select(
                ChatSession.user_id,
                ChatSession.created_at,
                ChatSession.last_active_at,
                ChatSession.expires_at,
                (ChatSession.expires_at > func.now()).label("active"),
            ).where(ChatSession.session_id == sid)
        )
    ).first()
    if row is None:
        logger.info("conversation.session_not_found session_id=%s", sid)
        raise SessionExpired(session_id)
    if row.user_id is None or row.user_id != uid:
        logger.info("conversation.session_forbidden session_id=%s", sid)
        raise SessionForbidden(session_id)
    if not row.active:
        logger.info("conversation.session_expired session_id=%s", sid)
        raise SessionExpired(session_id)
    return SessionInfo(
        session_id=sid,
        created_at=row.created_at,
        last_active_at=row.last_active_at,
        expires_at=row.expires_at,
    )


async def list_sessions(
    session: AsyncSession,
    user_id: Any,
    page: int = 1,
    page_size: int = 20,
) -> Tuple[List[SessionSummary], int]:
    """列出本人**有效**会话（只读，不续期）。

    - 过滤：`user_id = 当前用户 AND expires_at > now()`（他人与历史匿名会话不出现）；
    - 排序：`last_active_at DESC, session_id DESC`（最近活动优先，会话 ID 稳定兜底）；
    - 分页：`page` 从 1 开始，`page_size` 由调用方校验（1–100）；
    - 返回 `(当前页会话, 有效会话总数)`。
    """
    uid = UUID(str(user_id))
    filters = (ChatSession.user_id == uid, ChatSession.expires_at > func.now())

    total = int(
        (
            await session.execute(
                select(func.count()).select_from(ChatSession).where(*filters)
            )
        ).scalar_one()
    )
    rows = list(
        (
            await session.execute(
                select(ChatSession)
                .where(*filters)
                .order_by(ChatSession.last_active_at.desc(), ChatSession.session_id.desc())
                .limit(page_size)
                .offset((page - 1) * page_size)
            )
        )
        .scalars()
        .all()
    )
    if not rows:
        return [], total

    session_ids = [row.session_id for row in rows]
    counts: Dict[UUID, int] = {
        sid: int(count)
        for sid, count in (
            await session.execute(
                select(Message.session_id, func.count())
                .where(Message.session_id.in_(session_ids))
                .group_by(Message.session_id)
            )
        ).all()
    }
    # 每个会话最后一条消息（按 id 降序取第一名），避免逐条查询
    ranked = (
        select(
            Message.session_id.label("session_id"),
            Message.content.label("content"),
            func.row_number()
            .over(partition_by=Message.session_id, order_by=Message.id.desc())
            .label("rn"),
        )
        .where(Message.session_id.in_(session_ids))
        .subquery()
    )
    previews: Dict[UUID, str] = {
        sid: _preview(content)
        for sid, content in (
            await session.execute(
                select(ranked.c.session_id, ranked.c.content).where(ranked.c.rn == 1)
            )
        ).all()
    }
    # 标题：一次查询取回当前页所有用户消息（按 id 升序），在应用层分组后
    # 取每个会话的首条有效用户消息；不得逐会话查询（`api.md` §3.1.1）。
    user_contents: Dict[UUID, List[str]] = {sid: [] for sid in session_ids}
    for sid, content in (
        await session.execute(
            select(Message.session_id, Message.content)
            .where(Message.session_id.in_(session_ids), Message.role == "user")
            .order_by(Message.session_id, Message.id.asc())
        )
    ).all():
        user_contents[sid].append(content)
    titles: Dict[UUID, str] = {
        sid: build_session_title(contents) for sid, contents in user_contents.items()
    }

    return [
        SessionSummary(
            session_id=row.session_id,
            created_at=row.created_at,
            last_active_at=row.last_active_at,
            expires_at=row.expires_at,
            message_count=counts.get(row.session_id, 0),
            last_message=previews.get(row.session_id, ""),
            title=titles.get(row.session_id, ""),
        )
        for row in rows
    ], total


async def get_session_messages(
    session: AsyncSession,
    session_id: Any,
    user_id: Any,
    page: int = 1,
    page_size: int = 20,
) -> Tuple[SessionInfo, List[HistoryMessage], int]:
    """读取本人有效会话的完整消息页（只读，不续期）。

    - `load_context()` 只取模型上下文的一部分，本函数按 `id` 升序返回完整消息，
      供历史详情使用；`page`/`page_size` 翻页可逐步取回全部历史；
    - 校验顺序：归属（403）→ TTL（410）；读取不改变 `expires_at` / `last_active_at`；
    - 返回 `(会话元数据, 当前页消息, 消息总数)`。
    """
    info = await _require_active_owner(session, session_id, user_id)
    total = int(
        (
            await session.execute(
                select(func.count()).select_from(Message).where(
                    Message.session_id == info.session_id
                )
            )
        ).scalar_one()
    )
    rows = list(
        (
            await session.execute(
                select(Message)
                .where(Message.session_id == info.session_id)
                .order_by(Message.id.asc())
                .limit(page_size)
                .offset((page - 1) * page_size)
            )
        )
        .scalars()
        .all()
    )
    history: List[HistoryMessage] = []
    for row in rows:
        interaction = normalize_interaction(row.interaction)
        history.append(
            HistoryMessage(
                id=int(row.id),
                role=row.role,
                content=row.content,
                citations=list(row.citations or []),
                created_at=row.created_at,
                suggested_replies=list(interaction.get("suggested_replies", [])),
                reply_selection_mode=interaction.get(
                    "reply_selection_mode", "single"
                ),
                no_relevant_info=bool(interaction.get("no_relevant_info", False)),
            )
        )
    return info, history, total


async def append_message(
    session: AsyncSession,
    session_id: Any,
    role: str,
    content: str,
    user_id: Any,
    citations: Optional[Sequence[dict]] = None,
    *,
    interaction: Optional[dict] = None,
) -> int:
    """校验归属后追加一条消息，返回自增 id（未提交，flush 语义不变）。

    ``interaction``：user 消息恒存 ``{}``；assistant 保存规范化结果；省略参数
    或传入空值/非法值按 ``{}`` 兼容既有调用。提交由路由负责。
    """
    sid = await _require_owner(session, session_id, user_id)
    if role not in MESSAGE_ROLES:
        raise ValueError(f"role 只能是 {MESSAGE_ROLES}，收到 {role!r}")
    stored_interaction = {} if role == "user" else normalize_interaction(interaction)
    message = Message(
        session_id=sid,
        role=role,
        content=content,
        citations=list(citations) if citations else [],
        interaction=stored_interaction,
    )
    session.add(message)
    await session.flush()
    return int(message.id)


async def load_guidance_state(
    session: AsyncSession,
    session_id: Any,
    user_id: Any,
) -> Optional[dict]:
    """读取会话最新一条 assistant 的引导状态（只读，不续期、不修改、不提交）。

    - 先校验归属与有效期（他人/历史匿名 → ``SessionForbidden``，无效/过期 →
      ``SessionExpired``）；
    - 按 ``id`` 倒序只读取最新一条 assistant，不向更早消息回溯；
    - 该消息附加数据为空、版本不支持、状态缺失/为 null/非法时返回 ``None``；
    - 最新状态合法时返回独立副本（修改返回值不影响后续读取）。
    """
    info = await _require_active_owner(session, session_id, user_id)
    row = (
        await session.execute(
            select(Message.interaction)
            .where(
                Message.session_id == info.session_id,
                Message.role == "assistant",
            )
            .order_by(Message.id.desc())
            .limit(1)
        )
    ).first()
    if row is None:
        return None
    interaction = normalize_interaction(row[0])
    if not interaction:
        return None
    state = interaction.get("guidance_state")
    if not isinstance(state, dict):
        return None
    return dict(state)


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
    "HistoryMessage",
    "SessionExpired",
    "SessionForbidden",
    "SessionInfo",
    "SessionSummary",
    "HISTORY_PREVIEW_CHARS",
    "HISTORY_TITLE_MAX_CHARS",
    "create_session",
    "touch_session",
    "append_message",
    "load_guidance_state",
    "load_context",
    "list_sessions",
    "get_session_messages",
    "prune_expired",
    "estimate_tokens",
    "truncate_context",
    "to_llm_messages",
    "describe",
    "build_session_title",
]
