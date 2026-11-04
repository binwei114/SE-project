"""AI 对话路由（RAG 管线）。"""

from typing import Optional

from fastapi import APIRouter, HTTPException, Depends
from pydantic import BaseModel, Field

from app.models.mentor import Mentor
from app.services.retriever import KeywordRetriever
from app.services.generator import LLMGenerator, MockGenerator
from app.core.config import settings
from app.data.seed_data import SEED_MENTORS
from app.data.mentor_repository import get_repository

router = APIRouter(prefix="/api/chat", tags=["chat"])


class ChatRequest(BaseModel):
    message: str = Field(..., min_length=1, description="用户提问")
    session_id: Optional[str] = Field(
        default=None, description="会话 ID（可选，为未来多轮对话预留）"
    )


class Reference(BaseModel):
    mentor_id: int
    mentor_name: str
    field: str
    snippet: str
    url: str


class ChatResponse(BaseModel):
    code: int = 0
    message: str = "ok"
    data: dict


def _build_references(mentors: list[Mentor]) -> list[dict]:
    """从检索结果组装出处信息。"""
    refs = []
    for m in mentors:
        # 优先使用研究方向作为 snippet 字段
        snippet = ""
        if m.research_directions:
            snippet = f"研究方向：{', '.join(m.research_directions)}"
        elif m.topics:
            snippet = f"课题：{', '.join(m.topics[:2])}"
        elif m.description:
            snippet = m.description[:100]

        refs.append(
            Reference(
                mentor_id=m.id,
                mentor_name=m.name,
                field="research_directions",
                snippet=snippet,
                url=f"/mentors/{m.id}",
            ).model_dump()
        )
    return refs


@router.post("", response_model=ChatResponse)
def chat(request: ChatRequest, repo=Depends(get_repository)) -> ChatResponse:
    """发送用户消息，返回 AI 回答及引用的知识库出处。

    流程：问题 → 检索 → 生成 → 出处组装。
    未配置 LLM/embedding key 时自动降级为 mock 实现。
    """
    if not request.message or not request.message.strip():
        raise HTTPException(status_code=400, detail="message 不能为空")

    # 检索层
    mentors = SEED_MENTORS if settings.USE_SEED_DATA else [Mentor(**m) for m in repo.list(1, 100000)['items']]
    retriever = KeywordRetriever(mentors)
    top_k = len(mentors)  # 第一阶段返回所有匹配项
    references: list[Mentor] = retriever.retrieve(request.message, top_k=top_k)

    # 生成层
    if settings.LLM_API_KEY and settings.LLM_API_BASE and settings.LLM_MODEL:
        generator = LLMGenerator(settings.LLM_API_KEY, settings.LLM_API_BASE, settings.LLM_MODEL)
    else:
        generator = MockGenerator()
    reply = generator.generate(request.message, references)

    if not settings.USE_SEED_DATA:
        visible = {m['id'] for m in repo.list(1, 100000)['items']}
        if any(m.id not in visible for m in references):
            references = [m for m in references if m.id in visible]
            reply = MockGenerator().generate(request.message, references)

    # 组装响应
    no_relevant_info = len(references) == 0
    if no_relevant_info:
        reply = "知识库中暂无相关信息"

    return ChatResponse(
        code=0,
        message="ok",
        data={
            "session_id": request.session_id or "",
            "reply": reply,
            "references": _build_references(references),
            "no_relevant_info": no_relevant_info,
        },
    )
