"""认证接口（P3-B1）行为测试：真实 PostgreSQL + 真实事务，不做局部打桩。

覆盖：邮箱规范化、验证码一次性与次数上限、重发冷却与固定小时额度、登录事务、
退出撤销与重放、401/403/429/503 分支、并发消费与并发建号、迁移结构、清理规则。

约定：验证码通过隔离的 `console` 模式捕获（不真实发信），SMTP 失败路径单独打桩。
"""

from __future__ import annotations

import asyncio
from datetime import datetime, timedelta, timezone
from uuid import UUID, uuid4

import pytest
from sqlalchemy import delete, func, select, text, update

from app.core.config import settings
from app.db.models import (
    AuthEmailCode,
    AuthEmailState,
    AuthRateCounter,
    AuthSession,
    User,
)
from app.db.session import session_scope
from app.routers import auth as auth_module

ORIGIN = "http://localhost:5173"
ORIGIN_HEADERS = {"Origin": ORIGIN}


def _email(prefix: str = "auth") -> str:
    """每个用例独立邮箱，避免限流计数相互影响。"""
    return f"{prefix}{uuid4().hex[:10]}@stu.pku.edu.cn"


@pytest.fixture()
def auth_client(client, monkeypatch):
    """认证用例基座：console 邮件模式、确定性密钥、显式来源白名单。"""
    monkeypatch.setattr(settings, "AUTH_MAIL_MODE", "console")
    monkeypatch.setattr(settings, "AUTH_CODE_HMAC_KEY", "code-key-" + "a" * 40)
    monkeypatch.setattr(settings, "AUTH_RATE_HMAC_KEY", "rate-key-" + "b" * 40)
    monkeypatch.setattr(settings, "AUTH_ALLOWED_ORIGINS", ORIGIN)
    monkeypatch.setattr(settings, "AUTH_COOKIE_NAME", "pku_auth")
    monkeypatch.setattr(settings, "AUTH_COOKIE_SECURE", False)
    monkeypatch.setattr(settings, "AUTH_CODE_RESEND_SECONDS", 0)
    # 同一测试库共用 "testclient" 来源 IP，放宽 IP 额度后由专门用例覆盖
    monkeypatch.setattr(settings, "AUTH_CODE_IP_PER_HOUR", 10000)
    auth_module.reset_console_outbox()
    client.cookies.clear()
    yield client
    client.cookies.clear()
    auth_module.reset_console_outbox()


def _send_code(client, email: str, headers: dict | None = None):
    return client.post(
        "/api/auth/email-code", json={"email": email}, headers=headers or ORIGIN_HEADERS
    )


def _login(client, email: str, code: str, headers: dict | None = None):
    return client.post(
        "/api/auth/login",
        json={"email": email, "code": code},
        headers=headers or ORIGIN_HEADERS,
    )


def _obtain_code(client, email: str) -> str:
    response = _send_code(client, email)
    assert response.status_code == 200, response.text
    code = auth_module.console_last_code(email.strip().lower())
    assert code is not None and len(code) == 6
    return code


# --------------------------------------------------------------------------- 数据库断言辅助


async def _latest_code(email: str) -> dict | None:
    async with session_scope() as session:
        row = (
            await session.execute(
                select(
                    AuthEmailCode.id,
                    AuthEmailCode.status,
                    AuthEmailCode.code_hash,
                    AuthEmailCode.failed_attempts,
                    AuthEmailCode.expires_at,
                )
                .where(AuthEmailCode.email == email)
                .order_by(AuthEmailCode.created_at.desc())
                .limit(1)
            )
        ).mappings().first()
        return dict(row) if row else None


async def _count_users(email: str) -> int:
    async with session_scope() as session:
        return int(
            await session.scalar(
                select(func.count()).select_from(User).where(User.email == email)
            )
            or 0
        )


async def _auth_sessions(email: str) -> list[dict]:
    async with session_scope() as session:
        rows = (
            await session.execute(
                select(
                    AuthSession.id,
                    AuthSession.token_hash,
                    AuthSession.expires_at,
                    AuthSession.revoked_at,
                )
                .join(User, User.id == AuthSession.user_id)
                .where(User.email == email)
                .order_by(AuthSession.created_at)
            )
        ).mappings()
        return [dict(row) for row in rows]


async def _expire_latest_code(email: str) -> None:
    async with session_scope() as session:
        await session.execute(
            update(AuthEmailCode)
            .where(AuthEmailCode.email == email)
            .values(expires_at=text("clock_timestamp() - interval '1 second'"))
        )


async def _parallel_logins(email: str, code: str) -> list:
    async def attempt():
        try:
            async with session_scope() as session:
                return await auth_module.login_with_code(session, email, code, None)
        except Exception as exc:  # noqa: BLE001 - 并发用例需要拿到失败原因
            return exc

    return await asyncio.gather(attempt(), attempt())


async def _parallel_create_user(email: str) -> None:
    now = datetime.now(timezone.utc)

    async def attempt():
        async with session_scope() as session:
            await auth_module._get_or_create_user(session, email, now)

    await asyncio.gather(attempt(), attempt())


async def _schema_snapshot() -> dict:
    async with session_scope() as session:
        tables = await session.scalar(
            text(
                "SELECT count(*) FROM information_schema.tables WHERE table_schema = 'public' "
                "AND table_name IN ('users', 'auth_sessions', 'auth_email_codes', "
                "'auth_email_states', 'auth_rate_counters')"
            )
        )
        nullable_user_id = await session.scalar(
            text(
                "SELECT count(*) FROM information_schema.columns WHERE table_name = 'sessions' "
                "AND column_name = 'user_id' AND is_nullable = 'YES'"
            )
        )
        unique_email = await session.scalar(
            text("SELECT count(*) FROM pg_constraint WHERE conname = 'uq_users_email'")
        )
        code_check = await session.scalar(
            text(
                "SELECT count(*) FROM pg_constraint WHERE conname = "
                "'ck_auth_email_codes_status_allowed'"
            )
        )
        return {
            "auth_tables": int(tables or 0),
            "sessions_user_id_nullable": int(nullable_user_id or 0),
            "unique_email": int(unique_email or 0),
            "code_status_check": int(code_check or 0),
        }


class _PruneRows:
    def __init__(self, **kwargs) -> None:
        self.__dict__.update(kwargs)


async def _seed_prune_rows() -> _PruneRows:
    now = datetime.now(timezone.utc)
    expired_email = _email("prunexp")
    valid_email = _email("prunevalid")
    old_window = now - timedelta(hours=3)
    current_window = now.replace(minute=0, second=0, microsecond=0)
    session_email = _email("prunesess")
    async with session_scope() as session:
        user = User(email=session_email, display_name="北大用户test")
        session.add(user)
        await session.flush()
        expired_code = AuthEmailCode(
            id=uuid4(),
            email=expired_email,
            code_hash="deadbeef",
            status="consumed",
            failed_attempts=0,
            created_at=now - timedelta(days=2),
            expires_at=now - timedelta(hours=25),
            send_deadline_at=now - timedelta(days=2),
        )
        valid_code = AuthEmailCode(
            id=uuid4(),
            email=valid_email,
            code_hash="cafebabe",
            status="active",
            failed_attempts=0,
            created_at=now,
            expires_at=now + timedelta(minutes=5),
            send_deadline_at=now,
        )
        session.add_all([expired_code, valid_code])
        await session.flush()
        session.add_all(
            [
                AuthEmailState(
                    email=expired_email,
                    last_accepted_at=now - timedelta(hours=25),
                    latest_code_id=expired_code.id,
                ),
                AuthEmailState(
                    email=valid_email, last_accepted_at=now, latest_code_id=valid_code.id
                ),
                AuthRateCounter(
                    scope="email_send", subject_key="old-window", window_start=old_window, count=3
                ),
                AuthRateCounter(
                    scope="email_send",
                    subject_key="current-window",
                    window_start=current_window,
                    count=1,
                ),
                AuthSession(
                    user_id=user.id,
                    token_hash=f"hash-old-{uuid4().hex}",
                    created_at=now - timedelta(days=3),
                    expires_at=now - timedelta(hours=25),
                    revoked_at=None,
                ),
                AuthSession(
                    user_id=user.id,
                    token_hash=f"hash-live-{uuid4().hex}",
                    created_at=now,
                    expires_at=now + timedelta(hours=1),
                    revoked_at=now,
                ),
            ]
        )
        await session.flush()
        return _PruneRows(
            expired_email=expired_email,
            valid_email=valid_email,
            old_window=old_window,
            current_window=current_window,
            session_email=session_email,
        )


async def _prune(snapshot: _PruneRows) -> dict:
    return await auth_module.prune_auth_records()


async def _prune_state(snapshot: _PruneRows) -> dict:
    async with session_scope() as session:
        states = (
            await session.execute(
                select(AuthEmailState.email, AuthEmailState.latest_code_id).where(
                    AuthEmailState.email.in_([snapshot.expired_email, snapshot.valid_email])
                )
            )
        ).mappings()
        counters = (
            await session.execute(
                select(AuthRateCounter.subject_key).where(
                    AuthRateCounter.subject_key.in_(["old-window", "current-window"])
                )
            )
        ).scalars()
        sessions_alive = await session.scalar(
            select(func.count())
            .select_from(AuthSession)
            .join(User, User.id == AuthSession.user_id)
            .where(User.email == snapshot.session_email)
        )
        return {
            "states": {row["email"]: row["latest_code_id"] for row in states},
            "counters": list(counters),
            "sessions_alive": int(sessions_alive or 0),
        }


async def _cleanup_prune_rows(snapshot: _PruneRows) -> None:
    async with session_scope() as session:
        await session.execute(
            delete(AuthRateCounter).where(
                AuthRateCounter.subject_key.in_(["old-window", "current-window"])
            )
        )
        await session.execute(
            delete(AuthEmailState).where(
                AuthEmailState.email.in_([snapshot.expired_email, snapshot.valid_email])
            )
        )
        await session.execute(
            delete(AuthEmailCode).where(
                AuthEmailCode.email.in_([snapshot.expired_email, snapshot.valid_email])
            )
        )
        user_id = await session.scalar(
            select(User.id).where(User.email == snapshot.session_email)
        )
        if user_id:
            await session.execute(delete(AuthSession).where(AuthSession.user_id == user_id))
            await session.execute(delete(User).where(User.id == user_id))


# --------------------------------------------------------------------------- 迁移与结构


def test_auth_migration_creates_tables_and_user_ownership(client, db_ready):
    snapshot = client.portal.call(_schema_snapshot)
    assert snapshot["auth_tables"] == 5
    assert snapshot["sessions_user_id_nullable"] == 1
    assert snapshot["unique_email"] == 1
    assert snapshot["code_status_check"] == 1


# --------------------------------------------------------------------------- 发送验证码


def test_email_code_normalizes_address_and_returns_wait(auth_client):
    email = _email("norm")
    padded = f"  {email.upper()}  "

    response = _send_code(auth_client, padded)

    assert response.status_code == 200, response.text
    body = response.json()
    assert body["code"] == 0 and body["message"] == "ok"
    assert isinstance(body["data"]["retry_after_seconds"], int)
    assert 0 <= body["data"]["retry_after_seconds"] <= settings.AUTH_CODE_RESEND_SECONDS
    assert response.headers["cache-control"] == "no-store"

    record = auth_client.portal.call(_latest_code, email)
    assert record is not None
    assert record["status"] == "active"
    # 只存 HMAC 摘要，不存明文
    assert record["code_hash"] != auth_module.console_last_code(email)
    assert len(record["code_hash"]) == 64


@pytest.mark.parametrize(
    "bad_email",
    [
        "not-an-email",
        "a@example.com",
        "a@stu.pku.edu.cn.evil.com",
        "a@@stu.pku.edu.cn",
        "名前 <ab12@pku.edu.cn>",
        ".ab12@pku.edu.cn",
        "ab..12@pku.edu.cn",
        "ab\n12@stu.pku.edu.cn",
    ],
)
def test_email_code_rejects_invalid_addresses(auth_client, bad_email):
    response = _send_code(auth_client, bad_email)
    assert response.status_code == 400, response.text
    assert response.json()["message"] == auth_module.MSG_INVALID_EMAIL


def test_auth_requests_reject_extra_fields_and_wrong_types(auth_client):
    email = _email("shape")
    extra = auth_client.post(
        "/api/auth/email-code",
        json={"email": email, "role": "admin"},
        headers=ORIGIN_HEADERS,
    )
    assert extra.status_code == 422, extra.text

    numeric = auth_client.post(
        "/api/auth/email-code", json={"email": 12345}, headers=ORIGIN_HEADERS
    )
    assert numeric.status_code == 422, numeric.text

    numeric_code = _login(auth_client, email, 123456)  # type: ignore[arg-type]
    assert numeric_code.status_code == 422, numeric_code.text

    missing = auth_client.post("/api/auth/login", json={"email": email}, headers=ORIGIN_HEADERS)
    assert missing.status_code == 422, missing.text


def test_untrusted_or_missing_origin_is_rejected(auth_client):
    email = _email("origin")
    missing = auth_client.post("/api/auth/email-code", json={"email": email})
    assert missing.status_code == 403
    assert missing.json()["message"] == auth_module.MSG_ORIGIN_UNTRUSTED

    foreign = _send_code(auth_client, email, headers={"Origin": "http://evil.example.com"})
    assert foreign.status_code == 403

    null_origin = _send_code(auth_client, email, headers={"Origin": "null"})
    assert null_origin.status_code == 403


def test_missing_origin_config_disables_auth(monkeypatch, auth_client):
    email = _email("noorigin")
    monkeypatch.setattr(settings, "AUTH_ALLOWED_ORIGINS", "")
    response = _send_code(auth_client, email)
    assert response.status_code == 503
    assert response.json()["message"] == auth_module.MSG_UNAVAILABLE
    assert auth_client.get("/api/auth/me").status_code == 503


def test_missing_code_key_blocks_send_and_login_but_keeps_sessions(
    monkeypatch, auth_client
):
    email = _email("nokey")
    code = _obtain_code(auth_client, email)
    assert _login(auth_client, email, code).status_code == 200

    monkeypatch.setattr(settings, "AUTH_CODE_HMAC_KEY", "")
    assert _send_code(auth_client, email).status_code == 503
    assert _login(auth_client, email, code).status_code == 503
    # 已有登录态不受验证码能力缺失影响
    assert auth_client.get("/api/auth/me").status_code == 200


def test_smtp_failure_invalidates_codes_and_reports_503(monkeypatch, auth_client):
    email = _email("smtpfail")

    async def failing_delivery(target: str, code: str) -> None:
        raise auth_module.MailDeliveryError("smtp down")

    monkeypatch.setattr(auth_module, "deliver_login_code", failing_delivery)
    response = _send_code(auth_client, email)

    assert response.status_code == 503, response.text
    body = response.json()
    assert body["message"] == auth_module.MSG_MAIL_FAILED
    assert isinstance(body["data"]["retry_after_seconds"], int)

    record = auth_client.portal.call(_latest_code, email)
    assert record is not None and record["status"] == "failed"


def test_resend_cooling_blocks_and_reports_wait(monkeypatch, auth_client):
    email = _email("cooling")
    monkeypatch.setattr(settings, "AUTH_CODE_RESEND_SECONDS", 60)
    assert _send_code(auth_client, email).status_code == 200

    again = _send_code(auth_client, email)
    assert again.status_code == 429, again.text
    body = again.json()
    assert 1 <= body["data"]["retry_after_seconds"] <= 60
    assert again.headers["retry-after"] == str(body["data"]["retry_after_seconds"])
    assert body["message"] == auth_module.MSG_RATE_LIMITED

    # 大小写/空白不同也受同一冷却约束
    local, _, domain = email.partition("@")
    assert _send_code(auth_client, f"{local.upper()}@{domain}").status_code == 429


def test_hourly_email_quota_is_fixed_window(monkeypatch, auth_client):
    email = _email("quota")
    monkeypatch.setattr(settings, "AUTH_CODE_EMAIL_PER_HOUR", 2)
    monkeypatch.setattr(settings, "AUTH_CODE_IP_PER_HOUR", 10000)
    monkeypatch.setattr(settings, "AUTH_CODE_RESEND_SECONDS", 0)

    assert _send_code(auth_client, email).status_code == 200
    assert _send_code(auth_client, email).status_code == 200
    third = _send_code(auth_client, email)
    assert third.status_code == 429, third.text
    wait = third.json()["data"]["retry_after_seconds"]
    assert 1 <= wait <= 3600


def test_ip_quota_shared_by_source(monkeypatch, auth_client):
    monkeypatch.setattr(settings, "AUTH_CODE_IP_PER_HOUR", 2)
    monkeypatch.setattr(settings, "AUTH_CODE_EMAIL_PER_HOUR", 5)
    monkeypatch.setattr(settings, "AUTH_CODE_RESEND_SECONDS", 0)
    # 清空当前窗口的 IP 计数，避免其他用例的累计值干扰
    window = datetime.now(timezone.utc).replace(minute=0, second=0, microsecond=0)
    key = auth_module._subject_key("ip_send", "testclient")

    async def reset_counter() -> None:
        async with session_scope() as session:
            await session.execute(
                delete(AuthRateCounter).where(
                    AuthRateCounter.scope == "ip_send",
                    AuthRateCounter.subject_key == key,
                    AuthRateCounter.window_start == window,
                )
            )

    auth_client.portal.call(reset_counter)
    try:
        assert _send_code(auth_client, _email("ipquota1")).status_code == 200
        assert _send_code(auth_client, _email("ipquota2")).status_code == 200
        blocked = _send_code(auth_client, _email("ipquota3"))
        assert blocked.status_code == 429, blocked.text
        assert 1 <= blocked.json()["data"]["retry_after_seconds"] <= 3600
    finally:
        auth_client.portal.call(reset_counter)


# --------------------------------------------------------------------------- 登录与 /me


def test_login_creates_user_sets_cookie_and_me_returns_identity(auth_client):
    email = _email("login")
    code = _obtain_code(auth_client, email)

    response = _login(auth_client, email, code)

    assert response.status_code == 200, response.text
    body = response.json()
    assert body["code"] == 0
    assert body["data"]["user"]["email"] == email
    assert body["data"]["user"]["display_name"] == "北大用户" + email.split("@")[0][-4:]
    UUID(body["data"]["user"]["id"])
    assert body["data"]["expires_at"].endswith("Z")
    assert "role" not in body["data"]["user"]
    # 凭证不进响应正文
    cookie = response.headers["set-cookie"]
    assert auth_module.settings.AUTH_COOKIE_NAME in cookie
    assert "HttpOnly" in cookie and "Path=/api" in cookie and "samesite=lax" in cookie.lower()
    token = auth_client.cookies.get(settings.AUTH_COOKIE_NAME)
    assert token and token not in response.text
    assert response.headers["cache-control"] == "no-store"

    me = auth_client.get("/api/auth/me")
    assert me.status_code == 200
    assert me.json()["data"]["user"] == body["data"]["user"]
    assert me.json()["data"]["expires_at"] == body["data"]["expires_at"]
    assert "set-cookie" not in {k.lower() for k in me.headers}

    assert auth_client.portal.call(_count_users, email) == 1
    sessions = auth_client.portal.call(_auth_sessions, email)
    assert len(sessions) == 1 and sessions[0]["revoked_at"] is None
    assert sessions[0]["token_hash"] != token
    assert len(sessions[0]["token_hash"]) == 64


def test_short_local_part_display_name():
    assert auth_module.display_name_for("ab@pku.edu.cn") == "北大用户ab"
    assert auth_module.display_name_for("abcdef@pku.edu.cn") == "北大用户cdef"


def test_login_reuses_existing_user(auth_client):
    email = _email("reuse")
    first = _obtain_code(auth_client, email)
    assert _login(auth_client, email, first).status_code == 200
    user_id = auth_client.get("/api/auth/me").json()["data"]["user"]["id"]

    second = _obtain_code(auth_client, email)
    assert _login(auth_client, email, second).status_code == 200
    assert auth_client.get("/api/auth/me").json()["data"]["user"]["id"] == user_id
    assert auth_client.portal.call(_count_users, email) == 1
    # 同一浏览器换号/重认证：旧凭证在同一次成功事务内被撤销
    sessions = auth_client.portal.call(_auth_sessions, email)
    assert len(sessions) == 2
    assert sessions[0]["revoked_at"] is not None
    assert sessions[1]["revoked_at"] is None


def test_wrong_code_counts_and_invalidates_after_limit(auth_client):
    email = _email("wrong")
    code = _obtain_code(auth_client, email)
    wrong = "000000" if code != "000000" else "111111"

    for expected in (1, 2, 3, 4):
        response = _login(auth_client, email, wrong)
        assert response.status_code == 400
        assert response.json()["message"] == auth_module.MSG_CODE_INVALID
        assert auth_client.portal.call(_latest_code, email)["failed_attempts"] == expected
    # 第 4 次错误后正确码仍可用（V03）
    assert _login(auth_client, email, code).status_code == 200

    second_email = _email("wrong5")
    second_code = _obtain_code(auth_client, second_email)
    wrong2 = "000000" if second_code != "000000" else "111111"
    for _ in range(settings.AUTH_CODE_MAX_FAILURES):
        assert _login(auth_client, second_email, wrong2).status_code == 400
    record = auth_client.portal.call(_latest_code, second_email)
    assert record["failed_attempts"] == settings.AUTH_CODE_MAX_FAILURES
    assert record["status"] == "invalidated"
    # 次数耗尽后正确码也失效
    assert _login(auth_client, second_email, second_code).status_code == 400


def test_code_format_error_does_not_consume_attempts(auth_client):
    email = _email("format")
    code = _obtain_code(auth_client, email)

    for bad in ("12345", "1234567", "abcdef", "12 345"):
        response = _login(auth_client, email, bad)
        assert response.status_code == 400
        assert response.json()["message"] == auth_module.MSG_CODE_FORMAT
    assert auth_client.portal.call(_latest_code, email)["failed_attempts"] == 0
    assert _login(auth_client, email, code).status_code == 200


def test_leading_zero_code_is_preserved(monkeypatch, auth_client):
    email = _email("zero")
    monkeypatch.setattr(
        auth_module,
        "_draw_code",
        lambda target, history: "012345",
    )
    code = _obtain_code(auth_client, email)
    assert code == "012345"
    assert _login(auth_client, email, "012345").status_code == 200


def test_resend_invalidates_previous_code(auth_client):
    email = _email("resend")
    first = _obtain_code(auth_client, email)
    second = _obtain_code(auth_client, email)
    assert first != second

    stale = _login(auth_client, email, first)
    assert stale.status_code == 400
    assert stale.json()["message"] == auth_module.MSG_CODE_INVALID
    assert _login(auth_client, email, second).status_code == 200


def test_expired_code_is_rejected(auth_client):
    email = _email("expired")
    code = _obtain_code(auth_client, email)
    auth_client.portal.call(_expire_latest_code, email)

    response = _login(auth_client, email, code)
    assert response.status_code == 400
    assert response.json()["message"] == auth_module.MSG_CODE_INVALID


def test_concurrent_same_code_succeeds_at_most_once(auth_client):
    email = _email("race")
    code = _obtain_code(auth_client, email)

    outcomes = auth_client.portal.call(_parallel_logins, email, code)
    successes = [item for item in outcomes if not isinstance(item, Exception)]
    failures = [item for item in outcomes if isinstance(item, Exception)]

    assert len(successes) == 1
    assert len(failures) == 1
    assert getattr(failures[0], "status_code", None) == 400
    assert auth_client.portal.call(_count_users, email) == 1
    assert len(auth_client.portal.call(_auth_sessions, email)) == 1


def test_concurrent_first_login_creates_single_user(auth_client):
    email = _email("concurrentuser")
    auth_client.portal.call(_parallel_create_user, email)
    assert auth_client.portal.call(_count_users, email) == 1


# --------------------------------------------------------------------------- 退出与身份失效


def test_logout_revokes_session_and_rejects_replay(auth_client):
    email = _email("logout")
    code = _obtain_code(auth_client, email)
    assert _login(auth_client, email, code).status_code == 200
    token = auth_client.cookies.get(settings.AUTH_COOKIE_NAME)

    response = auth_client.post("/api/auth/logout", headers=ORIGIN_HEADERS)
    assert response.status_code == 200, response.text
    assert response.json() == {"code": 0, "message": "ok", "data": {}}
    cleared = response.headers["set-cookie"].lower()
    assert "max-age=0" in cleared and "path=/api" in cleared

    sessions = auth_client.portal.call(_auth_sessions, email)
    assert sessions[0]["revoked_at"] is not None

    # 保留的旧凭证重放不能继续访问受保护接口
    replay = auth_client.get("/api/auth/me", cookies={settings.AUTH_COOKIE_NAME: token})
    assert replay.status_code == 401
    assert replay.json()["message"] == auth_module.MSG_SESSION_INVALID
    # 普通 401 不下发清除 Cookie 的 Set-Cookie
    assert "set-cookie" not in {key.lower() for key in replay.headers}
    assert replay.headers["cache-control"] == "no-store"

    # 重复退出或无 Cookie 退出同样成功
    assert auth_client.post("/api/auth/logout", headers=ORIGIN_HEADERS).status_code == 200
    assert auth_client.post("/api/auth/logout", headers=ORIGIN_HEADERS).status_code == 200


def test_logout_requires_trusted_origin(auth_client):
    response = auth_client.post("/api/auth/logout")
    assert response.status_code == 403
    assert response.json()["message"] == auth_module.MSG_ORIGIN_UNTRUSTED


def test_me_without_or_with_unknown_cookie_is_401(auth_client):
    assert auth_client.get("/api/auth/me").status_code == 401
    unknown = auth_client.get(
        "/api/auth/me", cookies={settings.AUTH_COOKIE_NAME: "forged-token-value"}
    )
    assert unknown.status_code == 401
    assert "set-cookie" not in {key.lower() for key in unknown.headers}


def test_expired_session_is_not_accepted(auth_client):
    email = _email("sessionexp")
    code = _obtain_code(auth_client, email)
    assert _login(auth_client, email, code).status_code == 200

    async def expire_sessions() -> None:
        async with session_scope() as session:
            await session.execute(
                update(AuthSession)
                .where(
                    AuthSession.user_id.in_(select(User.id).where(User.email == email))
                )
                .values(expires_at=text("clock_timestamp() - interval '1 second'"))
            )

    auth_client.portal.call(expire_sessions)
    response = auth_client.get("/api/auth/me")
    assert response.status_code == 401


def test_identity_entry_points_for_b2(auth_client):
    email = _email("identity")
    code = _obtain_code(auth_client, email)
    assert _login(auth_client, email, code).status_code == 200

    from starlette.requests import Request

    scope = {
        "type": "http",
        "headers": [
            (b"cookie", f"{settings.AUTH_COOKIE_NAME}={auth_client.cookies.get(settings.AUTH_COOKIE_NAME)}".encode())
        ],
    }
    identity = auth_client.portal.call(auth_module.resolve_identity, Request(scope))
    assert identity is not None and identity.email == email
    assert auth_module.actor_key(identity) == f"user:{identity.user_id}"

    guest = auth_client.portal.call(
        auth_module.resolve_identity, Request({"type": "http", "headers": []})
    )
    assert guest is None


# --------------------------------------------------------------------------- 清理规则


def test_prune_keeps_valid_records_only(client, db_ready):
    snapshot = client.portal.call(_seed_prune_rows)
    try:
        result = client.portal.call(_prune, snapshot)
        assert result["codes"] >= 1

        state = client.portal.call(_prune_state, snapshot)
        # 过期码被删，协调行随之清理
        assert snapshot.expired_email not in state["states"]
        # 有效码与协调行保留
        assert state["states"].get(snapshot.valid_email) is not None
        # 过期窗口删除、当前窗口保留
        assert "old-window" not in state["counters"]
        assert "current-window" in state["counters"]
        # 过期登录记录删除、未过期记录保留
        assert state["sessions_alive"] == 1
    finally:
        client.portal.call(_cleanup_prune_rows, snapshot)


def test_prune_marks_stale_sending_codes_failed(client, db_ready):
    email = _email("stale")
    code_id = uuid4()

    async def seed_stale() -> None:
        now = datetime.now(timezone.utc)
        async with session_scope() as session:
            session.add(
                AuthEmailCode(
                    id=code_id,
                    email=email,
                    code_hash="f" * 64,
                    status="sending",
                    failed_attempts=0,
                    created_at=now - timedelta(minutes=1),
                    expires_at=now + timedelta(minutes=4),
                    send_deadline_at=now - timedelta(seconds=10),
                )
            )

    async def read_status() -> str | None:
        async with session_scope() as session:
            return await session.scalar(
                select(AuthEmailCode.status).where(AuthEmailCode.id == code_id)
            )

    async def cleanup() -> None:
        async with session_scope() as session:
            await session.execute(delete(AuthEmailCode).where(AuthEmailCode.email == email))

    client.portal.call(seed_stale)
    try:
        client.portal.call(_prune, None)
        assert client.portal.call(read_status) == "failed"
    finally:
        client.portal.call(cleanup)
