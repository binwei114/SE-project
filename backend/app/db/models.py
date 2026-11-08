"""ORM 模型：mentors / review_records / mentor_embeddings / sessions / messages。

与 `docs/spec/phase2/database_schema.md`（v1.0）一一对应；字段、约束、索引的
权威来源是该文档，本文件只是它的 Python 表述。表结构说明见 `docs/spec/ORM.md`。
"""

from __future__ import annotations

from datetime import datetime
from typing import Any, List, Optional
from uuid import UUID

from pgvector.sqlalchemy import Vector
from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Text,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import ARRAY, JSONB
from sqlalchemy.dialects.postgresql import UUID as PgUUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.config import settings
from app.db.base import Base

# 状态取值（与 database_schema.md 的 CHECK 约束一致，禁止在此之外新增取值）
MENTOR_STATUSES = ("pending", "approved", "rejected", "withdrawn")
EMBEDDING_STATUSES = ("not_applicable", "pending", "ready", "failed")
REVIEW_DECISIONS = ("submit", "approve", "reject", "withdraw", "restore")
MESSAGE_ROLES = ("user", "assistant")


def _in_clause(column: str, values: tuple[str, ...]) -> str:
    return f"{column} IN ({', '.join(repr(v) for v in values)})"


class Mentor(Base):
    """导师条目：提交即落库（pending），审核只改状态。"""

    __tablename__ = "mentors"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(Text, nullable=False)
    title: Mapped[str] = mapped_column(Text, nullable=False)
    college: Mapped[str] = mapped_column(Text, nullable=False)
    major: Mapped[str] = mapped_column(Text, nullable=False, server_default=text("''"))
    research_directions: Mapped[List[str]] = mapped_column(
        ARRAY(Text), nullable=False, server_default=text("'{}'::text[]")
    )
    topics: Mapped[List[str]] = mapped_column(
        ARRAY(Text), nullable=False, server_default=text("'{}'::text[]")
    )
    description: Mapped[str] = mapped_column(Text, nullable=False, server_default=text("''"))
    homepage_url: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    papers: Mapped[Any] = mapped_column(
        JSONB, nullable=False, server_default=text("'[]'::jsonb")
    )
    tags: Mapped[List[str]] = mapped_column(
        ARRAY(Text), nullable=False, server_default=text("'{}'::text[]")
    )
    status: Mapped[str] = mapped_column(Text, nullable=False, server_default=text("'pending'"))
    embedding_status: Mapped[str] = mapped_column(
        Text, nullable=False, server_default=text("'not_applicable'")
    )
    created_by: Mapped[str] = mapped_column(
        Text, nullable=False, server_default=text("'anonymous'")
    )
    source_url: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )

    review_records: Mapped[List["ReviewRecord"]] = relationship(
        back_populates="mentor", cascade="all, delete-orphan", order_by="ReviewRecord.id"
    )
    embedding: Mapped[Optional["MentorEmbedding"]] = relationship(
        back_populates="mentor", cascade="all, delete-orphan", uselist=False
    )

    __table_args__ = (
        CheckConstraint("btrim(name) <> ''", name="name_not_blank"),
        CheckConstraint("btrim(title) <> ''", name="title_not_blank"),
        CheckConstraint("btrim(college) <> ''", name="college_not_blank"),
        CheckConstraint(_in_clause("status", MENTOR_STATUSES), name="status_allowed"),
        CheckConstraint(
            _in_clause("embedding_status", EMBEDDING_STATUSES), name="embedding_status_allowed"
        ),
        CheckConstraint("cardinality(research_directions) >= 1", name="research_directions_min"),
        Index("idx_mentors_status", "status"),
        Index("idx_mentors_college", "college"),
        Index("idx_mentors_directions_gin", "research_directions", postgresql_using="gin"),
        Index("idx_mentors_tags_gin", "tags", postgresql_using="gin"),
    )


class ReviewRecord(Base):
    """审核记录：只追加，不更新、不删除。"""

    __tablename__ = "review_records"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    mentor_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("mentors.id", ondelete="CASCADE"), nullable=False
    )
    decision: Mapped[str] = mapped_column(Text, nullable=False)
    reason: Mapped[str] = mapped_column(Text, nullable=False, server_default=text("''"))
    reviewer: Mapped[str] = mapped_column(
        Text, nullable=False, server_default=text("'anonymous'")
    )
    previous_status: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    new_status: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )

    mentor: Mapped[Mentor] = relationship(back_populates="review_records")

    __table_args__ = (
        CheckConstraint(_in_clause("decision", REVIEW_DECISIONS), name="decision_allowed"),
        CheckConstraint(_in_clause("new_status", MENTOR_STATUSES), name="new_status_allowed"),
        Index("idx_review_records_mentor", "mentor_id", "created_at"),
    )


class MentorEmbedding(Base):
    """条目向量：只对 approved 条目存在，与 mentors 一对一。"""

    __tablename__ = "mentor_embeddings"

    mentor_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("mentors.id", ondelete="CASCADE"), primary_key=True
    )
    embedding: Mapped[Any] = mapped_column(Vector(settings.EMBEDDING_DIM), nullable=False)
    model: Mapped[str] = mapped_column(Text, nullable=False)
    source_fields: Mapped[List[str]] = mapped_column(
        ARRAY(Text), nullable=False, server_default=text("'{}'::text[]")
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )

    mentor: Mapped[Mentor] = relationship(back_populates="embedding")

    __table_args__ = (
        # HNSW + 余弦距离；与 embedding 归一化方式保持一致
        Index(
            "idx_mentor_embeddings_hnsw",
            "embedding",
            postgresql_using="hnsw",
            postgresql_ops={"embedding": "vector_cosine_ops"},
        ),
    )


class ChatSession(Base):
    """对话会话：后端签发，TTL 由配置决定（默认 7 天）。"""

    __tablename__ = "sessions"

    session_id: Mapped[UUID] = mapped_column(
        PgUUID(as_uuid=True), primary_key=True, server_default=func.gen_random_uuid()
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    last_active_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)

    messages: Mapped[List["Message"]] = relationship(
        back_populates="session", cascade="all, delete-orphan", order_by="Message.id"
    )

    __table_args__ = (Index("idx_sessions_expires", "expires_at"),)


class Message(Base):
    """会话消息：user / assistant 两类，citations 存引用出处。"""

    __tablename__ = "messages"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    session_id: Mapped[UUID] = mapped_column(
        PgUUID(as_uuid=True),
        ForeignKey("sessions.session_id", ondelete="CASCADE"),
        nullable=False,
    )
    role: Mapped[str] = mapped_column(Text, nullable=False)
    content: Mapped[str] = mapped_column(Text, nullable=False)
    citations: Mapped[Any] = mapped_column(
        JSONB, nullable=False, server_default=text("'[]'::jsonb")
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )

    session: Mapped[ChatSession] = relationship(back_populates="messages")

    __table_args__ = (
        CheckConstraint(_in_clause("role", MESSAGE_ROLES), name="role_allowed"),
        Index("idx_messages_session", "session_id", "created_at"),
    )


__all__ = [
    "MENTOR_STATUSES",
    "EMBEDDING_STATUSES",
    "REVIEW_DECISIONS",
    "MESSAGE_ROLES",
    "Mentor",
    "ReviewRecord",
    "MentorEmbedding",
    "ChatSession",
    "Message",
]
