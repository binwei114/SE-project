"""应用依赖注入。

除示例数据依赖外，这里提供 `POST /api/chat` 的**单进程内存频控**依赖
（`backend_architecture.md` §3.3：本期不引入 Redis/DB 计数）。
"""

import logging
import time
from collections import defaultdict, deque
from typing import Deque, Dict, List

from fastapi import HTTPException, Request

from app.core.config import settings
from app.models.mentor import Mentor
from app.data.seed_data import SEED_MENTORS

logger = logging.getLogger(__name__)


def require_trusted_origin(request: Request) -> None:
    """业务 POST 来源校验（契约 A.2.3/§3.6）：Origin 须完整命中白名单。

    - 白名单缺失/非法 → 503（受保护能力关闭，不降级为公开写入）；
    - Origin 缺失、`null` 或不在白名单 → 403。

    B1 身份入口在调用时延迟导入：`app/routers/__init__.py` 会预先导入全部路由，
    顶层导入会与本模块（被路由导入）形成循环。
    """
    from app.core.errors import ApiError
    from app.routers.auth import MSG_ORIGIN_UNTRUSTED, MSG_UNAVAILABLE, allowed_origins

    origins = allowed_origins()
    if origins is None:
        raise ApiError(503, MSG_UNAVAILABLE)
    origin = request.headers.get("origin")
    if not origin or origin == "null" or origin not in origins:
        raise ApiError(403, MSG_ORIGIN_UNTRUSTED)

# 按客户端标识的滑动窗口计数：{key: deque[单调递增时间戳]}（仅进程内，单实例有效）
_RATE_BUCKETS: Dict[str, Deque[float]] = defaultdict(deque)
_WINDOW_SECONDS = 60.0


def get_seed_mentors() -> List[Mentor]:
    """返回第一阶段的内存示例导师数据。"""
    return SEED_MENTORS


def _client_key(request: Request) -> str:
    """频控键：取客户端 IP；拿不到时退化为固定键（同进程共享额度）。"""
    client = getattr(request, "client", None)
    return getattr(client, "host", None) or "unknown"


def reset_rate_limit() -> None:
    """清空频控计数（测试用）。"""
    _RATE_BUCKETS.clear()


def chat_rate_limit(request: Request) -> None:
    """`POST /api/chat` 的按 IP 频控依赖：超限抛 429（由统一信封处理）。

    阈值取 `CHAT_RATE_LIMIT_PER_MINUTE`（<=0 表示关闭频控）。
    """
    limit = int(settings.CHAT_RATE_LIMIT_PER_MINUTE)
    if limit <= 0:
        return

    key = _client_key(request)
    now = time.monotonic()
    bucket = _RATE_BUCKETS[key]
    while bucket and now - bucket[0] >= _WINDOW_SECONDS:
        bucket.popleft()

    if len(bucket) >= limit:
        logger.info("chat.rate_limited key=%s limit=%s", key, limit)
        raise HTTPException(status_code=429, detail="请求过于频繁，请稍后再试")

    bucket.append(now)
