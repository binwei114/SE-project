"""pytest 公共夹具（数据库与会话清理测试）。

约定：

- 测试默认连接**独立测试库**：优先 `TEST_DATABASE_URL`；未设置时把
  `DATABASE_URL` 的库名加上 `_test`（如 `mentor_db_test`）。不会使用开发/演示库。
- 测试库在会话首次运行时自动创建，并执行 `alembic upgrade head`；不会自动清空
  已有测试数据（避免误删），需要干净库时请显式删除 `*_test` 库。
- 用例默认需要真实 PostgreSQL（`pgvector` / `JSONB` 无法用 sqlite 替代）；
  `db_ready` 在连不上测试库时 `pytest.skip`，不把环境问题算成失败。
- **事件循环只用一份**：`client` 为 session 级 `TestClient`，测试中的数据库断言通过
  `client.portal.call(...)` 在同一个事件循环里执行，避免连接池跨 loop 复用。
"""

from __future__ import annotations

import asyncio
import os
import re
import subprocess
import sys
from pathlib import Path
from typing import Any, List, Tuple
from uuid import UUID

import asyncpg
import pytest
from dotenv import load_dotenv
from sqlalchemy.engine import make_url

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:  # 允许直接 `pytest tests`（不经 python -m）
    sys.path.insert(0, str(BACKEND_DIR))

load_dotenv(BACKEND_DIR / ".env", override=False)


def _derive_test_database_url() -> str:
    """确定测试库连接串；必须在导入 app.* 之前调用。"""
    explicit = os.environ.get("TEST_DATABASE_URL", "").strip()
    if explicit:
        test_url = explicit
    else:
        base = os.environ.get("DATABASE_URL", "").strip()
        if not base:
            return ""
        url = make_url(base)
        database = url.database or "mentor_db"
        if not database.endswith("_test"):
            database = f"{database}_test"
        test_url = str(url.set(database=database))
    # 覆盖进程内的 DATABASE_URL，让 settings/engine/迁移都指向测试库。
    os.environ["DATABASE_URL"] = test_url
    return test_url


TEST_DATABASE_URL = _derive_test_database_url()


async def _ensure_test_database() -> None:
    """在测试库不存在时创建它（不删除已有库）。"""
    if not TEST_DATABASE_URL:
        return
    url = make_url(TEST_DATABASE_URL)
    database = url.database
    if not database or not re.fullmatch(r"[A-Za-z0-9_]+", database):
        raise RuntimeError(f"测试库名不合法：{database!r}")
    connect_kwargs = {
        "user": url.username,
        "password": url.password,
        "host": url.host or "127.0.0.1",
        "port": url.port or 5432,
    }
    admin = None
    last_error: Exception | None = None
    for admin_db in ("postgres", "template1"):
        try:
            admin = await asyncpg.connect(
                database=admin_db, timeout=5, **connect_kwargs
            )
            break
        except Exception as exc:  # noqa: BLE001 - 尝试下一个维护库
            last_error = exc
    if admin is None:
        raise RuntimeError(f"无法连接 PostgreSQL 测试服务器：{last_error}") from last_error
    try:
        exists = await admin.fetchval(
            "SELECT 1 FROM pg_database WHERE datname = $1", database
        )
        if not exists:
            await admin.execute(f'CREATE DATABASE "{database}"')
    finally:
        await admin.close()


def _migrate_test_database() -> None:
    env = os.environ.copy()
    env["DATABASE_URL"] = TEST_DATABASE_URL
    result = subprocess.run(
        [sys.executable, "-m", "alembic", "upgrade", "head"],
        cwd=BACKEND_DIR,
        env=env,
        capture_output=True,
        text=True,
    )
    if result.returncode != 0:
        raise RuntimeError(
            "测试库迁移失败：\n"
            f"stdout:\n{result.stdout}\n"
            f"stderr:\n{result.stderr}"
        )


@pytest.fixture(scope="session")
def test_database() -> None:
    """会话级：确保测试库存在并迁移到 head。"""
    if TEST_DATABASE_URL:
        try:
            asyncio.run(_ensure_test_database())
        except Exception as exc:  # noqa: BLE001 - 数据库不可用时按约定 skip
            pytest.skip(f"测试数据库不可用：{exc}")
        _migrate_test_database()
    yield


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
def db_ready(test_database) -> bool:
    if not TEST_DATABASE_URL:
        pytest.skip("未配置测试数据库（请设置 TEST_DATABASE_URL 或 DATABASE_URL）")
    if not _db_ready():
        pytest.skip("测试数据库不可用（请检查 TEST_DATABASE_URL 与 PostgreSQL）")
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


# --------------------------------------------------------------------------- B2 业务鉴权测试基座

# 测试用来源白名单（契约 A.2.3：完整 scheme://host:port）
TEST_ORIGIN = "http://testclient.local"
ORIGIN_HEADERS = {"Origin": TEST_ORIGIN}
ADMIN_TOKEN_TEST = "local-test-token"
ADMIN_HEADERS = ORIGIN_HEADERS | {"X-Admin-Token": ADMIN_TOKEN_TEST}


def login_user(client: TestClient, email: str) -> None:
    """console 验证码登录（需先启用 `auth_env`）。"""
    from app.routers import auth as auth_module

    response = client.post(
        "/api/auth/email-code", json={"email": email}, headers=ORIGIN_HEADERS
    )
    assert response.status_code == 200, response.text
    code = auth_module.console_last_code(email.strip().lower())
    assert code and len(code) == 6
    response = client.post(
        "/api/auth/login",
        json={"email": email, "code": code},
        headers=ORIGIN_HEADERS,
    )
    assert response.status_code == 200, response.text


def logout_user(client: TestClient) -> None:
    """退出当前登录态（幂等，清 Cookie）。"""
    client.post("/api/auth/logout", headers=ORIGIN_HEADERS)


@pytest.fixture()
def auth_env(client, monkeypatch):
    """认证/来源/管理员配置基座：console 邮件、确定性密钥、显式来源白名单。"""
    from app.core.config import settings
    from app.routers import auth as auth_module

    monkeypatch.setattr(settings, "AUTH_MAIL_MODE", "console")
    monkeypatch.setattr(settings, "AUTH_CODE_HMAC_KEY", "code-key-" + "a" * 40)
    monkeypatch.setattr(settings, "AUTH_RATE_HMAC_KEY", "rate-key-" + "b" * 40)
    monkeypatch.setattr(settings, "AUTH_ALLOWED_ORIGINS", TEST_ORIGIN)
    monkeypatch.setattr(settings, "AUTH_COOKIE_NAME", "pku_auth")
    monkeypatch.setattr(settings, "AUTH_COOKIE_SECURE", False)
    monkeypatch.setattr(settings, "AUTH_CODE_RESEND_SECONDS", 0)
    # 同一测试库共用 "testclient" 来源 IP，放宽 IP 额度
    monkeypatch.setattr(settings, "AUTH_CODE_IP_PER_HOUR", 10000)
    auth_module.reset_console_outbox()
    client.cookies.clear()
    yield client
    client.cookies.clear()
    auth_module.reset_console_outbox()
