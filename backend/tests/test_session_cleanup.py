"""过期会话清理（#53）：启动/周期任务共用同一清理函数。"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

import pytest
from sqlalchemy import func, select

from app.db.maintenance import cleanup_expired_sessions
from app.db.models import ChatSession, Message
from app.db.session import session_scope

pytestmark = pytest.mark.usefixtures("db_ready")


def test_cleanup_removes_expired_sessions_and_messages(client, db_ops):
    async def scenario():
        now = datetime.now(timezone.utc)
        async with session_scope() as session:
            expired = ChatSession(expires_at=now - timedelta(minutes=1))
            active = ChatSession(expires_at=now + timedelta(days=1))
            session.add_all([expired, active])
            await session.flush()
            expired_id = expired.session_id
            active_id = active.session_id
            session.add_all(
                [
                    Message(session_id=expired_id, role="user", content="过期会话消息"),
                    Message(session_id=active_id, role="user", content="活跃会话消息"),
                ]
            )

        deleted = await cleanup_expired_sessions()

        async with session_scope() as session:
            assert await session.get(ChatSession, expired_id) is None
            remaining = await session.scalar(
                select(func.count())
                .select_from(Message)
                .where(Message.session_id == expired_id)
            )
            assert remaining == 0
            assert await session.get(ChatSession, active_id) is not None
        return str(active_id), deleted

    active_id, deleted = client.portal.call(scenario)
    assert deleted >= 1
    db_ops.cleanup(client, active_id)
