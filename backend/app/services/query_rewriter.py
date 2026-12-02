"""LLM 上下文总结 / 查询改写（RAG 计划步骤 3，`backend_RAG开发计划.md` §2）。

- 输入：截断后的会话上下文（`conversation.ContextMessage` 形状的对象序列）+ 当前消息；
- 输出：`RewriteResult`（`intent_summary` / `constraints` / `search_query`）；
- 严格 JSON；LLM 不可用或解析失败 → 降级为用原始 `message` 作 `search_query`
  （冻结规则，见 RAG 计划 §5 降级总表），响应结构不变。
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from typing import Any, Sequence, Tuple

from app.services import llm

logger = logging.getLogger(__name__)

_SYSTEM_PROMPT = (
    "你是对话上下文压缩器，服务于高校导师检索。任务：把多轮对话压缩为一条高信噪比的"
    "检索意图，聚合分散在多轮中的显式与隐式偏好，而不是逐字复述历史。\n"
    "用户画像中的已确认兴趣只在当前问题未指明研究方向时作为补充偏好聚合；"
    "当前问题明确指明方向时以问题为准，忽略画像。\n"
    "只输出一个 JSON 对象，禁止输出任何解释、前后缀文字或代码围栏。字段定义：\n"
    '- "intent_summary": 字符串，用户需求/兴趣的一句话客观概括；\n'
    '- "constraints": 字符串数组，用户的显式偏好与排除项，没有则为空数组；\n'
    '- "search_query": 字符串，供向量检索的紧凑检索串，保留领域/方向关键语，'
    "去掉口语与虚词。"
)


@dataclass(frozen=True)
class RewriteResult:
    """总结结果；`degraded=True` 表示走了「原始 message 检索」降级。"""

    search_query: str
    intent_summary: str = ""
    constraints: Tuple[str, ...] = ()
    degraded: bool = False
    degrade_reason: str = ""


def _render_history(context: Sequence[Any]) -> str:
    """把上下文渲染进 prompt；assistant 轮附带其引用过的导师名（兴趣累积线索）。"""
    lines = []
    for msg in context:
        role = getattr(msg, "role", "user")
        content = str(getattr(msg, "content", "") or "")
        line = f"{role}: {content}"
        names = []
        for citation in getattr(msg, "citations", None) or []:
            name = citation.get("mentor_name") if isinstance(citation, dict) else None
            if name:
                names.append(str(name))
        if names:
            line += f"（引用导师：{'、'.join(dict.fromkeys(names))}）"
        lines.append(line)
    return "\n".join(lines) if lines else "（无）"


def _build_messages(
    context: Sequence[Any], message: str, interests: Sequence[str] | None = None
) -> list:
    user_content = f"【历史对话】\n{_render_history(context)}\n\n【当前问题】\n{message}"
    if interests:
        user_content += f"\n\n【用户画像·已确认兴趣】\n{'、'.join(interests)}"
    return [
        {"role": "system", "content": _SYSTEM_PROMPT},
        {"role": "user", "content": user_content},
    ]


async def summarize(
    context: Sequence[Any], message: str, interests: Sequence[str] | None = None
) -> RewriteResult:
    """多轮上下文 + 当前消息（可选已确认兴趣画像）→ 检索意图；失败降级为原始 `message`。

    `interests` 为 #96 确认保存的跨会话画像（P4-02 / #102）：仅在当前问题
    未指明方向时参与聚合（问题优先）；LLM 不可用的降级路径不使用画像，
    由调用方在检索串上做确定性融合兜底。
    """
    if not llm.llm_configured():
        return RewriteResult(
            search_query=message, degraded=True, degrade_reason="llm_not_configured"
        )
    try:
        raw = await llm.chat_completion(
            _build_messages(context, message, interests),
            temperature=0.1,
            max_tokens=512,
        )
        data = llm.parse_json_payload(raw)
        if not isinstance(data, dict):
            raise llm.LLMError("总结输出不是 JSON 对象")
        search_query = str(data.get("search_query") or "").strip()
        if not search_query:
            raise llm.LLMError("search_query 为空")
        constraints = tuple(
            str(item) for item in (data.get("constraints") or []) if str(item).strip()
        )
        return RewriteResult(
            search_query=search_query,
            intent_summary=str(data.get("intent_summary") or "").strip(),
            constraints=constraints,
        )
    except llm.LLMError as exc:
        logger.warning("query_rewriter 降级为原始 message 检索：%s", exc)
        return RewriteResult(
            search_query=message, degraded=True, degrade_reason=str(exc)
        )


__all__ = ["RewriteResult", "summarize"]
