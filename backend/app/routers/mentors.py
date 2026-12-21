"""导师查询与提交，遵循冻结的 API v1.2。"""
from fastapi import APIRouter, Depends, HTTPException, Query, Request
from app.core.errors import ok
from app.core.config import settings
from app.data.mentor_repository import get_repository
from app.dependencies import require_trusted_origin
from app.models.submission import Submission
from app.core.submission_limit import submission_limit
from app.routers.auth import Identity, actor_key, require_identity

router = APIRouter(prefix='/api/mentors', tags=['mentors'])


def pagination(page, page_size):
    if page < 1 or not 1 <= page_size <= 100:
        raise HTTPException(400, '分页参数超出范围')


def public(item):
    data = {k: v for k, v in item.items() if k != 'embedding_status' and not (k == 'source_url' and v is None)}
    data['homepage_url'] = data.get('homepage_url') or ''
    return data


@router.get('')
async def list_mentors(page: int = 1, page_size: int = 20, college: str | None = None,
                 research_direction: list[str] | None = Query(None), tag: list[str] | None = Query(None),
                 repo=Depends(get_repository)):
    pagination(page, page_size)
    if settings.USE_SEED_DATA:
        from app.data.seed_data import SEED_MENTORS
        rows = [m.model_dump(mode='json') for m in SEED_MENTORS if m.status == 'approved']
        rows = [m for m in rows if (not college or college.lower() in m['college'].lower()) and (not research_direction or set(research_direction) & set(m['research_directions'])) and (not tag or set(tag) & set(m['tags']))]
        rows.sort(key=lambda m: m['id'])
        data = dict(items=rows[(page-1)*page_size:page*page_size], total=len(rows), page=page, page_size=page_size)
    else:
        data = await repo.list(page, page_size, college=college, directions=research_direction, tags=tag)
    data['items'] = [public(m) for m in data['items']]
    return ok(data)


def canonical_colleges(names):
    prefixes = {name.partition('（')[0].strip() for name in names if name}
    return sorted(prefixes - {''})


@router.get('/colleges')
async def list_colleges(repo=Depends(get_repository)):
    if settings.USE_SEED_DATA:
        from app.data.seed_data import SEED_MENTORS
        names = [m.college for m in SEED_MENTORS if m.status == 'approved']
    else:
        names = await repo.approved_colleges()
    return ok({'items': [{'name': name} for name in canonical_colleges(names)]})


@router.get('/{mentor_id}')
async def get_mentor(mentor_id: int, repo=Depends(get_repository)):
    if settings.USE_SEED_DATA:
        from app.data.seed_data import SEED_MENTORS
        for m in SEED_MENTORS:
            if m.id == mentor_id and m.status == 'approved':
                return ok(public(m.model_dump(mode='json')))
        raise HTTPException(404, '导师条目不存在')
    return ok(public(await repo.get(mentor_id, public=True)))


@router.post(
    '',
    status_code=201,
    dependencies=[
        Depends(require_identity),        # 未登录 401（优先于频控/来源）
        Depends(require_trusted_origin),  # POST 来源校验 403（契约 A.2.3）
        Depends(submission_limit),        # 频控 429
    ],
)
async def submit(
    payload: Submission,
    repo=Depends(get_repository),
    identity: Identity = Depends(require_identity),
):
    """提交新条目：提交者取服务端身份（`user:<UUID>`），客户端自报身份无效。"""
    if settings.USE_SEED_DATA:
        raise HTTPException(503, '提交需要数据库模式，请设置 USE_SEED_DATA=false')
    return ok(await repo.submit(payload.checked(), submitter=actor_key(identity)))
