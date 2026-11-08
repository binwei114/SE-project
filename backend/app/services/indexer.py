"""approve 时的向量索引构建、撤销与修复（RAG 计划步骤 1 的服务入口）。

事务口径（对齐 `docs/spec/phase2/database_schema.md` §4.2 / §4.4）：

- 审核事务（后端②，P2-03）负责把 `status` 改为 `approved`、`embedding_status='pending'`；
- **事务外**调用 `build_for_mentor()` 生成向量：成功 `ready`，失败 `failed`
  （不回滚审核结论，可重试）；
- 驳回 / 下架 / 恢复后调用 `drop_for_mentor()`：删除向量行并置 `not_applicable`；
- 本模块**不 commit**——事务边界由调用方控制（与 `conversation.py` 同一约定）。

修复 / 重试方式（CLI，在 `backend/` 目录执行）：

    python -m app.services.indexer --mentor-id 3     # 重建单条（approve 后或失败重试）
    python -m app.services.indexer --all             # 全量重建 approved 条目
    python -m app.services.indexer --retry-failed    # 只补 failed / 缺向量的 approved 条目
"""

from __future__ import annotations

import argparse
import asyncio
import logging
from typing import Any, Dict, List, Optional
from types import SimpleNamespace

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.data.vector_store import PgVectorStore
from app.db.models import Mentor, MentorEmbedding
from app.db.session import dispose_engine, session_scope
from app.services.embedding import (
    MENTOR_EMBEDDING_FIELDS,
    EmbeddingError,
    build_mentor_text,
    get_embedding_provider,
)

logger = logging.getLogger(__name__)


async def build_for_mentor(session: AsyncSession, mentor_id: int, *, snapshot: Optional[Dict[str, Any]] = None) -> str:
    """Generate outside the approval transaction; lock and verify the version before writing.

    The caller owns commit/rollback. A supplied committed snapshot lets approval
    release its database connection while the external provider is running.
    """
    source = SimpleNamespace(**snapshot) if snapshot is not None else await session.get(Mentor, mentor_id)
    if source is None:
        raise ValueError(f"mentor_id={mentor_id} 不存在")
    version = source.updated_at
    vector = None
    status = 'not_applicable'
    provider = get_embedding_provider()
    if source.status == 'approved':
        status = 'failed'
        if provider.available:
            try:
                vector = (await provider.embed_documents([build_mentor_text(source)]))[0]
                status = 'ready'
            except EmbeddingError as exc:
                logger.warning("embedding 失败，mentor_id=%s：%s", mentor_id, exc)

    current = (await session.execute(
        select(Mentor).where(Mentor.id == mentor_id).with_for_update()
        .execution_options(populate_existing=True)
    )).scalar_one_or_none()
    if current is None or current.status != source.status or current.updated_at != version:
        return 'not_applicable'
    if current.status != 'approved':
        await _drop_vector(session, mentor_id)
        current.embedding_status = 'not_applicable'
        return current.embedding_status
    if vector is not None:
        await PgVectorStore(session).upsert(
            mentor_id=mentor_id, vector=vector, model=provider.model,
            source_fields=list(MENTOR_EMBEDDING_FIELDS),
        )
    current.embedding_status = status
    return status


async def drop_for_mentor(session: AsyncSession, mentor_id: int) -> str:
    """删除条目向量并置 `not_applicable`（驳回/下架/恢复后调用）。"""
    mentor = await session.get(Mentor, mentor_id)
    if mentor is None:
        raise ValueError(f"mentor_id={mentor_id} 不存在")
    await _drop_vector(session, mentor_id)
    mentor.embedding_status = "not_applicable"
    return mentor.embedding_status


async def _drop_vector(session: AsyncSession, mentor_id: int) -> None:
    row = await session.get(MentorEmbedding, mentor_id)
    if row is not None:
        await session.delete(row)


async def _approved_mentors(session: AsyncSession, *, only_broken: bool) -> List[Mentor]:
    stmt = select(Mentor).where(Mentor.status == "approved").order_by(Mentor.id)
    mentors = list((await session.execute(stmt)).scalars())
    if not only_broken:
        return mentors
    broken: List[Mentor] = []
    for mentor in mentors:
        has_vector = (await session.get(MentorEmbedding, mentor.id)) is not None
        if mentor.embedding_status != "ready" or not has_vector:
            broken.append(mentor)
    return broken


async def _build_many(session: AsyncSession, mentors: List[Mentor]) -> Dict[str, int]:
    summary: Dict[str, int] = {"ready": 0, "failed": 0, "not_applicable": 0}
    for mentor in mentors:
        status = await build_for_mentor(session, mentor.id)
        summary[status] = summary.get(status, 0) + 1
    return summary


async def rebuild_all(session: AsyncSession) -> Dict[str, int]:
    """全量重建 approved 条目向量（修复用）。"""
    mentors = await _approved_mentors(session, only_broken=False)
    return await _build_many(session, mentors)


async def retry_failed(session: AsyncSession) -> Dict[str, int]:
    """只重建 failed / 非 ready / 缺向量的 approved 条目（修复用）。"""
    mentors = await _approved_mentors(session, only_broken=True)
    return await _build_many(session, mentors)


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(
        description="向量索引构建 / 修复（approve 衔接，供 P2-03 审核流程与运维使用）"
    )
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--mentor-id", type=int, help="重建单条目（approve 后或失败重试）")
    group.add_argument("--all", action="store_true", help="全量重建 approved 条目")
    group.add_argument("--retry-failed", action="store_true", help="只补 failed / 缺向量的条目")
    args = parser.parse_args(argv)

    async def _run() -> Dict[str, Any]:
        try:
            async with session_scope() as session:
                if args.mentor_id is not None:
                    status = await build_for_mentor(session, args.mentor_id)
                    return {
                        "mode": "mentor",
                        "mentor_id": args.mentor_id,
                        "embedding_status": status,
                    }
                if args.all:
                    return {"mode": "all", **await rebuild_all(session)}
                return {"mode": "retry-failed", **await retry_failed(session)}
        finally:
            await dispose_engine()

    try:
        result = asyncio.run(_run())
    except Exception as exc:  # noqa: BLE001 - CLI 需要给出可读失败原因
        print(f"[FAIL] 索引构建失败：{type(exc).__name__}: {exc}")
        return 1
    print(f"[OK] {result}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
