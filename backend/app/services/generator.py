"""生成层抽象与实现。"""

from __future__ import annotations

from typing import List, Optional

from app.models.mentor import Mentor


class BaseGenerator:
    """生成器抽象接口。"""

    def generate(self, query: str, references: List[Mentor]) -> str:
        raise NotImplementedError


class MockGenerator(BaseGenerator):
    """Mock 生成器（无 LLM key 时使用）。

    拼接检索结果原文，返回结构化回答，响应结构与真实 LLM 生成一致。
    """

    def generate(self, query: str, references: List[Mentor]) -> str:
        if not references:
            return "知识库中暂无相关信息"

        lines = [f"针对您的问题「{query}」，知识库中找到以下相关导师："]
        for i, mentor in enumerate(references, 1):
            lines.append(
                f"{i}. {mentor.name}（{mentor.title}，{mentor.college} {mentor.major}）"
            )
            if mentor.research_directions:
                lines.append(f"   研究方向：{', '.join(mentor.research_directions)}")
            if mentor.topics:
                lines.append(f"   课题：{', '.join(mentor.topics[:2])}")
            if mentor.description:
                lines.append(f"   简介：{mentor.description}")
        return "\n".join(lines)


class LLMGenerator(BaseGenerator):
    """真实 LLM 生成器（待接入大模型 API 后实现）。

    当前为占位实现，行为与 MockGenerator 一致。
    """

    def __init__(self, api_key: str, api_base: str, model: str):
        self._api_key = api_key
        self._api_base = api_base
        self._model = model

    def generate(self, query: str, references: List[Mentor]) -> str:
        # TODO: 接入 LLM API 后替换为真实生成
        return MockGenerator().generate(query, references)