"""仅 API 审核入口；所有入口统一执行鉴权。"""
import secrets
from fastapi import APIRouter, Depends, Header, HTTPException
from fastapi.responses import JSONResponse
from pydantic import BaseModel
from app.core.config import settings
from app.core.errors import ok
from app.data.mentor_repository import get_repository
from app.routers.mentors import pagination


def reviewer(x_admin_token: str | None = Header(None)):
    if not settings.REVIEW_AUTH_ENABLED:
        return 'anonymous'
    if not settings.ADMIN_TOKEN or not x_admin_token or not secrets.compare_digest(x_admin_token, settings.ADMIN_TOKEN):
        raise HTTPException(401, '管理员凭证缺失或错误')
    return 'admin'


router = APIRouter(prefix='/api/review', tags=['review'], dependencies=[Depends(reviewer)])


@router.get('/pending')
def pending(page: int = 1, page_size: int = 20, repo=Depends(get_repository)):
    pagination(page, page_size)
    return ok(repo.list(page, page_size, status='pending'))


@router.get('/{mentor_id}')
def detail(mentor_id: int, repo=Depends(get_repository)):
    return ok(repo.detail(mentor_id))


class Reason(BaseModel):
    reason: str = ''

    def checked(self):
        reason = self.reason.strip()
        if not reason or len(reason) > 500:
            raise HTTPException(400, 'reason 必填且不得超过 500 字')
        return reason


def change(repo, mentor_id, action, reason, who):
    data = repo.transition(mentor_id, action, reason, who)
    if data.get('code') == 409:
        return JSONResponse(status_code=409, content=data)
    return ok(data)


@router.post('/{mentor_id}/approve')
def approve(mentor_id: int, repo=Depends(get_repository), who=Depends(reviewer)):
    return change(repo, mentor_id, 'approve', '', who)


@router.post('/{mentor_id}/reject')
def reject(mentor_id: int, body: Reason, repo=Depends(get_repository), who=Depends(reviewer)):
    return change(repo, mentor_id, 'reject', body.checked(), who)


@router.post('/{mentor_id}/withdraw')
def withdraw(mentor_id: int, body: Reason, repo=Depends(get_repository), who=Depends(reviewer)):
    return change(repo, mentor_id, 'withdraw', body.checked(), who)


@router.post('/{mentor_id}/restore')
def restore(mentor_id: int, repo=Depends(get_repository), who=Depends(reviewer)):
    return change(repo, mentor_id, 'restore', '', who)
