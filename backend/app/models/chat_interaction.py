"""对话引导附加数据（``messages.interaction``）的公共校验与默认状态。

权威契约：``docs/spec/api.md`` §3.3 与 ``docs/spec/database_schema.md`` §11。

- ``normalize_reply_options``：校验选项数组与选择模式；1 个或 5 个有效选项均可用，
  不设文本长度或数量上限；
- ``normalize_interaction``：把存储值归一为完整结构（``schema_version=1``），
  空值、空对象和不支持的版本返回 ``{}``；
- ``default_guidance_state``：仅在明确启动探索时创建全新的默认状态对象。
"""

from __future__ import annotations

from typing import Any, Optional, Tuple

SCHEMA_VERSION = 1
REPLY_SELECTION_MODES = ("single", "multiple")
GUIDANCE_PHASES = ("explore", "clarify", "recommend")
DEFAULT_REPLY_SELECTION_MODE = "single"


def default_guidance_state() -> dict:
    """返回新的默认引导状态对象（仅用于明确启动探索）。"""
    return {"phase": "explore", "summary": ""}


def normalize_reply_options(options: Any, mode: Any = DEFAULT_REPLY_SELECTION_MODE) -> Tuple[list[str], str]:
    """校验选项数组与选择模式，返回 ``(options, mode)``。

    规则（``docs/spec/api.md`` §3.3）：

    - 选项逐项去除首尾空白，按首次出现顺序精确去重；
    - 1 个或 5 个有效选项都保持可用，不设文本长度与数量拒绝规则；
    - 原始值非数组、任一元素非字符串或去空白后为空 → 整组选项归一为 ``[]``；
    - 模式缺失由调用方按 ``single`` 传入；显式非法值（含 ``None``）→
      ``([], "single")``；
    - 选项与模式独立校验：模式合法而选项非法时保留合法模式。
    """
    if not isinstance(mode, str) or mode not in REPLY_SELECTION_MODES:
        return [], DEFAULT_REPLY_SELECTION_MODE
    if not isinstance(options, list):
        return [], mode

    normalized: list[str] = []
    seen: set[str] = set()
    for item in options:
        if not isinstance(item, str):
            return [], mode
        text = item.strip()
        if not text:
            return [], mode
        if text not in seen:
            seen.add(text)
            normalized.append(text)
    return normalized, mode


def _normalize_guidance_state(value: Any) -> Optional[dict]:
    """校验内部引导状态；缺失、非对象或非法字段返回 ``None``。"""
    if not isinstance(value, dict):
        return None
    phase = value.get("phase")
    summary = value.get("summary")
    if not isinstance(phase, str) or phase not in GUIDANCE_PHASES:
        return None
    if not isinstance(summary, str):
        return None
    return {"phase": phase, "summary": summary}


def normalize_interaction(value: Any) -> dict:
    """把 ``messages.interaction`` 归一为完整结构。

    - ``None``、``{}``、非对象和不支持的 ``schema_version`` 返回 ``{}``；
    - 缺失 ``schema_version`` 的非空对象按版本 ``1`` 处理；
    - 有效非空对象返回父 issue 规定的完整结构，未知键忽略；
    - 字段默认值：``suggested_replies=[]``、``reply_selection_mode="single"``、
      ``no_relevant_info=false``、``guidance_state=null``；
    - 选项与状态独立校验：非法选项变为 ``[]``，非法状态变为 ``None``，
      合法部分保留；``no_relevant_info`` 非布尔值按 ``False`` 归一；
    - 返回的容器与默认值同输入对象相互独立（可安全修改）。
    """
    if not isinstance(value, dict) or not value:
        return {}

    version = value.get("schema_version", SCHEMA_VERSION)
    if isinstance(version, bool) or not isinstance(version, int) or version != SCHEMA_VERSION:
        return {}

    options_mode_present = "reply_selection_mode" in value
    raw_mode = (
        value.get("reply_selection_mode")
        if options_mode_present
        else DEFAULT_REPLY_SELECTION_MODE
    )
    options, mode = normalize_reply_options(value.get("suggested_replies"), raw_mode)

    raw_no_relevant = value.get("no_relevant_info")
    no_relevant_info = raw_no_relevant if isinstance(raw_no_relevant, bool) else False

    guidance_state = _normalize_guidance_state(value.get("guidance_state"))

    return {
        "schema_version": SCHEMA_VERSION,
        "suggested_replies": options,
        "reply_selection_mode": mode,
        "no_relevant_info": no_relevant_info,
        "guidance_state": guidance_state,
    }


__all__ = [
    "SCHEMA_VERSION",
    "REPLY_SELECTION_MODES",
    "GUIDANCE_PHASES",
    "DEFAULT_REPLY_SELECTION_MODE",
    "default_guidance_state",
    "normalize_reply_options",
    "normalize_interaction",
]
