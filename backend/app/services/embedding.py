"""Embedding 服务：provider、维度与模型统一走配置（`app/core/config.py`）。

设计要点：

- **配置驱动**：`EMBEDDING_PROVIDER` / `EMBEDDING_DIM` / `EMBEDDING_MODEL` /
  `EMBEDDING_API_BASE` / `EMBEDDING_API_KEY` 决定用哪个 provider 与几维向量；
  代码不硬编码维度与 endpoint。
- **未配置即降级**：`get_embedding_provider()` 返回的 provider 若 `available=False`，
  上层（审核发布、RAG 检索）应降级为关键词检索，接口结构不变。
- **provider 取值**：`openai`（OpenAI 兼容 `/embeddings`，默认）、`mock`（本地确定性
  向量，仅供离线冒烟/验收）、`none`（显式关闭）。
- **维度校验**：返回值维度必须等于 `EMBEDDING_DIM`，否则抛 `EmbeddingError`，
  避免把错误维度的向量写进 `vector(1024)` 列。
"""

from __future__ import annotations

import asyncio
import hashlib
import math
import re
from typing import Iterable, List, Optional, Sequence

import httpx

from app.core.config import settings

# 生成向量时纳入的字段顺序（与 database_schema.md / RAG 计划一致）
MENTOR_EMBEDDING_FIELDS = (
    "research_directions",
    "topics",
    "tags",
    "description",
    "papers",
)


class EmbeddingError(RuntimeError):
    """embedding 调用失败或配置不合法；上层据此降级，不改变业务结论。"""


class BaseEmbeddingProvider:
    """embedding provider 抽象。"""

    name = "base"
    model = ""
    dim = 0
    available = False

    async def embed_documents(self, texts: Sequence[str]) -> List[List[float]]:
        raise NotImplementedError

    async def embed_query(self, text: str) -> List[float]:
        vectors = await self.embed_documents([text])
        return vectors[0]

    async def aclose(self) -> None:
        """释放底层连接（httpx 客户端等）。"""
        return None

    # --- 内部工具 ---
    def _check_dim(self, vector: Sequence[float], index: int = -1) -> List[float]:
        if len(vector) != settings.EMBEDDING_DIM:
            raise EmbeddingError(
                f"embedding 维度不匹配：provider 返回 {len(vector)} 维，"
                f"配置 EMBEDDING_DIM={settings.EMBEDDING_DIM}"
                + (f"（第 {index} 条）" if index >= 0 else "")
            )
        return [float(v) for v in vector]


class DisabledEmbedding(BaseEmbeddingProvider):
    """显式关闭（`EMBEDDING_PROVIDER=none`）时使用：调用即报错，由上层降级。"""

    name = "none"
    available = False

    async def embed_documents(self, texts: Sequence[str]) -> List[List[float]]:
        raise EmbeddingError("embedding 未启用（EMBEDDING_PROVIDER=none）")


class OpenAICompatibleEmbedding(BaseEmbeddingProvider):
    """OpenAI 兼容 `/embeddings` 接口（DeepSeek / 通义 / OpenAI 等均可）。"""

    name = "openai"

    def __init__(
        self,
        api_base: str,
        api_key: str,
        model: str,
        batch_size: int,
        timeout: float,
        max_retries: int,
    ) -> None:
        self.api_base = api_base.rstrip("/")
        self.model = model
        self.dim = settings.EMBEDDING_DIM
        self.batch_size = max(1, batch_size)
        self.max_retries = max(0, max_retries)
        self._client = httpx.AsyncClient(
            timeout=timeout, headers={"Authorization": f"Bearer {api_key}"}
        )
        self.available = True

    async def embed_documents(self, texts: Sequence[str]) -> List[List[float]]:
        items = list(texts)
        vectors: List[List[float]] = []
        for start in range(0, len(items), self.batch_size):
            chunk = items[start : start + self.batch_size]
            payload = {"model": self.model, "input": chunk}
            data = await self._post_with_retry(payload)
            rows = sorted(data.get("data", []), key=lambda r: r.get("index", 0))
            if len(rows) != len(chunk):
                raise EmbeddingError(
                    f"embedding 返回条数不一致：请求 {len(chunk)} 条，返回 {len(rows)} 条"
                )
            for offset, row in enumerate(rows):
                vectors.append(self._check_dim(row.get("embedding") or [], start + offset))
        return vectors

    async def _post_with_retry(self, payload: dict) -> dict:
        last_error: Optional[Exception] = None
        for attempt in range(self.max_retries + 1):
            try:
                response = await self._client.post(f"{self.api_base}/embeddings", json=payload)
                if response.status_code >= 500:
                    raise EmbeddingError(f"embedding 服务 {response.status_code}：{response.text[:200]}")
                if response.status_code != 200:
                    raise EmbeddingError(
                        f"embedding 请求失败 {response.status_code}：{response.text[:200]}"
                    )
                return response.json()
            except (httpx.HTTPError, EmbeddingError) as exc:
                last_error = exc
                if attempt < self.max_retries:
                    await asyncio.sleep(0.5 * (2**attempt))
        raise EmbeddingError(f"embedding 调用失败：{last_error}")

    async def aclose(self) -> None:
        await self._client.aclose()


class MockEmbedding(BaseEmbeddingProvider):
    """本地确定性向量（词袋哈希 + L2 归一化）。

    **仅供离线冒烟与验收**：能验证“向量写入 / 余弦检索 / 降级链路是否连通”，
    不代表语义检索质量；正式演示与验收需配置真实 provider。
    """

    name = "mock"

    def __init__(self, dim: Optional[int] = None) -> None:
        self.dim = dim or settings.EMBEDDING_DIM
        self.model = "mock-hash-embedding"
        self.available = True

    async def embed_documents(self, texts: Sequence[str]) -> List[List[float]]:
        return [self._vectorize(t) for t in texts]

    def _vectorize(self, text: str) -> List[float]:
        vector = [0.0] * self.dim
        for token in self._tokenize(text):
            digest = hashlib.md5(token.encode("utf-8")).digest()
            index = int.from_bytes(digest[:4], "big") % self.dim
            sign = 1.0 if digest[4] % 2 == 0 else -1.0
            vector[index] += sign
        norm = math.sqrt(sum(v * v for v in vector))
        if norm == 0:
            vector[0] = 1.0
            return vector
        return [v / norm for v in vector]

    @staticmethod
    def _tokenize(text: str) -> Iterable[str]:
        lowered = (text or "").lower()
        latin = re.findall(r"[a-z0-9_]+", lowered)
        cjk = re.findall(r"[\u4e00-\u9fff]", lowered)
        bigrams = [a + b for a, b in zip(cjk, cjk[1:])]
        return [*latin, *cjk, *bigrams]


_provider: Optional[BaseEmbeddingProvider] = None


def get_embedding_provider() -> BaseEmbeddingProvider:
    """按配置返回进程内单例 provider（未配置/关闭时返回不可用 provider）。"""
    global _provider
    if _provider is not None:
        return _provider

    provider = settings.EMBEDDING_PROVIDER.strip().lower()
    if provider == "mock":
        _provider = MockEmbedding()
    elif provider == "openai" and settings.embedding_configured:
        _provider = OpenAICompatibleEmbedding(
            api_base=settings.EMBEDDING_API_BASE,
            api_key=settings.EMBEDDING_API_KEY,
            model=settings.EMBEDDING_MODEL,
            batch_size=settings.EMBEDDING_BATCH_SIZE,
            timeout=settings.EMBEDDING_TIMEOUT_SECONDS,
            max_retries=settings.EMBEDDING_MAX_RETRIES,
        )
    else:
        _provider = DisabledEmbedding()
    return _provider


def reset_embedding_provider() -> None:
    """清空单例（测试或运行期改配置后使用）。"""
    global _provider
    _provider = None


def build_mentor_text(mentor: object) -> str:
    """把导师条目拼成用于 embedding 的检索文本。

    字段顺序：研究方向 → 课题 → 标签 → 简介 → 论文标题。兼容 Pydantic 模型与
    ORM 模型（都用属性访问）。
    """

    def _list(name: str) -> str:
        values = getattr(mentor, name, None) or []
        if name == "papers":
            titles = []
            for paper in values:
                title = paper.get("title") if isinstance(paper, dict) else getattr(paper, "title", None)
                if title:
                    titles.append(str(title))
            return "；".join(titles)
        return "；".join(str(v) for v in values)

    parts = [
        _list("research_directions"),
        _list("topics"),
        _list("tags"),
        getattr(mentor, "description", "") or "",
        _list("papers"),
    ]
    return "\n".join(p.strip() for p in parts if p and p.strip())


__all__ = [
    "MENTOR_EMBEDDING_FIELDS",
    "EmbeddingError",
    "BaseEmbeddingProvider",
    "DisabledEmbedding",
    "OpenAICompatibleEmbedding",
    "MockEmbedding",
    "get_embedding_provider",
    "reset_embedding_provider",
    "build_mentor_text",
]
