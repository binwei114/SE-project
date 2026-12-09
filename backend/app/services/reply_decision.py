"""回复决策入口（#132 / 父 issue #125）：JSON 与 SSE 共用的意图判定服务。

一次调用同时完成旧「查询改写」（RAG 计划步骤 3）与新增「回复模式」判断：

- `mentor_search`：本轮需要检索导师资料（`search_query` 必填非空）；
- `general_reply`：通用问题 / 写作帮助 / 能力介绍，不走知识库检索；
- `clarify`：当前输入信息不足或需确认上一轮指代，走澄清路径。

失败语义（#132 冻结，与旧 `query_rewriter` 的降级不同）：

- **LLM 未配置**：返回降级决策 `mode=mentor_search` + 原始 message 作检索串
  （`degraded=True`）。此降级只在「平台默认能力 = 导师检索」主链路上成立：
  相关性证据由关键词匹配 / LLM 重排兜底（无 LLM 时关键词命中即匹配证据），
  见 `backend_architecture.md` §12；
- **LLM 已配置但调用/解析失败**：抛 `ReplyDecisionError`，由路由按服务失败返回
  错误信封（“暂时无法理解你的问题，请换个说法或重试”）。**不得退回“原始
  message 走既有 RAG”**——此时无法验证检索结果与本轮问题的相关性，
  盲目回退正是 #125 反馈的“机械重复上一轮推荐”根因之一。
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from typing import Any, List, Optional, Sequence, Tuple

from app.services import llm
from app.services.query_rewriter import render_history

logger = logging.getLogger(__name__)

DECISION_MODES = ("mentor_search", "general_reply", "clarify")

_SYSTEM_PROMPT = (
    "你是科研助手平台的回复决策器。任务：结合近期对话判断当前输入本轮应走哪条回复路径，"
    "并产出检索意图（如需检索）。只输出一个 JSON 对象，禁止任何解释、前后缀文字或代码围栏。\n"
    "决策规则：\n"
    "1. mode 取值：mentor_search（找导师/课题组/研究方向推荐/导师事实，需检索知识库）、"
    "general_reply（通用问题、写作帮助、平台能力介绍等与导师检索无关的请求）、"
    "clarify（当前输入信息不足或含糊、需要确认上一轮的指代或意图才能继续）；\n"
    "2. 当前输入与本轮明确修正优先：历史只用于理解指代、省略与对话进展，"
    "不得把旧请求自动当作本轮请求；\n"
    "3. 短输入（包括「。」「，」等纯标点）同样结合上下文判断：通常为 clarify（追问澄清）"
    "或 general_reply（简单应答）；仅当上下文表明用户在明确要求继续或扩展上一轮检索"
    "（如「还有呢」「继续推荐」）时才取 mentor_search；\n"
    "4. 用户画像中的已确认兴趣只在当前问题未指明研究方向且 mode=mentor_search 时并入"
    "检索串；当前问题明确指明方向时以问题为准，忽略画像；\n"
    "5. 字段定义：\n"
    '- "mode"：上述三者之一；\n'
    '- "search_query"：字符串，仅 mode=mentor_search 时必填且非空（紧凑检索串，'
    "保留方向/领域关键语，去掉口语与虚词）；其余 mode 为空字符串；\n"
    '- "intent_summary"：字符串，用户本轮需求的一句话客观概括；\n'
    '- "constraints"：字符串数组，用户的显式偏好与排除项，没有则为空数组；\n'
    '- "suggested_replies"：字符串数组，2-4 个建议的下一步问题或说法'
    "（clarify 与 general_reply 时尤其需要；mentor_search 可为空数组）。"
)


class ReplyDecisionError(RuntimeError):
    """决策调用或输出不合法；上层按服务失败处理，不得回退原始 RAG。"""


@dataclass(frozen=True)
class ReplyDecision:
    """决策结果；`degraded=True` 表示走了「LLM 未配置 → 导师检索默认」降级。"""

    mode: str
    search_query: str
    intent_summary: str = ""
    constraints: Tuple[str, ...] = ()
    suggested_replies: Tuple[str, ...] = ()
    degraded: bool = False
    degrade_reason: str = ""


def normalize_suggested_replies(value: Any) -> List[str]:
    """建议问题归一：非数组 → `[]`；过滤空白；按出现顺序去重。

    不因数量为 1 或 5 拒绝（#132 §1 字段规则）。
    """
    if not isinstance(value, list):
        return []
    seen = set()
    replies: List[str] = []
    for item in value:
        text = item.strip() if isinstance(item, str) else ""
        if text and text not in seen:
            seen.add(text)
            replies.append(text)
    return replies


def build_decision_messages(
    message: str,
    context: Optional[Sequence[Any]] = None,
    interests: Optional[Sequence[str]] = None,
) -> List[dict]:
    """组装决策 prompt（导出供测试与调用次数统计复用）。"""
    user_content = (
        f"【历史对话】\n{render_history(context or [])}\n\n【当前问题】\n{message}"
    )
    if interests:
        user_content += f"\n\n【用户画像·已确认兴趣】\n{'、'.join(interests)}"
    return [
        {"role": "system", "content": _SYSTEM_PROMPT},
        {"role": "user", "content": user_content},
    ]


def parse_decision(data: Any) -> ReplyDecision:
    """校验并归一决策输出；不合法抛 `ReplyDecisionError`（不降级）。"""
    if not isinstance(data, dict):
        raise ReplyDecisionError("决策输出不是 JSON 对象")
    mode = str(data.get("mode") or "").strip()
    if mode not in DECISION_MODES:
        raise ReplyDecisionError(f"决策 mode 非法：{mode!r}")
    search_query = str(data.get("search_query") or "").strip()
    if mode == "mentor_search" and not search_query:
        # 仅 mentor_search 要求非空检索串；其余 mode 允许为空（#132 §1）
        raise ReplyDecisionError("mentor_search 缺少 search_query")
    return ReplyDecision(
        mode=mode,
        search_query=search_query,
        intent_summary=str(data.get("intent_summary") or "").strip(),
        constraints=tuple(
            str(item) for item in (data.get("constraints") or []) if str(item).strip()
        ),
        suggested_replies=tuple(normalize_suggested_replies(data.get("suggested_replies"))),
    )


async def decide(
    message: str,
    context: Optional[Sequence[Any]] = None,
    interests: Optional[Sequence[str]] = None,
) -> ReplyDecision:
    """当前输入 + 近期上下文（可选画像）→ 回复决策。

    - LLM 未配置：降级决策 `mentor_search` + 原始 message（见模块 docstring）；
    - LLM 调用或输出不合法：抛 `ReplyDecisionError`，上层按服务失败处理。
    """
    if not llm.llm_configured():
        return ReplyDecision(
            mode="mentor_search",
            search_query=message,
            degraded=True,
            degrade_reason="llm_not_configured",
        )
    try:
        raw = await llm.chat_completion(
            build_decision_messages(message, context, interests),
            temperature=0.1,
            max_tokens=512,
        )
        return parse_decision(llm.parse_json_payload(raw))
    except llm.LLMError as exc:
        logger.warning("reply_decision 失败：%s", exc)
        raise ReplyDecisionError(str(exc)) from exc


__all__ = [
    "DECISION_MODES",
    "ReplyDecision",
    "ReplyDecisionError",
    "build_decision_messages",
    "decide",
    "normalize_suggested_replies",
    "parse_decision",
]
