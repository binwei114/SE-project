"""Alembic 环境：复用 `app.core.config` 的配置与 `app.db.session` 的引擎（asyncpg）。"""

from __future__ import annotations

import asyncio
import logging
import sys
from pathlib import Path

from alembic import context
from sqlalchemy.engine import Connection

# 输出迁移过程日志（alembic.ini 不含 logging 段，这里直接配根 logger）
logging.basicConfig(level=logging.INFO, format="%(levelname)s [%(name)s] %(message)s")

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.core.config import settings  # noqa: E402
from app.db import models  # noqa: E402,F401  导入即注册全部 ORM 模型
from app.db.base import Base  # noqa: E402
from app.db.session import dispose_engine, get_engine  # noqa: E402

config = context.config

# 连接串由配置提供（.env / 进程环境变量），不写进 alembic.ini。
# `%` 需转义，避免 ConfigParser 插值报错。
config.set_main_option("sqlalchemy.url", settings.DATABASE_URL.replace("%", "%%"))

target_metadata = Base.metadata


def run_migrations_offline() -> None:
    context.configure(
        url=settings.DATABASE_URL,
        target_metadata=target_metadata,
        literal_binds=True,
        compare_type=True,
        dialect_opts={"paramstyle": "named"},
    )
    with context.begin_transaction():
        context.run_migrations()


def do_run_migrations(connection: Connection) -> None:
    context.configure(connection=connection, target_metadata=target_metadata, compare_type=True)
    with context.begin_transaction():
        context.run_migrations()


async def run_async_migrations() -> None:
    # 复用 app/db/session.py 的唯一连接入口：连接池/连接超时等参数与运行时一致，
    # 避免迁移另建一套连接配置（曾因未走该入口而忽略 DB_CONNECT_TIMEOUT_SECONDS）。
    engine = get_engine()
    try:
        async with engine.connect() as connection:
            await connection.run_sync(do_run_migrations)
    finally:
        await dispose_engine()


def run_migrations_online() -> None:
    try:
        asyncio.run(run_async_migrations())
    except (OSError, TimeoutError) as exc:
        # 连接类失败给可操作的提示（端口被非 PostgreSQL 进程占满时，peer 只收不回，
        # 最终表现为 asyncio/asyncpg 的 TimeoutError，光看栈很难判断）
        raise SystemExit(
            f"\n[FAIL] 无法连接数据库：{type(exc).__name__}: {exc}\n"
            f"       当前 DATABASE_URL：{settings.DATABASE_URL.split('@')[-1]}\n"
            "       排查顺序：\n"
            "       1) 数据库是否已启动：scripts/bootstrap_pg.sh / pg_ctl status / docker ps\n"
            "       2) 端口是否被其他程序占用（非 PostgreSQL 进程会“连上但不回应”，最终报 TimeoutError）：\n"
            "          Windows: Get-NetTCPConnection -State Listen -LocalPort <端口> | Select-Object OwningProcess\n"
            "                   Get-Process -Id <PID>\n"
            "          Linux:   ss -ltnp | grep <端口>\n"
            "       3) .env 的 DATABASE_URL 主机/端口/库名是否与实际一致"
            "（目标机默认 55432；本地 Docker 建议用 55433/55434 等空闲端口）\n"
        ) from exc


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
