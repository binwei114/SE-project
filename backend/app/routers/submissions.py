"""提交者查看和补正自己的导师资料。"""
from fastapi import APIRouter, Depends, HTTPException
from pydantic import AwareDatetime

from app.core.config import settings
from app.core.errors import ok
from app.core.submission_limit import submission_limit
from app.data.mentor_repository import get_repository
from app.dependencies import require_trusted_origin
from app.models.submission import Submission
from app.routers.auth import Identity, actor_key, require_identity
from app.routers.mentors import pagination


def require_database_mode():
    if settings.USE_SEED_DATA:
        raise HTTPException(503, "本人提交接口需要数据库模式，请设置 USE_SEED_DATA=false")


router = APIRouter(prefix="/api/me/submissions", tags=["submissions"],
                   dependencies=[Depends(require_identity), Depends(require_database_mode)])


class Revision(Submission):
    expected_updated_at: AwareDatetime


@router.get("")
async def submissions(page: int = 1, page_size: int = 20, who: Identity = Depends(require_identity),
                      repo=Depends(get_repository)):
    pagination(page, page_size)
    return ok(await repo.owned_list(actor_key(who), page, page_size))


@router.get("/{mentor_id}")
async def detail(mentor_id: int, who: Identity = Depends(require_identity), repo=Depends(get_repository)):
    return ok(await repo.owned_detail(actor_key(who), mentor_id))


@router.post("/{mentor_id}/resubmit", dependencies=[Depends(require_trusted_origin), Depends(submission_limit)])
async def resubmit(mentor_id: int, body: Revision, who: Identity = Depends(require_identity),
                   repo=Depends(get_repository)):
    fields = body.checked().model_dump(mode="json", exclude={"expected_updated_at"})
    return ok(await repo.resubmit(actor_key(who), mentor_id, fields, body.expected_updated_at))
