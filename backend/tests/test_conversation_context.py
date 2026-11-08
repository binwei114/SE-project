"""上下文截断的纯函数测试（不依赖数据库）。"""

from __future__ import annotations

import pytest

from app.services.conversation import (
    ContextMessage,
    estimate_tokens,
    truncate_context,
    to_llm_messages,
)


def build_turns(turns: int, chars: int) -> list[ContextMessage]:
    """构造 `turns` 轮（user+assistant）历史，每条消息 `chars` 个字符。"""
    messages: list[ContextMessage] = []
    for index in range(turns):
        messages.append(ContextMessage("user", f"问{index}" + "甲" * (chars - 2)))
        messages.append(ContextMessage("assistant", f"答{index}" + "乙" * (chars - 2)))
    return messages


def test_estimate_tokens_counts_characters():
    assert estimate_tokens("") == 0
    assert estimate_tokens(None) == 0
    assert estimate_tokens("人工智能") == 4


def test_empty_history_returns_empty():
    assert truncate_context([]) == []


def test_keeps_last_ten_turns_and_starts_with_user():
    history = build_turns(12, 200)

    context = truncate_context(history, max_turns=10, max_tokens=100000)

    assert len(context) == 20                      # 10 轮 × 2 条
    assert context[0].role == "user"
    assert context[-1].role == "assistant"
    assert context == history[-20:]                # 取的是最近 10 轮，顺序不变


def test_token_limit_keeps_at_least_latest_turn():
    history = build_turns(2, 3000)                 # 每轮 6000 字符 > 4000 上限

    context = truncate_context(history, max_turns=10, max_tokens=4000)

    assert len(context) == 2                       # 至少保留最新一整轮
    assert [m.role for m in context] == ["user", "assistant"]
    assert context == history[-2:]


def test_token_limit_stops_before_older_turns():
    history = build_turns(3, 900)                  # 每轮 1800 字符

    context = truncate_context(history, max_turns=10, max_tokens=4000)

    assert len(context) == 4                       # 最多两轮（3600 ≤ 4000）
    assert context == history[-4:]


def test_drops_leading_assistant_without_pair():
    history = [ContextMessage("assistant", "孤立回答")] + build_turns(1, 10)

    context = truncate_context(history, max_turns=10, max_tokens=100000)

    assert [m.role for m in context] == ["user", "assistant"]
    assert context[0].content.startswith("问")


def test_to_llm_messages_shape():
    context = truncate_context(build_turns(1, 4), max_turns=10, max_tokens=100000)
    assert to_llm_messages(context) == [
        {"role": "user", "content": context[0].content},
        {"role": "assistant", "content": context[1].content},
    ]


def test_defaults_follow_settings(monkeypatch):
    from app.core.config import settings

    monkeypatch.setattr(settings, "CONTEXT_MAX_TURNS", 2)
    monkeypatch.setattr(settings, "CONTEXT_MAX_TOKENS", 100000)

    context = truncate_context(build_turns(5, 10))

    assert len(context) == 4
