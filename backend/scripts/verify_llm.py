"""真实 LLM 链路验证：回复决策 + 重排（不依赖数据库）。

用法（在 `backend/` 目录，`.env` 已配置 LLM_* 后执行）：

    python scripts/verify_llm.py

只输出非敏感结果（模型名、各环节结果与耗时），不打印 API Key。
退出码：0 = 验证通过；1 = 未配置或真实调用失败。
"""

from __future__ import annotations

import asyncio
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.core.config import settings  # noqa: E402
from app.data.seed_data import SEED_MENTORS  # noqa: E402
from app.services import llm as llm_service  # noqa: E402
from app.services.conversation import ContextMessage  # noqa: E402
from app.services.reply_decision import decide  # noqa: E402
from app.services.reranker import Candidate, rerank  # noqa: E402


async def main() -> int:
    print("LLM_API_BASE :", settings.LLM_API_BASE or "(未配置)")
    print("LLM_MODEL    :", settings.LLM_MODEL or "(未配置)")
    print("LLM_API_KEY  :", "已配置" if settings.LLM_API_KEY else "(未配置)")
    if not llm_service.llm_configured():
        print()
        print("[FAIL] LLM 未配置：请在 backend/.env 填 LLM_API_KEY / LLM_API_BASE / LLM_MODEL 后重试")
        return 1

    failures: list[str] = []

    # ------------------------------------------------------- 1) 回复决策（多轮指代）
    context = [
        ContextMessage(role="user", content="我想做体系结构方向的研究"),
        ContextMessage(
            role="assistant",
            content="知识库中体系结构方向有秦朗老师（教授，计算机学院）。",
            citations=[{"mentor_id": 12, "mentor_name": "秦朗"}],
        ),
    ]
    message = "他的课题是什么？最好对本科生友好"
    print()
    print("[1] 回复决策（reply_decision.decide，真实 DeepSeek 调用）")
    started = time.perf_counter()
    decision = await decide(message, context)
    elapsed_ms = (time.perf_counter() - started) * 1000
    reason = f"（{decision.degrade_reason}）" if decision.degraded else ""
    print(f"    耗时          : {elapsed_ms:.0f} ms")
    print(f"    degraded      : {decision.degraded}{reason}")
    print(f"    mode          : {decision.mode}")
    print(f"    intent_summary: {decision.intent_summary or '(空)'}")
    print(f"    constraints   : {list(decision.constraints) or '(空)'}")
    print(f"    search_query  : {decision.search_query}")
    print(f"    suggested     : {list(decision.suggested_replies) or '(空)'}")
    if decision.degraded:
        failures.append("决策层降级（真实调用失败）")
    else:
        print("    人工检查      : mode 应为 mentor_search，search_query 应把「他」消解为体系结构方向")

    # ------------------------------------------------------- 2) 重排（候选 = 种子导师）
    candidates = [Candidate(mentor_id=m.id, mentor=m) for m in SEED_MENTORS]
    query = decision.search_query if not decision.degraded else message
    print()
    print(f"[2] 重排（reranker.rerank，真实 DeepSeek 调用；候选 = {len(candidates)} 位种子导师）")
    started = time.perf_counter()
    picks, degraded = await rerank(query=query, candidates=candidates, top_k=settings.RAG_RETURN_K)
    elapsed_ms = (time.perf_counter() - started) * 1000
    print(f"    耗时          : {elapsed_ms:.0f} ms")
    print(f"    degraded      : {degraded}")
    known_ids = {c.mentor_id for c in candidates}
    name_by_id = {m.id: m.name for m in SEED_MENTORS}
    for pick in picks:
        mark = "OK" if pick.mentor_id in known_ids else "编造(异常!)"
        print(f"    - mentor_id={pick.mentor_id}（{name_by_id.get(pick.mentor_id, '?')}）[{mark}]")
        print(f"      reason         : {pick.reason}")
        print(f"      matched_fields : {list(pick.matched_fields) or '(空)'}")
    if degraded:
        failures.append("重排层降级（真实调用失败）")
    if not picks:
        failures.append("重排返回空列表")
    if any(p.mentor_id not in known_ids for p in picks):
        failures.append("重排输出了候选外的 mentor_id")

    # ------------------------------------------------------- 汇总
    print()
    if failures:
        for item in failures:
            print(f"[FAIL] {item}")
        return 1
    print("[OK] LLM 真实链路验证通过（决策 + 重排均为真实调用，未降级）")
    return 0


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
