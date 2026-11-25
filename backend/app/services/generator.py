"""生成层抽象与实现。"""

from __future__ import annotations

import json
import logging
import urllib.error
import urllib.request
from typing import List, Optional

from app.models.mentor import Mentor
from app.core.config import settings

logger = logging.getLogger(__name__)


class BaseGenerator:
    """生成器抽象接口。"""

    def generate(self, query: str, references: List[Mentor]) -> str:
        raise NotImplementedError


def build_generation_messages(query: str, references: List[Mentor]) -> List[dict]:
    """组装生成层 prompt（阻塞生成与流式生成共用，保证两条路径上下文一致）。

    上下文与 system 规则与历史 `LLMGenerator.generate()` 内联版本逐字一致，
    抽出是为了 `POST /api/chat/stream` 复用同一份拼装逻辑（P4-04）。
    """
    context_lines = [f"用户问题：{query}", "知识库中相关的导师信息如下："]
    for i, mentor in enumerate(references, 1):
        context_lines.append(
            f"{i}. {mentor.name}（{mentor.title}，{mentor.college} {mentor.major}）"
        )
        if mentor.research_directions:
            context_lines.append(f"   研究方向：{', '.join(mentor.research_directions)}")
        if mentor.topics:
            context_lines.append(f"   课题：{', '.join(mentor.topics[:2])}")
        if mentor.description:
            context_lines.append(f"   简介：{mentor.description}")
    return [
        {
            "role": "system",
            "content": (
                "你是科研导师推荐助手。根据提供的知识库上下文回答问题，"
                "必须基于上下文中的导师信息生成回答，不要编造不存在的导师或信息。"
                "在回答中引用出处时使用 [id] 格式（id 为导师的 mentor_id）。"
                "如果知识库中没有相关信息，直接回复「知识库中暂无相关信息」。"
            ),
        },
        {"role": "user", "content": "\n".join(context_lines)},
    ]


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
    """真实 LLM 生成器（DeepSeek V4.1 Flash）。

    通过 OpenAI 兼容接口调用 DeepSeek Chat Completions API。
    未配置 key 或调用失败时降级为 MockGenerator。
    """

    def __init__(self, api_key: str, api_base: str, model: str):
        self._api_key = api_key
        self._api_base = api_base.rstrip("/")
        self._model = model

    def generate(self, query: str, references: List[Mentor]) -> str:
        if not references:
            return "知识库中暂无相关信息"

        payload = {
            "model": self._model,
            "messages": build_generation_messages(query, references),
            "temperature": 0.3,
            "max_tokens": settings.LLM_MAX_TOKENS,
        }
        if settings.LLM_REASONING_EFFORT:
            payload["reasoning_effort"] = settings.LLM_REASONING_EFFORT

        try:
            req = urllib.request.Request(
                f"{self._api_base}/chat/completions",
                data=json.dumps(payload).encode("utf-8"),
                headers={
                    "Content-Type": "application/json",
                    "Authorization": f"Bearer {self._api_key}",
                },
                method="POST",
            )
            with urllib.request.urlopen(req, timeout=settings.LLM_TIMEOUT_SECONDS) as resp:
                body = json.loads(resp.read().decode("utf-8"))
            reply = body["choices"][0]["message"]["content"].strip()
            if not reply:
                return MockGenerator().generate(query, references)
            return reply
        except (urllib.error.URLError, urllib.error.HTTPError, TimeoutError, json.JSONDecodeError, KeyError) as exc:
            logger.warning("LLM 调用失败，降级为 Mock 生成：%s", exc)
            return MockGenerator().generate(query, references)