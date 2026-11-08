"""数据库自检（简易验收入口）：一条命令跑通数据层主要链路。

    python -m app.db.selfcheck                       # 默认查询串
    python -m app.db.selfcheck --query "机器人操作技能"
    python -m app.db.selfcheck --out ../docs/process/phase2/evidence/database/selfcheck-2026-11-01.txt

检查内容（与 `docs/process/phase2/phase2-db-acceptance.md` 的简易验收步骤对应）：

1. 连接与 5 张表行数；
2. 主键序列已推进（种子固定 id 之后不冲突）；
3. embedding provider 可用性与向量维度；
4. 向量检索：TOP-3 命中（只含 approved 条目）；
5. 会话链路：新建 session → 写 2 条 message → 读回 → TTL 字段；
6. 提交链路：插入 pending 条目 + submit 审核记录（同一事务）→ 级联删除还原。

不会修改种子数据；第 6 步的临时条目在结束时删除。
退出码：0 全通过；1 有失败项。
"""

from __future__ import annotations

import argparse
import asyncio
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import List, Optional, Tuple

from sqlalchemy import func, select, text

from app.core.config import settings
from app.data.vector_store import get_vector_store
from app.db.health import mask_dsn
from app.db.models import ChatSession, Mentor, Message, ReviewRecord
from app.db.session import dispose_engine, session_scope
from app.services.embedding import EmbeddingError, get_embedding_provider

DEFAULT_QUERY = "我想做机器人操作与强化学习方向的研究"

Lines = List[Tuple[bool, str]]


def _ok(lines: Lines, item: str, detail: str = "") -> None:
    lines.append((True, f"[PASS] {item}" + (f"：{detail}" if detail else "")))


def _bad(lines: Lines, item: str, detail: str) -> None:
    lines.append((False, f"[FAIL] {item}：{detail}"))


async def _check_tables(lines: Lines) -> bool:
    async with session_scope() as session:
        counts = {}
        for table in ("mentors", "review_records", "mentor_embeddings", "sessions", "messages"):
            counts[table] = int(
                (await session.execute(text(f"SELECT count(*) FROM {table}"))).scalar_one()
            )
    _ok(lines, "连接与表", f"连接串 {mask_dsn(settings.DATABASE_URL)}；行数 {counts}")
    return counts["mentors"] > 0


async def _check_sequence(lines: Lines) -> None:
    async with session_scope() as session:
        seq = (
            await session.execute(text("SELECT pg_get_serial_sequence('mentors', 'id')"))
        ).scalar_one()
        last_value, is_called = (
            await session.execute(text(f"SELECT last_value, is_called FROM {seq}"))
        ).one()
        max_id = (await session.execute(text("SELECT COALESCE(max(id), 0) FROM mentors"))).scalar_one()
    effective = last_value if is_called else last_value - 1
    if effective >= max_id:
        _ok(lines, "mentors.id 序列", f"last_value={last_value} ≥ max(id)={max_id}")
    else:
        _bad(lines, "mentors.id 序列", f"last_value={last_value} < max(id)={max_id}，请重跑 seed")


async def _check_search(lines: Lines, query: str) -> None:
    provider = get_embedding_provider()
    if not provider.available:
        lines.append(
            (
                True,
                f"[SKIP] 向量检索：embedding 未配置（provider={provider.name}），"
                "RAG 降级为关键词检索，接口结构不变",
            )
        )
        return
    try:
        vector = await provider.embed_query(query)
    except EmbeddingError as exc:
        _bad(lines, "embedding 调用", str(exc))
        return
    finally:
        await provider.aclose()

    async with session_scope() as session:
        store = await get_vector_store(session)
        hits = await store.search(vector, top_k=3)
        total = await store.count()
    if not hits:
        _bad(lines, "向量检索", "无命中（mentor_embeddings 是否为空？）")
        return
    detail = "；".join(
        f"{h.mentor_id}.{getattr(h.mentor, 'name', '?')} d={h.distance:.4f}" for h in hits
    )
    _ok(
        lines,
        "向量检索 TOP-3",
        f"query=「{query}」→ {detail}（库内向量 {total} 条，仅 approved 参与）",
    )


async def _check_session(lines: Lines) -> None:
    now = datetime.now(timezone.utc)
    async with session_scope() as session:
        chat = ChatSession(expires_at=now + timedelta(days=settings.SESSION_TTL_DAYS))
        session.add(chat)
        await session.flush()
        session_id = chat.session_id
        session.add_all(
            [
                Message(session_id=session_id, role="user", content="自检：用户消息"),
                Message(
                    session_id=session_id,
                    role="assistant",
                    content="自检：助手消息",
                    citations=[{"mentor_id": 1, "reason": "自检"}],
                ),
            ]
        )
        await session.flush()

    async with session_scope() as session:
        rows = (
            await session.execute(
                select(Message).where(Message.session_id == session_id).order_by(Message.id)
            )
        ).scalars().all()
        stored = await session.get(ChatSession, session_id)
        ttl_days = (stored.expires_at - now).total_seconds() / 86400 if stored else 0
        for row in rows:
            await session.delete(row)
        if stored is not None:
            await session.delete(stored)

    if len(rows) == 2 and 6.9 <= ttl_days <= 7.1:
        _ok(
            lines,
            "会话链路",
            f"session_id={session_id} 写入 {len(rows)} 条消息，TTL≈{ttl_days:.2f} 天，已清理",
        )
    else:
        _bad(lines, "会话链路", f"消息数={len(rows)}，TTL={ttl_days:.2f} 天（期望 2 条 / 7 天）")


async def _check_submit_transaction(lines: Lines) -> None:
    """同一事务写 mentors + review_records（schema 文档 4.1），随后级联删除。"""
    async with session_scope() as session:
        mentor = Mentor(
            name="自检临时条目",
            title="助理教授",
            college="自检学院",
            major="",
            research_directions=["人工智能"],
            topics=["自检课题"],
            description="selfcheck 临时条目，执行结束即删除",
            papers=[],
            tags=["selfcheck"],
            status="pending",
            created_by="selfcheck",
        )
        session.add(mentor)
        await session.flush()
        new_id = mentor.id
        session.add(
            ReviewRecord(
                mentor_id=new_id,
                decision="submit",
                previous_status=None,
                new_status="pending",
                reviewer="selfcheck",
            )
        )
        await session.flush()

    async with session_scope() as session:
        records = int(
            (
                await session.execute(
                    select(func.count())
                    .select_from(ReviewRecord)
                    .where(ReviewRecord.mentor_id == new_id)
                )
            ).scalar_one()
        )
        row = await session.get(Mentor, new_id)
        if row is not None:
            await session.delete(row)

    async with session_scope() as session:
        left = await session.get(Mentor, new_id)
        records_after = int(
            (
                await session.execute(
                    select(func.count())
                    .select_from(ReviewRecord)
                    .where(ReviewRecord.mentor_id == new_id)
                )
            ).scalar_one()
        )

    if records == 1 and left is None and records_after == 0:
        _ok(
            lines,
            "提交事务",
            f"新条目 id={new_id}（序列自增）＋1 条 submit 记录，已级联清理",
        )
    else:
        _bad(
            lines,
            "提交事务",
            f"records={records}（期望 1），mentor 残留={left is not None}，records_after={records_after}",
        )


async def run_selfcheck(query: str) -> Lines:
    lines: Lines = []
    print(f"== 数据库自检（P2-02）==\n")
    if not await _check_tables(lines):
        _bad(lines, "种子数据", "mentors 为空，请执行 python -m app.db.seed")
        for _, line in lines:
            print(line)
        return lines
    await _check_sequence(lines)
    await _check_search(lines, query)
    await _check_session(lines)
    await _check_submit_transaction(lines)
    for _, line in lines:
        print(line)
    ok = all(passed for passed, _ in lines)
    print(f"\n结论：{'通过' if ok else '未通过'}")
    return lines


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="数据库自检（简易验收）")
    parser.add_argument("--query", default=DEFAULT_QUERY, help="向量检索用的查询串")
    parser.add_argument("--out", default=None, help="把结果写入文件（UTF-8）")
    args = parser.parse_args(argv)

    async def _run() -> Lines:
        try:
            return await run_selfcheck(args.query)
        finally:
            await dispose_engine()

    lines = asyncio.run(_run())
    if args.out:
        out_path = Path(args.out)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text("\n".join(line for _, line in lines) + "\n", encoding="utf-8")
        print(f"结果已写入：{out_path}")
    return 0 if all(passed for passed, _ in lines) else 1


if __name__ == "__main__":
    sys.exit(main())
