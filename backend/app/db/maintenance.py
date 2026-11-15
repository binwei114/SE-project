"""数据库维护任务：过期会话与认证数据清理。

`prune_expired()` / `prune_auth_records()` 只负责生成/执行删除语句；本模块把它们
接入应用生命周期，避免过期会话、验证码、登录记录与计数窗口只被拒绝却永久留存。

启动时各清理一次（见 `app/main.py`），之后按配置周期执行。数据库不可用时只记录
警告，不阻塞应用启动；接口仍按既有降级/503 语义处理。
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


async def cleanup_expired_auth() -> dict:
    """清理过期验证码/登录记录/计数窗口与遗留 sending；失败只记录警告。"""
    from app.routers.auth import prune_auth_records

    return await prune_auth_records()


async def _cleanup_once() -> None:
    """执行一轮清理；两项能力各自的 0 值仍表示关闭对应清理。"""
    if settings.SESSION_PRUNE_INTERVAL_SECONDS > 0:
        await cleanup_expired_sessions()
    if settings.AUTH_PRUNE_INTERVAL_SECONDS > 0:
        await cleanup_expired_auth()


async def _cleanup_loop(interval_seconds: float) -> None:
    # 任务创建后先执行一次（相当于启动维护：遗留 sending 置 failed），再按间隔周期执行
    while True:
        await _cleanup_once()
        await asyncio.sleep(interval_seconds)


def start_cleanup_task() -> Optional[asyncio.Task[None]]:
    """按配置启动周期清理任务；两项间隔都 <= 0 时关闭。"""
    intervals = [
        float(value)
        for value in (
            settings.SESSION_PRUNE_INTERVAL_SECONDS,
            settings.AUTH_PRUNE_INTERVAL_SECONDS,
        )
        if float(value) > 0
    ]
    if not intervals:
        return None
    return asyncio.create_task(_cleanup_loop(min(intervals)), name="maintenance-prune")


__all__ = [
    "cleanup_expired_sessions",
    "cleanup_expired_auth",
    "start_cleanup_task",
]


async def _run_once() -> None:
    from app.db.session import dispose_engine

    try:
        print("sessions:", await cleanup_expired_sessions())
        print("auth:", await cleanup_expired_auth())
    finally:
        await dispose_engine()


if __name__ == "__main__":  # 手工清理：cd backend && python -m app.db.maintenance
    logging.basicConfig(level=logging.INFO)
    asyncio.run(_run_once())
