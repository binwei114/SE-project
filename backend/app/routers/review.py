"""仅 API 审核入口：有效登录 Cookie + `X-Admin-Token` 双凭证（契约 §4.1/U15）。

- 无有效登录 → 401（即使携带正确管理员凭证）；
- Cookie 有效但凭证缺失/错误 → 403；
- `ADMIN_TOKEN` 配置缺失 → 503"审核服务暂时不可用"（有登录时），无登录仍 401；
- `REVIEW_AUTH_ENABLED` 已废弃：任何取值都执行双凭证校验，匿名审核旁路已消除；
- POST 须通过来源校验（403），GET 不做来源校验；
- 审核操作者始终取自 Cookie 对应用户（`user:<UUID>`），不回退固定 `admin`；
- 本人限制在仓储层执行（资源存在性之后、幂等/状态机之前）。
"""
import secrets

from fastapi import APIRouter, Depends, Header, HTTPException, Request
from fastapi.responses import JSONResponse
from pydantic import AwareDatetime, BaseModel

from app.core.config import settings
from app.core.errors import ApiError, ok
from app.data.mentor_repository import get_repository
from app.dependencies import require_trusted_origin
from app.routers.auth import Identity, actor_key, require_identity
from app.routers.mentors import pagination

MSG_REVIEW_UNAVAILABLE = "审核服务暂时不可用"
MSG_NO_REVIEW_PERM = "无审核权限"


async def review_access(
    request: Request,
    x_admin_token: str | None = Header(default=None),
    identity: Identity = Depends(require_identity),
) -> Identity:
    """审核统一门禁，顺序对齐契约 §4.1。

    有效 Cookie（401）→ POST 来源校验（403）→ 管理员配置就绪（503）→
    管理员凭证（403）；操作者身份随返回值交给路由层。
    """
    if request.method != "GET":
        require_trusted_origin(request)
    if not settings.ADMIN_TOKEN:
        raise ApiError(503, MSG_REVIEW_UNAVAILABLE)
    if not x_admin_token or not secrets.compare_digest(x_admin_token, settings.ADMIN_TOKEN):
        raise ApiError(403, MSG_NO_REVIEW_PERM)
    return identity


router = APIRouter(prefix="/api/review", tags=["review"], dependencies=[Depends(review_access)])


@router.get('/pending')
async def pending(page: int = 1, page_size: int = 20, repo=Depends(get_repository)):
    pagination(page, page_size)
    return ok(await repo.list(page, page_size, status='pending'))


@router.get('/{mentor_id}')
async def detail(mentor_id: int, repo=Depends(get_repository)):
    return ok(await repo.detail(mentor_id))


class Version(BaseModel):
    expected_updated_at: AwareDatetime | None = None


class Reason(Version):
    reason: str = ''

    def checked(self):
        reason = self.reason.strip()
        if not reason or len(reason) > 500:
            raise HTTPException(400, 'reason 必填且不得超过 500 字')
        return reason


async def change(repo, mentor_id, action, reason, who, expected=None):
    data = await repo.transition(mentor_id, action, reason, actor_key(who), expected)
    if data.get('code') == 409:
        return JSONResponse(status_code=409, content=data)
    return ok(data)


@router.post('/{mentor_id}/approve')
async def approve(mentor_id: int, body: Version | None = None, repo=Depends(get_repository), who=Depends(review_access)):
    return await change(repo, mentor_id, 'approve', '', who, body.expected_updated_at if body else None)


@router.post('/{mentor_id}/reject')
async def reject(mentor_id: int, body: Reason, repo=Depends(get_repository), who=Depends(review_access)):
    return await change(repo, mentor_id, 'reject', body.checked(), who, body.expected_updated_at)


@router.post('/{mentor_id}/withdraw')
async def withdraw(mentor_id: int, body: Reason, repo=Depends(get_repository), who=Depends(review_access)):
    return await change(repo, mentor_id, 'withdraw', body.checked(), who)


@router.post('/{mentor_id}/restore')
async def restore(mentor_id: int, repo=Depends(get_repository), who=Depends(review_access)):
    return await change(repo, mentor_id, 'restore', '', who)
