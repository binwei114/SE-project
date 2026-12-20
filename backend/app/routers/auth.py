"""北大邮箱验证码登录：发送验证码、登录/自动建号、退出、当前用户。

契约权威来源：`docs/spec/phase3/auth_contract.md`（T1 定稿）。实现约定见
`docs/spec/phase3/backend_auth_b1.md`。

职责边界（P3-B1）：

- 只负责认证本身（用户、登录记录、验证码、限流、邮件、清理）与 B2 可复用的
  身份入口（`resolve_identity` / `require_identity` / `optional_identity` /
  `actor_key`）；对话、提交、审核的归属与权限校验由 B2 接线。
- 验证码只存 HMAC-SHA256 摘要；登录凭证只在 HttpOnly Cookie 中传递，数据库
  只存该凭证的 SHA-256 摘要；日志只出现脱敏邮箱，不出现验证码与凭证。
- 计数与锁全部落在 PostgreSQL（`auth_rate_counters` / `auth_email_states`），
  重启不丢计数，多进程同样受同一约束；不复用 `dependencies.py` 的进程内频控。
"""

from __future__ import annotations

import asyncio
import hashlib
import hmac
import logging
import math
import re
import secrets
import smtplib
import ssl
from contextlib import asynccontextmanager
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from email.message import EmailMessage
from email.utils import formataddr
from typing import AsyncIterator, Dict, List, Optional, Sequence, Tuple
from uuid import UUID, uuid4

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel
from sqlalchemy import delete, exists, select, text, update
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.errors import ApiError, ok
from app.db.models import (
    AuthEmailCode,
    AuthEmailState,
    AuthRateCounter,
    AuthSession,
    User,
)
from app.db.session import get_session_factory

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/auth", tags=["auth"])

# 契约 §3.1 的错误文案（前端直接展示，不得改写）
MSG_INVALID_EMAIL = "请输入有效的北大邮箱"
MSG_CODE_FORMAT = "验证码须为6位数字"
MSG_CODE_INVALID = "验证码错误或已失效"
MSG_SESSION_INVALID = "登录已失效，请重新登录"
MSG_ORIGIN_UNTRUSTED = "请求来源不受信任"
MSG_RATE_LIMITED = "请求过于频繁，请稍后重试"
MSG_MAIL_FAILED = "验证码发送失败，请稍后重试"
MSG_UNAVAILABLE = "服务暂时不可用，请稍后重试"

ALLOWED_EMAIL_DOMAINS = ("stu.pku.edu.cn", "pku.edu.cn")
COOKIE_PATH = "/api"
LOCK_RETRIES = 3
CODE_DRAW_ATTEMPTS = 20
# 过期数据保留期（契约 A.4.5）：验证码/登录记录过期 24 小时后可删
PRUNE_GRACE_SECONDS = 24 * 3600
# 计数窗口结束 1 小时后可删（窗口长 1 小时）
COUNTER_PRUNE_SECONDS = 2 * 3600

_LOCAL_PART = re.compile(r"[A-Za-z0-9!#$%&'*+/=?^_`{|}~-]+(?:\.[A-Za-z0-9!#$%&'*+/=?^_`{|}~-]+)*")
_CODE_PATTERN = re.compile(r"[0-9]{6}")
_ORIGIN_PATTERN = re.compile(r"https?://[^/\s]+")


# --------------------------------------------------------------------------- 配置能力检查


def allowed_origins() -> Optional[List[str]]:
    """解析来源白名单；缺失或含非法项时返回 None（对应能力关闭，返回 503）。"""
    raw = (settings.AUTH_ALLOWED_ORIGINS or "").strip()
    if not raw:
        return None
    items = [part.strip() for part in raw.split(",")]
    if any(not item for item in items):
        return None
    for item in items:
        if item in ("*", "null") or not _ORIGIN_PATTERN.fullmatch(item):
            return None
    return items


def _secret_ready(value: str) -> bool:
    return len((value or "").encode("utf-8")) >= 32


def cookie_config_ready() -> bool:
    return bool((settings.AUTH_COOKIE_NAME or "").strip()) and allowed_origins() is not None


def code_config_ready() -> bool:
    return _secret_ready(settings.AUTH_CODE_HMAC_KEY)


def rate_config_ready() -> bool:
    return _secret_ready(settings.AUTH_RATE_HMAC_KEY)


def mail_config_ready() -> bool:
    mode = (settings.AUTH_MAIL_MODE or "").strip().lower()
    if mode == "console":
        return True
    if mode != "smtp":
        return False
    if not settings.SMTP_HOST or not settings.SMTP_FROM_ADDRESS:
        return False
    if not 0 < int(settings.SMTP_PORT) < 65536:
        return False
    if (settings.SMTP_SECURITY or "").strip().lower() not in ("starttls", "ssl"):
        return False
    # 需要认证时账号密码必须成对配置；不使用明文连接作为回退
    if settings.SMTP_USERNAME and not settings.SMTP_PASSWORD:
        return False
    return True


def describe_auth_readiness() -> List[str]:
    """返回不含秘密的配置问题清单（启动时记录，标识各能力是否就绪）。"""
    issues: List[str] = []
    if not (settings.AUTH_COOKIE_NAME or "").strip():
        issues.append("AUTH_COOKIE_NAME 缺失：认证与受保护接口返回 503")
    if allowed_origins() is None:
        issues.append("AUTH_ALLOWED_ORIGINS 缺失或非法：认证与受保护接口返回 503")
    if not code_config_ready():
        issues.append("AUTH_CODE_HMAC_KEY 缺失或不足 32 字节：发送验证码与验证码登录返回 503")
    if not rate_config_ready():
        issues.append("AUTH_RATE_HMAC_KEY 缺失或不足 32 字节：发送验证码返回 503")
    if not mail_config_ready():
        issues.append(
            f"AUTH_MAIL_MODE={settings.AUTH_MAIL_MODE!r} 或 SMTP 配置不完整：发送验证码返回 503"
        )
    if (settings.AUTH_MAIL_MODE or "").strip().lower() == "console":
        issues.append("AUTH_MAIL_MODE=console：验证码不真实发信，仅限隔离开发环境")
    if not settings.ADMIN_TOKEN:
        issues.append("ADMIN_TOKEN 缺失：审核能力关闭（由 B2 接线后返回 503）")
    return issues


def log_auth_readiness(target: Optional[logging.Logger] = None) -> None:
    sink = target or logger
    issues = describe_auth_readiness()
    if issues:
        for issue in issues:
            sink.warning("auth config: %s", issue)
    else:
        sink.info("auth config: 认证能力配置就绪")


# --------------------------------------------------------------------------- 输入规范化


def normalize_email(raw: str) -> str:
    """去首尾空白 → 小写 → 校验；返回值即唯一身份键（契约 A.1.2）。"""
    email = (raw or "").strip().lower()
    if len(email) > 254 or email.count("@") != 1:
        raise ApiError(400, MSG_INVALID_EMAIL)
    local, _, domain = email.partition("@")
    if not 1 <= len(local) <= 64 or not _LOCAL_PART.fullmatch(local):
        raise ApiError(400, MSG_INVALID_EMAIL)
    if domain not in ALLOWED_EMAIL_DOMAINS:
        raise ApiError(400, MSG_INVALID_EMAIL)
    return email


def normalize_code(raw: str) -> str:
    code = (raw or "").strip()
    if not _CODE_PATTERN.fullmatch(code):
        raise ApiError(400, MSG_CODE_FORMAT)
    return code


def display_name_for(email: str) -> str:
    """默认显示名：北大用户 + 规范化邮箱 @ 前部分最后 4 个字符（契约 U14）。"""
    local = email.split("@", 1)[0]
    return "北大用户" + (local[-4:] if len(local) > 4 else local)


def _mask_email(email: str) -> str:
    local, _, domain = email.partition("@")
    return f"{local[:1]}***@{domain}"


def _isoformat(moment: datetime) -> str:
    return (
        moment.astimezone(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")
    )


# --------------------------------------------------------------------------- 摘要与键


def _hash_token(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def _code_digest(email: str, code_id: UUID, code: str) -> str:
    payload = f"login|{len(email)}:{email}|{code_id}|{code}".encode("utf-8")
    return hmac.new(
        (settings.AUTH_CODE_HMAC_KEY or "").encode("utf-8"), payload, hashlib.sha256
    ).hexdigest()


def _subject_key(scope: str, subject: str) -> str:
    payload = f"{scope}|{len(subject)}:{subject}".encode("utf-8")
    return hmac.new(
        (settings.AUTH_RATE_HMAC_KEY or "").encode("utf-8"), payload, hashlib.sha256
    ).hexdigest()


def _draw_code(email: str, history: Sequence[Tuple[UUID, str]]) -> str:
    """安全随机 6 位数字；不与本邮箱尚未到期的历史码取值相同（契约 A.3.1）。"""
    for _ in range(CODE_DRAW_ATTEMPTS):
        candidate = f"{secrets.randbelow(1_000_000):06d}"
        if any(_code_digest(email, code_id, candidate) == stored for code_id, stored in history):
            continue
        return candidate
    return f"{secrets.randbelow(1_000_000):06d}"


# --------------------------------------------------------------------------- 邮件发送


class MailDeliveryError(Exception):
    """SMTP 明确失败、配置不可用或整体期限超时。"""


# console 模式（仅隔离开发/测试环境）的验证码留存，真实模式不保存明文
_CONSOLE_OUTBOX: Dict[str, List[str]] = {}


def console_outbox(email: str) -> List[str]:
    return list(_CONSOLE_OUTBOX.get(email, []))


def console_last_code(email: str) -> Optional[str]:
    codes = _CONSOLE_OUTBOX.get(email) or []
    return codes[-1] if codes else None


def reset_console_outbox() -> None:
    _CONSOLE_OUTBOX.clear()


def _build_message(to: str, code: str) -> EmailMessage:
    message = EmailMessage()
    message["Subject"] = "科研规划平台登录验证码"
    message["From"] = formataddr((settings.SMTP_FROM_NAME, settings.SMTP_FROM_ADDRESS))
    message["To"] = to
    message.set_content(
        f"你的登录验证码为：{code}\n"
        "验证码自签发起5分钟内有效，仅可使用一次。重新获取后，旧验证码立即失效。\n"
        "如非本人操作，请忽略本邮件。\n"
    )
    return message


def _send_mail_blocking(to: str, code: str) -> None:
    """在独立线程内完成 SMTP 全流程（连接、TLS、认证、服务端接受）。"""
    security = (settings.SMTP_SECURITY or "").strip().lower()
    timeout = float(settings.SMTP_TOTAL_TIMEOUT_SECONDS)
    context = ssl.create_default_context()
    if security == "ssl":
        client: smtplib.SMTP = smtplib.SMTP_SSL(
            settings.SMTP_HOST, int(settings.SMTP_PORT), timeout=timeout, context=context
        )
    elif security == "starttls":
        client = smtplib.SMTP(settings.SMTP_HOST, int(settings.SMTP_PORT), timeout=timeout)
    else:
        raise MailDeliveryError("SMTP_SECURITY 只接受 starttls 或 ssl")
    message = _build_message(to, code)
    try:
        if security == "starttls":
            client.starttls(context=context)
        if settings.SMTP_USERNAME:
            client.login(settings.SMTP_USERNAME, settings.SMTP_PASSWORD)
        client.send_message(message)
    finally:
        try:
            client.quit()
        except Exception:  # noqa: BLE001 - 关闭失败不影响已获得的结果
            pass


async def deliver_login_code(email: str, code: str) -> None:
    """发送验证码；整体期限由 `SMTP_TOTAL_TIMEOUT_SECONDS` 控制（契约 A.3.4）。"""
    if (settings.AUTH_MAIL_MODE or "").strip().lower() == "console":
        _CONSOLE_OUTBOX.setdefault(email, []).append(code)
        logger.info("auth console mail mode: code captured for %s", _mask_email(email))
        logger.info("=== 本地开发验证码 [%s]: %s ===", email, code)
        return
    try:
        await asyncio.wait_for(
            asyncio.to_thread(_send_mail_blocking, email, code),
            timeout=float(settings.SMTP_TOTAL_TIMEOUT_SECONDS),
        )
    except (asyncio.TimeoutError, MailDeliveryError, smtplib.SMTPException, OSError, ssl.SSLError) as exc:
        raise MailDeliveryError(type(exc).__name__) from exc


# --------------------------------------------------------------------------- 会话与时间工具


@asynccontextmanager
async def auth_db() -> AsyncIterator[AsyncSession]:
    """认证专用短会话/短事务；不与业务 `get_db_session` 共用实例（契约 A.4.3）。"""
    factory = get_session_factory()
    session = factory()
    try:
        yield session
    except Exception:
        await session.rollback()
        raise
    finally:
        await session.close()


async def _clock(session: AsyncSession) -> datetime:
    """以数据库时间（clock_timestamp）为准，避免多进程时钟漂移。"""
    moment = await session.scalar(text("SELECT clock_timestamp()"))
    assert moment is not None
    return moment


def _hour_start(moment: datetime) -> datetime:
    return moment.replace(minute=0, second=0, microsecond=0)


def _seconds_to_next_hour(moment: datetime) -> int:
    return max(1, math.ceil(3600 - (moment - _hour_start(moment)).total_seconds()))


def _no_store(payload: dict) -> JSONResponse:
    return JSONResponse(content=payload, headers={"Cache-Control": "no-store"})


def _set_auth_cookie(response: JSONResponse, token: str) -> None:
    response.set_cookie(
        key=settings.AUTH_COOKIE_NAME,
        value=token,
        max_age=int(settings.AUTH_SESSION_TTL_SECONDS),
        path=COOKIE_PATH,
        httponly=True,
        samesite="lax",
        secure=bool(settings.AUTH_COOKIE_SECURE),
    )


def _clear_auth_cookie(response: JSONResponse) -> None:
    response.delete_cookie(
        key=settings.AUTH_COOKIE_NAME,
        path=COOKIE_PATH,
        httponly=True,
        samesite="lax",
        secure=bool(settings.AUTH_COOKIE_SECURE),
    )


def _client_ip(request: Request) -> str:
    """直接取连接对端 IP，不信任客户端自报的转发头（契约 A.3.3）。"""
    client = getattr(request, "client", None)
    return getattr(client, "host", None) or "unknown"


def _require_trusted_origin(request: Request) -> None:
    origins = allowed_origins()
    if origins is None:
        raise ApiError(503, MSG_UNAVAILABLE)
    origin = request.headers.get("origin")
    if not origin or origin == "null" or origin not in origins:
        raise ApiError(403, MSG_ORIGIN_UNTRUSTED)


# --------------------------------------------------------------------------- 发送受理（数据库事务）


class _WindowChanged(Exception):
    """等待锁期间跨越小时边界：按当前窗口重新取得计数后再受理（契约 A.3.2）。"""


@dataclass(frozen=True)
class _Reserved:
    code_id: UUID
    code: str
    email: str


async def _lock_counter(session: AsyncSession, scope: str, key: str, window: datetime) -> int:
    await session.execute(
        pg_insert(AuthRateCounter)
        .values(scope=scope, subject_key=key, window_start=window, count=0)
        .on_conflict_do_nothing(index_elements=["scope", "subject_key", "window_start"])
    )
    count = await session.scalar(
        select(AuthRateCounter.count)
        .where(
            AuthRateCounter.scope == scope,
            AuthRateCounter.subject_key == key,
            AuthRateCounter.window_start == window,
        )
        .with_for_update()
    )
    return int(count or 0)


async def _lock_state(session: AsyncSession, email: str) -> AuthEmailState:
    await session.execute(
        pg_insert(AuthEmailState)
        .values(email=email)
        .on_conflict_do_nothing(index_elements=["email"])
    )
    state = await session.scalar(
        select(AuthEmailState).where(AuthEmailState.email == email).with_for_update()
    )
    assert state is not None
    return state


async def _lock_latest_code(session: AsyncSession, email: str) -> Optional[AuthEmailCode]:
    return await session.scalar(
        select(AuthEmailCode)
        .where(AuthEmailCode.email == email)
        .order_by(AuthEmailCode.created_at.desc(), AuthEmailCode.id.desc())
        .limit(1)
        .with_for_update()
    )


async def reserve_send(session: AsyncSession, email: str, ip: str) -> _Reserved:
    """按契约 A.3.2 的固定顺序加锁、计数并登记新码；提交由调用方完成。"""
    window = _hour_start(await _clock(session))
    ip_key = _subject_key("ip_send", ip)
    email_key = _subject_key("email_send", email)

    ip_count = await _lock_counter(session, "ip_send", ip_key, window)
    state = await _lock_state(session, email)
    email_count = await _lock_counter(session, "email_send", email_key, window)
    await _lock_latest_code(session, email)

    now = await _clock(session)
    if _hour_start(now) != window:
        raise _WindowChanged()

    waits: List[int] = []
    if state.last_accepted_at is not None:
        remaining = settings.AUTH_CODE_RESEND_SECONDS - (now - state.last_accepted_at).total_seconds()
        if remaining > 0:
            waits.append(math.ceil(remaining))
    if email_count >= settings.AUTH_CODE_EMAIL_PER_HOUR:
        waits.append(_seconds_to_next_hour(now))
    if ip_count >= settings.AUTH_CODE_IP_PER_HOUR:
        waits.append(_seconds_to_next_hour(now))
    if waits:
        # 超限拒绝不增加计数、不签发新码、不作废旧码（契约 A.3.2 步骤 3）
        raise ApiError(429, MSG_RATE_LIMITED, {"retry_after_seconds": max(1, max(waits))})

    await session.execute(
        update(AuthRateCounter)
        .where(
            AuthRateCounter.scope == "ip_send",
            AuthRateCounter.subject_key == ip_key,
            AuthRateCounter.window_start == window,
        )
        .values(count=AuthRateCounter.count + 1)
    )
    await session.execute(
        update(AuthRateCounter)
        .where(
            AuthRateCounter.scope == "email_send",
            AuthRateCounter.subject_key == email_key,
            AuthRateCounter.window_start == window,
        )
        .values(count=AuthRateCounter.count + 1)
    )

    # 重发后旧码立即失效（契约 U10/U13）
    await session.execute(
        update(AuthEmailCode)
        .where(
            AuthEmailCode.email == email,
            AuthEmailCode.status.in_(("active", "sending")),
        )
        .values(status="invalidated")
    )

    history = list(
        (
            await session.execute(
                select(AuthEmailCode.id, AuthEmailCode.code_hash).where(
                    AuthEmailCode.email == email, AuthEmailCode.expires_at > now
                )
            )
        ).all()
    )
    code = _draw_code(email, [(row[0], row[1]) for row in history])
    code_id = uuid4()
    session.add(
        AuthEmailCode(
            id=code_id,
            email=email,
            code_hash=_code_digest(email, code_id, code),
            purpose="login",
            status="sending",
            failed_attempts=0,
            created_at=now,
            expires_at=now + timedelta(seconds=settings.AUTH_CODE_TTL_SECONDS),
            send_deadline_at=now + timedelta(seconds=float(settings.SMTP_TOTAL_TIMEOUT_SECONDS)),
        )
    )
    state.last_accepted_at = now
    state.latest_code_id = code_id
    await session.flush()
    return _Reserved(code_id=code_id, code=code, email=email)


async def _reserve_with_retry(email: str, ip: str) -> _Reserved:
    for _ in range(LOCK_RETRIES):
        try:
            async with auth_db() as session:
                reserved = await reserve_send(session, email, ip)
                await session.commit()
                return reserved
        except _WindowChanged:
            continue
    raise ApiError(503, MSG_UNAVAILABLE)


async def activate_send(code_id: UUID, email: str) -> bool:
    """SMTP 接受后，条件激活同一枚、仍为 sending、仍为最新且未过期的码。"""
    async with auth_db() as session:
        now = await _clock(session)
        latest = (
            select(AuthEmailState.latest_code_id)
            .where(AuthEmailState.email == email)
            .scalar_subquery()
        )
        result = await session.execute(
            update(AuthEmailCode)
            .where(
                AuthEmailCode.id == code_id,
                AuthEmailCode.email == email,
                AuthEmailCode.status == "sending",
                AuthEmailCode.expires_at > now,
                AuthEmailCode.id == latest,
            )
            .values(status="active")
        )
        await session.commit()
        return (result.rowcount or 0) > 0


async def fail_send(code_id: UUID, email: str) -> None:
    """SMTP 明确失败/超时：新码作废，旧码也不可用（契约 A.3.5）。"""
    async with auth_db() as session:
        await session.execute(
            update(AuthEmailCode)
            .where(AuthEmailCode.id == code_id, AuthEmailCode.status == "sending")
            .values(status="failed")
        )
        await session.execute(
            update(AuthEmailCode)
            .where(AuthEmailCode.email == email, AuthEmailCode.status == "active")
            .values(status="invalidated")
        )
        await session.commit()


async def remaining_resend_seconds(email: str) -> Optional[int]:
    """再次受理发送前至少需要等待的秒数；数据库不可用时返回 None（省略该字段）。"""
    try:
        async with auth_db() as session:
            now = await _clock(session)
            last = await session.scalar(
                select(AuthEmailState.last_accepted_at).where(AuthEmailState.email == email)
            )
    except (SQLAlchemyError, OSError) as exc:
        logger.warning("auth resend wait unknown: %s", type(exc).__name__)
        return None
    if last is None:
        return 0
    return max(0, math.ceil(settings.AUTH_CODE_RESEND_SECONDS - (now - last).total_seconds()))


# --------------------------------------------------------------------------- 登录事务


@dataclass(frozen=True)
class Identity:
    """B2 可复用的不可变身份值（不含 ORM 对象与未结束事务）。"""

    user_id: UUID
    email: str
    display_name: str
    expires_at: datetime


async def _get_or_create_user(session: AsyncSession, email: str, now: datetime) -> User:
    """唯一约束 + 安全 upsert：并发首次登录不重复建号（契约 A.4.4）。"""
    await session.execute(
        pg_insert(User)
        .values(
            email=email,
            display_name=display_name_for(email),
            email_verified_at=now,
            created_at=now,
            updated_at=now,
        )
        .on_conflict_do_nothing(index_elements=["email"])
    )
    user = await session.scalar(select(User).where(User.email == email).with_for_update())
    assert user is not None
    if user.email_verified_at is None:
        user.email_verified_at = now
        user.updated_at = now
    return user


async def login_with_code(
    session: AsyncSession, email: str, code: str, previous_token: Optional[str]
) -> Tuple[Identity, str]:
    """验证码消费、建号/取号、旧凭证撤销与新登录记录签发（同一事务）。"""
    now = await _clock(session)
    await _lock_state(session, email)
    latest = await _lock_latest_code(session, email)

    if (
        latest is None
        or latest.status != "active"
        or latest.expires_at <= now
        or latest.failed_attempts >= settings.AUTH_CODE_MAX_FAILURES
    ):
        raise ApiError(400, MSG_CODE_INVALID)

    if not hmac.compare_digest(latest.code_hash, _code_digest(email, latest.id, code)):
        latest.failed_attempts += 1
        if latest.failed_attempts >= settings.AUTH_CODE_MAX_FAILURES:
            latest.status = "invalidated"
        # 错误次数先提交，再返回 400（不随失败事务回滚）
        await session.commit()
        raise ApiError(400, MSG_CODE_INVALID)

    latest.status = "consumed"
    user = await _get_or_create_user(session, email, now)

    if previous_token:
        await session.execute(
            update(AuthSession)
            .where(
                AuthSession.token_hash == _hash_token(previous_token),
                AuthSession.revoked_at.is_(None),
            )
            .values(revoked_at=now)
        )

    token = secrets.token_urlsafe(32)
    expires_at = now + timedelta(seconds=settings.AUTH_SESSION_TTL_SECONDS)
    session.add(
        AuthSession(
            user_id=user.id,
            token_hash=_hash_token(token),
            created_at=now,
            expires_at=expires_at,
        )
    )
    await session.flush()
    await session.commit()
    identity = Identity(
        user_id=user.id, email=user.email, display_name=user.display_name, expires_at=expires_at
    )
    return identity, token


# --------------------------------------------------------------------------- B2 可复用的身份入口


async def resolve_identity(request: Request) -> Optional[Identity]:
    """解析并校验 Cookie 凭证；无/无效返回 None，配置或数据库故障抛 503。

    B2 的受保护接口应使用 `require_identity`（无身份即 401）；公开接口可用
    `optional_identity` 区分游客与登录用户。
    """
    if not cookie_config_ready():
        raise ApiError(503, MSG_UNAVAILABLE)
    token = request.cookies.get(settings.AUTH_COOKIE_NAME)
    if not token:
        return None
    try:
        async with auth_db() as session:
            row = (
                await session.execute(
                    select(AuthSession, User)
                    .join(User, User.id == AuthSession.user_id)
                    .where(
                        AuthSession.token_hash == _hash_token(token),
                        AuthSession.revoked_at.is_(None),
                        AuthSession.expires_at > text("clock_timestamp()"),
                    )
                )
            ).first()
    except (SQLAlchemyError, OSError) as exc:
        logger.warning("auth identity lookup failed: %s", type(exc).__name__)
        raise ApiError(503, MSG_UNAVAILABLE) from exc
    if row is None:
        return None
    auth_session, user = row
    return Identity(
        user_id=user.id,
        email=user.email,
        display_name=user.display_name,
        expires_at=auth_session.expires_at,
    )


async def require_identity(request: Request) -> Identity:
    """受保护业务依赖：`Depends(require_identity)`，无有效登录返回 401。"""
    identity = await resolve_identity(request)
    if identity is None:
        raise ApiError(401, MSG_SESSION_INVALID)
    return identity


async def optional_identity(request: Request) -> Optional[Identity]:
    """公开业务依赖：`Depends(optional_identity)`，游客为 None。"""
    return await resolve_identity(request)


def actor_key(identity: Identity) -> str:
    """内部操作者标识（写入 `created_by` / `reviewer`）：`user:<UUID>`。"""
    return f"user:{identity.user_id}"


# --------------------------------------------------------------------------- 清理


async def prune_auth_records() -> Dict[str, int]:
    """接入既有维护周期：过期发送置失败、过期验证码/登录记录/计数清理（契约 A.4.5）。"""
    now: Optional[datetime] = None
    try:
        async with auth_db() as session:
            now = await _clock(session)
            expired_before = now - timedelta(seconds=PRUNE_GRACE_SECONDS)
            stale = await session.execute(
                update(AuthEmailCode)
                .where(
                    AuthEmailCode.status == "sending",
                    AuthEmailCode.send_deadline_at < now,
                )
                .values(status="failed")
            )
            await session.execute(
                update(AuthEmailState)
                .where(
                    AuthEmailState.latest_code_id.in_(
                        select(AuthEmailCode.id).where(AuthEmailCode.expires_at < expired_before)
                    )
                )
                .values(latest_code_id=None)
            )
            codes = await session.execute(
                delete(AuthEmailCode).where(AuthEmailCode.expires_at < expired_before)
            )
            sessions_deleted = await session.execute(
                delete(AuthSession).where(AuthSession.expires_at < expired_before)
            )
            counters = await session.execute(
                delete(AuthRateCounter).where(
                    AuthRateCounter.window_start < now - timedelta(seconds=COUNTER_PRUNE_SECONDS)
                )
            )
            states = await session.execute(
                delete(AuthEmailState).where(
                    AuthEmailState.last_accepted_at.is_not(None),
                    AuthEmailState.last_accepted_at < expired_before,
                    ~exists().where(
                        AuthEmailCode.email == AuthEmailState.email,
                        AuthEmailCode.status.in_(("active", "sending")),
                    ),
                )
            )
            await session.commit()
            return {
                "sending_failed": stale.rowcount or 0,
                "codes": codes.rowcount or 0,
                "auth_sessions": sessions_deleted.rowcount or 0,
                "rate_counters": counters.rowcount or 0,
                "email_states": states.rowcount or 0,
            }
    except (SQLAlchemyError, OSError) as exc:
        logger.warning("auth prune skipped: %s", type(exc).__name__)
        return {}


# --------------------------------------------------------------------------- 认证接口


class EmailCodeRequest(BaseModel):
    email: str

    model_config = {"extra": "forbid"}


class LoginRequest(BaseModel):
    email: str
    code: str

    model_config = {"extra": "forbid"}


def _identity_payload(identity: Identity) -> dict:
    return {
        "user": {
            "id": str(identity.user_id),
            "email": identity.email,
            "display_name": identity.display_name,
        },
        "expires_at": _isoformat(identity.expires_at),
    }


def _require_send_capability() -> None:
    if not (
        cookie_config_ready()
        and code_config_ready()
        and rate_config_ready()
        and mail_config_ready()
    ):
        raise ApiError(503, MSG_UNAVAILABLE)


@router.post("/email-code")
async def send_email_code(payload: EmailCodeRequest, request: Request) -> JSONResponse:
    _require_trusted_origin(request)
    _require_send_capability()
    email = normalize_email(payload.email)
    ip = _client_ip(request)

    try:
        reserved = await _reserve_with_retry(email, ip)
    except (SQLAlchemyError, OSError) as exc:
        logger.warning("auth send database failure: %s", type(exc).__name__)
        raise ApiError(503, MSG_UNAVAILABLE) from exc

    try:
        await deliver_login_code(email, reserved.code)
    except MailDeliveryError as exc:
        logger.warning("auth mail delivery failed for %s: %s", _mask_email(email), exc)
        await fail_send(reserved.code_id, email)
        retry = await remaining_resend_seconds(email)
        data = {"retry_after_seconds": retry} if retry is not None else {}
        raise ApiError(503, MSG_MAIL_FAILED, data) from exc

    if not await activate_send(reserved.code_id, email):
        logger.warning("auth code activation failed for %s", _mask_email(email))
        raise ApiError(503, MSG_UNAVAILABLE)

    retry = await remaining_resend_seconds(email)
    logger.info("auth code sent to %s", _mask_email(email))
    return _no_store(ok({"retry_after_seconds": retry or 0}))


@router.post("/login")
async def login(payload: LoginRequest, request: Request) -> JSONResponse:
    _require_trusted_origin(request)
    if not (cookie_config_ready() and code_config_ready()):
        raise ApiError(503, MSG_UNAVAILABLE)
    email = normalize_email(payload.email)
    code = normalize_code(payload.code)
    previous = request.cookies.get(settings.AUTH_COOKIE_NAME)
    try:
        async with auth_db() as session:
            identity, token = await login_with_code(session, email, code, previous)
    except (SQLAlchemyError, OSError) as exc:
        logger.warning("auth login database failure: %s", type(exc).__name__)
        raise ApiError(503, MSG_UNAVAILABLE) from exc
    logger.info("auth login ok for %s", _mask_email(email))
    response = _no_store(ok(_identity_payload(identity)))
    _set_auth_cookie(response, token)
    return response


@router.get("/me")
async def me(request: Request) -> JSONResponse:
    identity = await resolve_identity(request)
    if identity is None:
        raise ApiError(401, MSG_SESSION_INVALID)
    return _no_store(ok(_identity_payload(identity)))


@router.post("/logout")
async def logout(request: Request) -> JSONResponse:
    _require_trusted_origin(request)
    if not cookie_config_ready():
        raise ApiError(503, MSG_UNAVAILABLE)
    token = request.cookies.get(settings.AUTH_COOKIE_NAME)
    if token:
        try:
            async with auth_db() as session:
                await session.execute(
                    update(AuthSession)
                    .where(
                        AuthSession.token_hash == _hash_token(token),
                        AuthSession.revoked_at.is_(None),
                    )
                    .values(revoked_at=text("clock_timestamp()"))
                )
                await session.commit()
        except (SQLAlchemyError, OSError) as exc:
            # 撤销结果不能确认：报失败、不清 Cookie、保留重试所需凭证（契约 U05）
            logger.warning("auth logout database failure: %s", type(exc).__name__)
            raise ApiError(503, MSG_UNAVAILABLE) from exc
    response = _no_store(ok({}))
    _clear_auth_cookie(response)
    return response


__all__ = [
    "router",
    "Identity",
    "resolve_identity",
    "require_identity",
    "optional_identity",
    "actor_key",
    "normalize_email",
    "normalize_code",
    "display_name_for",
    "login_with_code",
    "reserve_send",
    "prune_auth_records",
    "describe_auth_readiness",
    "log_auth_readiness",
    "console_last_code",
    "console_outbox",
    "reset_console_outbox",
    "MSG_INVALID_EMAIL",
    "MSG_CODE_FORMAT",
    "MSG_CODE_INVALID",
    "MSG_SESSION_INVALID",
    "MSG_ORIGIN_UNTRUSTED",
    "MSG_RATE_LIMITED",
    "MSG_MAIL_FAILED",
    "MSG_UNAVAILABLE",
]
