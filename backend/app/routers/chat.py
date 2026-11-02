"""AI 对话路由：会话管理 + 编排入口（对齐 `docs/spec/api.md` §3）。

职责边界（见 `docs/spec/phase2/conversation_and_chat_backend_1.md`）：

- 本文件**只做编排**：频控 → 校验 → 会话 → 上下文 → RAG（当前空出）→ 落库 → 信封；
- 会话/消息读写只经 `app.services.conversation`，本层不写 SQL；
- **RAG 尚未接入**：见 `_rag_placeholder()`，当前固定返回 `知识库中暂无相关信息`；
- 持久化（user / assistant 消息与 `citations`）在本层完成，**不散落进 RAG 各服务**。
"""

from __future__ import annotations

import logging
import time
from typing import List, Optional, Sequence, Tuple

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.errors import ok
from app.db.session import get_db_session
from app.dependencies import chat_rate_limit
from app.services import conversation
from app.services.conversation import ContextMessage

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/chat", tags=["chat"])

# 无检索结果时的固定回答（`api.md` §3：不允许编造）
NO_RELEVANT_INFO_REPLY = "知识库中暂无相关信息"
DB_UNAVAILABLE_MESSAGE = "知识库暂时不可用，请稍后再试"
SESSION_EXPIRED_MESSAGE = "会话已失效，请开启新会话"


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


def _rag_placeholder(
    context: Sequence[ContextMessage], message: str
) -> Tuple[str, List[Reference], bool]:
    """RAG 空位（人工标注，非缺陷）。

    契约与接入顺序见 `conversation_and_chat_backend_1.md` §7.3 的 ⑦–⑩。
    本任务按组内决定**完全空出** RAG：不构造检索、不调用 LLM，固定返回"暂无相关信息"，
    以保证会话、频控、信封与**持久化**逻辑可独立验收；接入时只替换本函数内部。

    接入清单（保持本层不改动）：
      1. 意图总结：`app/services/query_rewriter.py`（多轮上下文 + 当前问题 → search_query）
      2. 向量检索：`app/services/embedding.py` + `app/data/vector_store.py`
         （`PgVectorStore.search(K=settings.RAG_RECALL_K)`；embedding 不可用降级关键词）
      3. 重排：`app/services/reranker.py`（取前 `settings.RAG_RETURN_K`，复核 `status="approved"`）
      4. 生成：`app/services/generator.py`（失败降级 `MockGenerator`）

    约束：上述服务**不得**写 `sessions` / `messages`（持久化只在本路由，见 §3）。
    """
    _ = (context, message)  # 预留参数，接入时使用
    return NO_RELEVANT_INFO_REPLY, [], True


@router.post("")
async def chat(
    request: ChatRequest,
    _rate_limit: None = Depends(chat_rate_limit),
    session: AsyncSession = Depends(get_db_session),
) -> dict:
    """发送用户消息，返回 AI 回答及知识库出处。

    编排顺序（`conversation_and_chat_backend_1.md` §7.3）：
    频控 → 校验 → 会话（创建/续期，过期 410）→ 提交A → 读上下文+截断
    → 提交B（user 消息）→ RAG（当前空出）→ 提交C（assistant 消息 + citations）→ 信封。
    """
    started = time.perf_counter()
    message = _normalize_message(request.message)

    try:
        # ③ 会话解析：空/未传 → 新建；否则续期（不存在、过期、非法 id → 410）
        raw_session_id = (request.session_id or "").strip()
        if raw_session_id:
            try:
                session_id = await conversation.touch_session(session, raw_session_id)
            except conversation.SessionExpired as exc:
                raise HTTPException(status_code=410, detail=SESSION_EXPIRED_MESSAGE) from exc
        else:
            session_id = await conversation.create_session(session)

        # ④ 提交点 A：会话创建/续期先落库（避免 LLM 长耗时期间持有事务）
        await session.commit()

        # ⑤ 读历史并截断（截断只影响后续送入 RAG 的上下文，不删库）
        history = await conversation.load_context(session, session_id)
        context = conversation.truncate_context(history)

        # ⑥ 提交点 B：用户提问先落库（RAG 失败也可追溯）
        await conversation.append_message(session, session_id, "user", message)
        await session.commit()

        # ⑦–⑩ RAG：当前空出，固定返回无结果（接入点见 _rag_placeholder）
        reply, references, no_relevant_info = _rag_placeholder(context, message)

        # ⑪ 提交点 C：assistant 回答与引用一并落库（无结果时 citations 为空数组）
        citations = [ref.model_dump() for ref in references]
        await conversation.append_message(
            session, session_id, "assistant", reply, citations=citations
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
        "chat.done session_id=%s message_len=%s context_msgs=%s refs=%s no_info=%s elapsed_ms=%.0f",
        session_id,
        len(message),
        len(context),
        len(references),
        no_relevant_info,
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
