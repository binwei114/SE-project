"""Read and replace the authenticated user's research interests."""

import logging
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Header
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field, StringConstraints
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import ApiError, ok
from app.data.directions import DIRECTIONS
from app.db.session import get_db_session
from app.dependencies import require_trusted_origin
from app.routers.auth import Identity, MSG_UNAVAILABLE, require_identity
from app.services.interests import interests_etag, read_interests, replace_interests

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/me/interests", tags=["interests"])


class InterestsInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    tags: list[Annotated[str, StringConstraints(strict=True, max_length=50)]] = Field(
        max_length=len(DIRECTIONS)
    )


def interests_response(user_id: UUID, tags: list[str]) -> JSONResponse:
    return JSONResponse(ok({"tags": tags}), headers={"ETag": interests_etag(user_id, tags)})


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
    return interests_response(identity.user_id, tags)


@router.put("")
async def put_interests(
    payload: InterestsInput,
    identity: Identity = Depends(require_identity),
    _origin: None = Depends(require_trusted_origin),
    db: AsyncSession = Depends(get_db_session),
    if_match: Annotated[str | None, Header()] = None,
) -> JSONResponse:
    try:
        tags = await replace_interests(db, identity.user_id, payload.tags, if_match)
    except (SQLAlchemyError, OSError) as exc:
        logger.warning("interest write failed: %s", type(exc).__name__)
        raise ApiError(503, MSG_UNAVAILABLE) from exc
    return interests_response(identity.user_id, tags)
