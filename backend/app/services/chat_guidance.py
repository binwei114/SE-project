"""对话引导决策服务（#131 / 父 #127；下游 #130；依赖 B = #128）。

JSON 与 SSE 共用的引导入口：在 ``reply_decision`` 之前拦截可确定的引导轮次
（开场、探索、跳过、不确定、方向解释、条件确认），返回本轮正文、建议回答、
选择模式与下一份 ``guidance_state``；未命中时返回 ``None`` 让调用方走既有
``reply_decision`` → RAG 链路。

本模块的模板行为来自 B 的公共样例（``docs/spec/phase4/chat_guidance_examples.json``，
17 个 case）——三开场、活动多选、方向解释、跳过/不确定的固定文案与推进规则
全部由样例锚定；模型可用时用 LLM 生成探索问题与累计摘要，失败回落模板。
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from typing import Any, List, Optional, Sequence, Tuple

from app.models.chat_interaction import (
    REPLY_SELECTION_MODES,
    default_guidance_state,
    normalize_reply_options,
)
from app.services import llm
from app.services.query_rewriter import render_history

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# 固定文案（样例锚定：case 0/1/14/15/16 与降级矩阵的 11 行模板）

OPENING_QUESTION = "你现在更接近哪种情况？"
OPENING_OPTIONS = (
    "还不知道自己喜欢什么",
    "已有感兴趣的方向，想找导师",
    "已有候选导师，想进一步了解",
)

EXPLORE_QUESTION = "学过的课程或做过的事情里，哪些体验让你更想继续探索？"
EXPLORE_OPTIONS = ("编程实现一个功能", "理解数学原理", "分析数据或实验现象")

CLARIFY_QUESTION = "你想先了解具体研究问题，还是直接看看这个方向的导师？"
CLARIFY_OPTIONS = ("想先了解具体研究问题", "看看这个方向的导师", "换个方向")

SKIP_REPLY = "好的，先跳过这个问题。我们换个角度聊聊。"
UNCERTAIN_REPLY = "没关系，给你几个具体的研究例子，看看哪个更吸引你。"

# 三代表方向的固定通俗解释（验收要求：通俗描述 + 具体研究问题示例）
DIRECTION_EXPLANATIONS = {
    "人工智能": (
        "人工智能是让计算机完成通常需要人类智能的任务，比如识别图像、理解语言、下棋决策。\n"
        "具体研究问题示例：如何让模型从少量样本中学会新类别（少样本学习）？"
        "如何让大模型回答时可验证、不出错？"
    ),
    "程序设计系统": (
        "程序设计系统研究编程语言与开发工具本身：怎么让写程序更安全、更高效。\n"
        "具体研究问题示例：如何证明一段并发程序不会死锁？"
        "编译器如何自动发现空指针错误？"
    ),
    "计算机图形学": (
        "计算机图形学研究如何用计算机生成和处理图像，从游戏画面到科学可视化。\n"
        "具体研究问题示例：如何实时渲染逼真的光影？"
        "如何从照片重建三维场景？"
    ),
}

# 三个预置开场的触发短语（样例：寒暄即触发 case 14/15；显式探索意图同）
OPENING_TRIGGERS = (
    "你好", "嗨", "hello", "hi", "开始", "不知道", "不知道怎么选",
    "不知道喜欢什么", "想找导师", "不知道选什么方向",
)

# 已有方向/已有候选开场的回答分支
UNSURE_OPENING_ANSWER = "还不知道自己喜欢什么"
DIRECTION_OPENING_ANSWER = "已有感兴趣的方向"
CANDIDATE_OPENING_ANSWER = "已有候选导师"

# 明确要求推荐/直接询问导师 → 短路引导，走 RAG（样例 case 14 state_reset）
RECOMMEND_TRIGGERS = ("推荐", "有哪些导师", "哪位导师", "找导师", "导师名单")

SKIP_TRIGGERS = ("跳过", "跳过这个问题", "不想回答", "下一个问题")
UNCERTAIN_TRIGGERS = ("不确定", "不知道", "想不出来", "随便", "都行")
DIRECTION_EXPLAIN_TRIGGERS = (
    "什么是", "什么意思", "解释", "介绍一下", "了解方向", "什么是人工智能",
)

# 方向调整触发词（活跃引导中用户想改方向）
DIRECTION_CHANGE_TRIGGERS = ("换个方向", "换方向", "调整方向", "换个研究方向", "调整寻找条件")


@dataclass
class GuidanceOutcome:
    """一轮引导回复的结果；``None`` 由调用方以“未命中引导”解释。"""

    reply: str
    suggested_replies: List[str] = field(default_factory=list)
    reply_selection_mode: str = "single"
    next_state: Optional[dict] = None          # 下一份 guidance_state；None = 重置
    answer_basis: str = "clarification"
    no_relevant_info: bool = False
    degraded: List[str] = field(default_factory=list)
    # 方向解释分支允许无引用的探索正文（issue：解释分支允许没有导师引用）


def _starts_with_trigger(message: str, triggers: Sequence[str]) -> bool:
    lowered = (message or "").strip().lower()
    return any(lowered == t or lowered.startswith(t) for t in triggers)


def _contains_any(message: str, triggers: Sequence[str]) -> bool:
    lowered = (message or "").strip().lower()
    return any(t in lowered for t in triggers)


# ---------------------------------------------------------------------------
# 引导入口（JSON/SSE 共用）


def _opening_option_outcome(message: str) -> Optional[GuidanceOutcome]:
    """三开场选项文案对应的引导分支（开场状态或本地欢迎页首条消息共用）。"""
    if DIRECTION_OPENING_ANSWER in message:
        return GuidanceOutcome(
            reply="你想找哪个方向的导师？可以选下面的，也可以直接输入：",
            suggested_replies=["人工智能", "程序设计系统", "计算机图形学"],
            reply_selection_mode="single",
            next_state={
                "phase": "clarify",
                "summary": "用户已有感兴趣的方向，尚未指定具体方向。",
            },
        )
    if CANDIDATE_OPENING_ANSWER in message:
        return GuidanceOutcome(
            reply="请告诉我导师姓名或想了解的问题，我帮你查资料：",
            suggested_replies=[],
            reply_selection_mode="single",
            next_state={
                "phase": "recommend",
                "summary": "用户已有候选导师，等待输入姓名。",
            },
        )
    if UNSURE_OPENING_ANSWER in message:
        return GuidanceOutcome(
            reply=EXPLORE_QUESTION,
            suggested_replies=list(EXPLORE_OPTIONS),
            reply_selection_mode="multiple",
            next_state={
                "phase": "explore",
                "summary": "用户正在探索兴趣，尚未回答第一个探索问题。",
            },
        )
    return None


async def guidance_turn(
    message: str,
    context: Optional[Sequence[Any]] = None,
    state: Optional[dict] = None,
    interests: Optional[Sequence[str]] = None,
) -> Optional[GuidanceOutcome]:
    """判断本轮是否为引导轮；命中返回 ``GuidanceOutcome``，否则 ``None``。

    路由优先级（issue「引导决策」节）：
    1. 无状态 + 开场触发（寒暄/探索意图）或三句开场选项文案 → 三开场之一；
    2. 明确要求推荐/询问具体导师 → ``None``（短路，走既有 RAG，状态重置）；
    3. 活跃引导中的普通回答 → 按当前 phase 推进（含跳过/不确定/方向解释/方向调整/补充条件）；
    4. 无引导且非触发 → ``None``（原 RAG，状态保持 ``None``）。
    """
    message = (message or "").strip()
    if not message:
        return None

    # 开场选项分发（最优先）：explore 初始状态下的三选一回答，
    # 以及本地欢迎页直接把选项文案作为首条消息时（前端 #143），
    # 均须在推荐短路之前（选项文案含"想找导师"等词，不能被误判为推荐请求）。
    initial_explore = (
        state is not None
        and state.get("phase") == "explore"
        and "尚未选择起点" in str(state.get("summary") or "")
    )
    if initial_explore:
        opening_option = _opening_option_outcome(message)
        if opening_option is not None:
            return opening_option
    if state is None and message in OPENING_OPTIONS:
        return _opening_option_outcome(message)

    # 优先级 2：明确推荐/导师询问 → 短路（调用方走 reply_decision/RAG 并重置状态）
    if _contains_any(message, RECOMMEND_TRIGGERS):
        return None

    # 优先级 1：无状态 + 开场触发（含已确认兴趣时仍从三开场起，样例 case 14/15）
    if state is None:
        if _starts_with_trigger(message, OPENING_TRIGGERS):
            return GuidanceOutcome(
                reply=OPENING_QUESTION,
                suggested_replies=list(OPENING_OPTIONS),
                reply_selection_mode="single",
                next_state={
                    "phase": "explore",
                    "summary": "用户开始探索兴趣，尚未选择起点。",
                },
            )
        return None

    phase = state.get("phase")
    if phase not in ("explore", "clarify", "recommend"):
        return None

    # 优先级 3：活跃引导推进
    if phase == "explore":
        return await _advance_explore(message, state, interests)
    if phase == "clarify":
        return _advance_clarify(message, state)
    if phase == "recommend":
        return _advance_recommend(message, state)
    # recommend 阶段的其余追问由 RAG 处理（推荐正文沿用 RAG）
    return None


async def _advance_explore(
    message: str, state: dict, interests: Optional[Sequence[str]]
) -> Optional[GuidanceOutcome]:
    """explore 阶段推进：跳过 / 不确定 / 方向解释 / 活动回答 → 方向多选。"""
    summary = str(state.get("summary") or "")

    if _contains_any(message, SKIP_TRIGGERS):
        return GuidanceOutcome(
            reply=SKIP_REPLY + "你对哪个方向更感兴趣？",
            suggested_replies=["人工智能", "程序设计系统", "计算机图形学"],
            reply_selection_mode="single",
            next_state={"phase": "clarify", "summary": summary + " 用户跳过了活动探索。"},
        )

    if _contains_any(message, UNCERTAIN_TRIGGERS):
        return GuidanceOutcome(
            reply=UNCERTAIN_REPLY,
            suggested_replies=list(EXPLORE_OPTIONS) + ["先看看导师推荐"],
            reply_selection_mode="single",
            next_state={"phase": "explore", "summary": summary + " 用户暂时不确定。"},
        )

    for direction, explanation in DIRECTION_EXPLANATIONS.items():
        if direction in message and _contains_any(message, DIRECTION_EXPLAIN_TRIGGERS):
            return GuidanceOutcome(
                reply=explanation + "\n这个方向你感兴趣吗？",
                suggested_replies=["感兴趣，看看这个方向的导师", "不感兴趣，换个方向"],
                reply_selection_mode="single",
                next_state={
                    "phase": "clarify",
                    "summary": summary + f" 用户想了解{direction}。",
                },
            )

    # 活动回答（多选或自由输入）→ 方向多选（样例 case 16：答“编程实现一个功能”后下一步）
    if llm.llm_configured():
        outcome = await _llm_explore_followup(message, state, interests)
        if outcome is not None:
            return outcome
    # 模板降级：活动回答后给方向多选（降级矩阵第 4 行）
    return GuidanceOutcome(
        reply="从你做的事情来看，这些方向可能适合你：",
        suggested_replies=["人工智能", "程序设计系统", "计算机图形学"],
        reply_selection_mode="multiple",
        next_state={"phase": "clarify", "summary": summary + f" 用户回答：{message}。"},
    )


def _advance_clarify(message: str, state: dict) -> Optional[GuidanceOutcome]:
    """clarify 阶段推进：方向解释 / 方向调整 / 跳过 / 不确定 / 方向回答 → 条件确认。"""
    summary = str(state.get("summary") or "")

    # 方向解释：用户想了解某个方向是什么（任何 phase 都可触发，解释分支无引用）
    for direction, explanation in DIRECTION_EXPLANATIONS.items():
        if direction in message and _contains_any(message, DIRECTION_EXPLAIN_TRIGGERS):
            return GuidanceOutcome(
                reply=explanation + "\n这个方向你感兴趣吗？",
                suggested_replies=["感兴趣，看看这个方向的导师", "不感兴趣，换个方向"],
                reply_selection_mode="single",
                next_state={
                    "phase": "clarify",
                    "summary": summary + f" 用户想了解{direction}。",
                },
            )

    # 方向调整 / 条件调整 → 进入条件澄清（issue：调整寻找条件、换个研究方向）
    if _contains_any(message, DIRECTION_CHANGE_TRIGGERS):
        return GuidanceOutcome(
            reply="好的，你想找哪个方向？可以选或直接输入：",
            suggested_replies=["人工智能", "程序设计系统", "计算机图形学"],
            reply_selection_mode="single",
            next_state={
                "phase": "clarify",
                "summary": summary + " 用户要求调整方向。",
            },
        )

    if _contains_any(message, SKIP_TRIGGERS):
        return GuidanceOutcome(
            reply=SKIP_REPLY + "要不要先按现有条件看看推荐？",
            suggested_replies=["按条件推荐", "继续补充条件", "换个方向"],
            reply_selection_mode="single",
            next_state={"phase": "clarify", "summary": summary + " 用户跳过条件澄清。"},
        )

    if _contains_any(message, UNCERTAIN_TRIGGERS):
        return GuidanceOutcome(
            reply=UNCERTAIN_REPLY,
            suggested_replies=["先看看导师推荐", "继续探索", "换个方向"],
            reply_selection_mode="single",
            next_state={"phase": "clarify", "summary": summary + " 用户不确定方向。"},
        )

    # 方向回答（含多选）→ 总结条件并给确认单选
    return GuidanceOutcome(
        reply=f"好的，按「{message}」找导师。还有想补充的条件吗？",
        suggested_replies=["按这个条件推荐", "补充条件", "换个方向"],
        reply_selection_mode="single",
        next_state={
            "phase": "recommend",
            "summary": summary + f" 用户条件：{message}。",
        },
    )


def _advance_recommend(message: str, state: dict) -> Optional[GuidanceOutcome]:
    """条件确认阶段推进：方向调整 / 补充条件；其余追问交给 RAG。"""
    summary = str(state.get("summary") or "")

    if _contains_any(message, DIRECTION_CHANGE_TRIGGERS):
        return GuidanceOutcome(
            reply="好的，你想找哪个方向？可以选或直接输入：",
            suggested_replies=["人工智能", "程序设计系统", "计算机图形学"],
            reply_selection_mode="single",
            next_state={
                "phase": "clarify",
                "summary": summary + " 用户要求调整方向。",
            },
        )

    if message.strip() == "补充条件":
        return GuidanceOutcome(
            reply="还想补充什么条件？可以直接输入，例如方向、学院或排除项。",
            suggested_replies=["按这个条件推荐", "换个方向"],
            reply_selection_mode="single",
            next_state={
                "phase": "clarify",
                "summary": summary + " 用户选择补充条件。",
            },
        )

    return None


# ---------------------------------------------------------------------------
# LLM 增强（可用时生成探索追问与累计摘要；失败回落模板）


async def _llm_explore_followup(
    message: str, state: dict, interests: Optional[Sequence[str]]
) -> Optional[GuidanceOutcome]:
    """explore 活动回答后的 LLM 追问：结合摘要与画像给出方向示例。

    输出非法/调用失败返回 ``None``，由模板降级接住（不外抛）。
    """
    summary = str(state.get("summary") or "")
    user_content = (
        f"【累计摘要】\n{summary or '（无）'}\n\n【用户本轮回答】\n{message}"
    )
    if interests:
        user_content += f"\n\n【已确认兴趣】\n{'、'.join(interests)}"
    messages = [
        {
            "role": "system",
            "content": (
                "你是科研方向探索助手。用户刚回答了“哪类活动让他想继续探索”。"
                "根据回答给出 2-3 个可能适合的研究方向作为建议选项，"
                "并生成一句自然的引导正文（≤40 字）。"
                "只输出 JSON：{\"reply\": \"正文\", \"suggested_replies\": [\"方向1\", \"方向2\", \"方向3\"],"
                " \"reply_selection_mode\": \"single\", \"summary\": \"更新后的累计摘要\"}。"
                "摘要须完整保留已有兴趣、条件、排除项和本轮回答，简洁完整，不截断。"
            ),
        },
        {"role": "user", "content": user_content},
    ]
    try:
        raw = await llm.chat_completion(messages, temperature=0.2, max_tokens=512)
        data = llm.parse_json_payload(raw)
        if not isinstance(data, dict):
            return None
        reply = str(data.get("reply") or "").strip()
        if not reply:
            return None
        options, mode = normalize_reply_options(
            data.get("suggested_replies"), data.get("reply_selection_mode") or "single"
        )
        new_summary = str(data.get("summary") or "").strip()
        if not new_summary:
            new_summary = summary + f" 用户回答：{message}。"
        return GuidanceOutcome(
            reply=reply,
            suggested_replies=options,
            reply_selection_mode=mode,
            next_state={"phase": "clarify", "summary": new_summary},
        )
    except llm.LLMError as exc:
        logger.warning("chat_guidance LLM 追问失败，回落模板：%s", exc)
        return None


__all__ = [
    "GuidanceOutcome",
    "guidance_turn",
    "OPENING_QUESTION",
    "OPENING_OPTIONS",
    "EXPLORE_QUESTION",
    "EXPLORE_OPTIONS",
    "DIRECTION_EXPLANATIONS",
    "SKIP_REPLY",
    "UNCERTAIN_REPLY",
]
