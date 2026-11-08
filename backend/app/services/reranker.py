"""LLM 重排序 / 筛选（RAG 计划步骤 5，`backend_RAG开发计划.md` §2）。

- 只从候选内挑选：`mentor_id` 不在候选内的 LLM 输出一律丢弃（红线：不得编造）；
- `reason` 必须引用条目内客观字段；LLM 降级时按距离/匹配度排序 + 模板理由
  （模板理由同样只引用客观事实：命中字段名 / 余弦距离）；
- 候选均不相关 → 空列表（触发「知识库中暂无相关信息」路径）；
- 返回 `(picks, degraded)`，`degraded=True` 表示走了模板理由降级。
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from typing import Any, List, Optional, Sequence, Tuple

from app.core.config import settings
from app.services import llm

logger = logging.getLogger(__name__)

# reason / matched_fields 只允许引用这些字段（与 api.md §3 references.field 一致）
REFERENCEABLE_FIELDS = (
    "research_directions",
    "topics",
    "description",
    "tags",
    "papers",
)


@dataclass(frozen=True)
class Candidate:
    """一条待重排的候选（mentor 为 ORM 或 Pydantic 条目，按属性访问）。"""

    mentor_id: int
    mentor: Any
    distance: Optional[float] = None      # 向量路径：余弦距离，越小越相似
    keyword_score: Optional[int] = None   # 关键词路径：命中字段数，越大越相关


@dataclass(frozen=True)
class RerankedPick:
    """重排后的一条精筛结果。"""

    mentor_id: int
    reason: str
    matched_fields: Tuple[str, ...] = ()


def _candidate_lines(candidates: Sequence[Candidate]) -> List[str]:
    """把候选条目的客观字段渲染进 prompt（只给客观信息，不给相似度分数）。"""
    lines: List[str] = []
    for candidate in candidates:
        mentor = candidate.mentor
        parts = [
            f"- mentor_id={candidate.mentor_id}",
            f"姓名：{getattr(mentor, 'name', '')}",
            f"学院/专业：{getattr(mentor, 'college', '')} {getattr(mentor, 'major', '')}",
        ]
        directions = "、".join(getattr(mentor, "research_directions", None) or [])
        if directions:
            parts.append(f"研究方向：{directions}")
        topics = "、".join((getattr(mentor, "topics", None) or [])[:3])
        if topics:
            parts.append(f"课题：{topics}")
        tags = "、".join(getattr(mentor, "tags", None) or [])
        if tags:
            parts.append(f"标签：{tags}")
        description = str(getattr(mentor, "description", "") or "")[:160]
        if description:
            parts.append(f"简介：{description}")
        papers = []
        for paper in getattr(mentor, "papers", None) or []:
            title = (
                paper.get("title") if isinstance(paper, dict) else getattr(paper, "title", None)
            )
            if title:
                papers.append(str(title))
        if papers:
            parts.append(f"论文：{'；'.join(papers[:3])}")
        lines.append("；".join(parts))
    return lines


def _system_prompt(top_k: int) -> str:
    return (
        "你是导师候选重排器。只依据候选条目的客观字段，挑选最贴合检索意图的导师。\n"
        "规则：\n"
        "1. 只能从候选列表给出的 mentor_id 中选择，禁止编造不存在的 mentor_id；\n"
        "2. reason 必须引用该条目内真实存在的字段内容（研究方向/课题/标签/简介/论文），"
        "禁止主观评价、禁止编造；\n"
        "3. 候选均不相关时输出 []；\n"
        f"4. 按贴合度从高到低排序，最多输出 {top_k} 条；\n"
        "5. 只输出一个 JSON 数组，禁止输出任何解释、前后缀文字或代码围栏。\n"
        '每个元素形如：{"mentor_id": 2, "reason": "研究方向为自然语言处理……", '
        '"matched_fields": ["research_directions"]}；matched_fields 只能取：'
        "research_directions、topics、description、tags、papers。"
    )


def _match_fields(query: str, mentor: Any) -> List[Tuple[str, str]]:
    """找出条目内与检索词双向子串匹配的可引用字段（模板 reason 的客观依据）。"""
    lowered = (query or "").lower()
    hits: List[Tuple[str, str]] = []
    if not lowered:
        return hits
    for field_name in ("research_directions", "topics", "tags"):
        for item in getattr(mentor, field_name, None) or []:
            text = str(item)
            if text and (text.lower() in lowered or lowered in text.lower()):
                hits.append((field_name, text))
    description = str(getattr(mentor, "description", "") or "")
    if description and (
        description.lower() in lowered or lowered in description.lower()
    ):
        hits.append(("description", description[:60]))
    for paper in getattr(mentor, "papers", None) or []:
        title = (
            paper.get("title") if isinstance(paper, dict) else getattr(paper, "title", None)
        )
        if title:
            text = str(title)
            if text.lower() in lowered or lowered in text.lower():
                hits.append(("papers", text))
    return hits


def _fallback_reason(query: str, mentor: Any, distance: Optional[float]) -> str:
    """降级模板理由：只引用客观事实（命中字段 / 余弦距离），不含主观评价。"""
    hits = _match_fields(query, mentor)
    parts: List[str] = []
    if hits:
        fields = "、".join(dict.fromkeys(hit[0] for hit in hits))
        parts.append(f"检索词命中字段：{fields}")
    if distance is not None:
        parts.append(f"向量相似度排序靠前（余弦距离 {distance:.3f}）")
    if not parts:
        parts.append("按关键词匹配度排序")
    return "；".join(parts)


def _fallback(
    query: str, candidates: Sequence[Candidate], top_k: int
) -> List[RerankedPick]:
    """降级路径：距离升序 / 匹配度降序 + 模板理由（RAG 计划 §5）。"""
    ordered = sorted(
        candidates,
        key=lambda c: (
            c.distance if c.distance is not None else float("inf"),
            -(c.keyword_score or 0),
        ),
    )
    picks: List[RerankedPick] = []
    for candidate in ordered[: max(1, top_k)]:
        matched = _match_fields(query, candidate.mentor)
        picks.append(
            RerankedPick(
                mentor_id=candidate.mentor_id,
                reason=_fallback_reason(query, candidate.mentor, candidate.distance),
                matched_fields=tuple(dict.fromkeys(hit[0] for hit in matched)),
            )
        )
    return picks


async def rerank(
    query: str,
    candidates: Sequence[Candidate],
    top_k: Optional[int] = None,
) -> Tuple[List[RerankedPick], bool]:
    """候选 → 精筛结果。返回 `(picks, degraded)`。

    - LLM 正常：只保留候选内的 `mentor_id`，按 LLM 顺序截断 `top_k`；
    - LLM 输出 `[]`：候选均不相关，返回空列表（非降级）；
    - LLM 不可用 / 输出不合法 / 全部条目无效：走 `_fallback` 并标记降级。
    """
    if not candidates:
        return [], False
    limit = top_k if top_k and top_k > 0 else settings.RAG_RETURN_K

    if not llm.llm_configured():
        return _fallback(query, candidates, limit), True

    try:
        messages = [
            {"role": "system", "content": _system_prompt(limit)},
            {
                "role": "user",
                "content": (
                    f"【检索意图】\n{query}\n\n【候选条目】\n"
                    + "\n".join(_candidate_lines(candidates))
                ),
            },
        ]
        raw = await llm.chat_completion(messages, temperature=0.1, max_tokens=1024)
        data = llm.parse_json_payload(raw)
        if isinstance(data, dict):
            # 容忍 {"results": [...]} 之类的包装
            for key in ("results", "reranked", "picks", "data"):
                if isinstance(data.get(key), list):
                    data = data[key]
                    break
        if not isinstance(data, list):
            raise llm.LLMError("重排输出不是 JSON 数组")
        if not data:
            # 候选均不相关（合法输出，非降级）
            return [], False

        known = {candidate.mentor_id for candidate in candidates}
        picks: List[RerankedPick] = []
        seen = set()
        for item in data:
            if not isinstance(item, dict):
                continue
            try:
                mentor_id = int(item.get("mentor_id"))
            except (TypeError, ValueError):
                continue
            if mentor_id not in known or mentor_id in seen:
                continue  # 编造 / 重复的 mentor_id 一律丢弃
            reason = str(item.get("reason") or "").strip()
            if not reason:
                continue
            matched = tuple(
                str(field)
                for field in (item.get("matched_fields") or [])
                if str(field) in REFERENCEABLE_FIELDS
            )
            seen.add(mentor_id)
            picks.append(
                RerankedPick(
                    mentor_id=mentor_id, reason=reason, matched_fields=matched
                )
            )
        if not picks:
            # 输出非空但全部无效（含编造 id）→ 不信任，走降级
            logger.warning("reranker 输出全部无效，降级为距离/匹配度排序")
            return _fallback(query, candidates, limit), True
        return picks[:limit], False
    except llm.LLMError as exc:
        logger.warning("reranker 降级为距离/匹配度排序：%s", exc)
        return _fallback(query, candidates, limit), True


__all__ = ["Candidate", "RerankedPick", "REFERENCEABLE_FIELDS", "rerank"]
