"""数据层入口（PostgreSQL 16 + pgvector）。

对外只暴露三件事：声明基类 `Base`、会话获取方式、ORM 模型。
其他模块不要直接 `create_engine`，统一从 `app.db.session` 取会话。

    from app.db import session_scope
    from app.db.models import Mentor
    from sqlalchemy import select

    async with session_scope() as session:
        mentors = (await session.execute(select(Mentor).limit(3))).scalars().all()

模块清单：

- `base.py`    声明基类与约束命名规则
- `models.py`  5 张表的 ORM 模型
- `session.py` 引擎 / 会话 / 事务边界（唯一连接入口）
- `health.py`  健康检查（预检脚本与后续探活复用）
- `seed.py`    13 位虚构导师种子导入（幂等）
- `preflight.py` 目标机 PostgreSQL / pgvector / 表结构预检 CLI
"""

from app.db.base import Base
from app.db.models import (
    ChatSession,
    Mentor,
    MentorEmbedding,
    Message,
    ReviewRecord,
)
from app.db.session import (
    dispose_engine,
    get_db_session,
    get_engine,
    get_session_factory,
    session_scope,
)

__all__ = [
    "Base",
    "ChatSession",
    "Mentor",
    "MentorEmbedding",
    "Message",
    "ReviewRecord",
    "dispose_engine",
    "get_db_session",
    "get_engine",
    "get_session_factory",
    "session_scope",
]
