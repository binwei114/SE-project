"""Behavioral tests against the shared real PostgreSQL database and public HTTP APIs.

P3-B2：提交与审核需要登录；提交者与审核者使用不同账号（本人限制不拦截他人操作）。
"""
from uuid import uuid4

import pytest

from app.services.embedding import reset_embedding_provider
from conftest import (
    ADMIN_TOKEN_TEST,
    ADMIN_HEADERS,
    ORIGIN_HEADERS,
    auth_env,
    login_user,
    logout_user,
)

pytestmark = pytest.mark.usefixtures("db_ready")


@pytest.fixture(autouse=True)
def isolate_embedding():
    reset_embedding_provider()
    yield
    reset_embedding_provider()


from app.core.config import settings  # noqa: E402


def login_submitter(client):
    login_user(client, f"i-sub-{uuid4().hex[:10]}@stu.pku.edu.cn")


def login_admin(client, monkeypatch):
    monkeypatch.setattr(settings, 'ADMIN_TOKEN', ADMIN_TOKEN_TEST)
    login_user(client, f"i-admin-{uuid4().hex[:10]}@stu.pku.edu.cn")


def test_submitted_mentor_is_pending_and_retrievable_for_review(client, auth_env, monkeypatch):
    monkeypatch.setattr(settings, 'USE_SEED_DATA', False)
    name = f'虚构联调导师-{uuid4().hex[:8]}'
    login_submitter(client)
    response = client.post('/api/mentors', json={
        'name': name, 'title': '教授', 'college': '信息科学技术学院',
        'research_directions': ['人工智能'], 'source_url': 'https://example.com/source',
    }, headers=ORIGIN_HEADERS)
    assert response.status_code == 201, response.text
    item_id = response.json()['data']['id']
    assert client.get(f'/api/mentors/{item_id}').status_code == 404
    logout_user(client)
    login_admin(client, monkeypatch)
    detail = client.get(f'/api/review/{item_id}', headers=ADMIN_HEADERS).json()['data']
    assert detail['item']['name'] == name
    assert detail['item']['status'] == 'pending'
    assert [r['decision'] for r in detail['review_records']] == ['submit']
    client.post(f'/api/review/{item_id}/reject', json={'reason': '联调测试结束'}, headers=ADMIN_HEADERS)


def test_mentor_api_honors_the_shared_database_dependency(client, monkeypatch):
    from fastapi import HTTPException
    from app.db.session import get_db_session
    monkeypatch.setattr(settings, 'USE_SEED_DATA', False)
    async def unavailable_database():
        raise HTTPException(503, '数据库暂不可用，请稍后重试')
        yield
    client.app.dependency_overrides[get_db_session] = unavailable_database
    try:
        response = client.get('/api/mentors')
        assert response.status_code == 503
        assert response.json()['message'] == '数据库暂不可用，请稍后重试'
    finally:
        client.app.dependency_overrides.pop(get_db_session, None)


def test_published_mentor_is_visible_and_withdrawn_mentor_is_hidden(client, auth_env, monkeypatch):
    monkeypatch.setattr(settings, 'USE_SEED_DATA', False)
    monkeypatch.setattr(settings, 'EMBEDDING_PROVIDER', 'mock')  # 本机无真实 embedding，用 mock 保证 ready
    college = f'测试学院-{uuid4().hex[:8]}'

    def options():
        items = client.get('/api/mentors/colleges').json()['data']['items']
        return [item['name'] for item in items]

    login_submitter(client)
    response = client.post('/api/mentors', json={'name': f'虚构公开导师-{uuid4().hex[:8]}', 'title': '教授', 'college': f'{college}（交叉方向）', 'research_directions': ['人工智能'], 'tags': ['公共层联调']}, headers=ORIGIN_HEADERS)
    item_id = response.json()['data']['id']
    assert college not in options()
    logout_user(client)
    login_admin(client, monkeypatch)
    approved = client.post(f'/api/review/{item_id}/approve', headers=ADMIN_HEADERS)
    assert approved.status_code == 200, approved.text
    assert approved.json()['data']['embedding_status'] == 'ready'
    assert client.get(f'/api/mentors/{item_id}').json()['data']['id'] == item_id
    assert options().count(college) == 1
    filtered = client.get('/api/mentors', params={'college': college}).json()['data']
    assert [m['id'] for m in filtered['items']] == [item_id]
    listed = client.get('/api/mentors', params=[('research_direction', '人工智能'), ('research_direction', '不存在'), ('tag', '公共层联调')]).json()['data']
    assert item_id in [m['id'] for m in listed['items']]
    before = client.get(f'/api/review/{item_id}', headers=ADMIN_HEADERS).json()['data']['review_records']
    assert client.post(f'/api/review/{item_id}/approve', headers=ADMIN_HEADERS).status_code == 200
    assert client.get(f'/api/review/{item_id}', headers=ADMIN_HEADERS).json()['data']['review_records'] == before
    assert client.post(f'/api/review/{item_id}/withdraw', json={'reason': '测试下架'}, headers=ADMIN_HEADERS).status_code == 200
    assert client.get(f'/api/mentors/{item_id}').status_code == 404
    assert college not in options()
    assert client.post(f'/api/review/{item_id}/restore', headers=ADMIN_HEADERS).json()['data']['status'] == 'pending'
    assert client.get(f'/api/mentors/{item_id}').status_code == 404
    client.post(f'/api/review/{item_id}/reject', json={'reason': '测试结束'}, headers=ADMIN_HEADERS)


def test_embedding_unavailable_does_not_undo_publication(client, auth_env, monkeypatch):
    monkeypatch.setattr(settings, 'USE_SEED_DATA', False)
    monkeypatch.setattr(settings, 'EMBEDDING_PROVIDER', 'none')
    login_submitter(client)
    item_id = client.post('/api/mentors', json={'name': '虚构索引降级导师', 'title': '教授', 'college': '测试学院', 'research_directions': ['人工智能']}, headers=ORIGIN_HEADERS).json()['data']['id']
    logout_user(client)
    login_admin(client, monkeypatch)
    response = client.post(f'/api/review/{item_id}/approve', headers=ADMIN_HEADERS)
    assert response.status_code == 200
    assert response.json()['data']['embedding_status'] == 'failed'
    assert client.get(f'/api/mentors/{item_id}').status_code == 200
    client.post(f'/api/review/{item_id}/withdraw', json={'reason': '测试结束'}, headers=ADMIN_HEADERS)


@pytest.fixture
def delayed_embedding(monkeypatch, client):
    """A controllable external embedding HTTP service; application modules stay real."""
    import json
    from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
    from threading import Event, Thread
    from types import SimpleNamespace
    state = SimpleNamespace(started=Event(), release=Event(), calls=0)
    class Handler(BaseHTTPRequestHandler):
        def do_POST(self):
            self.rfile.read(int(self.headers['Content-Length']))
            state.calls += 1
            call = state.calls
            if call == 1:
                state.started.set()
                state.release.wait(5)
            vector = [0.0] * 1024
            vector[call % 1024] = 1.0
            body = json.dumps({'data': [{'index': 0, 'embedding': vector}]}).encode()
            self.send_response(200)
            self.send_header('Content-Type', 'application/json')
            self.send_header('Content-Length', str(len(body)))
            self.end_headers()
            self.wfile.write(body)
        def log_message(self, *_): pass
    server = ThreadingHTTPServer(('127.0.0.1', 0), Handler)
    thread = Thread(target=server.serve_forever, daemon=True)
    thread.start()
    monkeypatch.setattr(settings, 'EMBEDDING_PROVIDER', 'openai')
    monkeypatch.setattr(settings, 'EMBEDDING_API_BASE', f'http://127.0.0.1:{server.server_port}')
    monkeypatch.setattr(settings, 'EMBEDDING_API_KEY', 'local-test-only')
    monkeypatch.setattr(settings, 'EMBEDDING_MODEL', 'test-embedding')
    monkeypatch.setattr(settings, 'EMBEDDING_MAX_RETRIES', 0)
    try:
        yield state
    finally:
        state.release.set()
        from app.services.embedding import get_embedding_provider
        client.portal.call(get_embedding_provider().aclose)
        server.shutdown()
        server.server_close()
        thread.join()


@pytest.mark.parametrize('republish', [False, True])
def test_late_embedding_cannot_overwrite_withdrawal_or_a_new_publication(client, auth_env, monkeypatch, delayed_embedding, republish):
    from concurrent.futures import ThreadPoolExecutor
    monkeypatch.setattr(settings, 'USE_SEED_DATA', False)
    login_submitter(client)
    item_id = client.post('/api/mentors', json={'name': '虚构并发索引导师', 'title': '教授', 'college': '测试学院', 'research_directions': ['人工智能']}, headers=ORIGIN_HEADERS).json()['data']['id']
    logout_user(client)
    login_admin(client, monkeypatch)
    with ThreadPoolExecutor() as executor:
        approval = executor.submit(client.post, f'/api/review/{item_id}/approve', headers=ADMIN_HEADERS)
        try:
            assert delayed_embedding.started.wait(3)
            assert client.post(f'/api/review/{item_id}/withdraw', json={'reason': '生成期间下架'}, headers=ADMIN_HEADERS).status_code == 200
            if republish:
                assert client.post(f'/api/review/{item_id}/restore', headers=ADMIN_HEADERS).status_code == 200
                assert client.post(f'/api/review/{item_id}/approve', headers=ADMIN_HEADERS).json()['data']['embedding_status'] == 'ready'
            before = client.get(f'/api/review/{item_id}', headers=ADMIN_HEADERS).json()['data']['item']
        finally:
            delayed_embedding.release.set()
        assert approval.result().status_code == 200
    after = client.get(f'/api/review/{item_id}', headers=ADMIN_HEADERS).json()['data']['item']
    assert after['status'] == ('approved' if republish else 'withdrawn')
    assert after['embedding_status'] == ('ready' if republish else 'not_applicable')
    assert after['updated_at'] == before['updated_at']
    if republish:
        client.post(f'/api/review/{item_id}/withdraw', json={'reason': '测试结束'}, headers=ADMIN_HEADERS)


def test_chat_drops_a_reference_withdrawn_while_the_reply_is_generating(client, auth_env, monkeypatch, db_ops):
    import json
    from concurrent.futures import ThreadPoolExecutor
    from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
    from threading import Event, Thread
    from app.services.llm import reset_llm_client
    monkeypatch.setattr(settings, 'USE_SEED_DATA', False)
    monkeypatch.setattr(settings, 'EMBEDDING_PROVIDER', 'none')
    name = f'虚构引用竞态-{uuid4().hex[:8]}'
    login_submitter(client)
    item_id = client.post('/api/mentors', json={'name': name, 'title': '教授', 'college': '测试学院', 'research_directions': ['人工智能']}, headers=ORIGIN_HEADERS).json()['data']['id']
    logout_user(client)
    login_admin(client, monkeypatch)
    assert client.post(f'/api/review/{item_id}/approve', headers=ADMIN_HEADERS).status_code == 200
    started, release = Event(), Event()
    class Handler(BaseHTTPRequestHandler):
        def do_POST(self):
            payload = json.loads(self.rfile.read(int(self.headers['Content-Length'])))
            system = payload['messages'][0]['content']
            generation = '科研导师推荐助手' in system
            decision = '回复决策器' in system
            if generation:
                started.set()
                release.wait(5)
            if decision:
                # #132：决策调用先于生成，必须返回合法决策 JSON（否则按服务失败 503）；
                # 检索串用当前问题（导师名），保证只召回本条竞态导师
                content = (
                    '{"mode":"mentor_search","intent_summary":"找该导师",'
                    f'"constraints":[],"search_query":"{name}"}}'
                )
            else:
                content = f'旧候选：{name}' if generation else 'not JSON'
            body = json.dumps({'choices': [{'message': {'content': content}}]}).encode()
            self.send_response(200)
            self.send_header('Content-Length', str(len(body)))
            self.send_header('Content-Type', 'application/json')
            self.end_headers()
            self.wfile.write(body)
        def log_message(self, *_): pass
    server = ThreadingHTTPServer(('127.0.0.1', 0), Handler)
    thread = Thread(target=server.serve_forever, daemon=True)
    thread.start()
    client.portal.call(reset_llm_client)
    monkeypatch.setattr(settings, 'LLM_API_BASE', f'http://127.0.0.1:{server.server_port}')
    monkeypatch.setattr(settings, 'LLM_API_KEY', 'local-test-only')
    monkeypatch.setattr(settings, 'LLM_MODEL', 'test-model')
    try:
        with ThreadPoolExecutor() as executor:
            result = executor.submit(client.post, '/api/chat', json={'message': name}, headers=ORIGIN_HEADERS)
            try:
                assert started.wait(3)
                assert client.post(f'/api/review/{item_id}/withdraw', json={'reason': '回答生成期间下架'}, headers=ADMIN_HEADERS).status_code == 200
            finally:
                release.set()
            response = result.result()
        assert response.status_code == 200, response.text
        data = response.json()['data']
        assert data['references'] == []
        assert data['no_relevant_info'] is True
        # #132：引用被全部下架 → 无知识库依据，按无结果澄清引导回包
        assert data['reply'].startswith('知识库中暂无相关信息')
        assert data['answer_basis'] == 'clarification'
        assert data['suggested_replies']
        db_ops.cleanup(client, data['session_id'])
    finally:
        release.set()
        client.portal.call(reset_llm_client)
        server.shutdown()
        server.server_close()
        thread.join()


def test_failed_audit_does_not_leave_a_partially_submitted_mentor(client, auth_env, monkeypatch):
    from sqlalchemy import text
    from app.db.session import session_scope
    monkeypatch.setattr(settings, 'USE_SEED_DATA', False)
    token = uuid4().hex
    name = f'虚构事务回滚-{token}'
    async def install_failure():
        async with session_scope() as session:
            await session.execute(text(f"CREATE FUNCTION issue30_audit_{token}() RETURNS trigger LANGUAGE plpgsql AS $$ BEGIN IF (SELECT name FROM mentors WHERE id=NEW.mentor_id) = '{name}' THEN RAISE EXCEPTION 'controlled test audit failure'; END IF; RETURN NEW; END $$"))
            await session.execute(text(f'CREATE TRIGGER issue30_audit_{token} BEFORE INSERT ON review_records FOR EACH ROW EXECUTE FUNCTION issue30_audit_{token}()'))
    async def remove_failure():
        async with session_scope() as session:
            await session.execute(text(f'DROP TRIGGER IF EXISTS issue30_audit_{token} ON review_records'))
            await session.execute(text(f'DROP FUNCTION IF EXISTS issue30_audit_{token}()'))
    client.portal.call(install_failure)
    try:
        login_submitter(client)
        response = client.post('/api/mentors', json={'name': name, 'title': '教授', 'college': '测试学院', 'research_directions': ['人工智能']}, headers=ORIGIN_HEADERS)
        assert response.status_code == 503
        logout_user(client)
        login_admin(client, monkeypatch)
        pending = client.get('/api/review/pending?page_size=100', headers=ADMIN_HEADERS).json()['data']['items']
        assert all(item['name'] != name for item in pending)
    finally:
        client.portal.call(remove_failure)


def test_public_optional_urls_match_the_frontend_contract(client, auth_env, monkeypatch):
    monkeypatch.setattr(settings, 'USE_SEED_DATA', False)
    college = f'测试学院-{uuid4().hex[:8]}'
    login_submitter(client)
    item_id = client.post('/api/mentors', json={'name': '虚构字段契约导师', 'title': '教授', 'college': college, 'research_directions': ['人工智能']}, headers=ORIGIN_HEADERS).json()['data']['id']
    logout_user(client)
    login_admin(client, monkeypatch)
    client.post(f'/api/review/{item_id}/approve', headers=ADMIN_HEADERS)
    try:
        detail = client.get(f'/api/mentors/{item_id}').json()['data']
        assert detail['homepage_url'] == ''
        assert 'source_url' not in detail
        listed = client.get('/api/mentors', params={'college': college}).json()['data']['items'][0]
        assert listed['homepage_url'] == '' and 'source_url' not in listed
    finally:
        client.post(f'/api/review/{item_id}/withdraw', json={'reason': '契约测试结束'}, headers=ADMIN_HEADERS)
