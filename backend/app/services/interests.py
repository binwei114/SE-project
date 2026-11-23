"""Account interests backed by the shared research direction vocabulary."""

import hashlib
import json
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import ApiError
from app.data.directions import DIRECTIONS
from app.db.models import User, UserInterest


def normalize_tags(tags: list[str]) -> list[str]:
    """Trim and deduplicate in input order. Reject the entire invalid list."""
    normalized = list(dict.fromkeys(tag.strip() for tag in tags))
    if any(tag not in DIRECTIONS for tag in normalized):
        raise ApiError(400, "tags 包含未收录的研究方向")
    return normalized


def interests_etag(user_id: UUID, tags: list[str]) -> str:
    value = json.dumps([str(user_id), tags], ensure_ascii=False).encode("utf-8")
    return '"' + hashlib.sha256(value).hexdigest() + '"'


async def read_interests(db: AsyncSession, user_id: UUID) -> list[str]:
    tags = await db.scalar(
        select(UserInterest.tags).where(UserInterest.user_id == user_id)
    )
    return tags or []


async def replace_interests(
    db: AsyncSession, user_id: UUID, tags: list[str], if_match: str | None = None
) -> list[str]:
    normalized = normalize_tags(tags)
    # The same row exists even before the first interest write. Every writer
    # takes this lock so the snapshot check and upsert are atomic per account.
    await db.scalar(select(User.id).where(User.id == user_id).with_for_update())
    if if_match is not None:
        current = await read_interests(db, user_id)
        if if_match != interests_etag(user_id, current):
            raise ApiError(412, "兴趣已在其他窗口变更，请重新确认")

    statement = insert(UserInterest).values(user_id=user_id, tags=normalized)
    result = await db.execute(
        statement.on_conflict_do_update(
            index_elements=[UserInterest.user_id],
            set_={"tags": statement.excluded.tags},
        ).returning(UserInterest.tags)
    )
    saved = result.scalar_one()
    await db.commit()
    return saved
