"""OpenAI 兼容 embedding；来源链接仅存储，绝不抓取。"""
import json
import math
from urllib.request import Request, urlopen
from app.core.config import settings


def embed(item):
    if not all([settings.EMBEDDING_API_BASE, settings.EMBEDDING_API_KEY, settings.EMBEDDING_MODEL]):
        raise RuntimeError('embedding 未配置')
    text = '\n'.join([*item['research_directions'], *item['topics'], item['description'], *item['tags']])
    req = Request(settings.EMBEDDING_API_BASE.rstrip('/') + '/embeddings', data=json.dumps({'model': settings.EMBEDDING_MODEL, 'input': text}).encode(), headers={'Authorization': 'Bearer ' + settings.EMBEDDING_API_KEY, 'Content-Type': 'application/json'})
    with urlopen(req, timeout=15) as response:
        vector = json.load(response)['data'][0]['embedding']
    if len(vector) != 1024 or any(type(v) not in (int, float) or not math.isfinite(v) for v in vector):
        raise ValueError('embedding 必须为 1024 维有限数值')
    return vector
