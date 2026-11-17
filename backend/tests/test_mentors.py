"""导师提交与审核鉴权测试（P3-B2：登录门禁、双凭证矩阵、本人限制、服务端身份）。"""
from uuid import uuid4

import pytest

from app.core.config import settings
from app.core.submission_limit import _hits
from app.models.submission import Submission
from conftest import (
    ADMIN_TOKEN_TEST,
    ADMIN_HEADERS,
    ORIGIN_HEADERS,
    auth_env,
    login_user,
    logout_user,
)

PAYLOAD = dict(name='虚构导师', title='教授', college='信息学院', research_directions=['人工智能'])

REVIEW_ROUTES = ['/pending', '/1', '/1/approve', '/1/reject', '/1/withdraw', '/1/restore']


@pytest.fixture(autouse=True)
def mentor_settings(monkeypatch):
    monkeypatch.setattr(settings, 'USE_SEED_DATA', True)
    _hits.clear()


def login_submitter(client):
    login_user(client, f"m-sub-{uuid4().hex[:10]}@stu.pku.edu.cn")


def login_admin(client, monkeypatch):
    monkeypatch.setattr(settings, 'ADMIN_TOKEN', ADMIN_TOKEN_TEST)
    login_user(client, f"m-admin-{uuid4().hex[:10]}@stu.pku.edu.cn")


def review_call(client, path, headers=None):
    if path in ('/pending', '/1'):
        return client.get('/api/review' + path, headers=headers)
    return client.post('/api/review' + path, json={'reason': 'x'}, headers=headers)


def test_seed_filters_and_pagination(client):
    """公开浏览不受鉴权影响（游客可用）。"""
    all_items = client.get('/api/mentors').json()['data']['items']
    assert len(all_items) == 13
    first = all_items[0]
    r = client.get('/api/mentors', params=[('research_direction', first['research_directions'][0]), ('research_direction', '不存在'), ('tag', first['tags'][0])])
    assert first['id'] in [m['id'] for m in r.json()['data']['items']]
    assert client.get('/api/mentors?research_direction=人工').json()['data']['total'] == 0
    assert client.get('/api/mentors?page=0').status_code == 400
    assert client.get('/api/mentors?page=999').json()['data']['items'] == []
    assert client.get('/api/mentors/99999').status_code == 404


def test_review_permission_matrix(client, auth_env, monkeypatch):
    """全部审核路由 × 游客/普通用户/双凭证（契约 §4 矩阵，不能只测单一路由）。"""
    monkeypatch.setattr(settings, 'ADMIN_TOKEN', ADMIN_TOKEN_TEST)
    # 游客：带或不带管理员凭证均 401（无 Cookie 即使凭证正确也 401）
    for token in (None, ADMIN_TOKEN_TEST):
        headers = ORIGIN_HEADERS | {'X-Admin-Token': token} if token else ORIGIN_HEADERS
        for path in REVIEW_ROUTES:
            assert review_call(client, path, headers).status_code == 401
    # 普通登录用户：仅 Cookie → 403
    login_user(client, f"m-user-{uuid4().hex[:10]}@stu.pku.edu.cn")
    for path in REVIEW_ROUTES:
        assert review_call(client, path, ORIGIN_HEADERS).status_code == 403
    # 登录 + 管理员凭证：GET 通过；POST 因条目不存在/状态冲突 404/409（鉴权已通过）
    for path in REVIEW_ROUTES:
        assert review_call(client, path, ADMIN_HEADERS).status_code in (200, 404, 409)
    assert client.get('/api/review/pending', headers=ADMIN_HEADERS).json()['code'] == 0


def test_review_bypass_switch_is_disabled(client, auth_env, monkeypatch):
    """`REVIEW_AUTH_ENABLED` 任何取值都执行双凭证，匿名审核旁路已消除。"""
    monkeypatch.setattr(settings, 'ADMIN_TOKEN', ADMIN_TOKEN_TEST)
    for enabled in (False, True):
        monkeypatch.setattr(settings, 'REVIEW_AUTH_ENABLED', enabled)
        assert client.get('/api/review/pending', headers=ORIGIN_HEADERS).status_code == 401
        login_user(client, f"m-bypass-{uuid4().hex[:10]}@stu.pku.edu.cn")
        assert client.get('/api/review/pending', headers=ORIGIN_HEADERS).status_code == 403
        logout_user(client)


def test_review_missing_admin_token_503(client, auth_env, monkeypatch):
    """`ADMIN_TOKEN` 缺失：无登录 401，有登录 503"审核服务暂时不可用"。"""
    monkeypatch.setattr(settings, 'ADMIN_TOKEN', '')
    assert client.get('/api/review/pending', headers=ORIGIN_HEADERS).status_code == 401
    login_user(client, f"m-noadmin-{uuid4().hex[:10]}@stu.pku.edu.cn")
    r = client.get('/api/review/pending', headers=ORIGIN_HEADERS)
    assert r.status_code == 503
    assert r.json()['message'] == '审核服务暂时不可用'


def test_review_wrong_admin_token_403(client, auth_env, monkeypatch):
    login_admin(client, monkeypatch)
    r = client.get('/api/review/pending', headers=ORIGIN_HEADERS | {'X-Admin-Token': 'wrong-token'})
    assert r.status_code == 403
    assert r.json()['message'] == '无审核权限'


@pytest.mark.parametrize('patch', [dict(name=' '), dict(research_directions=[]), dict(research_directions=['人工']), dict(tags=['a'*51]), dict(description='a'*2001)])
def test_submission_validation(patch):
    from fastapi import HTTPException
    with pytest.raises(HTTPException) as exc:
        Submission(**(PAYLOAD | patch)).checked()
    assert exc.value.status_code == 400


def test_managed_fields_and_source():
    data = Submission(**(PAYLOAD | dict(status='approved', id=999, source_url='https://example.com'))).checked().model_dump()
    assert 'status' not in data and 'id' not in data
    assert str(data['source_url']) == 'https://example.com/'


def test_seed_submission_failure_rate_limit(client, auth_env, monkeypatch):
    monkeypatch.setattr(settings, 'SUBMIT_RATE_LIMIT_PER_MINUTE', 1)
    login_submitter(client)
    assert client.post('/api/mentors', json=PAYLOAD, headers=ORIGIN_HEADERS).status_code == 503
    r = client.post('/api/mentors', json=PAYLOAD, headers=ORIGIN_HEADERS)
    assert r.status_code == r.json()['code'] == 429


@pytest.mark.parametrize('status', ['pending', 'approved', 'rejected', 'withdrawn'])
@pytest.mark.parametrize('action,source,target', [('approve','pending','approved'), ('reject','pending','rejected'), ('withdraw','approved','withdrawn'), ('restore','withdrawn','pending')])
def test_state_matrix(client, auth_env, monkeypatch, status, action, source, target):
    """状态机回归：提交者与审核者必须不同账号（本人限制不拦截他人操作）。"""
    monkeypatch.setattr(settings, 'USE_SEED_DATA', False)
    login_submitter(client)
    item_id = client.post('/api/mentors', json=PAYLOAD | {'name': f'虚构状态测试-{uuid4().hex[:8]}'}, headers=ORIGIN_HEADERS).json()['data']['id']
    logout_user(client)
    login_admin(client, monkeypatch)

    def change(verb, reason='原始理由'):
        return client.post(f'/api/review/{item_id}/{verb}', json={'reason': reason}, headers=ADMIN_HEADERS)

    if status in ('approved', 'withdrawn'):
        assert change('approve').status_code == 200
    if status == 'withdrawn':
        assert change('withdraw').status_code == 200
    if status == 'rejected':
        assert change('reject').status_code == 200
    before = client.get(f'/api/review/{item_id}', headers=ADMIN_HEADERS).json()['data']['review_records']
    response = change(action, '新的理由')
    after = client.get(f'/api/review/{item_id}', headers=ADMIN_HEADERS).json()['data']['review_records']
    if status == target:
        assert response.status_code == 200 and response.json()['data']['status'] == target
        assert after == before
        if action in ('reject', 'withdraw'):
            assert response.json()['data']['reason'] == '原始理由'
    elif status != source:
        assert response.status_code == 409 and response.json()['data']['status'] == status
        assert after == before
    else:
        assert response.status_code == 200 and response.json()['data']['status'] == target
        assert len(after) == len(before) + 1
    final_status = client.get(f'/api/review/{item_id}', headers=ADMIN_HEADERS).json()['data']['item']['status']
    if final_status == 'approved': change('withdraw')
    if final_status == 'pending': change('reject')


def test_database_failure(client, auth_env, monkeypatch):
    from app.db.session import get_db_session
    from sqlalchemy.ext.asyncio import create_async_engine, async_sessionmaker
    from sqlalchemy.engine import make_url
    monkeypatch.setattr(settings, 'USE_SEED_DATA', False)
    login_submitter(client)
    async def unreachable_database():
        engine = create_async_engine(make_url(settings.DATABASE_URL).set(host='127.0.0.1', port=65439), connect_args={'timeout': .2})
        try:
            async with async_sessionmaker(engine)() as session:
                yield session
        finally:
            await engine.dispose()
    client.app.dependency_overrides[get_db_session] = unreachable_database
    try:
        response = client.post('/api/mentors', json=PAYLOAD, headers=ORIGIN_HEADERS)
        assert response.status_code == response.json()['code'] == 503
    finally:
        client.app.dependency_overrides.pop(get_db_session, None)


def test_reason_and_url_errors(client, auth_env, monkeypatch):
    login_admin(client, monkeypatch)
    assert client.post('/api/review/1/reject', json={'reason': ' '}, headers=ADMIN_HEADERS).status_code == 400
    logout_user(client)
    login_submitter(client)
    assert client.post('/api/mentors', json=PAYLOAD | {'homepage_url': 'invalid'}, headers=ORIGIN_HEADERS).status_code == 400
    assert client.post('/api/mentors', json=PAYLOAD | {'papers': 123}, headers=ORIGIN_HEADERS).status_code == 422
