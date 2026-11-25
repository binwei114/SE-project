"""检索层抽象与实现。"""

from __future__ import annotations

from typing import List, Optional, Tuple

from app.models.mentor import Mentor


class BaseRetriever:
    """检索器抽象接口。"""

    def retrieve(self, query: str, top_k: int = 3) -> List[Mentor]:
        raise NotImplementedError


class KeywordRetriever(BaseRetriever):
    """基于关键词重叠的 mock 检索器（无 embedding key 时使用）。

    接口形状与真实向量检索器一致，可在环境变量切换时替换。
    """

    def __init__(self, mentors: List[Mentor]):
        self._mentors = mentors

    def retrieve(self, query: str, top_k: int = 3) -> List[Mentor]:
        return [m for m, _ in self.retrieve_scored(query, top_k)]

    def retrieve_scored(self, query: str, top_k: int = 3) -> List[Tuple[Mentor, int]]:
        """关键词检索，返回 (导师, 命中字段数) 并按命中数降序。

        分数供重排降级路径排序使用（RAG 计划 §5：重排不可用 → 按匹配度排序）。
        """
        query_lower = query.lower()
        scored: list[tuple[Mentor, int]] = []
        for mentor in self._mentors:
            if mentor.status != 'approved':
                continue
            score = 0
            fields = [
                mentor.name,
                mentor.title,
                mentor.college,
                mentor.major,
                *mentor.research_directions,
                *mentor.topics,
                mentor.description,
                *mentor.tags,
            ]
            for field in fields:
                if not field:
                    continue
                field_lower = field.lower()
                # 双向子串匹配：
                # 1) query in field —— query 是短关键词（如"计算机"），field 是完整文本
                # 2) field in query —— field 更像关键词、query 是自然语言长句（对话场景）
                if query_lower in field_lower or field_lower in query_lower:
                    score += 1
            if score > 0:
                scored.append((mentor, score))
        scored.sort(key=lambda x: x[1], reverse=True)
        return scored[: max(1, top_k)]


class VectorRetriever(BaseRetriever):
    """真实向量检索器（待接入 pgvector 后实现）。

    当前为占位实现，行为与 KeywordRetriever 一致。
    """

    def __init__(self, mentors: List[Mentor]):
        self._mentors = mentors

    def retrieve(self, query: str, top_k: int = 3) -> List[Mentor]:
        # TODO: 接入 pgvector 后替换为向量相似度检索
        return KeywordRetriever(self._mentors).retrieve(query, top_k)
