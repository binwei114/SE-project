"""#131 / 父 #127：chat_guidance 引导决策测试（纯函数层，无数据库依赖）。

覆盖（对齐 B 公共样例 docs/spec/phase4/chat_guidance_examples.json 17 case 的行为锚点）：

- 三开场：无状态 + 寒暄触发（case 14/15）；
- 明确推荐短路：有/无状态均返回 None（case 14 state_reset）；
- explore 推进：跳过 / 不确定 / 方向解释 / 活动回答→方向多选（case 16）；
- clarify 推进：方向回答→条件确认（降级矩阵第 5 行）；
- LLM 增强：追问成功 / 失败回落模板 / 选项归一；
- 摘要保留：跳过与推进均追加而非替换。
"""

from __future__ import annotations

import asyncio

import pytest

from app.models.chat_interaction import normalize_interaction, normalize_reply_options
from app.services import chat_guidance, llm as llm_module


def _run(message, state=None, context=None, interests=None):
    return asyncio.run(
        chat_guidance.guidance_turn(message, context, state, interests)
    )


# --------------------------------------------------------------------------- 三开场


def test_greeting_without_state_triggers_opening():
    """case 14/15：寒暄（你好）在无状态下触发三开场。"""
    outcome = _run("你好")
    assert outcome is not None
    assert outcome.reply == chat_guidance.OPENING_QUESTION
    assert outcome.suggested_replies == list(chat_guidance.OPENING_OPTIONS)
    assert outcome.reply_selection_mode == "single"
    assert outcome.next_state == {
        "phase": "explore",
        "summary": "用户开始探索兴趣，尚未选择起点。",
    }
    assert outcome.no_relevant_info is False
    assert outcome.answer_basis == "clarification"


def test_explore_intent_without_state_triggers_opening():
    outcome = _run("不知道怎么选")
    assert outcome is not None
    assert outcome.reply == chat_guidance.OPENING_QUESTION


def test_welcome_option_texts_trigger_branches_without_state():
    """本地欢迎页三句选项作为首条消息（无状态）也能进入对应引导分支。"""
    unsure = _run("还不知道自己喜欢什么")
    assert unsure is not None
    assert unsure.reply == chat_guidance.EXPLORE_QUESTION
    assert unsure.suggested_replies == list(chat_guidance.EXPLORE_OPTIONS)
    assert unsure.reply_selection_mode == "multiple"
    assert unsure.next_state == {
        "phase": "explore",
        "summary": "用户正在探索兴趣，尚未回答第一个探索问题。",
    }

    direction = _run("已有感兴趣的方向，想找导师")
    assert direction is not None
    assert "你想找哪个方向" in direction.reply
    assert direction.suggested_replies == ["人工智能", "程序设计系统", "计算机图形学"]
    assert direction.reply_selection_mode == "single"
    assert direction.next_state["phase"] == "clarify"

    candidate = _run("已有候选导师，想进一步了解")
    assert candidate is not None
    assert "导师姓名" in candidate.reply
    assert candidate.reply_selection_mode == "single"
    assert candidate.next_state["phase"] == "recommend"


def test_no_trigger_no_state_returns_none():
    """普通提问不进引导（case 12：old_history guidance_state=null）。"""
    assert _run("帮我推荐一位做体系结构的导师") is None
    assert _run("量子引力方向有哪些导师") is None


# --------------------------------------------------------------------------- 推荐短路


def test_explicit_recommendation_short_circuits_even_in_guidance():
    """case 14：活跃引导中明确要推荐 → None（走 RAG，状态由调用方重置）。"""
    state = {"phase": "explore", "summary": "用户已选活动：编程实现一个功能。"}
    assert _run("帮我推荐做体系结构的导师", state) is None
    assert _run("人工智能方向有哪些导师", state) is None


# --------------------------------------------------------------------------- explore 推进


def test_explore_skip_advances_to_clarify_without_repeat():
    """跳过后推进到方向多选，不再重复同一问题。"""
    state = {"phase": "explore", "summary": "用户开始探索兴趣。"}
    outcome = _run("跳过这个问题", state)

    assert outcome is not None
    assert "跳过" in outcome.reply
    assert outcome.reply_selection_mode == "single"
    assert "人工智能" in outcome.suggested_replies
    assert outcome.next_state["phase"] == "clarify"
    # 摘要追加保留（不替换）
    assert "用户开始探索兴趣" in outcome.next_state["summary"]
    assert "跳过" in outcome.next_state["summary"]


def test_explore_uncertain_keeps_examples_and_recommend_path():
    state = {"phase": "explore", "summary": "用户开始探索兴趣。"}
    outcome = _run("暂时不确定", state)

    assert outcome is not None
    assert "研究例子" in outcome.reply
    assert "先看看导师推荐" in outcome.suggested_replies
    assert outcome.next_state["phase"] == "explore"
    assert "不确定" in outcome.next_state["summary"]


def test_direction_explanation_returns_fixed_content_without_citations():
    """三代表方向解释：通俗描述 + 具体研究问题示例（issue 验收）。"""
    state = {"phase": "explore", "summary": "用户开始探索兴趣。"}
    outcome = _run("什么是人工智能", state)

    assert outcome is not None
    assert "让计算机" in outcome.reply          # 通俗描述
    assert "少样本学习" in outcome.reply          # 具体研究问题示例
    assert outcome.suggested_replies            # 后续判断兴趣
    assert outcome.next_state["phase"] == "clarify"
    assert "人工智能" in outcome.next_state["summary"]


def test_explore_activity_answer_gives_direction_multiple(monkeypatch):
    """case 16：答“编程实现一个功能”后 → 方向多选（模板降级路径）。"""
    monkeypatch.setattr(llm_module, "llm_configured", lambda: False)
    state = {"phase": "explore", "summary": "用户开始探索兴趣。"}
    outcome = _run("编程实现一个功能", state)

    assert outcome is not None
    assert outcome.reply_selection_mode == "multiple"
    assert "人工智能" in outcome.suggested_replies
    assert outcome.next_state["phase"] == "clarify"
    assert "编程实现一个功能" in outcome.next_state["summary"]


# --------------------------------------------------------------------------- clarify 推进


def test_clarify_direction_answer_enters_condition_confirm():
    state = {"phase": "clarify", "summary": "用户回答：编程实现一个功能。"}
    outcome = _run("人工智能", state)

    assert outcome is not None
    assert "按「人工智能」找导师" in outcome.reply
    assert outcome.suggested_replies == ["按这个条件推荐", "补充条件", "换个方向"]
    assert outcome.reply_selection_mode == "single"
    assert outcome.next_state["phase"] == "recommend"
    assert "编程实现一个功能" in outcome.next_state["summary"]   # 摘要不丢
    assert "人工智能" in outcome.next_state["summary"]


def test_clarify_multi_select_all_enters_condition():
    """多选答案全部进入条件（issue：多选所有内容进入条件）。"""
    monkeypatch = pytest.MonkeyPatch()
    monkeypatch.setattr(llm_module, "llm_configured", lambda: False)
    try:
        state = {"phase": "clarify", "summary": "用户回答：分析数据。"}
        outcome = _run("人工智能、计算机图形学", state)
        assert outcome is not None
        assert outcome.next_state["phase"] == "recommend"
        assert "人工智能" in outcome.next_state["summary"]
        assert "计算机图形学" in outcome.next_state["summary"]
    finally:
        monkeypatch.undo()


def test_clarify_skip_with_existing_conditions_offers_recommend():
    state = {"phase": "clarify", "summary": "用户条件：人工智能。"}
    outcome = _run("跳过这个问题", state)

    assert outcome is not None
    assert "先看看推荐" in outcome.reply or "按现有条件" in outcome.reply
    assert "按条件推荐" in outcome.suggested_replies
    assert "人工智能" in outcome.next_state["summary"]      # 条件保留


# --------------------------------------------------------------------------- LLM 增强


def test_llm_followup_success_uses_llm_output(monkeypatch):
    state = {"phase": "explore", "summary": "用户开始探索兴趣。"}

    async def fake_chat(messages, **_kwargs):
        return (
            '{"reply": "从你的描述看，这些方向值得考虑：", '
            '"suggested_replies": ["人工智能", "计算机图形学"], '
            '"reply_selection_mode": "single", '
            '"summary": "用户喜欢动手实现，倾向人工智能或图形学。"}'
        )

    monkeypatch.setattr(llm_module, "llm_configured", lambda: True)
    monkeypatch.setattr(llm_module, "chat_completion", fake_chat)

    outcome = _run("编程实现一个功能", state)

    assert outcome is not None
    assert outcome.reply == "从你的描述看，这些方向值得考虑："
    assert outcome.suggested_replies == ["人工智能", "计算机图形学"]
    assert outcome.next_state["summary"] == "用户喜欢动手实现，倾向人工智能或图形学。"


def test_llm_invalid_options_fall_back_to_valid_part(monkeypatch):
    """选项单独非法时保留正文与合法部分（issue：选项置空不影响正文）。"""
    state = {"phase": "explore", "summary": "用户开始探索兴趣。"}

    async def fake_chat(messages, **_kwargs):
        return '{"reply": "正文", "suggested_replies": [123, "人工智能"], "summary": "S"}'

    monkeypatch.setattr(llm_module, "llm_configured", lambda: True)
    monkeypatch.setattr(llm_module, "chat_completion", fake_chat)

    outcome = _run("编程实现一个功能", state)
    assert outcome is not None
    assert outcome.reply == "正文"
    assert outcome.suggested_replies == []      # 非法项 → 整组归一为空
    assert outcome.next_state["summary"] == "S"


def test_llm_failure_falls_back_to_template(monkeypatch):
    state = {"phase": "explore", "summary": "用户开始探索兴趣。"}

    async def broken_chat(messages, **_kwargs):
        raise llm_module.LLMError("网络超时")

    monkeypatch.setattr(llm_module, "llm_configured", lambda: True)
    monkeypatch.setattr(llm_module, "chat_completion", broken_chat)

    outcome = _run("编程实现一个功能", state)
    assert outcome is not None                       # 模板接住
    assert outcome.reply_selection_mode == "multiple"
    assert "人工智能" in outcome.suggested_replies


def test_llm_failure_preserves_all_known_conditions(monkeypatch):
    """模型摘要更新失败时，模板摘要完整保留已表达条件（issue 验收）。"""
    state = {
        "phase": "explore",
        "summary": "用户排除生物方向；条件：偏好编程实现。",
    }

    async def broken_chat(messages, **_kwargs):
        raise llm_module.LLMError("不可用")

    monkeypatch.setattr(llm_module, "llm_configured", lambda: True)
    monkeypatch.setattr(llm_module, "chat_completion", broken_chat)

    outcome = _run("分析数据或实验现象", state)
    assert outcome is not None
    summary = outcome.next_state["summary"]
    assert "排除生物方向" in summary
    assert "偏好编程实现" in summary
    assert "分析数据或实验现象" in summary


# --------------------------------------------------------------------------- 契约归一复用


def test_outcome_conforms_to_interaction_contract():
    """GuidanceOutcome 组装成 interaction 后通过 B 的契约校验。"""
    outcome = _run("你好")
    interaction = {
        "schema_version": 1,
        "suggested_replies": outcome.suggested_replies,
        "reply_selection_mode": outcome.reply_selection_mode,
        "no_relevant_info": outcome.no_relevant_info,
        "guidance_state": outcome.next_state,
    }
    normalized = normalize_interaction(interaction)
    assert normalized["suggested_replies"] == list(chat_guidance.OPENING_OPTIONS)
    assert normalized["reply_selection_mode"] == "single"
    assert normalized["guidance_state"]["phase"] == "explore"
    assert normalize_reply_options([" 人工智能 ", "人工智能"], "multiple") == (
        ["人工智能"],
        "multiple",
    )


# --------------------------------------------------------------------------- 三种开场全流程


def test_direction_opening_answer_leads_to_direction_multi_select():
    """选「已有感兴趣的方向」→ 方向单选（支持自由输入）。"""
    state = {"phase": "explore", "summary": "用户开始探索兴趣，尚未选择起点。"}
    outcome = _run("已有感兴趣的方向，想找导师", state)

    assert outcome is not None
    assert "你想找哪个方向" in outcome.reply
    assert "人工智能" in outcome.suggested_replies
    assert outcome.reply_selection_mode == "single"
    assert outcome.next_state["phase"] == "clarify"
    assert "已有感兴趣的方向" in outcome.next_state["summary"]


def test_candidate_opening_answer_leads_to_mentor_qa_prompt():
    """选「已有候选导师」→ 请输入导师姓名，下轮走导师问答（RAG）。"""
    state = {"phase": "explore", "summary": "用户开始探索兴趣，尚未选择起点。"}
    outcome = _run("已有候选导师，想进一步了解", state)

    assert outcome is not None
    assert "导师姓名" in outcome.reply
    assert outcome.suggested_replies == []
    assert outcome.next_state["phase"] == "recommend"
    assert "候选导师" in outcome.next_state["summary"]


def test_unsure_opening_answer_starts_activity_multi_select():
    """选「还不知道自己喜欢什么」→ 与公共样例一致：活动多选 3 项。"""
    state = {"phase": "explore", "summary": "用户开始探索兴趣，尚未选择起点。"}
    outcome = _run("还不知道自己喜欢什么", state)

    assert outcome is not None
    assert outcome.reply == chat_guidance.EXPLORE_QUESTION
    assert outcome.suggested_replies == list(chat_guidance.EXPLORE_OPTIONS)
    assert outcome.reply_selection_mode == "multiple"
    assert outcome.next_state == {
        "phase": "explore",
        "summary": "用户正在探索兴趣，尚未回答第一个探索问题。",
    }


def test_direction_change_in_active_guidance_restarts_clarify():
    """活跃引导中说「换个方向」→ 回到方向选择，不丢已有摘要。"""
    state = {"phase": "clarify", "summary": "用户条件：人工智能。"}
    outcome = _run("换个方向", state)

    assert outcome is not None
    assert "你想找哪个方向" in outcome.reply
    assert "人工智能" in outcome.suggested_replies
    assert outcome.next_state["phase"] == "clarify"
    assert "人工智能" in outcome.next_state["summary"]      # 原有条件保留


def test_direction_change_in_recommend_phase_restarts_clarify():
    """recommend 阶段说「调整寻找条件」→ 回到方向选择。"""
    state = {"phase": "recommend", "summary": "用户条件：计算机图形学。"}
    outcome = _run("调整寻找条件", state)

    assert outcome is not None
    assert "你想找哪个方向" in outcome.reply
    assert outcome.next_state["phase"] == "clarify"
    assert "计算机图形学" in outcome.next_state["summary"]


def test_recommend_phase_add_condition_returns_clarify_prompt():
    """recommend 阶段点「补充条件」→ 进入补充条件询问并保留已有条件。"""
    state = {"phase": "recommend", "summary": "用户条件：人工智能。"}
    outcome = _run("补充条件", state)

    assert outcome is not None
    assert "补充什么条件" in outcome.reply
    assert outcome.reply_selection_mode == "single"
    assert outcome.suggested_replies == ["按这个条件推荐", "换个方向"]
    assert outcome.next_state["phase"] == "clarify"
    assert "用户条件：人工智能。" in outcome.next_state["summary"]
    assert "补充条件" in outcome.next_state["summary"]


def test_explore_proactive_recommend_after_sufficient_info():
    """探索多轮后（摘要已有条件）跳过时主动提供先看推荐。"""
    state = {
        "phase": "explore",
        "summary": "用户回答：编程实现一个功能。用户回答：理解数学原理。",
    }
    outcome = _run("跳过这个问题", state)

    assert outcome is not None
    assert outcome.next_state["phase"] == "clarify"
    assert "编程实现" in outcome.next_state["summary"]        # 之前的回答保留


def test_generation_prompt_includes_unknown_marking():
    """生成 prompt 含「未知/资料中未提及」指令（issue：资料缺招生/指导方式时标未知）。"""
    from app.services.generator import build_generation_messages

    messages = build_generation_messages("谁接收本科生？", [])
    system = messages[0]["content"]
    assert "未知" in system
    assert "资料中未提及" in system
