"""11/3 检查点：实测 embedding provider / model / 维度一致性。

用法（在 `backend/` 目录执行）：

    python scripts/verify_embedding.py

只输出非敏感结果（provider / model / api_base / 配置维度 / 实测维度 / 耗时 /
相似度抽样），**绝不打印 API Key**；配置来自本机 `.env` 或环境变量。
退出码：0 = 验证通过；1 = 验证失败（当天登记风险，11/5 复核）。
"""

from __future__ import annotations

import asyncio
import math
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.core.config import settings  # noqa: E402
from app.services.embedding import (  # noqa: E402
    EmbeddingError,
    get_embedding_provider,
)


def _cosine_similarity(a: list, b: list) -> float:
    dot = sum(x * y for x, y in zip(a, b))
    norm_a = math.sqrt(sum(x * x for x in a))
    norm_b = math.sqrt(sum(y * y for y in b))
    if norm_a == 0 or norm_b == 0:
        return 0.0
    return dot / (norm_a * norm_b)


async def main() -> int:
    provider = get_embedding_provider()
    print(f"provider          : {provider.name}")
    print(f"provider.available: {provider.available}")
    print(f"model             : {provider.model or settings.EMBEDDING_MODEL or '(未配置)'}")
    print(f"api_base          : {settings.EMBEDDING_API_BASE or '(未配置)'}")
    print(f"EMBEDDING_DIM     : {settings.EMBEDDING_DIM}")

    if not provider.available:
        print("[FAIL] embedding provider 不可用（未配置 / EMBEDDING_PROVIDER=none）")
        print("       请先在本机 backend/.env 配置 EMBEDDING_* 后重试；")
        print("       今日内将此结果登记为风险，11/5 复核。")
        return 1

    texts = [
        "自然语言处理 大语言模型 本科生科研项目",
        "计算机体系结构 高性能计算",
        "食堂晚饭吃什么",
    ]
    try:
        started = time.perf_counter()
        vectors = await provider.embed_documents(texts)
        elapsed_ms = (time.perf_counter() - started) * 1000
    except EmbeddingError as exc:
        print(f"[FAIL] embedding 调用失败：{exc}")
        print("       今日内将此结果登记为风险，11/5 复核。")
        return 1
    finally:
        await provider.aclose()

    dims = [len(v) for v in vectors]
    print(f"实测维度          : {dims[0]}（{len(texts)} 条输入维度一致：{len(set(dims)) == 1}）")
    print(f"总耗时            : {elapsed_ms:.0f} ms（{len(texts)} 条）")
    if dims[0] != settings.EMBEDDING_DIM:
        print(
            f"[FAIL] 维度不一致：provider 返回 {dims[0]} 维，EMBEDDING_DIM={settings.EMBEDDING_DIM}；"
            "       按 RAG 计划 §7-2：首次建库前改 EMBEDDING_DIM 与 schema。"
        )
        return 1

    related = _cosine_similarity(vectors[0], vectors[1])
    unrelated = _cosine_similarity(vectors[0], vectors[2])
    print(f"相似度抽样        : 相关对 {related:.4f} / 无关对 {unrelated:.4f}")
    print("[OK] provider/model/维度验证通过（1024 维一致性成立）")
    return 0


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
