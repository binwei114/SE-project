"""Account interests backed by the shared research direction vocabulary."""

from uuid import UUID

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import ApiError
from app.data.directions import DIRECTIONS
from app.db.models import UserInterest


def normalize_tags(tags: list[str]) -> list[str]:
    """Trim and deduplicate in input order. Reject the entire invalid list."""
    normalized = list(dict.fromkeys(tag.strip() for tag in tags))
    if any(tag not in DIRECTIONS for tag in normalized):
        raise ApiError(400, "tags 包含未收录的研究方向")
    return normalized


async def read_interests(db: AsyncSession, user_id: UUID) -> list[str]:
    tags = await db.scalar(
        select(UserInterest.tags).where(UserInterest.user_id == user_id)
    )
    return tags or []


async def replace_interests(
    db: AsyncSession, user_id: UUID, tags: list[str]
) -> list[str]:
    normalized = normalize_tags(tags)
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
