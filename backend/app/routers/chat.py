"""AI 对话路由：会话管理 + 编排入口（对齐 `docs/spec/api.md` §3）。

职责边界（见 `docs/spec/phase2/conversation_and_chat_backend_1.md`）：

- 本文件**只做编排**：频控 → 校验 → 会话 → 上下文 → RAG → 落库 → 信封；
- 会话/消息读写只经 `app.services.conversation`，本层不写 SQL；
- 回复编排（#132）：频控 → 校验 → 会话 → 上下文 → 回复决策（reply_decision）
  → （导师检索时）检索/重排 → 三路径生成（检索/通用/澄清）→ 落库 → 信封/SSE；
- 持久化（user / assistant 消息与 `citations`）在本层完成，**不散落进 RAG 各服务**。
"""

from __future__ import annotations

import asyncio
import json
import logging
import time
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, AsyncIterator, Dict, List, Optional, Sequence, Tuple

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.errors import ok
from app.data.vector_store import PgVectorStore
from app.db.models import Mentor as MentorORM
from app.db.session import get_db_session, get_session_factory
from app.dependencies import chat_rate_limit, require_trusted_origin
from app.routers.auth import Identity, require_identity
from app.models.chat_interaction import SCHEMA_VERSION as INTERACTION_SCHEMA_VERSION
from app.services import chat_guidance
from app.services import conversation
from app.services import interest_hints
from app.services import llm as llm_service
from app.services import reply_decision, reranker
from app.services.conversation import ContextMessage
from app.services.interests import read_interests
from app.services.embedding import EmbeddingError, get_embedding_provider
from app.services.generator import (
    CLARIFY_FALLBACK_REPLY,
    GENERAL_ADVICE_MARKER,
    GENERAL_FALLBACK_REPLY,
    LLMGenerator,
    MockGenerator,
    NO_RESULT_REPLY,
    NO_RESULT_SUGGESTED_REPLIES,
    build_clarify_messages,
    build_general_messages,
    build_generation_messages,
)
from app.services.query_rewriter import render_history
from app.services.reply_decision import ReplyDecision
from app.services.retriever import KeywordRetriever

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/chat", tags=["chat"])

# 回复决策失败（#132 §5）：不得回退原始 RAG，按服务失败返回明确提示
DECISION_FAILED_MESSAGE = "暂时无法理解你的问题，请换个说法或重试"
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


@dataclass
class RagRetrieval:
    """RAG 管线 ⑦–⑨ 的检索结果（只读；生成层 ⑩ 的输入）。

    P4-03 拆出本结构：`POST /api/chat/stream` 需要先把检索做完并释放数据库
    事务，再去流式生成；`POST /api/chat` 继续复用同一段检索代码。
    """

    search_query: str
    by_id: Dict[int, reranker.Candidate]
    chosen: List[reranker.RerankedPick]
    references: List[Reference]
    degraded: List[str]
    candidates: int
    metrics: Dict[str, float]
    mentor_views: Optional[List[Any]] = None

    @property
    def mentors(self) -> List[Any]:
        if self.mentor_views is not None:
            return list(self.mentor_views)
        return [self.by_id[pick.mentor_id].mentor for pick in self.chosen]


def _mentor_view(mentor: Any) -> Any:
    """把 ORM 条目快照成纯数据对象（生成阶段脱离数据库会话后仍可读）。

    流式路径在检索短事务结束（rollback）后不再持有数据库会话，ORM 实例会因
    rollback 过期并脱管，生成层再访问属性会抛 `DetachedInstanceError`
    （真实后端联调实测，见 `docs/tmp/phase4/pr115-test-report-draft.md`）。
    """
    from types import SimpleNamespace

    return SimpleNamespace(
        name=getattr(mentor, "name", ""),
        title=getattr(mentor, "title", ""),
        college=getattr(mentor, "college", ""),
        major=getattr(mentor, "major", ""),
        research_directions=list(getattr(mentor, "research_directions", None) or []),
        topics=list(getattr(mentor, "topics", None) or []),
        description=getattr(mentor, "description", "") or "",
    )


async def _retrieve(session: AsyncSession, search_query: str) -> RagRetrieval:
    """RAG 管线 ⑧–⑨：检索 → 重排（含 approved 复核与引用组装）。

    本函数只读不写（不触碰 `sessions` / `messages`）；生成由
    `_generate_reply()`（阻塞）或 `POST /api/chat/stream`（流式）单独执行。
    检索串由调用方传入：`reply_decision.decide()` 的输出经兴趣融合后的结果
    （#132：改写职责并入决策入口，本层不再调用 query_rewriter）。
    """
    degraded: List[str] = []
    metrics: Dict[str, float] = {}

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
    metrics["retrieve_ms"] = (time.perf_counter() - started) * 1000

    # ⑨ 重排：只从候选内挑选；逐条复核 status="approved"；失败 → 距离/匹配度排序
    started = time.perf_counter()
    picks, rerank_degraded = await reranker.rerank(
        query=search_query, candidates=candidates, top_k=settings.RAG_RETURN_K
    )
    metrics["rerank_ms"] = (time.perf_counter() - started) * 1000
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
    return RagRetrieval(
        search_query=search_query,
        by_id=by_id,
        chosen=chosen,
        references=references,
        degraded=degraded,
        candidates=len(candidates),
        metrics=metrics,
    )


async def _load_interest_profile(
    session: AsyncSession, user_id: Any, message: str
) -> Tuple[List[str], List[str], List[str]]:
    """读取已确认兴趣并抽取候选（P4-02 / #102）。

    返回 `(interests, suggestions, degraded)`。读取失败只标记 `interests`
    降级（返回空画像），**不影响问答主链路**；候选只做建议，不写画像。
    """
    try:
        confirmed = await read_interests(session, user_id)
    except (SQLAlchemyError, OSError) as exc:
        logger.warning(
            "chat.interests_unavailable user_id=%s error=%s", user_id, exc
        )
        try:
            await session.rollback()  # 释放失败的读事务，后续操作另起事务
        except (SQLAlchemyError, OSError):
            pass
        return [], [], ["interests"]
    interests = [str(tag) for tag in confirmed or []]
    return interests, interest_hints.suggest_interests(message, interests), []


@dataclass
class ReplyOutcome:
    """一条回复的编排结果（#132）：正文、引用、依据与协议字段。"""

    reply: str
    references: List[Reference]
    # knowledge_base / general / mixed / clarification（api.md §3）
    answer_basis: str
    # 仅当本轮执行了导师检索且无相关资料时为 true（不执行检索恒为 false）
    no_relevant_info: bool
    suggested_replies: List[str]
    extra_degraded: List[str]


def _answer_basis_for_search_reply(reply: str) -> str:
    """导师检索路径：正文含通用建议分节标记 → mixed，否则 knowledge_base。"""
    return "mixed" if GENERAL_ADVICE_MARKER in reply else "knowledge_base"


async def _generate_short_reply(
    message: str,
    context: Sequence[ContextMessage],
    decision: ReplyDecision,
    knowledge_gap: bool,
) -> Tuple[str, List[str]]:
    """短回复生成（general / clarify / 检索无结果续答）。

    LLM 失败回退固定文案并标记 `general`（#132 §5：已确定通用回答的，
    返回固定能力说明并标记降级）。返回 `(reply, extra_degraded)`。
    """
    history = render_history(context)
    if knowledge_gap or decision.mode == "general_reply":
        messages = build_general_messages(
            message,
            history=history,
            intent_summary=decision.intent_summary,
            knowledge_gap=knowledge_gap,
        )
    else:
        messages = build_clarify_messages(
            message, history=history, intent_summary=decision.intent_summary
        )
    try:
        reply = await llm_service.chat_completion(messages, temperature=0.3)
        return reply.strip(), []
    except llm_service.LLMError as exc:
        logger.warning("通用/澄清生成失败，降级固定文案：%s", exc)
        if knowledge_gap:
            fallback = NO_RESULT_REPLY
        elif decision.mode == "general_reply":
            fallback = GENERAL_FALLBACK_REPLY
        else:
            fallback = CLARIFY_FALLBACK_REPLY
        return fallback, ["general"]


async def _generate_reply(
    message: str,
    context: Sequence[ContextMessage],
    decision: ReplyDecision,
    retrieval: Optional[RagRetrieval],
) -> ReplyOutcome:
    """#132 三条回复路径的阻塞版生成（`POST /api/chat` 编排用）。

    - mentor_search + 有相关候选：生成接收当前原话 + 近期上下文 + 知识库候选，
      检索串只用于找资料，不当作用户请求；
    - mentor_search + 无相关候选：说明资料不足并给通用部分/澄清
      （`no_relevant_info=true`，不编造导师）；
    - general_reply / clarify：不检索、不附引用（`no_relevant_info=false`）。
    """
    if decision.mode == "mentor_search" and retrieval is not None and retrieval.chosen:
        started = time.perf_counter()
        history = render_history(context)
        mock_reply = MockGenerator().generate(message, retrieval.mentors)
        generate_degraded: List[str] = []
        if llm_service.llm_configured():
            generator = LLMGenerator(
                settings.LLM_API_KEY, settings.LLM_API_BASE, settings.LLM_MODEL
            )
            try:
                reply = await asyncio.to_thread(
                    generator.generate, message, retrieval.mentors, history
                )
                if reply == mock_reply:
                    # LLMGenerator 内部失败时会静默回退 Mock 拼装；如实标记降级
                    generate_degraded.append("generate")
            except Exception as exc:  # noqa: BLE001 - 生成失败必须降级，不外抛
                logger.warning("生成失败，降级 MockGenerator：%s", exc)
                reply = mock_reply
                generate_degraded.append("generate")
        else:
            reply = mock_reply
            generate_degraded.append("generate")
        logger.info(
            "chat.generate mode=mentor_search generate_ms=%.0f refs=%s degraded=%s",
            (time.perf_counter() - started) * 1000,
            len(retrieval.references),
            generate_degraded,
        )
        return ReplyOutcome(
            reply=reply,
            references=list(retrieval.references),
            answer_basis=_answer_basis_for_search_reply(reply),
            no_relevant_info=False,
            suggested_replies=list(decision.suggested_replies),
            extra_degraded=generate_degraded,
        )

    if decision.mode == "mentor_search":
        # 检索已执行但无相关候选：资料不足说明 + 通用部分/澄清（不附引用）
        if llm_service.llm_configured():
            reply, extra = await _generate_short_reply(
                message, context, decision, knowledge_gap=True
            )
            # 固定文案属于澄清引导：与 SSE 同场景保持同一 answer_basis 与建议
            fallback = "general" in extra
            return ReplyOutcome(
                reply=reply,
                references=[],
                answer_basis="clarification" if fallback else "general",
                no_relevant_info=True,
                suggested_replies=(
                    list(NO_RESULT_SUGGESTED_REPLIES)
                    if fallback
                    else list(decision.suggested_replies)
                ),
                extra_degraded=extra,
            )
        return ReplyOutcome(
            reply=NO_RESULT_REPLY,
            references=[],
            answer_basis="clarification",
            no_relevant_info=True,
            suggested_replies=list(NO_RESULT_SUGGESTED_REPLIES),
            extra_degraded=["general"],
        )

    # general_reply / clarify：未执行导师检索，no_relevant_info 恒为 false（#132 §3）
    basis = "general" if decision.mode == "general_reply" else "clarification"
    if llm_service.llm_configured():
        reply, extra = await _generate_short_reply(
            message, context, decision, knowledge_gap=False
        )
    else:
        reply = GENERAL_FALLBACK_REPLY if basis == "general" else CLARIFY_FALLBACK_REPLY
        extra = ["general"]
    return ReplyOutcome(
        reply=reply,
        references=[],
        answer_basis=basis,
        no_relevant_info=False,
        suggested_replies=list(decision.suggested_replies),
        extra_degraded=extra,
    )


def _guidance_outcome_to_reply(guidance: chat_guidance.GuidanceOutcome) -> ReplyOutcome:
    """把引导轮结果适配为编排层统一的 `ReplyOutcome`（#131 接线辅助）。"""
    return ReplyOutcome(
        reply=guidance.reply,
        references=[],
        answer_basis=guidance.answer_basis,
        no_relevant_info=guidance.no_relevant_info,
        suggested_replies=list(guidance.suggested_replies),
        extra_degraded=list(guidance.degraded),
    )


def _build_interaction(
    suggested_replies: Sequence[str],
    reply_selection_mode: str,
    no_relevant_info: bool,
    guidance_state: Optional[dict],
) -> dict:
    """组装 `messages.interaction`（契约见 `app/models/chat_interaction.py`）。"""
    return {
        "schema_version": INTERACTION_SCHEMA_VERSION,
        "suggested_replies": list(suggested_replies),
        "reply_selection_mode": reply_selection_mode,
        "no_relevant_info": no_relevant_info,
        "guidance_state": guidance_state,
    }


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

        # ⑥′ 兴趣画像（P4-02 / #102）：读已确认标签 + 抽取候选；失败只降级不影响问答
        interests, interest_suggestions, interest_degraded = await _load_interest_profile(
            session, identity.user_id, message
        )

        # ⑥″ 引导决策（#131）：在 reply_decision 之前拦截引导轮次
        # （开场/探索/跳过/不确定/方向解释/条件确认）；未命中走既有链路。
        guidance_state = await conversation.load_guidance_state(
            session, session_id, identity.user_id
        )
        guidance = await chat_guidance.guidance_turn(
            message, context, guidance_state, interests=interests
        )
        if guidance is not None:
            # 引导轮：不检索、不附引用；提交点 C 写正文 + 完整 interaction
            outcome = _guidance_outcome_to_reply(guidance)
            degraded = interest_degraded + outcome.extra_degraded
            citations: List[dict] = []
            interaction = _build_interaction(
                outcome.suggested_replies,
                guidance.reply_selection_mode,
                outcome.no_relevant_info,
                guidance.next_state,
            )
            await conversation.append_message(
                session,
                session_id,
                "assistant",
                outcome.reply,
                identity.user_id,
                citations=citations,
                interaction=interaction,
            )
            await session.commit()

            elapsed_ms = (time.perf_counter() - started) * 1000
            logger.info(
                "chat.done session_id=%s mode=guidance/%s basis=%s message_len=%s "
                "context_msgs=%s refs=0 no_info=%s degraded=%s elapsed_ms=%.0f",
                session_id,
                (guidance_state or {}).get("phase", "-"),
                outcome.answer_basis,
                len(message),
                len(context),
                outcome.no_relevant_info,
                degraded,
                elapsed_ms,
            )
            return ok(
                {
                    "session_id": str(session_id),
                    "reply": outcome.reply,
                    "references": citations,
                    "no_relevant_info": outcome.no_relevant_info,
                    "answer_basis": outcome.answer_basis,
                    "suggested_replies": outcome.suggested_replies,
                    "reply_selection_mode": guidance.reply_selection_mode,
                    "interest_suggestions": interest_suggestions,
                }
            )

        # ⑦ 回复决策（#132）：JSON 与 SSE 共用入口；失败按服务失败，不回退原始 RAG
        decision_started = time.perf_counter()
        try:
            decision = await reply_decision.decide(message, context, interests=interests)
        except reply_decision.ReplyDecisionError as exc:
            await session.rollback()
            logger.warning("chat.decision_failed session_id=%s error=%s", session_id, exc)
            raise HTTPException(status_code=503, detail=DECISION_FAILED_MESSAGE) from exc
        decision_degraded = ["decision"] if decision.degraded else []
        decision_ms = (time.perf_counter() - decision_started) * 1000

        # ⑧–⑨ 检索（仅 mentor_search）：决策检索串 + 兴趣融合兜底（问题优先）
        retrieval: Optional[RagRetrieval] = None
        if decision.mode == "mentor_search":
            search_query = interest_hints.fuse_interests(
                decision.search_query, message, list(interests)
            )
            retrieval = await _retrieve(session, search_query)
            logger.info(
                "chat.rag decision_ms=%.0f retrieve_ms=%.0f rerank_ms=%.0f "
                "candidates=%s degraded=%s no_info=%s",
                decision_ms,
                retrieval.metrics.get("retrieve_ms", 0.0),
                retrieval.metrics.get("rerank_ms", 0.0),
                retrieval.candidates,
                retrieval.degraded,
                not retrieval.chosen,
            )

        # ⑩ 生成：三条回复路径共用（正文、answer_basis、no_relevant_info、建议问题）
        outcome = await _generate_reply(message, context, decision, retrieval)
        references = outcome.references
        degraded = (
            interest_degraded
            + decision_degraded
            + (retrieval.degraded if retrieval else [])
            + outcome.extra_degraded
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
                outcome.no_relevant_info = not references
                if references:
                    outcome.reply = MockGenerator().generate(
                        message, [visible_by_id[ref.mentor_id] for ref in references]
                    )
                    outcome.answer_basis = _answer_basis_for_search_reply(outcome.reply)
                else:
                    # 引用被全部下架：无知识库依据，按无结果澄清引导回包
                    outcome.reply = NO_RESULT_REPLY
                    outcome.answer_basis = "clarification"
                    outcome.suggested_replies = list(NO_RESULT_SUGGESTED_REPLIES)
                degraded.append('visibility')

        # ⑪ 提交点 C：assistant 回答与引用一并落库（无知识库依据时 citations 为空数组）。
        # #131：每条成功 assistant 都写完整 interaction；引导被短路/未激活时
        # guidance_state 显式为 None（历史读取据此返回 null，不回溯旧状态）。
        citations = [ref.model_dump() for ref in references]
        interaction = _build_interaction(
            outcome.suggested_replies,
            "single",
            outcome.no_relevant_info,
            None,
        )
        await conversation.append_message(
            session,
            session_id,
            "assistant",
            outcome.reply,
            identity.user_id,
            citations=citations,
            interaction=interaction,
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
        "chat.done session_id=%s mode=%s basis=%s message_len=%s context_msgs=%s "
        "refs=%s no_info=%s degraded=%s elapsed_ms=%.0f",
        session_id,
        decision.mode,
        outcome.answer_basis,
        len(message),
        len(context),
        len(references),
        outcome.no_relevant_info,
        degraded,
        elapsed_ms,
    )

    return ok(
        {
            "session_id": str(session_id),
            "reply": outcome.reply,
            "references": citations,
            "no_relevant_info": outcome.no_relevant_info,
            # #132 §3：本轮回答依据与建议问题（前端按可选字段降级兼容）
            "answer_basis": outcome.answer_basis,
            "suggested_replies": outcome.suggested_replies,
            # #131：非引导轮默认 single；引导轮已在上面提前返回时带上实际模式
            "reply_selection_mode": "single",
            # P4-02 / #102：候选兴趣（词表命中 − 已确认），只建议不写库；
            # 字段缺失或为空时前端按普通对话处理（api.md §3/§4.4）
            "interest_suggestions": interest_suggestions,
        }
    )


# ---------------------------------------------------------------------------
# P4-03：流式最终生成 `POST /api/chat/stream`
#
# 协议（`api.md` §3.2）：`meta → delta* → done`；任何失败发 `error` 后终止。
# 开流前（鉴权/参数/会话/检索）失败仍按 JSON 信封返回 HTTP 状态码；开流后
# 只能以 `error` 事件表达失败，半截正文不落库、不发 `done`。
#
# 事务（`backend_architecture.md` §10）：
#   提交点 A（会话）→ 提交点 B（user 消息）→ 检索短事务（结束即释放）
#   → 生成（不持有任何数据库会话）→ 复核可见性 → 提交点 C（assistant+引用）
#   → `done`。与 `POST /api/chat` 的差别：C 由流生成器在短会话内提交，
#   `done` 严格在提交之后发送。

STREAM_MEDIA_TYPE = "text/event-stream; charset=utf-8"
STREAM_RESPONSE_HEADERS = {
    "Cache-Control": "no-store",
    "Connection": "keep-alive",
    # 反向代理（nginx 等）默认整段缓冲 SSE；显式关闭，保证 delta 逐段到达浏览器
    "X-Accel-Buffering": "no",
}
# 未配置 LLM 的环境用 Mock 文案分片，保证流式路径可本地/演示联调
STREAM_MOCK_CHUNK_CHARS = 40

_StreamErrorSpec = Tuple[str, str]
STREAM_ERR_GENERATION: _StreamErrorSpec = ("generation_failed", "生成中断，请重试")
STREAM_ERR_EMPTY: _StreamErrorSpec = ("empty_generation", "生成结果为空，请重试")
STREAM_ERR_VISIBILITY: _StreamErrorSpec = (
    "visibility_changed",
    "引用的导师条目已下架，请重新提问",
)
STREAM_ERR_STORAGE: _StreamErrorSpec = ("storage_failed", DB_UNAVAILABLE_MESSAGE)
STREAM_ERR_INTERNAL: _StreamErrorSpec = ("internal_error", "服务器内部错误，请稍后再试")


def _sse_event(event: str, data: dict) -> str:
    """编码一帧 SSE：`event:` + 单行 `data:` JSON + 空行。

    JSON 序列化会转义换行，保证 `data` 恒为单行（SSE 按行分帧）；中文不
    转义，UTF-8 原样输出。跨网络分片由客户端按空行重组（见 `api.md` §3.2）。
    """
    payload = json.dumps(data, ensure_ascii=False, separators=(",", ":"))
    return f"event: {event}\ndata: {payload}\n\n"


def _chunk_text(text: str, size: int = STREAM_MOCK_CHUNK_CHARS) -> List[str]:
    """Mock 文案分片：按固定字符数切段（不足一段时返回单段）。"""
    if not text:
        return [""]
    return [text[i : i + size] for i in range(0, len(text), size)]


async def _client_disconnected(request: Request) -> bool:
    """客户端是否已断开；检测本身失败时按未断开处理（不中断生成）。"""
    try:
        return await request.is_disconnected()
    except Exception:  # noqa: BLE001 - 断连探测失败不等于断连
        return False


@dataclass
class StreamPlan:
    """开流前完成的副作用、决策与检索结果；生成阶段不再依赖数据库会话。"""

    session_id: Any
    user_id: Any
    message: str
    context: List[ContextMessage]
    decision: ReplyDecision
    retrieval: Optional[RagRetrieval]
    degraded: List[str]
    interest_suggestions: List[str] = field(default_factory=list)
    interests: List[str] = field(default_factory=list)
    # #131：引导轮命中时非空（此时 decision/retrieval 为占位值，不使用）
    guidance: Optional[chat_guidance.GuidanceOutcome] = None
    guidance_selection_mode: str = "single"

    @property
    def no_relevant_info(self) -> bool:
        if self.guidance is not None:
            return self.guidance.no_relevant_info
        # 仅当本轮执行了导师检索且无相关资料（#132 §3）；未检索恒为 false
        return self.decision.mode == "mentor_search" and not (
            self.retrieval and self.retrieval.references
        )


def _restrict_to_visible(retrieval: RagRetrieval, visible_ids: set) -> None:
    """把检索结果限制在仍可见（approved）的条目内（开流前/终检共用）。"""
    retrieval.chosen = [
        pick for pick in retrieval.chosen if pick.mentor_id in visible_ids
    ]
    retrieval.references = [
        ref for ref in retrieval.references if ref.mentor_id in visible_ids
    ]


async def _visible_reference_ids(
    session: AsyncSession, references: Sequence[Reference]
) -> set:
    """复核引用条目当前是否仍为 approved（只读，不加锁：生成期间不能持锁）。"""
    if not references:
        return set()
    rows = await session.execute(
        select(MentorORM.id).where(
            MentorORM.id.in_([ref.mentor_id for ref in references]),
            MentorORM.status == "approved",
        )
    )
    return set(rows.scalars())


async def _prepare_stream(
    message: str, raw_session_id: str, identity: Identity
) -> StreamPlan:
    """开流前完成：会话解析（A）、user 消息（B）、检索与开流前可见性复核。

    三段都是短事务，结束即释放——生成期间不持有任何数据库会话（任务红线）。
    失败在这里抛 `HTTPException`，端点尚未返回 200，错误按 JSON 信封下发。
    """
    factory = get_session_factory()

    # 提交点 A + B：与 `POST /api/chat` 完全一致（归属校验 → 续期/创建 → 落 user 消息）
    async with factory() as session:
        try:
            if raw_session_id:
                session_id = await conversation.touch_session(
                    session, raw_session_id, identity.user_id
                )
            else:
                session_id = await conversation.create_session(
                    session, identity.user_id
                )
            await session.commit()

            history = await conversation.load_context(
                session, session_id, identity.user_id
            )
            context = conversation.truncate_context(history)

            await conversation.append_message(
                session, session_id, "user", message, identity.user_id
            )
            await session.commit()

            # 兴趣画像（P4-02 / #102）：读已确认标签 + 抽取候选；失败只降级不影响问答
            interests, interest_suggestions, interest_degraded = (
                await _load_interest_profile(session, identity.user_id, message)
            )

            # 引导状态（#131）：在 session 关闭前读取（只读，不提交）
            guidance_state = await conversation.load_guidance_state(
                session, session_id, identity.user_id
            )
        except conversation.SessionExpired as exc:
            await session.rollback()
            raise HTTPException(
                status_code=410, detail=SESSION_EXPIRED_MESSAGE
            ) from exc
        except conversation.SessionForbidden as exc:
            await session.rollback()
            raise HTTPException(
                status_code=403, detail=SESSION_FORBIDDEN_MESSAGE
            ) from exc
        except (SQLAlchemyError, OSError) as exc:
            await session.rollback()
            logger.warning("chat.stream.prepare_unavailable error=%s", exc)
            raise HTTPException(
                status_code=503, detail=DB_UNAVAILABLE_MESSAGE
            ) from exc

    # 引导决策（#131）：开流前、reply_decision 之前；命中则短路决策与检索
    # （guidance_state 已在上面的 session 块内读取）
    guidance = await chat_guidance.guidance_turn(
        message, context, guidance_state, interests=interests
    )
    if guidance is not None:
        return StreamPlan(
            session_id=session_id,
            user_id=identity.user_id,
            message=message,
            context=context,
            decision=ReplyDecision(
                mode="clarify",
                search_query="",
                degraded=True,
                degrade_reason="superseded_by_guidance",
            ),
            retrieval=None,
            degraded=list(interest_degraded) + list(guidance.degraded),
            interest_suggestions=interest_suggestions,
            interests=list(interests),
            guidance=guidance,
            guidance_selection_mode=guidance.reply_selection_mode,
        )

    # 回复决策（#132）：开流前执行，失败按 JSON 信封返回（不发成功流、不落 assistant）
    try:
        decision = await reply_decision.decide(message, context, interests=interests)
    except reply_decision.ReplyDecisionError as exc:
        logger.warning("chat.stream.decision_failed error=%s", exc)
        raise HTTPException(status_code=503, detail=DECISION_FAILED_MESSAGE) from exc
    degraded = list(interest_degraded)
    if decision.degraded:
        degraded.append("decision")

    # 检索（仅 mentor_search；只读短事务）：结束前复核可见性并 rollback 释放
    retrieval: Optional[RagRetrieval] = None
    if decision.mode == "mentor_search":
        search_query = interest_hints.fuse_interests(
            decision.search_query, message, list(interests)
        )
        try:
            async with factory() as session:
                retrieval = await _retrieve(session, search_query)
                if retrieval.references:
                    visible = await _visible_reference_ids(session, retrieval.references)
                    wanted = {ref.mentor_id for ref in retrieval.references}
                    if visible != wanted:
                        _restrict_to_visible(retrieval, visible)
                        degraded.append("visibility")
                        logger.info(
                            "chat.stream.preflight_visibility refs=%s visible=%s",
                            len(wanted),
                            len(visible),
                        )
                # 快照生成层输入：rollback 会让 ORM 实例过期并脱管，生成阶段只能用纯数据
                retrieval.mentor_views = [
                    _mentor_view(retrieval.by_id[pick.mentor_id].mentor)
                    for pick in retrieval.chosen
                    if pick.mentor_id in retrieval.by_id
                ]
                await session.rollback()
        except (SQLAlchemyError, OSError) as exc:
            logger.warning("chat.stream.retrieve_unavailable error=%s", exc)
            raise HTTPException(
                status_code=503, detail=DB_UNAVAILABLE_MESSAGE
            ) from exc

    return StreamPlan(
        session_id=session_id,
        user_id=identity.user_id,
        message=message,
        context=context,
        decision=decision,
        retrieval=retrieval,
        degraded=degraded,
        interest_suggestions=interest_suggestions,
        interests=list(interests),
    )


def _stream_error(plan: StreamPlan, spec: _StreamErrorSpec) -> dict:
    """`error` 事件载荷：稳定机器码 + 可读中文原因 + 会话标识。"""
    code, message = spec
    return {
        "code": code,
        "message": message,
        "session_id": str(plan.session_id),
        "retryable": True,
    }


async def _event_stream(
    plan: StreamPlan, request: Request
) -> AsyncIterator[str]:
    """SSE 事件生成器：`meta → delta* → (commit C) → done`，失败发 `error` 终止。

    #132：按开流前决策分三条生成路径，与 JSON 回包同语义——
    - mentor_search + 有相关候选：流式生成（当前原话 + 近期上下文 + 知识库候选）；
    - mentor_search + 无相关候选 / general_reply / clarify：短回复路径
      （LLM 流式或固定文案单段 delta），不附引用、不落 citations。
    """
    started = time.perf_counter()
    degraded = list(plan.degraded)
    parts: List[str] = []
    suggested = list(plan.decision.suggested_replies)
    selection_mode = "single"
    yield _sse_event("meta", {"session_id": str(plan.session_id)})

    if plan.guidance is not None:
        # #131 引导轮：正文单段 delta（模板文案已完整，无需真实增量）；
        # 提交点 C 写正文 + 完整 interaction；done 带选项与选择模式
        guidance = plan.guidance
        selection_mode = plan.guidance_selection_mode
        suggested = list(guidance.suggested_replies)
        if await _client_disconnected(request):
            logger.info(
                "chat.stream_aborted session_id=%s reason=client_disconnect",
                plan.session_id,
            )
            return
        parts.append(guidance.reply)
        yield _sse_event("delta", {"text": guidance.reply})

        reply = "".join(parts)
        if not reply.strip():
            yield _sse_event("error", _stream_error(plan, STREAM_ERR_EMPTY))
            return

        citations: List[dict] = []
        factory = get_session_factory()
        try:
            async with factory() as session:
                interaction = _build_interaction(
                    suggested,
                    selection_mode,
                    guidance.no_relevant_info,
                    guidance.next_state,
                )
                await conversation.append_message(
                    session,
                    plan.session_id,
                    "assistant",
                    reply,
                    plan.user_id,
                    citations=citations,
                    interaction=interaction,
                )
                await session.commit()
        except (SQLAlchemyError, OSError) as exc:
            logger.warning("chat.stream.persist_unavailable error=%s", exc)
            yield _sse_event("error", _stream_error(plan, STREAM_ERR_STORAGE))
            return

        yield _sse_event(
            "done",
            {
                "session_id": str(plan.session_id),
                "references": citations,
                "no_relevant_info": plan.no_relevant_info,
                "degraded": sorted(set(degraded)),
                "answer_basis": guidance.answer_basis,
                "suggested_replies": suggested,
                "reply_selection_mode": selection_mode,
                "interest_suggestions": list(plan.interest_suggestions),
            },
        )
        elapsed_ms = (time.perf_counter() - started) * 1000
        logger.info(
            "chat.stream_done session_id=%s mode=guidance basis=%s message_len=%s "
            "refs=0 no_info=%s degraded=%s reply_chars=%s elapsed_ms=%.0f",
            plan.session_id,
            guidance.answer_basis,
            len(plan.message),
            plan.no_relevant_info,
            sorted(set(degraded)),
            len(reply),
            elapsed_ms,
        )
        return

    search_reply = (
        plan.decision.mode == "mentor_search"
        and plan.retrieval is not None
        and bool(plan.retrieval.references)
    )

    if search_reply:
        # 路径 A：导师检索（有相关候选）
        used_llm = False
        if llm_service.llm_configured():
            try:
                messages = build_generation_messages(
                    plan.message,
                    plan.retrieval.mentors,
                    render_history(plan.context),
                )
                async for text in llm_service.stream_chat_completion(messages):
                    if not text:
                        continue
                    if await _client_disconnected(request):
                        logger.info(
                            "chat.stream_aborted session_id=%s reason=client_disconnect",
                            plan.session_id,
                        )
                        return
                    used_llm = True
                    parts.append(text)
                    yield _sse_event("delta", {"text": text})
            except llm_service.LLMError as exc:
                if used_llm:
                    # 已有正文流出：不能静默换内容，明确终止且不落库
                    # （半截不得显示为成功）
                    logger.warning(
                        "chat.stream.generation_failed session_id=%s error=%s",
                        plan.session_id,
                        exc,
                    )
                    yield _sse_event("error", _stream_error(plan, STREAM_ERR_GENERATION))
                    return
                # 首 token 前失败：沿用冻结降级矩阵，改走 Mock 分片并标记降级
                logger.warning(
                    "chat.stream.llm_unavailable_before_first_token error=%s", exc
                )
        if not used_llm:
            degraded.append("generate")
            mock_reply = MockGenerator().generate(
                plan.message, plan.retrieval.mentors
            )
            for text in _chunk_text(mock_reply):
                if await _client_disconnected(request):
                    logger.info(
                        "chat.stream_aborted session_id=%s reason=client_disconnect",
                        plan.session_id,
                    )
                    return
                parts.append(text)
                yield _sse_event("delta", {"text": text})
    else:
        # 路径 B/C/无结果：短回复（general / clarify / 资料不足说明）
        if plan.decision.mode == "mentor_search":
            knowledge_gap = True
        else:
            knowledge_gap = False
        if knowledge_gap or plan.decision.mode == "general_reply":
            messages = build_general_messages(
                plan.message,
                history=render_history(plan.context),
                intent_summary=plan.decision.intent_summary,
                knowledge_gap=knowledge_gap,
            )
        else:
            messages = build_clarify_messages(
                plan.message,
                history=render_history(plan.context),
                intent_summary=plan.decision.intent_summary,
            )
        used_llm = False
        if llm_service.llm_configured():
            try:
                async for text in llm_service.stream_chat_completion(messages):
                    if not text:
                        continue
                    if await _client_disconnected(request):
                        logger.info(
                            "chat.stream_aborted session_id=%s reason=client_disconnect",
                            plan.session_id,
                        )
                        return
                    used_llm = True
                    parts.append(text)
                    yield _sse_event("delta", {"text": text})
            except llm_service.LLMError as exc:
                if used_llm:
                    logger.warning(
                        "chat.stream.generation_failed session_id=%s error=%s",
                        plan.session_id,
                        exc,
                    )
                    yield _sse_event("error", _stream_error(plan, STREAM_ERR_GENERATION))
                    return
                logger.warning(
                    "chat.stream.short_reply_llm_unavailable error=%s", exc
                )
        if not used_llm:
            # #132 §5：已确定为通用/澄清/无结果的，LLM 不可用时回退固定文案并标记降级
            degraded.append("general")
            if plan.decision.mode == "mentor_search":
                fallback = NO_RESULT_REPLY
                suggested = list(NO_RESULT_SUGGESTED_REPLIES)
            elif plan.decision.mode == "general_reply":
                fallback = GENERAL_FALLBACK_REPLY
            else:
                fallback = CLARIFY_FALLBACK_REPLY
            for text in _chunk_text(fallback):
                if await _client_disconnected(request):
                    logger.info(
                        "chat.stream_aborted session_id=%s reason=client_disconnect",
                        plan.session_id,
                    )
                    return
                parts.append(text)
                yield _sse_event("delta", {"text": text})

    reply = "".join(parts)
    if not reply.strip():
        logger.warning("chat.stream.empty_generation session_id=%s", plan.session_id)
        yield _sse_event("error", _stream_error(plan, STREAM_ERR_EMPTY))
        return

    # 客户端已断开：不再落库（未完成正文不写成助手回复），静默结束
    if await _client_disconnected(request):
        logger.info(
            "chat.stream_aborted session_id=%s reason=client_disconnect_before_persist",
            plan.session_id,
        )
        return

    # 提交点 C：生成结束后的短会话——先终检可见性，再写 assistant + citations
    citations: List[dict] = []
    references = plan.retrieval.references if search_reply else []
    factory = get_session_factory()
    try:
        async with factory() as session:
            if references:
                visible = await _visible_reference_ids(session, references)
                if visible != {ref.mentor_id for ref in references}:
                    # 生成中条目下架：正文已流出无法撤回 → 终止且不落库
                    await session.rollback()
                    logger.warning(
                        "chat.stream.visibility_changed session_id=%s refs=%s visible=%s",
                        plan.session_id,
                        len(references),
                        len(visible),
                    )
                    yield _sse_event(
                        "error", _stream_error(plan, STREAM_ERR_VISIBILITY)
                    )
                    return
            citations = [ref.model_dump() for ref in references]
            interaction = _build_interaction(
                suggested,
                "single",
                plan.no_relevant_info,
                None,  # #131：非引导轮显式 guidance_state=None（不回溯旧状态）
            )
            await conversation.append_message(
                session,
                plan.session_id,
                "assistant",
                reply,
                plan.user_id,
                citations=citations,
                interaction=interaction,
            )
            await session.commit()
    except (SQLAlchemyError, OSError) as exc:
        logger.warning("chat.stream.persist_unavailable error=%s", exc)
        yield _sse_event("error", _stream_error(plan, STREAM_ERR_STORAGE))
        return

    # done 严格在提交点 C 之后：客户端收到 done 即可从历史读到完整正文与引用
    if search_reply:
        answer_basis = _answer_basis_for_search_reply(reply)
    elif plan.decision.mode == "mentor_search":
        # 检索执行但无相关资料：LLM 续答为通用说明；固定文案降级为澄清引导
        answer_basis = "clarification" if "general" in degraded else "general"
    else:
        answer_basis = (
            "general" if plan.decision.mode == "general_reply" else "clarification"
        )
    yield _sse_event(
        "done",
        {
            "session_id": str(plan.session_id),
            "references": citations,
            "no_relevant_info": plan.no_relevant_info,
            "degraded": sorted(set(degraded)),
            # #132 §3：与 JSON 回包同字段同语义（api.md §3/§3.2）
            "answer_basis": answer_basis,
            "suggested_replies": suggested,
            # #131：与 JSON 回包同字段（引导轮带实际模式，其余 single）
            "reply_selection_mode": "single",
            # P4-02 / #102：与 JSON 回包同字段同语义（api.md §3/§3.2/§4.4）
            "interest_suggestions": list(plan.interest_suggestions),
        },
    )
    elapsed_ms = (time.perf_counter() - started) * 1000
    logger.info(
        "chat.stream_done session_id=%s mode=%s basis=%s message_len=%s "
        "context_msgs=%s refs=%s no_info=%s degraded=%s reply_chars=%s elapsed_ms=%.0f",
        plan.session_id,
        plan.decision.mode,
        answer_basis,
        len(plan.message),
        len(plan.context),
        len(citations),
        plan.no_relevant_info,
        sorted(set(degraded)),
        len(reply),
        elapsed_ms,
    )


@router.post("/stream")
async def chat_stream(
    request: Request,
    payload: ChatRequest,
    identity: Identity = Depends(require_identity),
    _origin: None = Depends(require_trusted_origin),
    _rate_limit: None = Depends(chat_rate_limit),
) -> StreamingResponse:
    """发送用户消息，正文以 SSE 逐段返回（P4-03；请求体与 `/api/chat` 一致）。

    鉴权顺序与 `/api/chat` 相同：身份（401）→ 来源（403）→ 频控（429）→
    参数（400/422）→ 会话（403/410）→ 检索（503）。这些失败发生在开流前，
    仍按 JSON 信封返回状态码；开流后失败只能用 `error` 事件表达。

    注意不注入 `get_db_session`：FastAPI 的 yield 依赖在返回 StreamingResponse
    时即清理，而流生成器要到响应体阶段才执行；数据库会话由 `_prepare_stream`
    与 `_event_stream` 各自开短会话，生成期间不持有任何数据库会话。
    """
    message = _normalize_message(payload.message)
    raw_session_id = (payload.session_id or "").strip()
    plan = await _prepare_stream(message, raw_session_id, identity)
    return StreamingResponse(
        _safe_event_stream(plan, request),
        media_type=STREAM_MEDIA_TYPE,
        headers=STREAM_RESPONSE_HEADERS,
    )


async def _safe_event_stream(
    plan: StreamPlan, request: Request
) -> AsyncIterator[str]:
    """`_event_stream` 的兜底包装：未预期异常转为 `error(internal_error)`。

    已知失败路径（生成/可见性/落库）在 `_event_stream` 内各自发对应 `error`；
    这里只兜“没料到的异常”——开流后无法再改 HTTP 状态码，静默断流会让
    客户端把半截当作网络抖动，必须显式发 `error` 终止（api.md §3.2）。
    `asyncio.CancelledError`（客户端断开）是 BaseException，不会被吞。
    """
    stream = _event_stream(plan, request)
    try:
        async for frame in stream:
            yield frame
    except Exception as exc:  # noqa: BLE001 - 未知失败必须显式终止，不无声断流
        logger.warning(
            "chat.stream.internal_error session_id=%s error=%s",
            plan.session_id,
            exc,
        )
        try:
            yield _sse_event("error", _stream_error(plan, STREAM_ERR_INTERNAL))
        except Exception:  # noqa: BLE001 - 连接已断时发不出 error 属预期
            pass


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
    - `title`：首条有效用户消息按码点截断至 30 字，无有效首问为空字符串；
      `last_message` 仍是最后一条消息预览，两者相互独立；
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
                    "title": row.title,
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
                    # #131 / B：interaction 回读（旧消息缺省时为默认值）
                    "suggested_replies": message.suggested_replies,
                    "reply_selection_mode": message.reply_selection_mode,
                    "no_relevant_info": message.no_relevant_info,
                    "created_at": _isoformat(message.created_at),
                }
                for message in messages
            ],
            "total": total,
            "page": page,
            "page_size": page_size,
        }
    )
