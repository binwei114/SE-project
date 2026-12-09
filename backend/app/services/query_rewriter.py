"""历史上下文渲染（#132 起旧「查询改写」职责并入 `reply_decision`）。

本模块只保留 `render_history`：把截断后的会话上下文渲染进 prompt，
assistant 轮附带其引用过的导师名（兴趣累积线索）。决策、检索串改写、
降级语义统一由 `app/services/reply_decision.py::decide()` 承担：

- 旧 `summarize()` 的「LLM 失败 → 原始 message 检索」降级已被 #132 废止，
  决策失败按服务失败处理，不得盲目回退（详见 reply_decision 模块 docstring）；
- 历史 `RewriteResult` 的字段被 `ReplyDecision` 取代
  （`mode` / `search_query` / `intent_summary` / `constraints`）。
"""

from __future__ import annotations

from typing import Any, Sequence

__all__ = ["render_history"]


def render_history(context: Sequence[Any]) -> str:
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
