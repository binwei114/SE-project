"""LLM 调用封装：OpenAI 兼容 chat/completions（总结层与重排层共用）。

设计要点（对齐 `docs/spec/phase2/backend_RAG开发计划.md` §4「总结与重排复用同一 LLM」）：

- **配置驱动**：`LLM_API_KEY` / `LLM_API_BASE` / `LLM_MODEL`（`app/core/config.py`）
  决定调用目标；未配置时 `llm_configured()` 返回 False，上层直接走冻结降级路径，
  不发起任何请求。
- **重试口径与 `embedding.py` 一致**：网络错误 / 5xx 指数退避（`LLM_MAX_RETRIES`，
  默认 1），4xx 不重试。
- **严格 JSON**：`parse_json_payload()` 容忍 ```json 围栏、思考标签与前后缀说明文字，
  只提取第一个配平的 JSON 对象/数组；失败抛 `LLMError`，由上层按冻结规则降级。
- 生成层沿用第一阶段 `generator.py`（同步实现），本模块不接管。
"""

from __future__ import annotations

import asyncio
import json
import re
from typing import Any, Optional, Sequence

import httpx

from app.core.config import settings


class LLMError(RuntimeError):
    """LLM 调用失败或输出不合法；上层据此降级，不改变业务结论。"""


def llm_configured() -> bool:
    """LLM 是否具备可用条件（未配置时上层走降级路径）。"""
    return bool(settings.LLM_API_KEY and settings.LLM_API_BASE and settings.LLM_MODEL)


_client: Optional[httpx.AsyncClient] = None


def _get_client() -> httpx.AsyncClient:
    """进程内共享的异步客户端（与 `embedding.py` 同一单例模式）。"""
    global _client
    if _client is None:
        _client = httpx.AsyncClient(
            timeout=settings.LLM_TIMEOUT_SECONDS,
            headers={"Authorization": f"Bearer {settings.LLM_API_KEY}"},
        )
    return _client


async def reset_llm_client() -> None:
    """释放底层连接（测试或运行期改配置后使用）。"""
    global _client
    if _client is not None:
        await _client.aclose()
        _client = None


async def chat_completion(
    messages: Sequence[dict],
    *,
    temperature: float = 0.2,
    max_tokens: int | None = None,
) -> str:
    """调用 chat/completions 并返回文本内容；失败抛 `LLMError`。"""
    if not llm_configured():
        raise LLMError("LLM 未配置（LLM_API_KEY / LLM_API_BASE / LLM_MODEL）")
    payload = {
        "model": settings.LLM_MODEL,
        "messages": list(messages),
        "temperature": temperature,
        "max_tokens": settings.LLM_MAX_TOKENS if max_tokens is None else max_tokens,
    }
    if settings.LLM_REASONING_EFFORT:
        payload["reasoning_effort"] = settings.LLM_REASONING_EFFORT
    url = f"{settings.LLM_API_BASE.rstrip('/')}/chat/completions"
    last_error: Optional[Exception] = None
    for attempt in range(settings.LLM_MAX_RETRIES + 1):
        try:
            response = await _get_client().post(url, json=payload)
            if response.status_code >= 500:
                raise LLMError(f"LLM 服务 {response.status_code}：{response.text[:200]}")
            if response.status_code != 200:
                raise LLMError(f"LLM 请求失败 {response.status_code}：{response.text[:200]}")
            body = response.json()
            choices = body.get("choices") or []
            content = (choices[0].get("message") or {}).get("content") if choices else None
            if not content or not str(content).strip():
                raise LLMError("LLM 返回内容为空")
            return str(content).strip()
        except (httpx.HTTPError, LLMError, ValueError) as exc:
            last_error = exc
            if attempt < settings.LLM_MAX_RETRIES:
                await asyncio.sleep(0.5 * (2**attempt))
    raise LLMError(f"LLM 调用失败：{last_error}")


_THINK_RE = re.compile(r"<think>.*?</think>", flags=re.DOTALL)
_FENCE_HEAD_RE = re.compile(r"^```[a-zA-Z0-9_-]*\s*")
_FENCE_TAIL_RE = re.compile(r"\s*```$")


def _strip_wrappers(text: str) -> str:
    """去掉思考标签与代码围栏（思考模型/爱加围栏的模型都可能产出）。"""
    cleaned = _THINK_RE.sub("", text or "").strip()
    cleaned = _FENCE_HEAD_RE.sub("", cleaned)
    cleaned = _FENCE_TAIL_RE.sub("", cleaned)
    return cleaned.strip()


def parse_json_payload(text: str) -> Any:
    """从 LLM 输出中提取严格 JSON（容忍围栏/思考标签/前后缀文字）。

    只取第一个配平的 JSON 对象或数组；无法解析时抛 `LLMError`。
    """
    cleaned = _strip_wrappers(text)
    try:
        return json.loads(cleaned)
    except json.JSONDecodeError:
        pass

    start = -1
    for index, char in enumerate(cleaned):
        if char in "{[":
            start = index
            break
    if start < 0:
        raise LLMError("LLM 输出中未找到 JSON")
    opener = cleaned[start]
    closer = "}" if opener == "{" else "]"
    depth = 0
    in_string = False
    escaped = False
    for index in range(start, len(cleaned)):
        char = cleaned[index]
        if in_string:
            if escaped:
                escaped = False
            elif char == "\\":
                escaped = True
            elif char == '"':
                in_string = False
            continue
        if char == '"':
            in_string = True
        elif char == opener:
            depth += 1
        elif char == closer:
            depth -= 1
            if depth == 0:
                try:
                    return json.loads(cleaned[start : index + 1])
                except json.JSONDecodeError as exc:
                    raise LLMError(f"LLM 输出 JSON 解析失败：{exc}") from exc
    raise LLMError("LLM 输出 JSON 未闭合")


__all__ = [
    "LLMError",
    "llm_configured",
    "chat_completion",
    "reset_llm_client",
    "parse_json_payload",
]
