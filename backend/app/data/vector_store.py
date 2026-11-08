"""pgvector 向量存取（含内存回退）。

职责边界：

- **只做向量写入/删除/相似检索**，不调用 embedding（见 `app/services/embedding.py`），
  也不决定业务状态（`mentors.status` 由审核流程负责）。
- 检索一律 `JOIN mentors` 并过滤 `status = 'approved'`；调用方返回引用前仍应复核状态。
- 数据库不可用或未配置时回退 `InMemoryVectorStore`（进程内、小样本），
  两者接口一致，保证演示链路不断。

典型用法：

    async with session_scope() as session:
        store = await get_vector_store(session)
        await store.upsert(mentor_id=1, vector=vec, model="qwen3.7-text-embedding-flash",
                           source_fields=["research_directions", "topics"])
        hits = await store.search(query_vector, top_k=10)   # 余弦距离升序
        await store.delete(mentor_id=1)
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Sequence

from sqlalchemy import func, select, text
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.db.models import Mentor, MentorEmbedding
from app.db.session import get_session_factory


@dataclass
class VectorHit:
    """一条检索命中：`distance` 为余弦距离（越小越相似）。"""

    mentor_id: int
    distance: float
    mentor: Any = None


@dataclass
class StoredVector:
    """内存回退里的单条向量。"""

    mentor_id: int
    vector: List[float]
    model: str
    source_fields: Sequence[str] = field(default_factory=tuple)


def _validate_vector(vector: Sequence[float], mentor_id: Optional[int] = None) -> List[float]:
    values = [float(v) for v in vector]
    if len(values) != settings.EMBEDDING_DIM:
        suffix = f"（mentor_id={mentor_id}）" if mentor_id is not None else ""
        raise ValueError(
            f"向量维度不匹配：得到 {len(values)} 维，"
            f"配置 EMBEDDING_DIM={settings.EMBEDDING_DIM}{suffix}"
        )
    return values


class BaseVectorStore:
    """向量存取抽象。"""

    backend = "base"

    async def upsert(
        self,
        mentor_id: int,
        vector: Sequence[float],
        model: str,
        source_fields: Sequence[str] = (),
    ) -> None:
        raise NotImplementedError

    async def delete(self, mentor_id: int) -> None:
        raise NotImplementedError

    async def search(self, query_vector: Sequence[float], top_k: int = 10) -> List[VectorHit]:
        raise NotImplementedError

    async def count(self) -> int:
        raise NotImplementedError

    async def aclose(self) -> None:
        return None


class PgVectorStore(BaseVectorStore):
    """pgvector 实现：`mentor_embeddings` 表 + HNSW 余弦距离。"""

    backend = "pgvector"

    def __init__(self, session: AsyncSession, owns_session: bool = False) -> None:
        self._session = session
        self._owns_session = owns_session

    async def upsert(
        self,
        mentor_id: int,
        vector: Sequence[float],
        model: str,
        source_fields: Sequence[str] = (),
    ) -> None:
        values = _validate_vector(vector, mentor_id)
        stmt = pg_insert(MentorEmbedding).values(
            mentor_id=mentor_id,
            embedding=values,
            model=model,
            source_fields=list(source_fields),
        )
        stmt = stmt.on_conflict_do_update(
            index_elements=[MentorEmbedding.mentor_id],
            set_={
                "embedding": values,
                "model": model,
                "source_fields": list(source_fields),
                "updated_at": func.now(),
            },
        )
        await self._session.execute(stmt)

    async def delete(self, mentor_id: int) -> None:
        row = await self._session.get(MentorEmbedding, mentor_id)
        if row is not None:
            await self._session.delete(row)

    async def search(self, query_vector: Sequence[float], top_k: int = 10) -> List[VectorHit]:
        values = _validate_vector(query_vector)
        distance = MentorEmbedding.embedding.cosine_distance(values).label("distance")
        stmt = (
            select(Mentor.id, distance, Mentor)
            .join(MentorEmbedding, MentorEmbedding.mentor_id == Mentor.id)
            .where(Mentor.status == "approved")
            .order_by(distance)
            .limit(max(1, top_k))
        )
        rows = (await self._session.execute(stmt)).all()
        return [
            VectorHit(mentor_id=row[0], distance=float(row[1]), mentor=row[2]) for row in rows
        ]

    async def count(self) -> int:
        total = await self._session.execute(select(func.count()).select_from(MentorEmbedding))
        return int(total.scalar_one())

    async def aclose(self) -> None:
        if self._owns_session:
            await self._session.close()


class InMemoryVectorStore(BaseVectorStore):
    """内存回退：数据库不可用时保证演示链路可用（进程内，重启即失效）。

    没有 `mentors` 表可 JOIN，检索不会过滤状态；调用方需自行传 `allowed_ids`
    （通常是已发布条目 id）或在使用前过滤。
    """

    backend = "memory"

    def __init__(self) -> None:
        self._items: Dict[int, StoredVector] = {}

    async def upsert(
        self,
        mentor_id: int,
        vector: Sequence[float],
        model: str,
        source_fields: Sequence[str] = (),
    ) -> None:
        self._items[mentor_id] = StoredVector(
            mentor_id=mentor_id,
            vector=_validate_vector(vector, mentor_id),
            model=model,
            source_fields=tuple(source_fields),
        )

    async def delete(self, mentor_id: int) -> None:
        self._items.pop(mentor_id, None)

    async def search(
        self,
        query_vector: Sequence[float],
        top_k: int = 10,
        allowed_ids: Optional[Sequence[int]] = None,
    ) -> List[VectorHit]:
        query = _validate_vector(query_vector)
        allowed = set(allowed_ids) if allowed_ids is not None else None
        hits: List[VectorHit] = []
        for mentor_id, stored in self._items.items():
            if allowed is not None and mentor_id not in allowed:
                continue
            hits.append(
                VectorHit(mentor_id=mentor_id, distance=_cosine_distance(query, stored.vector))
            )
        hits.sort(key=lambda h: h.distance)
        return hits[: max(1, top_k)]

    async def count(self) -> int:
        return len(self._items)


def _cosine_distance(a: Sequence[float], b: Sequence[float]) -> float:
    dot = sum(x * y for x, y in zip(a, b))
    norm_a = math.sqrt(sum(x * x for x in a))
    norm_b = math.sqrt(sum(y * y for y in b))
    if norm_a == 0 or norm_b == 0:
        return 1.0
    return 1.0 - dot / (norm_a * norm_b)


async def get_vector_store(
    session: Optional[AsyncSession] = None, force_memory: bool = False
) -> BaseVectorStore:
    """返回可用的向量存储：数据库可用用 pgvector，否则回退内存。

    - 传 `session`：复用调用方事务（推荐，向量与业务状态一次提交）；
    - 不传 `session`：自行探测数据库并按需新建会话（脚本/冒烟场景）。
    """
    if force_memory:
        return InMemoryVectorStore()
    if session is not None:
        return PgVectorStore(session)
    factory = get_session_factory()
    probe = factory()
    try:
        available = await _session_alive(probe)
    finally:
        await probe.close()
    if not available:
        return InMemoryVectorStore()
    return PgVectorStore(factory(), owns_session=True)


async def _session_alive(session: AsyncSession) -> bool:
    try:
        await session.execute(text("SELECT 1"))
        return True
    except Exception:  # noqa: BLE001 - 探测失败即视为不可用
        return False


__all__ = [
    "BaseVectorStore",
    "PgVectorStore",
    "InMemoryVectorStore",
    "VectorHit",
    "StoredVector",
    "get_vector_store",
]
