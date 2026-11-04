"""pytest 公共夹具（P2-06 chat 会话/编排测试）。

约定：

- 用例默认需要真实 PostgreSQL（`pgvector` / `JSONB` 无法用 sqlite 替代）；
  `db_ready` 在连不上 `DATABASE_URL` 时 `pytest.skip`，不把环境问题算成失败。
- **事件循环只用一份**：`client` 为 session 级 `TestClient`，测试中的数据库断言通过
  `client.portal.call(...)` 在同一个事件循环里执行，避免连接池跨 loop 复用。
"""

from __future__ import annotations

import asyncio
import sys
from pathlib import Path
from typing import Any, List, Tuple
from uuid import UUID

import pytest

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:  # 允许直接 `pytest tests`（不经 python -m）
    sys.path.insert(0, str(BACKEND_DIR))

from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy import delete, func, select, text, update  # noqa: E402

from app.db import health  # noqa: E402
from app.db.models import ChatSession, Message  # noqa: E402
from app.db.session import dispose_engine, session_scope  # noqa: E402
from app.dependencies import reset_rate_limit  # noqa: E402
from app.main import app  # noqa: E402


def _db_ready() -> bool:
    async def _check() -> bool:
        try:
            return await health.ping()
        finally:
            await dispose_engine()

    try:
        return asyncio.run(_check())
    except Exception:  # noqa: BLE001 - 连接失败一律视为不可用
        return False


@pytest.fixture(scope="session")
def db_ready() -> bool:
    if not _db_ready():
        pytest.skip("数据库不可用（请配置 DATABASE_URL 并执行 alembic upgrade head）")
    return True


@pytest.fixture(scope="session")
def client(db_ready) -> TestClient:
    """整个测试会话共用一个事件循环（`client.portal`）。"""
    with TestClient(app) as test_client:
        yield test_client


@pytest.fixture(autouse=True)
def _reset_rate_limit():
    """每个用例前清空频控计数，避免相互影响。"""
    from app.core.submission_limit import _hits
    reset_rate_limit()
    _hits.clear()
    yield
    reset_rate_limit()
    _hits.clear()


# --------------------------------------------------------------------------- 数据库断言辅助


async def _fetch_messages(session_id: str) -> List[Tuple[str, str]]:
    async with session_scope() as session:
        rows = (
            await session.execute(
                select(Message)
                .where(Message.session_id == UUID(session_id))
                .order_by(Message.id)
            )
        ).scalars()
        return [(row.role, row.content) for row in rows]


async def _expire_session(session_id: str) -> None:
    async with session_scope() as session:
        await session.execute(
            update(ChatSession)
            .where(ChatSession.session_id == UUID(session_id))
            .values(expires_at=func.now() - text("interval '1 minute'"))
        )


async def _delete_session(session_id: str) -> None:
    async with session_scope() as session:
        await session.execute(
            delete(ChatSession).where(ChatSession.session_id == UUID(session_id))
        )


class DbOps:
    """在 TestClient 的事件循环内做数据库断言/造数（不新建连接池）。"""

    @staticmethod
    def messages(client: TestClient, session_id: str) -> List[Tuple[str, str]]:
        return client.portal.call(_fetch_messages, session_id)

    @staticmethod
    def expire(client: TestClient, session_id: str) -> None:
        client.portal.call(_expire_session, session_id)

    @staticmethod
    def cleanup(client: TestClient, *session_ids: Any) -> None:
        for session_id in session_ids:
            if session_id:
                client.portal.call(_delete_session, str(session_id))


@pytest.fixture()
def db_ops() -> type[DbOps]:
    return DbOps
