"""单实例 IP 频控，不信任客户端提供的转发头。"""
from collections import deque
from threading import Lock
from time import monotonic
from fastapi import HTTPException, Request
from app.core.config import settings

_hits = {}
_lock = Lock()


def submission_limit(request: Request):
    now = monotonic()
    key = request.client.host if request.client else 'unknown'
    limit = settings.SUBMIT_RATE_LIMIT_PER_MINUTE
    if limit <= 0:
        return  # 0 及以下表示关闭频控（与 CHAT_RATE_LIMIT_PER_MINUTE 口径一致）
    with _lock:
        for ip in list(_hits):
            while _hits[ip] and _hits[ip][0] <= now - 60:
                _hits[ip].popleft()
            if not _hits[ip]:
                del _hits[ip]
        hits = _hits.setdefault(key, deque())
        if len(hits) >= limit:
            raise HTTPException(429, f'提交过于频繁，每分钟上限 {limit} 次，请稍后再试')
        hits.append(now)
