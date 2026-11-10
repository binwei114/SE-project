"""数据库维护任务：过期会话清理。

`prune_expired()` 只负责生成/执行删除语句；本模块把它接入应用生命周期，
避免过期会话只被拒绝、却永久留在 `sessions` / `messages` 中。

启动时清理一次，之后按 `SESSION_PRUNE_INTERVAL_SECONDS` 周期执行。数据库
不可用时只记录警告，不阻塞应用启动；接口仍按既有降级/503 语义处理。
"""

from __future__ import annotations

import asyncio
import logging
from typing import Optional

from app.core.config import settings
from app.db.session import session_scope
from app.services.conversation import prune_expired

logger = logging.getLogger(__name__)


async def cleanup_expired_sessions() -> int:
    """删除过期会话并返回条数；失败只记录警告，不向调用方抛出。"""
    try:
        async with session_scope() as session:
            deleted = await prune_expired(session)
        if deleted:
            logger.info("session cleanup removed %s expired sessions", deleted)
        return deleted
    except Exception as exc:  # noqa: BLE001 - 维护任务不能影响主服务启动/请求
        logger.warning("session cleanup skipped: %s", exc)
        return 0


async def _cleanup_loop(interval_seconds: float) -> None:
    while True:
        await asyncio.sleep(interval_seconds)
        await cleanup_expired_sessions()


def start_cleanup_task() -> Optional[asyncio.Task[None]]:
    """按配置启动周期清理任务；间隔 <= 0 时关闭。"""
    interval = float(settings.SESSION_PRUNE_INTERVAL_SECONDS)
    if interval <= 0:
        return None
    return asyncio.create_task(_cleanup_loop(interval), name="session-prune")


__all__ = ["cleanup_expired_sessions", "start_cleanup_task"]
