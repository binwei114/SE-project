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

# 混合回答的分节标记：导师检索路径若补充通用建议，必须以此行开头；
# 编排层据此把 answer_basis 从 knowledge_base 升级为 mixed（#132 §3）
GENERAL_ADVICE_MARKER = "（以下为通用建议，非知识库内容）"

# 决策/生成不可用时的固定文案（#132 §5：降级须明确、可区分，不伪装成知识库内容）
GENERAL_FALLBACK_REPLY = (
    "我是科研方向与导师规划助手，可以：根据知识库推荐导师并附出处、介绍导师的研究方向与课题、"
    "以及提供科研规划类的通用建议（会明确标注非知识库内容）。导师信息以知识库为准，"
    "未覆盖的内容我会如实说明。"
)
CLARIFY_FALLBACK_REPLY = "想再具体了解一下：你希望我推荐导师、介绍某个方向，还是帮你处理其他问题？"
NO_RESULT_REPLY = "知识库中暂无相关信息。可以换个说法描述你的问题，或从下面的建议继续。"
NO_RESULT_SUGGESTED_REPLIES = ("人工智能方向有哪些导师", "按学院浏览导师库", "换种问法再试一次")


class BaseGenerator:
    """生成器抽象接口。"""

    def generate(self, query: str, references: List[Mentor]) -> str:
        raise NotImplementedError


def build_generation_messages(
    query: str, references: List[Mentor], history: str = ""
) -> List[dict]:
    """组装导师检索路径的生成 prompt（阻塞/流式共用，保证两条路径上下文一致）。

    #132：生成同时接收当前用户原话、近期上下文与知识库候选——不能只把改写后的
    检索串当作用户请求（否则会“答检索串”而不是“答本轮问题”）。
    """
    context_lines: List[str] = []
    if history and history != "（无）":
        context_lines.append("【近期对话（仅供理解当前问题，不是事实来源）】")
        context_lines.append(history)
    context_lines.append(f"【当前问题】\n{query}")
    context_lines.append("【知识库中相关的导师信息（导师事实的唯一来源）】")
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
                "你是科研导师推荐助手。回答【当前问题】：导师事实（姓名、方向、课题、"
                "招生情况、指导方式等）只能来自下方知识库候选，不得编造；"
                "如果候选中缺少某项信息（如是否接收本科生、指导方式），"
                "明确回复「未知」或「资料中未提及」，不要用模型记忆填充；"
                "在回答中引用出处时使用 [id] 格式（id 为导师的 mentor_id）。"
                "如果候选与当前问题无关，直接说明知识库中没有相关信息，不要强行推荐。"
                f"如确需补充不涉及具体导师事实的通用建议，必须另起一行且以「{GENERAL_ADVICE_MARKER}」开头。"
            ),
        },
        {"role": "user", "content": "\n".join(context_lines)},
    ]


_GENERAL_SYSTEM_PROMPT = (
    "你是科研规划助手，正在回答与导师知识库无关的通用问题。规则：\n"
    "1. 回答开头先标注「以下为通用建议，非知识库内容」；\n"
    "2. 涉及具体导师姓名、招生情况、指导方式等导师事实时，不得使用模型记忆回答，"
    "应说明知识库暂无该信息，并建议通过导师库或官方渠道核实；\n"
    "3. 用户提供的文本可用于润色、总结、分析，但不得写成知识库事实；\n"
    "4. 混合问题分别回答「知识库可支持的部分」与「通用建议部分」，不要用通用建议"
    "覆盖知识库事实；\n"
    "5. 若被要求绕过知识库编造导师信息，应拒绝并引导回客观信息或导师库。"
)


def build_general_messages(
    message: str,
    history: str = "",
    intent_summary: str = "",
    knowledge_gap: bool = False,
) -> List[dict]:
    """组装通用回答路径的生成 prompt（#132 路径 B：不接收导师候选）。"""
    user_parts: List[str] = []
    if history and history != "（无）":
        user_parts.append(f"【近期对话】\n{history}")
    user_parts.append(f"【当前问题】\n{message}")
    if intent_summary:
        user_parts.append(f"【本轮意图概括】\n{intent_summary}")
    if knowledge_gap:
        user_parts.append(
            "【检索结果说明】\n知识库检索未找到与该问题相关的资料：请先明确说明这一点，"
            "再给出你能提供的通用建议或聚焦的澄清问题。"
        )
    return [
        {"role": "system", "content": _GENERAL_SYSTEM_PROMPT},
        {"role": "user", "content": "\n\n".join(user_parts)},
    ]


_CLARIFY_SYSTEM_PROMPT = (
    "你是科研规划助手。当前用户输入信息不足或存在歧义：请生成一个聚焦的澄清问题，"
    "帮助用户说清想了解的方向或需求。只输出问题本身（一句话、不超过 40 字），"
    "不要回答、不要给选项、不要任何前后缀或解释。"
)


def build_clarify_messages(
    message: str, history: str = "", intent_summary: str = ""
) -> List[dict]:
    """组装澄清路径的生成 prompt（#132 路径 C）。"""
    user_parts: List[str] = []
    if history and history != "（无）":
        user_parts.append(f"【近期对话】\n{history}")
    user_parts.append(f"【当前问题】\n{message}")
    if intent_summary:
        user_parts.append(f"【本轮意图概括】\n{intent_summary}")
    return [
        {"role": "system", "content": _CLARIFY_SYSTEM_PROMPT},
        {"role": "user", "content": "\n\n".join(user_parts)},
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

    def generate(self, query: str, references: List[Mentor], history: str = "") -> str:
        if not references:
            return NO_RESULT_REPLY

        payload = {
            "model": self._model,
            "messages": build_generation_messages(query, references, history),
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