from concurrent.futures import ThreadPoolExecutor
from uuid import uuid4

from fastapi import HTTPException

from app.core.config import settings
from app.data.mentor_repository import MentorRepository
from conftest import ADMIN_HEADERS, ADMIN_TOKEN_TEST, ORIGIN_HEADERS, login_user, logout_user


def test_revision_lifecycle(client, auth_env, monkeypatch):
    monkeypatch.setattr(settings, 'ADMIN_TOKEN', ADMIN_TOKEN_TEST)
    monkeypatch.setattr(settings, 'SUBMIT_RATE_LIMIT_PER_MINUTE', 0)
    monkeypatch.setattr(settings, 'EMBEDDING_PROVIDER', 'mock')
    owner, reviewer = [f"rev-{uuid4().hex[:10]}@stu.pku.edu.cn" for _ in range(2)]
    base = '/api/me/submissions'
    assert client.get(base).status_code == 401
    login_user(client, owner)
    fields = dict(name='示例导师', college='测试学院', title='教授', research_directions=['人工智能'])
    mid = client.post('/api/mentors', json=fields, headers=ORIGIN_HEADERS).json()['data']['id']
    url = f'{base}/{mid}'
    review = f'/api/review/{mid}'
    def switch(email):
        logout_user(client)
        login_user(client, email)

    def revise(body):
        return client.post(url+'/resubmit', json=body, headers=ORIGIN_HEADERS)

    for round_no in range(2):
        mine = client.get(url).json()['data']
        assert mine['status'] == 'pending'
        assert revise(dict(fields, expected_updated_at=mine['updated_at'])).status_code == 409
        switch(reviewer)
        assert client.get(base).json()['data']['total'] == 0
        assert client.get(url).status_code == 404
        assert revise(dict(fields, expected_updated_at=mine['updated_at'])).status_code == 404
        stale = client.get(review, headers=ADMIN_HEADERS).json()['data']['item']['updated_at']
        reason = f'请补充资料 {round_no}'
        client.post(review+'/reject', json=dict(reason=reason, expected_updated_at=stale),
                    headers=ADMIN_HEADERS).raise_for_status()
        switch(owner)
        current = client.get(base).json()['data']['items'][0]
        assert current['latest_rejection_reason'] == reason
        if round_no:
            assert revise(body).status_code == 409  # 上轮表单不可覆盖本轮驳回
        body = dict(fields, description=f'补充 {round_no}', expected_updated_at=current['updated_at'])
        assert client.post(url+'/resubmit', json=body).status_code == 403
        if round_no == 0:
            async def fail_record(*args):
                raise HTTPException(503, '测试事务回滚')
            with monkeypatch.context() as patch:
                patch.setattr(MentorRepository, 'record', fail_record)
                assert revise(body).status_code == 503
            assert client.get(url).json()['data'] == current
        with ThreadPoolExecutor(max_workers=2) as pool:
            assert sorted(r.status_code for r in pool.map(revise, [body, body])) == [200, 409]
        assert client.get(f'/api/mentors/{mid}').status_code == 404
        assert client.get(url).json()['data']['description'] == body['description']
        switch(reviewer)
        for version in ({}, dict(expected_updated_at=stale)):
            assert client.post(review+'/approve', json=version, headers=ADMIN_HEADERS).status_code == 409
        detail = client.get(review, headers=ADMIN_HEADERS).json()['data']
        assert [r['decision'] for r in detail['review_records']] == ['submit'] + ['reject','submit']*(round_no+1)
        if round_no == 1:
            client.post(review+'/approve', json=dict(expected_updated_at=detail['item']['updated_at']),
                        headers=ADMIN_HEADERS).raise_for_status()
            assert client.get(f'/api/mentors/{mid}').json()['data']['description'] == body['description']
        else:
            switch(owner)
