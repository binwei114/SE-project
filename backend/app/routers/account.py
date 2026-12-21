"""当前登录用户的账号资料接口。

#147：允许已登录用户修改自己的展示名（`display_name`）。登录身份始终是
规范化邮箱；本模块只更新 `users.display_name` 与 `users.updated_at`，不修改
邮箱、密码、会话归属或审核权限。
"""

from __future__ import annotations

import logging
import string
import unicodedata

from fastapi import APIRouter, Depends
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict
from sqlalchemy import text, update
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import ApiError, ok
from app.db.models import User
from app.db.session import get_db_session
from app.dependencies import require_trusted_origin
from app.routers.auth import (
    Identity,
    MSG_SESSION_INVALID,
    MSG_UNAVAILABLE,
    require_identity,
)

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/me", tags=["account"])

DISPLAY_NAME_MAX_CODE_POINTS = 20
MSG_DISPLAY_NAME_EMPTY = "显示名不能为空"
MSG_DISPLAY_NAME_TOO_LONG = "显示名不能超过 20 个字符"
MSG_DISPLAY_NAME_CONTROL = "显示名不能包含控制字符或换行"
MSG_DISPLAY_NAME_CHARS = "显示名包含不支持的字符"

_ASCII_PUNCTUATION = frozenset(string.punctuation)


def _has_control_or_linebreak(value: str) -> bool:
    for char in value:
        category = unicodedata.category(char)
        if category in {"Cc", "Cf", "Cs", "Zl", "Zp"}:
            return True
    return False


def _is_cjk_ideograph(char: str) -> bool:
    name = unicodedata.name(char, "")
    return (
        "CJK UNIFIED IDEOGRAPH" in name
        or "CJK COMPATIBILITY IDEOGRAPH" in name
    )


def _allowed_display_name_char(char: str) -> bool:
    category = unicodedata.category(char)
    # 英文（拉丁字母）与中文（CJK 汉字）；词内可含组合标记。
    if category.startswith("L"):
        if char.isascii():
            return True
        name = unicodedata.name(char, "")
        return name.startswith("LATIN") or _is_cjk_ideograph(char)
    if category.startswith("M") or category.startswith("P") or category == "Zs":
        return True
    if category == "Nd":
        return True
    # 常用 ASCII 符号（如 + = < > $ | ~ 等）归入符号类，但属于显示名常用标点。
    return char.isascii() and char in _ASCII_PUNCTUATION


def normalize_display_name(raw: str) -> str:
    """校验并规范化显示名；失败抛 400（统一错误信封由上层处理）。"""
    if _has_control_or_linebreak(raw):
        raise ApiError(400, MSG_DISPLAY_NAME_CONTROL)

    value = raw.strip()
    if not value:
        raise ApiError(400, MSG_DISPLAY_NAME_EMPTY)
    if len(value) > DISPLAY_NAME_MAX_CODE_POINTS:
        raise ApiError(400, MSG_DISPLAY_NAME_TOO_LONG)
    if any(not _allowed_display_name_char(char) for char in value):
        raise ApiError(400, MSG_DISPLAY_NAME_CHARS)
    return value


class DisplayNameInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    display_name: str


@router.patch("")
async def update_me(
    payload: DisplayNameInput,
    identity: Identity = Depends(require_identity),
    _origin: None = Depends(require_trusted_origin),
    db: AsyncSession = Depends(get_db_session),
) -> JSONResponse:
    display_name = normalize_display_name(payload.display_name)
    try:
        result = await db.execute(
            update(User)
            .where(User.id == identity.user_id)
            .values(display_name=display_name, updated_at=text("clock_timestamp()"))
            .returning(User.id, User.email, User.display_name)
        )
        row = result.one_or_none()
        if row is None:
            raise ApiError(401, MSG_SESSION_INVALID)
        await db.commit()
    except ApiError:
        raise
    except (SQLAlchemyError, OSError) as exc:
        logger.warning("account display name update failed: %s", type(exc).__name__)
        raise ApiError(503, MSG_UNAVAILABLE) from exc

    return JSONResponse(
        ok(
            {
                "id": str(row.id),
                "email": row.email,
                "display_name": row.display_name,
            }
        ),
        headers={"Cache-Control": "no-store"},
    )


__all__ = [
    "router",
    "normalize_display_name",
    "DISPLAY_NAME_MAX_CODE_POINTS",
    "MSG_DISPLAY_NAME_EMPTY",
    "MSG_DISPLAY_NAME_TOO_LONG",
    "MSG_DISPLAY_NAME_CONTROL",
    "MSG_DISPLAY_NAME_CHARS",
]
