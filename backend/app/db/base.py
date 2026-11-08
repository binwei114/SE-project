"""SQLAlchemy 声明基类。

所有 ORM 模型必须继承 `Base`；`Base.metadata` 是 Alembic 自动比对的目标元数据。
"""

from __future__ import annotations

from sqlalchemy import MetaData
from sqlalchemy.orm import DeclarativeBase

# 统一约束命名，保证 Alembic 迁移可重复、可回滚。
# 表内约束/索引如需与 docs/spec/phase2/database_schema.md 保持同名，请显式命名。
NAMING_CONVENTION = {
    "ix": "ix_%(table_name)s_%(column_0_N_name)s",
    "uq": "uq_%(table_name)s_%(column_0_N_name)s",
    "ck": "ck_%(table_name)s_%(constraint_name)s",
    "fk": "fk_%(table_name)s_%(column_0_name)s",
    "pk": "pk_%(table_name)s",
}


class Base(DeclarativeBase):
    """全部数据表模型的基类。"""

    metadata = MetaData(naming_convention=NAMING_CONVENTION)
