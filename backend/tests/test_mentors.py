from uuid import uuid4
import pytest
from app.core.config import settings
from app.core.submission_limit import _hits
from app.models.submission import Submission

PAYLOAD = dict(name='虚构导师', title='教授', college='信息学院', research_directions=['人工智能'])

@pytest.fixture(autouse=True)
def mentor_settings(monkeypatch):
    monkeypatch.setattr(settings, 'USE_SEED_DATA', True)
    monkeypatch.setattr(settings, 'REVIEW_AUTH_ENABLED', False)
    _hits.clear()


def test_seed_filters_and_pagination(client):
    all_items = client.get('/api/mentors').json()['data']['items']
    assert len(all_items) == 13
    first = all_items[0]
    r = client.get('/api/mentors', params=[('research_direction', first['research_directions'][0]), ('research_direction', '不存在'), ('tag', first['tags'][0])])
    assert first['id'] in [m['id'] for m in r.json()['data']['items']]
    assert client.get('/api/mentors?research_direction=人工').json()['data']['total'] == 0
    assert client.get('/api/mentors?page=0').status_code == 400
    assert client.get('/api/mentors?page=999').json()['data']['items'] == []
    assert client.get('/api/mentors/99999').status_code == 404


def test_auth_all_review_routes(client, monkeypatch):
    monkeypatch.setattr(settings, 'REVIEW_AUTH_ENABLED', True)
    monkeypatch.setattr(settings, 'ADMIN_TOKEN', 'local-test-token')
    for path in ['/pending', '/1', '/1/approve', '/1/reject', '/1/withdraw', '/1/restore']:
        method = client.get if path in ['/pending', '/1'] else client.post
        assert method('/api/review' + path).status_code == 401
    assert client.get('/api/review/pending', headers={'X-Admin-Token': 'local-test-token'}).status_code == 200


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


def test_seed_submission_failure_rate_limit(client, monkeypatch):
    monkeypatch.setattr(settings, 'SUBMIT_RATE_LIMIT_PER_MINUTE', 1)
    assert client.post('/api/mentors', json=PAYLOAD).status_code == 503
    r = client.post('/api/mentors', json=PAYLOAD)
    assert r.status_code == r.json()['code'] == 429


@pytest.mark.parametrize('status', ['pending', 'approved', 'rejected', 'withdrawn'])
@pytest.mark.parametrize('action,source,target', [('approve','pending','approved'), ('reject','pending','rejected'), ('withdraw','approved','withdrawn'), ('restore','withdrawn','pending')])
def test_state_matrix(client, monkeypatch, status, action, source, target):
    monkeypatch.setattr(settings, 'USE_SEED_DATA', False)
    item_id = client.post('/api/mentors', json=PAYLOAD | {'name': f'虚构状态测试-{uuid4().hex[:8]}'}).json()['data']['id']
    def change(verb, reason='原始理由'):
        return client.post(f'/api/review/{item_id}/{verb}', json={'reason': reason})
    if status in ('approved', 'withdrawn'):
        assert change('approve').status_code == 200
    if status == 'withdrawn':
        assert change('withdraw').status_code == 200
    if status == 'rejected':
        assert change('reject').status_code == 200
    before = client.get(f'/api/review/{item_id}').json()['data']['review_records']
    response = change(action, '新的理由')
    after = client.get(f'/api/review/{item_id}').json()['data']['review_records']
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
    final_status = client.get(f'/api/review/{item_id}').json()['data']['item']['status']
    if final_status == 'approved': change('withdraw')
    if final_status == 'pending': change('reject')


def test_database_failure(client, monkeypatch):
    from app.db.session import get_db_session
    from sqlalchemy.ext.asyncio import create_async_engine, async_sessionmaker
    from sqlalchemy.engine import make_url
    monkeypatch.setattr(settings, 'USE_SEED_DATA', False)
    async def unreachable_database():
        engine = create_async_engine(make_url(settings.DATABASE_URL).set(host='127.0.0.1', port=65439), connect_args={'timeout': .2})
        try:
            async with async_sessionmaker(engine)() as session:
                yield session
        finally:
            await engine.dispose()
    client.app.dependency_overrides[get_db_session] = unreachable_database
    try:
        response = client.post('/api/mentors', json=PAYLOAD)
        assert response.status_code == response.json()['code'] == 503
    finally:
        client.app.dependency_overrides.pop(get_db_session, None)


def test_reason_and_url_errors(client):
    assert client.post('/api/review/1/reject', json={'reason': ' '}).status_code == 400
    assert client.post('/api/mentors', json=PAYLOAD | {'homepage_url': 'invalid'}).status_code == 400
    assert client.post('/api/mentors', json=PAYLOAD | {'papers': 123}).status_code == 422
