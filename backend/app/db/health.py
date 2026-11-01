"""数据库健康检查：连接、pgvector、表与索引、迁移版本。

供预检脚本（`python -m app.db.preflight`）与后续路由的健康探活复用。
"""

from __future__ import annotations

import re
from typing import Any, Dict, List

from sqlalchemy import text

from app.core.config import settings
from app.db.session import session_scope

REQUIRED_TABLES = ("mentors", "review_records", "mentor_embeddings", "sessions", "messages")
REQUIRED_INDEXES = (
    "idx_mentors_status",
    "idx_mentors_college",
    "idx_mentors_directions_gin",
    "idx_mentors_tags_gin",
    "idx_review_records_mentor",
    "idx_sessions_expires",
    "idx_messages_session",
    "idx_mentor_embeddings_hnsw",
)


def mask_dsn(dsn: str) -> str:
    """打码连接串中的口令，用于日志与证据文件。"""
    if "@" not in dsn:
        return dsn
    scheme, _, rest = dsn.partition("://")
    credentials, _, host = rest.rpartition("@")
    user = credentials.split(":", 1)[0]
    return f"{scheme}://{user}:***@{host}"


async def check_database(with_tables: bool = True) -> Dict[str, Any]:
    """探测数据库状态；失败不抛异常，返回 `available=False` 与原因。

    `with_tables=False` 只做连通性探测（快）；预检必须传 True，否则会误报缺表。
    """
    result: Dict[str, Any] = {
        "available": False,
        "dsn": mask_dsn(settings.DATABASE_URL),
        "server_version": None,
        "pgvector_version": None,
        "tables": {},
        "missing_tables": [],
        "indexes": [],
        "missing_indexes": [],
        "embedding_type": None,
        "embedding_dim": None,
        "alembic_version": None,
        "error": None,
    }

    try:
        async with session_scope() as session:
            row = (await session.execute(text("SELECT version()"))).scalar_one()
            result["server_version"] = row
            result["pgvector_version"] = (
                await session.execute(
                    text("SELECT extversion FROM pg_extension WHERE extname = 'vector'")
                )
            ).scalar_one_or_none()

            if with_tables:
                rows = await session.execute(
                    text(
                        "SELECT table_name FROM information_schema.tables "
                        "WHERE table_schema = current_schema()"
                    )
                )
                existing = {name for (name,) in rows.all()}
                for table in REQUIRED_TABLES:
                    if table in existing:
                        count = (
                            await session.execute(text(f"SELECT count(*) FROM {table}"))
                        ).scalar_one()
                        result["tables"][table] = count
                    else:
                        result["missing_tables"].append(table)

                index_rows = await session.execute(
                    text(
                        "SELECT indexname FROM pg_indexes WHERE schemaname = current_schema()"
                    )
                )
                index_names = {name for (name,) in index_rows.all()}
                result["indexes"] = sorted(i for i in REQUIRED_INDEXES if i in index_names)
                result["missing_indexes"] = [i for i in REQUIRED_INDEXES if i not in index_names]

                if "mentor_embeddings" in existing:
                    result["embedding_type"] = (
                        await session.execute(
                            text(
                                "SELECT format_type(atttypid, atttypmod) FROM pg_attribute "
                                "WHERE attrelid = 'mentor_embeddings'::regclass "
                                "AND attname = 'embedding'"
                            )
                        )
                    ).scalar_one_or_none()
                    # pgvector 维度直接存在 typmod 里，format_type 返回 "vector(1024)"
                    match = re.search(r"\((\d+)\)", result["embedding_type"] or "")
                    result["embedding_dim"] = int(match.group(1)) if match else None

                if "alembic_version" in existing:
                    result["alembic_version"] = (
                        await session.execute(text("SELECT version_num FROM alembic_version"))
                    ).scalar_one_or_none()

            result["available"] = True
    except Exception as exc:  # noqa: BLE001 - 健康检查不允许抛错
        result["error"] = f"{type(exc).__name__}: {exc}"

    return result


async def ping() -> bool:
    """最小连通性探测。"""
    info = await check_database(with_tables=False)
    return bool(info["available"])


def summarize(info: Dict[str, Any]) -> List[str]:
    """把健康检查结果转成便于人读的行（预检脚本与日志共用）。"""
    lines = [f"连接串：{info['dsn']}"]
    if not info["available"]:
        lines.append(f"连接失败：{info['error']}")
        return lines
    lines.append(f"PostgreSQL：{info['server_version']}")
    lines.append(f"pgvector 扩展版本：{info['pgvector_version'] or '未安装'}")
    if info["tables"]:
        for table, count in info["tables"].items():
            lines.append(f"表 {table}：{count} 行")
    if info["missing_tables"]:
        lines.append(f"缺表：{', '.join(info['missing_tables'])}")
    if info["indexes"]:
        lines.append(f"索引：{', '.join(info['indexes'])}")
    if info["missing_indexes"]:
        lines.append(f"缺索引：{', '.join(info['missing_indexes'])}")
    if info["embedding_dim"] is not None:
        lines.append(
            f"mentor_embeddings.embedding 类型：{info['embedding_type']}（{info['embedding_dim']} 维）"
        )
    lines.append(f"alembic 版本：{info['alembic_version'] or '未迁移'}")
    return lines


__all__ = [
    "REQUIRED_TABLES",
    "REQUIRED_INDEXES",
    "check_database",
    "ping",
    "summarize",
    "mask_dsn",
]
