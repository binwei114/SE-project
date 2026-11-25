"""LLM 调用封装：OpenAI 兼容 chat/completions（总结层与重排层共用）。

设计要点（对齐 `docs/spec/phase2/backend_RAG开发计划.md` §4「总结与重排复用同一 LLM」）：

- **配置驱动**：`LLM_API_KEY` / `LLM_API_BASE` / `LLM_MODEL`（`app/core/config.py`）
  决定调用目标；未配置时 `llm_configured()` 返回 False，上层直接走冻结降级路径，
  不发起任何请求。
- **重试口径与 `embedding.py` 一致**：网络错误 / 5xx 指数退避（`LLM_MAX_RETRIES`，
  默认 1），4xx 不重试。
- **严格 JSON**：`parse_json_payload()` 容忍 ```json 围栏、思考标签与前后缀说明文字，
  只提取第一个配平的 JSON 对象/数组；失败抛 `LLMError`，由上层按冻结规则降级。
- 生成层沿用第一阶段 `generator.py`（同步实现）；P4-03 起本模块新增
  `stream_chat_completion()`（OpenAI 兼容流式），供 `POST /api/chat/stream` 使用。
"""

from __future__ import annotations

import asyncio
import json
import re
from typing import Any, AsyncIterator, Optional, Sequence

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


def _chat_payload(
    messages: Sequence[dict],
    *,
    temperature: float,
    max_tokens: int | None,
    stream: bool = False,
) -> dict:
    """构造 chat/completions 请求体（阻塞与流式共用，保证两条路径参数一致）。"""
    payload = {
        "model": settings.LLM_MODEL,
        "messages": list(messages),
        "temperature": temperature,
        "max_tokens": settings.LLM_MAX_TOKENS if max_tokens is None else max_tokens,
    }
    if settings.LLM_REASONING_EFFORT:
        payload["reasoning_effort"] = settings.LLM_REASONING_EFFORT
    if stream:
        payload["stream"] = True
    return payload


async def chat_completion(
    messages: Sequence[dict],
    *,
    temperature: float = 0.2,
    max_tokens: int | None = None,
) -> str:
    """调用 chat/completions 并返回文本内容；失败抛 `LLMError`。"""
    if not llm_configured():
        raise LLMError("LLM 未配置（LLM_API_KEY / LLM_API_BASE / LLM_MODEL）")
    payload = _chat_payload(
        messages, temperature=temperature, max_tokens=max_tokens
    )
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


async def stream_chat_completion(
    messages: Sequence[dict],
    *,
    temperature: float = 0.2,
    max_tokens: int | None = None,
) -> AsyncIterator[str]:
    """流式调用 chat/completions，逐段产出正文增量；失败抛 `LLMError`（P4-03）。

    - 只透传 `choices[0].delta.content`；`reasoning_content` 等推理字段不外发
      （推理过程输出不在本期范围）；
    - 忽略 SSE 注释行（`: ping`）与无 `data:` 前缀的行；`[DONE]` 即结束；
    - 已产出增量后不再重试（已发出的内容无法回放），失败直接抛 `LLMError`，
      由调用方决定终止流或降级。
    """
    if not llm_configured():
        raise LLMError("LLM 未配置（LLM_API_KEY / LLM_API_BASE / LLM_MODEL）")
    payload = _chat_payload(
        messages, temperature=temperature, max_tokens=max_tokens, stream=True
    )
    url = f"{settings.LLM_API_BASE.rstrip('/')}/chat/completions"
    last_error: Optional[Exception] = None
    for attempt in range(settings.LLM_MAX_RETRIES + 1):
        produced = False
        try:
            async with _get_client().stream("POST", url, json=payload) as response:
                if response.status_code != 200:
                    body = (await response.aread()).decode("utf-8", "replace")[:200]
                    raise LLMError(f"LLM 请求失败 {response.status_code}：{body}")
                async for line in response.aiter_lines():
                    if not line or line.startswith(":"):
                        continue
                    if not line.startswith("data:"):
                        continue
                    data = line[len("data:") :].strip()
                    if not data:
                        continue
                    if data == "[DONE]":
                        break
                    try:
                        chunk = json.loads(data)
                    except ValueError as exc:
                        raise LLMError(f"LLM 流式输出不是合法 JSON：{exc}") from exc
                    choices = chunk.get("choices") or []
                    if not choices:
                        continue
                    delta = (choices[0].get("delta") or {}).get("content")
                    if delta:
                        produced = True
                        yield str(delta)
            return
        except (httpx.HTTPError, LLMError, ValueError) as exc:
            last_error = exc
            if produced or attempt >= settings.LLM_MAX_RETRIES:
                break
            await asyncio.sleep(0.5 * (2**attempt))
    raise LLMError(f"LLM 流式调用失败：{last_error}")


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
    "stream_chat_completion",
    "reset_llm_client",
    "parse_json_payload",
]
