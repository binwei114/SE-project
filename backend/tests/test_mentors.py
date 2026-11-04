from contextlib import contextmanager
from unittest.mock import MagicMock
import pytest
from fastapi.testclient import TestClient
from app.main import create_app
from app.core.config import settings
from app.core.submission_limit import _hits
from app.data.mentor_repository import MentorRepository, get_repository
from app.models.submission import Submission

PAYLOAD = dict(name='虚构导师', title='教授', college='信息学院', research_directions=['人工智能'])

@pytest.fixture
def client(monkeypatch):
    monkeypatch.setattr(settings, 'USE_SEED_DATA', True)
    monkeypatch.setattr(settings, 'REVIEW_AUTH_ENABLED', False)
    _hits.clear()
    return TestClient(create_app())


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
    repo = MagicMock()
    repo.list.return_value = dict(items=[], total=0)
    client.app.dependency_overrides[get_repository] = lambda: repo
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
def test_state_matrix(status, action, source, target):
    conn = MagicMock()
    item = dict(id=14, status=status, embedding_status='failed', updated_at='version')
    def execute(sql, params=None):
        cursor = MagicMock()
        if 'SELECT * FROM mentors' in sql:
            cursor.fetchone.return_value = item.copy()
        elif 'SELECT reason' in sql:
            cursor.fetchone.return_value = {'reason': '原始理由'}
        elif 'UPDATE mentors' in sql:
            cursor.fetchone.return_value = item | dict(status=target, embedding_status='pending' if action=='approve' else 'not_applicable')
        return cursor
    conn.execute.side_effect = execute
    repo = MentorRepository()
    @contextmanager
    def connect():
        yield conn
    repo.connect = connect
    repo.index = MagicMock(return_value='failed')
    result = repo.transition(14, action, '理由', 'anonymous')
    writes = [c for c in conn.execute.call_args_list if 'INSERT INTO review_records' in c.args[0]]
    if status == target:
        assert result['status'] == target and not writes
        repo.index.assert_not_called()
        if action in ('reject', 'withdraw'):
            assert result['reason'] == '原始理由'
    elif status != source:
        assert result['code'] == 409 and result['data']['status'] == status and not writes
    else:
        assert result['status'] == target and len(writes) == 1
        if action == 'approve':
            repo.index.assert_called_once()


def test_database_failure(client, monkeypatch):
    import psycopg
    monkeypatch.setattr(settings, 'USE_SEED_DATA', False)
    monkeypatch.setattr(psycopg, 'connect', MagicMock(side_effect=psycopg.OperationalError('offline')))
    r = client.post('/api/mentors', json=PAYLOAD)
    assert r.status_code == r.json()['code'] == 503

@pytest.mark.parametrize('current_status,current_version', [('withdrawn', 'version'), ('approved', 'new-version')])
def test_late_embedding_does_not_restore_index(monkeypatch, current_status, current_version):
    from app.services import mentor_embedding
    monkeypatch.setattr(mentor_embedding, 'embed', lambda item: [0.1] * 1024)
    conn = MagicMock()
    conn.execute.return_value.fetchone.return_value = dict(status=current_status, updated_at=current_version)
    repo = MentorRepository()
    @contextmanager
    def connect():
        yield conn
    repo.connect = connect
    assert repo.index(dict(id=14, updated_at='version')) == 'not_applicable'
    assert not any('INSERT' in c.args[0] or 'UPDATE mentors' in c.args[0] for c in conn.execute.call_args_list)


def test_reason_and_url_errors(client):
    assert client.post('/api/review/1/reject', json={'reason': ' '}).status_code == 400
    assert client.post('/api/mentors', json=PAYLOAD | {'homepage_url': 'invalid'}).status_code == 400
    assert client.post('/api/mentors', json=PAYLOAD | {'papers': 123}).status_code == 422
