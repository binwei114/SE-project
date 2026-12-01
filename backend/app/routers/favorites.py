"""当前用户的导师收藏。"""

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import delete, func, select, text
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.errors import ok
from app.db.models import Mentor, MentorFavorite
from app.db.session import get_db_session
from app.dependencies import require_trusted_origin
from app.routers.auth import Identity, require_identity
from app.routers.mentors import pagination, public


def require_database_mode():
    if settings.USE_SEED_DATA:
        raise HTTPException(503, "收藏需要数据库模式")


router = APIRouter(
    prefix="/api/me/favorites", tags=["favorites"],
    dependencies=[Depends(require_identity), Depends(require_database_mode)],
)
write_checks = [Depends(require_trusted_origin)]


@router.get("")
async def list_favorites(
    page: int = 1, page_size: int = 20,
    identity: Identity = Depends(require_identity), db: AsyncSession = Depends(get_db_session),
):
    pagination(page, page_size)
    await db.execute(text("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ"))
    visible = (
        select(Mentor.__table__).join(MentorFavorite, MentorFavorite.mentor_id == Mentor.id)
        .where(MentorFavorite.user_id == identity.user_id, Mentor.status == "approved")
    )
    total = await db.scalar(select(func.count()).select_from(visible.subquery()))
    rows = await db.execute(visible.order_by(Mentor.id).offset((page - 1) * page_size).limit(page_size))
    return ok(dict(items=[public(dict(row)) for row in rows.mappings()], total=total,
                   page=page, page_size=page_size))


@router.get("/{mentor_id}")
async def favorite_status(
    mentor_id: int, identity: Identity = Depends(require_identity), db: AsyncSession = Depends(get_db_session),
):
    favorite = select(MentorFavorite.user_id).where(
        MentorFavorite.user_id == identity.user_id, MentorFavorite.mentor_id == mentor_id,
    ).exists()
    value = await db.scalar(select(favorite).select_from(Mentor).where(
        Mentor.id == mentor_id, Mentor.status == "approved",
    ))
    if value is None:
        raise HTTPException(404, "导师条目不存在")
    return ok(dict(mentor_id=mentor_id, is_favorite=value))


@router.put("/{mentor_id}", dependencies=write_checks)
async def add_favorite(
    mentor_id: int, identity: Identity = Depends(require_identity), db: AsyncSession = Depends(get_db_session),
):
    # 与审核下架互斥，多个收藏请求仍可同时读取导师。
    visible = await db.scalar(select(Mentor.id).where(
        Mentor.id == mentor_id, Mentor.status == "approved",
    ).with_for_update(read=True))
    if visible is None:
        raise HTTPException(404, "导师条目不存在")
    await db.execute(insert(MentorFavorite).values(
        user_id=identity.user_id, mentor_id=mentor_id,
    ).on_conflict_do_nothing())
    await db.commit()
    return ok(dict(mentor_id=mentor_id, is_favorite=True))


@router.delete("/{mentor_id}", dependencies=write_checks)
async def remove_favorite(
    mentor_id: int, identity: Identity = Depends(require_identity), db: AsyncSession = Depends(get_db_session),
):
    await db.execute(delete(MentorFavorite).where(
        MentorFavorite.user_id == identity.user_id, MentorFavorite.mentor_id == mentor_id,
    ))
    await db.commit()
    return ok(dict(mentor_id=mentor_id, is_favorite=False))
