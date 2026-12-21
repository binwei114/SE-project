from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.core.config import settings
from app.data.mentor_repository import get_repository
from app.routers.mentors import router


def test_public_colleges(monkeypatch):
    class Repo:
        async def approved_colleges(self):
            return [' 计算机学院（方向一）', '计算机学院', '智能学院 ', '（空）', '']

    app = FastAPI()
    app.include_router(router)
    app.dependency_overrides[get_repository] = Repo
    monkeypatch.setattr(settings, 'USE_SEED_DATA', False)
    with TestClient(app) as client:
        result = client.get('/api/mentors/colleges')
        assert result.status_code == 200
        assert result.json()['data']['items'] == [{'name': '智能学院'}, {'name': '计算机学院'}]
        monkeypatch.setattr(settings, 'USE_SEED_DATA', True)
        assert len(client.get('/api/mentors/colleges').json()['data']['items']) == 8
