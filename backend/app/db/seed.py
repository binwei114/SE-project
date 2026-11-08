"""种子导入：把 `app/data/seed_data.py` 的 13 位虚构导师写入数据库。

幂等：按固定主键 `id = 1..13` 做 `INSERT ... ON CONFLICT (id) DO UPDATE`，
**可以重复执行**；重复执行只刷新字段，不会产生重复条目，也不会打断已有审核记录。

命令（在 `backend/` 目录下执行）：

    python -m app.db.seed                  # 导入 + 按配置生成向量
    python -m app.db.seed --skip-embedding # 只导数据（未配置 embedding 时）

导入完成后会同步 `mentors.id` 序列（`setval`），否则后续 `POST /api/mentors`
会因序列未推进而主键冲突。
"""

from __future__ import annotations

import argparse
import asyncio
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from sqlalchemy import func, select, text
from sqlalchemy.dialects.postgresql import insert as pg_insert

from app.core.config import settings
from app.data.seed_data import SEED_MENTORS
from app.data.vector_store import get_vector_store
from app.db.models import Mentor
from app.db.session import dispose_engine, session_scope
from app.services.embedding import (
    MENTOR_EMBEDDING_FIELDS,
    EmbeddingError,
    build_mentor_text,
    get_embedding_provider,
)


def _as_utc(value: datetime) -> datetime:
    """种子里的时间是 naive UTC，落 timestamptz 前补时区。"""
    return value if value.tzinfo is not None else value.replace(tzinfo=timezone.utc)


def _paper_payload(papers: List[Any]) -> List[Dict[str, str]]:
    payload: List[Dict[str, str]] = []
    for paper in papers:
        title = getattr(paper, "title", None)
        url = getattr(paper, "url", None)
        if title:
            payload.append({"title": str(title), "url": str(url) if url else ""})
    return payload


def seed_row(mentor: Any) -> Dict[str, Any]:
    """把种子 Pydantic 模型转成 `mentors` 行（字段对齐 database_schema.md）。"""
    return {
        "id": mentor.id,
        "name": mentor.name,
        "title": mentor.title,
        "college": mentor.college,
        "major": mentor.major or "",
        "research_directions": list(mentor.research_directions),
        "topics": list(mentor.topics),
        "description": mentor.description or "",
        "homepage_url": str(mentor.homepage_url) if mentor.homepage_url else None,
        "papers": _paper_payload(mentor.papers),
        "tags": list(mentor.tags),
        "status": "approved",
        "embedding_status": "not_applicable",
        "created_by": "seed",
        "source_url": None,
        "created_at": _as_utc(mentor.created_at),
        "updated_at": _as_utc(mentor.updated_at),
    }


async def _upsert_mentors(session: Any) -> int:
    rows = [seed_row(m) for m in SEED_MENTORS]
    stmt = pg_insert(Mentor).values(rows)
    stmt = stmt.on_conflict_do_update(
        index_elements=[Mentor.id],
        set_={
            "name": stmt.excluded.name,
            "title": stmt.excluded.title,
            "college": stmt.excluded.college,
            "major": stmt.excluded.major,
            "research_directions": stmt.excluded.research_directions,
            "topics": stmt.excluded.topics,
            "description": stmt.excluded.description,
            "homepage_url": stmt.excluded.homepage_url,
            "papers": stmt.excluded.papers,
            "tags": stmt.excluded.tags,
            "status": stmt.excluded.status,
            "created_by": stmt.excluded.created_by,
            "updated_at": func.now(),
        },
    )
    await session.execute(stmt)
    return len(rows)


async def _sync_sequences(session: Any) -> None:
    """种子使用固定 id，导入后必须把序列推到 max(id)，否则新插入会主键冲突。"""
    await session.execute(
        text(
            "SELECT setval(pg_get_serial_sequence('mentors', 'id'), "
            "COALESCE((SELECT max(id) FROM mentors), 0) + 1, false)"
        )
    )


async def _embed_approved(session: Any, provider: Any) -> Dict[str, int]:
    """为已发布条目生成向量；失败只置 `failed`，不回滚数据。"""
    mentors = (
        (await session.execute(select(Mentor).where(Mentor.status == "approved").order_by(Mentor.id)))
        .scalars()
        .all()
    )
    if not mentors:
        return {"ready": 0, "failed": 0}

    store = await get_vector_store(session)
    summary = {"ready": 0, "failed": 0}
    try:
        vectors = await provider.embed_documents([build_mentor_text(m) for m in mentors])
    except EmbeddingError as exc:
        print(f"[WARN] embedding 调用失败，条目保持 not_applicable/failed：{exc}")
        for mentor in mentors:
            mentor.embedding_status = "failed"
        summary["failed"] = len(mentors)
        return summary

    for mentor, vector in zip(mentors, vectors):
        await store.upsert(
            mentor_id=mentor.id,
            vector=vector,
            model=provider.model,
            source_fields=list(MENTOR_EMBEDDING_FIELDS),
        )
        mentor.embedding_status = "ready"
        summary["ready"] += 1
    return summary


async def seed(skip_embedding: bool = False) -> Dict[str, Any]:
    """执行导入，返回摘要（供 CLI 与冒烟脚本打印）。"""
    provider = get_embedding_provider()
    result: Dict[str, Any] = {
        "provider": provider.name,
        "provider_available": provider.available,
        "model": provider.model,
        "imported": 0,
        "embedding": {"ready": 0, "failed": 0},
        "total_mentors": 0,
        "vector_count": 0,
    }

    async with session_scope() as session:
        result["imported"] = await _upsert_mentors(session)
        await _sync_sequences(session)

        if not skip_embedding and provider.available:
            result["embedding"] = await _embed_approved(session, provider)
        elif not skip_embedding:
            print(
                "[INFO] embedding 未配置（EMBEDDING_PROVIDER/EMBEDDING_API_KEY），"
                "条目保持 not_applicable，RAG 走关键词降级"
            )

        result["total_mentors"] = int(
            (await session.execute(select(func.count()).select_from(Mentor))).scalar_one()
        )

    if provider.available and not skip_embedding:
        store = await get_vector_store()
        try:
            result["vector_count"] = await store.count()
        finally:
            await store.aclose()

    return result


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="导入 13 位虚构导师种子数据（幂等）")
    parser.add_argument("--skip-embedding", action="store_true", help="只导数据，不生成向量")
    args = parser.parse_args(argv)

    print(f"目标数据库：{settings.DATABASE_URL.split('@')[-1]}")
    try:
        summary = asyncio.run(_run(args.skip_embedding))
    except Exception as exc:  # noqa: BLE001 - CLI 需要给出可读失败原因
        print(f"[FAIL] 种子导入失败：{type(exc).__name__}: {exc}")
        print("       请先执行迁移：alembic upgrade head")
        return 1

    print(f"provider：{summary['provider']}（available={summary['provider_available']}）")
    print(f"导入/更新：{summary['imported']} 条；库中 mentors 共 {summary['total_mentors']} 条")
    print(
        f"向量：ready={summary['embedding']['ready']} failed={summary['embedding']['failed']}"
        f"；mentor_embeddings 共 {summary['vector_count']} 条"
    )
    print("[OK] 种子导入完成（可重复执行）")
    return 0


async def _run(skip_embedding: bool) -> Dict[str, Any]:
    """在同一个事件循环里导入并释放连接池。"""
    try:
        return await seed(skip_embedding=skip_embedding)
    finally:
        await dispose_engine()


if __name__ == "__main__":
    raise SystemExit(main())
