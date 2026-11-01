"""数据库连接与会话管理——**全后端唯一的连接获取入口**。

约定（详见 `backend/README.md`、`docs/spec/backend_architecture.md`）：

- 其余模块一律不自行 `create_engine`，只从这里取 `AsyncSession`；
- `get_db_session()` 供 FastAPI 依赖使用，只负责“开/关会话”，**不自动提交**：
  写操作请在路由/服务内显式 `await session.commit()`（FastAPI 的 yield 依赖清理
  发生在响应之后，若在依赖里统一提交，会出现“刚提交就查不到”的竞态）；
- 脚本/批处理请用 `session_scope()`，它自带事务边界（正常提交、异常回滚）。
"""

from __future__ import annotations

from contextlib import asynccontextmanager
from typing import AsyncIterator, Optional

from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)

from app.core.config import settings

_engine: Optional[AsyncEngine] = None
_session_factory: Optional[async_sessionmaker[AsyncSession]] = None


def get_engine() -> AsyncEngine:
    """返回进程内唯一的异步引擎（惰性创建，首次使用时才建立连接池）。"""
    global _engine
    if _engine is None:
        _engine = create_async_engine(
            settings.DATABASE_URL,
            echo=settings.DB_ECHO,
            pool_size=settings.DB_POOL_SIZE,
            max_overflow=settings.DB_MAX_OVERFLOW,
            pool_pre_ping=True,
            pool_recycle=settings.DB_POOL_RECYCLE_SECONDS,
            connect_args={"timeout": settings.DB_CONNECT_TIMEOUT_SECONDS},
        )
    return _engine


def get_session_factory() -> async_sessionmaker[AsyncSession]:
    global _session_factory
    if _session_factory is None:
        _session_factory = async_sessionmaker(
            bind=get_engine(),
            expire_on_commit=False,
            autoflush=False,
        )
    return _session_factory


async def get_db_session() -> AsyncIterator[AsyncSession]:
    """FastAPI 依赖：`Depends(get_db_session)`。不自动提交，事务由调用方掌控。"""
    factory = get_session_factory()
    async with factory() as session:
        try:
            yield session
        except Exception:
            await session.rollback()
            raise


@asynccontextmanager
async def session_scope() -> AsyncIterator[AsyncSession]:
    """脚本/服务层事务边界：正常退出提交，异常回滚。"""
    factory = get_session_factory()
    async with factory() as session:
        try:
            yield session
            await session.commit()
        except Exception:
            await session.rollback()
            raise


async def dispose_engine() -> None:
    """释放连接池（应用关闭、脚本结束、测试用例收尾时调用）。"""
    global _engine, _session_factory
    if _engine is not None:
        await _engine.dispose()
    _engine = None
    _session_factory = None


__all__ = [
    "get_engine",
    "get_session_factory",
    "get_db_session",
    "session_scope",
    "dispose_engine",
]
