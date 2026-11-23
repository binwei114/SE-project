"""Read and replace the authenticated user's research interests."""

import logging

from fastapi import APIRouter, Depends
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, StrictStr
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import ApiError, ok
from app.db.session import get_db_session
from app.dependencies import require_trusted_origin
from app.routers.auth import Identity, MSG_UNAVAILABLE, require_identity
from app.services.interests import read_interests, replace_interests

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/me/interests", tags=["interests"])


class InterestsInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    tags: list[StrictStr]


def interests_response(tags: list[str]) -> JSONResponse:
    return JSONResponse(ok({"tags": tags}), headers={"Cache-Control": "no-store"})


@router.get("")
async def get_interests(
    identity: Identity = Depends(require_identity),
    db: AsyncSession = Depends(get_db_session),
) -> JSONResponse:
    try:
        tags = await read_interests(db, identity.user_id)
    except (SQLAlchemyError, OSError) as exc:
        logger.warning("interest read failed: %s", type(exc).__name__)
        raise ApiError(503, MSG_UNAVAILABLE) from exc
    return interests_response(tags)


@router.put("")
async def put_interests(
    payload: InterestsInput,
    identity: Identity = Depends(require_identity),
    _origin: None = Depends(require_trusted_origin),
    db: AsyncSession = Depends(get_db_session),
) -> JSONResponse:
    try:
        tags = await replace_interests(db, identity.user_id, payload.tags)
    except (SQLAlchemyError, OSError) as exc:
        logger.warning("interest write failed: %s", type(exc).__name__)
        raise ApiError(503, MSG_UNAVAILABLE) from exc
    return interests_response(tags)
