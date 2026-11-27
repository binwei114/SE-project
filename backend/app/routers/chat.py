"""AI 对话路由：会话管理 + 编排入口（对齐 `docs/spec/api.md` §3）。

职责边界（见 `docs/spec/phase2/conversation_and_chat_backend_1.md`）：

- 本文件**只做编排**：频控 → 校验 → 会话 → 上下文 → RAG → 落库 → 信封；
- 会话/消息读写只经 `app.services.conversation`，本层不写 SQL；
- RAG 管线（意图总结 → 向量/关键词检索 → LLM 重排 → 生成）在 `_run_rag()` 内实现，
  各层失败按 `conversation_and_chat_backend_1.md` §7.6 冻结降级矩阵回退；
- 持久化（user / assistant 消息与 `citations`）在本层完成，**不散落进 RAG 各服务**。
"""

from __future__ import annotations

import asyncio
import logging
import time
from datetime import datetime, timezone
from typing import Any, List, Optional, Sequence, Tuple

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.errors import ok
from app.data.vector_store import PgVectorStore
from app.db.models import Mentor as MentorORM
from app.db.session import get_db_session
from app.dependencies import chat_rate_limit, require_trusted_origin
from app.routers.auth import Identity, require_identity
from app.services import conversation
from app.services import llm as llm_service
from app.services import query_rewriter, reranker
from app.services.conversation import ContextMessage
from app.services.embedding import EmbeddingError, get_embedding_provider
from app.services.generator import BaseGenerator, LLMGenerator, MockGenerator
from app.services.retriever import KeywordRetriever

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/chat", tags=["chat"])

# 无检索结果时的固定回答（`api.md` §3：不允许编造）
NO_RELEVANT_INFO_REPLY = "知识库中暂无相关信息"
DB_UNAVAILABLE_MESSAGE = "知识库暂时不可用，请稍后再试"
SESSION_EXPIRED_MESSAGE = "会话已失效，请开启新会话"
SESSION_FORBIDDEN_MESSAGE = "无权访问该对话"

# 历史接口分页上限（`api.md` §3.1，与 `/api/mentors` 口径一致）
HISTORY_DEFAULT_PAGE_SIZE = 20
HISTORY_MAX_PAGE_SIZE = 100


def _paging(page: int, page_size: int) -> Tuple[int, int]:
    """历史接口分页校验：`page >= 1`、`1 <= page_size <= 100`，越界 400。"""
    if page < 1:
        raise HTTPException(status_code=400, detail="page 必须大于等于 1")
    if page_size < 1 or page_size > HISTORY_MAX_PAGE_SIZE:
        raise HTTPException(
            status_code=400, detail=f"page_size 必须在 1–{HISTORY_MAX_PAGE_SIZE} 之间"
        )
    return page, page_size


def _isoformat(moment: datetime) -> str:
    """UTC ISO 8601（与认证接口口径一致，秒级精度、`Z` 后缀）。"""
    return (
        moment.astimezone(timezone.utc)
        .replace(microsecond=0)
        .isoformat()
        .replace("+00:00", "Z")
    )


class ChatRequest(BaseModel):
    """请求体。未知字段（如 `history`）按契约忽略，不报错。"""

    message: str = Field(..., description="用户提问")
    session_id: Optional[str] = Field(default=None, description="会话 ID；首次不传")

    model_config = {"extra": "ignore"}


class Reference(BaseModel):
    """知识库出处（`api.md` §3）。RAG 接入后按此形状填充。"""

    mentor_id: int
    mentor_name: str
    field: str
    snippet: str
    url: str
    reason: str


def _normalize_message(raw: str) -> str:
    """去空白后校验：空 → 400；超过 `CHAT_MAX_INPUT_CHARS` → 400。"""
    message = (raw or "").strip()
    if not message:
        raise HTTPException(status_code=400, detail="message 不能为空")
    limit = settings.CHAT_MAX_INPUT_CHARS
    if limit > 0 and len(message) > limit:
        raise HTTPException(status_code=400, detail=f"message 超过 {limit} 字上限")
    return message


# references.field 允许的字段（api.md §3）；snippet 标签与之对应
_SNIPPET_LABELS = {
    "research_directions": "研究方向",
    "topics": "课题",
    "tags": "标签",
    "papers": "论文",
    "description": "简介",
}


def _field_text(mentor: Any, field: str) -> str:
    """取条目内某字段的客观文本（ORM / Pydantic 条目均按属性访问）。"""
    if field in ("research_directions", "topics", "tags"):
        return "、".join(str(v) for v in (getattr(mentor, field, None) or []))
    if field == "papers":
        titles = []
        for paper in getattr(mentor, "papers", None) or []:
            title = (
                paper.get("title")
                if isinstance(paper, dict)
                else getattr(paper, "title", None)
            )
            if title:
                titles.append(str(title))
        return "；".join(titles)
    return str(getattr(mentor, "description", "") or "")


def _pick_reference_field(mentor: Any, matched_fields: Sequence[str]) -> str:
    """优先用重排命中的字段；否则回退到条目内首个非空可引用字段。"""
    for field in matched_fields:
        if field in _SNIPPET_LABELS and _field_text(mentor, field):
            return field
    for field in ("research_directions", "topics", "description"):
        if _field_text(mentor, field):
            return field
    return "description"


def _build_snippet(mentor: Any, field: str) -> str:
    """可定位 snippet：来自条目内客观文本，≤200 字（api.md §3）。"""
    text = _field_text(mentor, field) or _field_text(mentor, "description")
    label = _SNIPPET_LABELS.get(field, "简介")
    snippet = f"{label}：{text}" if text else label
    return snippet[:200]


async def _keyword_candidates(
    session: AsyncSession, query: str, top_k: int
) -> List[reranker.Candidate]:
    """关键词降级检索：approved 条目上按命中字段数打分（RAG 计划 §5）。"""
    rows = list(
        (
            await session.execute(
                select(MentorORM)
                .where(MentorORM.status == "approved")
                .order_by(MentorORM.id)
            )
        )
        .scalars()
        .all()
    )
    scored = KeywordRetriever(rows).retrieve_scored(query, top_k=top_k)
    return [
        reranker.Candidate(mentor_id=mentor.id, mentor=mentor, keyword_score=score)
        for mentor, score in scored
    ]


async def _run_rag(
    session: AsyncSession, context: Sequence[ContextMessage], message: str
) -> Tuple[str, List[Reference], bool, List[str]]:
    """RAG 管线 ⑦–⑩：意图总结 → 检索 → 重排 → 生成。

    返回 `(reply, references, no_relevant_info, degraded)`；`degraded` 为
    `vector|rewrite|rerank|generate` 标记集合（§7.8 日志口径）。
    各层失败均按冻结降级矩阵回退（§7.6），响应结构不变；本函数只读不写
    （不触碰 `sessions` / `messages`，提交点仍由路由控制）。
    """
    degraded: List[str] = []

    # ⑦ 意图总结：失败/未配置 → 用原始 message 检索（结构不变）
    started = time.perf_counter()
    rewrite = await query_rewriter.summarize(context, message)
    rewrite_ms = (time.perf_counter() - started) * 1000
    if rewrite.degraded:
        degraded.append("rewrite")
    search_query = rewrite.search_query

    # ⑧ 检索：embedding 可用 → 向量召回 K=RAG_RECALL_K；否则/失败/索引为空 → 关键词降级
    started = time.perf_counter()
    candidates: List[reranker.Candidate] = []
    provider = get_embedding_provider()
    vector_failed = not provider.available
    if provider.available:
        try:
            query_vector = await provider.embed_query(search_query)
            hits = await PgVectorStore(session).search(
                query_vector, top_k=settings.RAG_RECALL_K
            )
            candidates = [
                reranker.Candidate(
                    mentor_id=hit.mentor_id, mentor=hit.mentor, distance=hit.distance
                )
                for hit in hits
            ]
            # 本期不设相似度阈值：非空索引必然有命中；空结果即索引未建好
            if not candidates:
                vector_failed = True
        except EmbeddingError as exc:
            logger.warning("embedding 检索失败，降级关键词检索：%s", exc)
            vector_failed = True
    if vector_failed:
        degraded.append("vector")
        candidates = await _keyword_candidates(session, search_query, settings.RAG_RECALL_K)
    retrieve_ms = (time.perf_counter() - started) * 1000

    # ⑨ 重排：只从候选内挑选；逐条复核 status="approved"；失败 → 距离/匹配度排序
    started = time.perf_counter()
    picks, rerank_degraded = await reranker.rerank(
        query=search_query, candidates=candidates, top_k=settings.RAG_RETURN_K
    )
    rerank_ms = (time.perf_counter() - started) * 1000
    if rerank_degraded:
        degraded.append("rerank")

    by_id = {candidate.mentor_id: candidate for candidate in candidates}
    chosen: List[reranker.RerankedPick] = []
    for pick in picks:
        candidate = by_id.get(pick.mentor_id)
        if candidate is None:
            continue  # 防御：重排输出不在候选内（reranker 已过滤，双保险）
        if getattr(candidate.mentor, "status", None) != "approved":
            continue  # 返回前复核可见性：非 approved 条目不可引用
        chosen.append(pick)

    # ⑩ 生成：无候选 → 固定文案，不调用 LLM；LLM 失败 → MockGenerator
    generate_ms = 0.0
    if not chosen:
        logger.info(
            "chat.rag rewrite_ms=%.0f retrieve_ms=%.0f rerank_ms=%.0f generate_ms=%.0f "
            "candidates=%s degraded=%s no_info=true",
            rewrite_ms, retrieve_ms, rerank_ms, generate_ms, len(candidates), degraded,
        )
        return NO_RELEVANT_INFO_REPLY, [], True, degraded

    mentors = [by_id[pick.mentor_id].mentor for pick in chosen]
    started = time.perf_counter()
    mock_reply = MockGenerator().generate(search_query, mentors)
    if llm_service.llm_configured():
        generator: BaseGenerator = LLMGenerator(
            settings.LLM_API_KEY, settings.LLM_API_BASE, settings.LLM_MODEL
        )
        try:
            reply = await asyncio.to_thread(generator.generate, search_query, mentors)
            if reply == mock_reply:
                # LLMGenerator 内部失败时会静默回退 Mock 拼装；如实标记降级
                degraded.append("generate")
        except Exception as exc:  # noqa: BLE001 - 生成失败必须降级，不外抛
            logger.warning("生成失败，降级 MockGenerator：%s", exc)
            reply = mock_reply
            degraded.append("generate")
    else:
        reply = mock_reply
        degraded.append("generate")
    generate_ms = (time.perf_counter() - started) * 1000

    references = []
    for pick in chosen:
        mentor = by_id[pick.mentor_id].mentor
        field = _pick_reference_field(mentor, pick.matched_fields)
        references.append(
            Reference(
                mentor_id=pick.mentor_id,
                mentor_name=str(getattr(mentor, "name", "")),
                field=field,
                snippet=_build_snippet(mentor, field),
                url=f"/mentors/{pick.mentor_id}",
                reason=pick.reason,
            )
        )
    logger.info(
        "chat.rag rewrite_ms=%.0f retrieve_ms=%.0f rerank_ms=%.0f generate_ms=%.0f "
        "candidates=%s degraded=%s no_info=false",
        rewrite_ms, retrieve_ms, rerank_ms, generate_ms, len(candidates), degraded,
    )
    return reply, references, False, degraded


@router.post("")
async def chat(
    request: ChatRequest,
    identity: Identity = Depends(require_identity),
    _origin: None = Depends(require_trusted_origin),
    _rate_limit: None = Depends(chat_rate_limit),
    session: AsyncSession = Depends(get_db_session),
) -> dict:
    """发送用户消息，返回 AI 回答及知识库出处。

    鉴权顺序（`auth_contract.md` §4.2）：身份（401）→ 来源（403）→ 频控（429），
    全部通过后才打开业务数据库会话；拒绝路径不建会话、不读写目标对话。

    编排顺序（`conversation_and_chat_backend_1.md` §7.3）：
    校验 → 会话（归属校验 → 创建/续期，过期 410、他人 403）→ 提交A
    → 读上下文+截断 → 提交B（user 消息）→ RAG（总结→检索→重排→生成）
    → 提交C（assistant 消息 + citations）→ 信封。
    """
    started = time.perf_counter()
    message = _normalize_message(request.message)

    try:
        # ③ 会话解析：空/未传 → 新建（绑定当前用户）；否则先归属校验再续期
        raw_session_id = (request.session_id or "").strip()
        if raw_session_id:
            try:
                session_id = await conversation.touch_session(
                    session, raw_session_id, identity.user_id
                )
            except conversation.SessionExpired as exc:
                raise HTTPException(status_code=410, detail=SESSION_EXPIRED_MESSAGE) from exc
            except conversation.SessionForbidden as exc:
                raise HTTPException(status_code=403, detail=SESSION_FORBIDDEN_MESSAGE) from exc
        else:
            session_id = await conversation.create_session(session, identity.user_id)

        # ④ 提交点 A：会话创建/续期先落库（避免 LLM 长耗时期间持有事务）
        await session.commit()

        # ⑤ 读历史并截断（截断只影响后续送入 RAG 的上下文，不删库）
        history = await conversation.load_context(session, session_id, identity.user_id)
        context = conversation.truncate_context(history)

        # ⑥ 提交点 B：用户提问先落库（RAG 失败也可追溯）
        await conversation.append_message(
            session, session_id, "user", message, identity.user_id
        )
        await session.commit()

        # ⑦–⑩ RAG 管线（只读；降级规则见 §7.6，服务不写 sessions/messages）
        reply, references, no_relevant_info, degraded = await _run_rag(
            session, context, message
        )

        # Generation can outlive a review transition. Re-read visibility from the
        # database, not cached candidate objects; hold shared locks until commit C.
        if references:
            visible = list((await session.execute(
                select(MentorORM).where(
                    MentorORM.id.in_([ref.mentor_id for ref in references]),
                    MentorORM.status == 'approved',
                ).with_for_update(read=True).execution_options(populate_existing=True)
            )).scalars())
            visible_by_id = {mentor.id: mentor for mentor in visible}
            current = [ref for ref in references if ref.mentor_id in visible_by_id]
            if len(current) != len(references):
                references = current
                no_relevant_info = not references
                reply = MockGenerator().generate(message, [visible_by_id[ref.mentor_id] for ref in references])
                degraded.append('visibility')

        # ⑪ 提交点 C：assistant 回答与引用一并落库（无结果时 citations 为空数组）
        citations = [ref.model_dump() for ref in references]
        await conversation.append_message(
            session, session_id, "assistant", reply, identity.user_id, citations=citations
        )
        await session.commit()
    except HTTPException:
        await session.rollback()
        raise
    except (SQLAlchemyError, OSError) as exc:
        await session.rollback()
        logger.warning("chat.database_unavailable error=%s", exc)
        raise HTTPException(status_code=503, detail=DB_UNAVAILABLE_MESSAGE) from exc

    elapsed_ms = (time.perf_counter() - started) * 1000
    logger.info(
        "chat.done session_id=%s message_len=%s context_msgs=%s refs=%s no_info=%s "
        "degraded=%s elapsed_ms=%.0f",
        session_id,
        len(message),
        len(context),
        len(references),
        no_relevant_info,
        degraded,
        elapsed_ms,
    )

    return ok(
        {
            "session_id": str(session_id),
            "reply": reply,
            "references": citations,
            "no_relevant_info": no_relevant_info,
        }
    )


@router.get("/sessions")
async def list_chat_sessions(
    page: int = Query(1, description="页码，从 1 开始"),
    page_size: int = Query(HISTORY_DEFAULT_PAGE_SIZE, description="每页条数，1–100"),
    identity: Identity = Depends(require_identity),
    session: AsyncSession = Depends(get_db_session),
) -> dict:
    """列出本人**有效**会话（P4-10，`api.md` §3.1）。

    - 鉴权：需有效登录（401）；只返回本人且 `expires_at > now()` 的会话；
    - 排序：最近活动倒序，`session_id` 兜底保证稳定；`page`/`page_size` 分页；
    - **只读**：不续期、不更新 `last_active_at` / `expires_at`；
    - 数据库不可用 → 503 信封。
    """
    page, page_size = _paging(page, page_size)
    try:
        rows, total = await conversation.list_sessions(
            session, identity.user_id, page=page, page_size=page_size
        )
    except (SQLAlchemyError, OSError) as exc:
        logger.warning("chat.history_list_unavailable error=%s", exc)
        raise HTTPException(status_code=503, detail=DB_UNAVAILABLE_MESSAGE) from exc

    return ok(
        {
            "items": [
                {
                    "session_id": str(row.session_id),
                    "created_at": _isoformat(row.created_at),
                    "last_active_at": _isoformat(row.last_active_at),
                    "expires_at": _isoformat(row.expires_at),
                    "message_count": row.message_count,
                    "last_message": row.last_message,
                }
                for row in rows
            ],
            "total": total,
            "page": page,
            "page_size": page_size,
        }
    )


@router.get("/sessions/{session_id}")
async def get_chat_session(
    session_id: str,
    page: int = Query(1, description="页码，从 1 开始"),
    page_size: int = Query(HISTORY_DEFAULT_PAGE_SIZE, description="每页条数，1–100"),
    identity: Identity = Depends(require_identity),
    session: AsyncSession = Depends(get_db_session),
) -> dict:
    """读取本人有效会话详情（P4-10，`api.md` §3.1）。

    - 鉴权：需有效登录（401）；他人或历史匿名会话 403；不存在/非法 ID 或本人
      已过期 410（归属先于 TTL）；
    - 消息按 `id` 升序分页返回，含完整 `content` 与 `citations`；配合 `total`
      可翻页取回全部历史（`load_context()` 只取模型上下文，不用于本接口）；
    - **只读**：读取不续期，`expires_at` / `last_active_at` 保持不变。
    """
    page, page_size = _paging(page, page_size)
    try:
        info, messages, total = await conversation.get_session_messages(
            session, session_id, identity.user_id, page=page, page_size=page_size
        )
    except conversation.SessionExpired as exc:
        raise HTTPException(status_code=410, detail=SESSION_EXPIRED_MESSAGE) from exc
    except conversation.SessionForbidden as exc:
        raise HTTPException(status_code=403, detail=SESSION_FORBIDDEN_MESSAGE) from exc
    except (SQLAlchemyError, OSError) as exc:
        logger.warning("chat.history_detail_unavailable error=%s", exc)
        raise HTTPException(status_code=503, detail=DB_UNAVAILABLE_MESSAGE) from exc

    return ok(
        {
            "session_id": str(info.session_id),
            "created_at": _isoformat(info.created_at),
            "last_active_at": _isoformat(info.last_active_at),
            "expires_at": _isoformat(info.expires_at),
            "items": [
                {
                    "id": message.id,
                    "role": message.role,
                    "content": message.content,
                    "citations": message.citations,
                    "created_at": _isoformat(message.created_at),
                }
                for message in messages
            ],
            "total": total,
            "page": page,
            "page_size": page_size,
        }
    )
