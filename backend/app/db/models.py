"""ORM 模型：mentors / review_records / mentor_embeddings / sessions / messages，
以及第三阶段的认证表 users / auth_sessions / auth_email_codes /
auth_email_states / auth_rate_counters（权威定义见
`docs/spec/phase3/auth_contract.md` 附录 A.4）。

账号兴趣见 `docs/spec/database_schema.md` §8。模型与该文档一一对应；字段、约束、
索引的权威来源是该文档，本文件只是它的 Python 表述。表结构说明见 `docs/spec/ORM.md`。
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
    Integer,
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
# 验证码状态：sending 不可登录；active 才可校验（契约 A.3.1）
AUTH_CODE_STATUSES = ("sending", "active", "consumed", "invalidated", "failed")
AUTH_CODE_PURPOSE = "login"
# 限流计数口径（契约 A.4.1）
AUTH_RATE_SCOPES = ("email_send", "ip_send")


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
    # 归属用户：历史匿名对话为 NULL，且不可被认领（契约 A.4.2）
    user_id: Mapped[Optional[UUID]] = mapped_column(
        PgUUID(as_uuid=True), ForeignKey("users.id", ondelete="RESTRICT"), nullable=True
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

    __table_args__ = (
        Index("idx_sessions_expires", "expires_at"),
        Index("idx_sessions_user", "user_id"),
    )


class Message(Base):
    """会话消息：user / assistant 两类，citations 存引用出处。

    ``interaction`` 存对话引导附加数据（选项、选择模式、无结果标志与内部状态），
    默认 ``{}``；校验与归一规则见 ``app/models/chat_interaction.py``。
    """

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
    interaction: Mapped[Any] = mapped_column(
        JSONB, nullable=False, server_default=text("'{}'::jsonb")
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )

    session: Mapped[ChatSession] = relationship(back_populates="messages")

    __table_args__ = (
        CheckConstraint(_in_clause("role", MESSAGE_ROLES), name="role_allowed"),
        Index("idx_messages_session", "session_id", "created_at"),
    )


class User(Base):
    """平台用户：以规范化北大邮箱为唯一身份键，首次登录自动创建。

    不保存任何校园账号、密码或管理员角色（契约 U01/U14/A.4.1）。
    """

    __tablename__ = "users"

    id: Mapped[UUID] = mapped_column(
        PgUUID(as_uuid=True), primary_key=True, server_default=func.gen_random_uuid()
    )
    email: Mapped[str] = mapped_column(Text, nullable=False, unique=True)
    display_name: Mapped[str] = mapped_column(Text, nullable=False)
    email_verified_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )

    __table_args__ = (
        # 只允许存规范化值（去空白 + 小写），避免大小写不同建出两个账号
        CheckConstraint("email = lower(btrim(email))", name="email_normalized"),
        CheckConstraint("btrim(display_name) <> ''", name="display_name_not_blank"),
    )


class UserInterest(Base):
    """Confirmed research directions for one account."""

    __tablename__ = "user_interests"

    user_id: Mapped[UUID] = mapped_column(
        PgUUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), primary_key=True
    )
    tags: Mapped[List[str]] = mapped_column(
        ARRAY(Text), nullable=False, server_default=text("'{}'::text[]")
    )


class AuthSession(Base):
    """登录记录：只存凭证摘要，支持固定到期与服务端撤销（契约 U02–U05/A.2.1）。"""

    __tablename__ = "auth_sessions"

    id: Mapped[UUID] = mapped_column(
        PgUUID(as_uuid=True), primary_key=True, server_default=func.gen_random_uuid()
    )
    user_id: Mapped[UUID] = mapped_column(
        PgUUID(as_uuid=True), ForeignKey("users.id", ondelete="RESTRICT"), nullable=False
    )
    token_hash: Mapped[str] = mapped_column(Text, nullable=False, unique=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    revoked_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True), nullable=True
    )

    __table_args__ = (
        Index("idx_auth_sessions_expires", "expires_at"),
        Index("idx_auth_sessions_user", "user_id"),
    )


class AuthEmailCode(Base):
    """邮箱验证码：只存 HMAC 摘要，一次性消费（契约 A.3.1/A.4.1）。"""

    __tablename__ = "auth_email_codes"

    id: Mapped[UUID] = mapped_column(PgUUID(as_uuid=True), primary_key=True)
    email: Mapped[str] = mapped_column(Text, nullable=False)
    code_hash: Mapped[str] = mapped_column(Text, nullable=False)
    purpose: Mapped[str] = mapped_column(
        Text, nullable=False, server_default=text("'login'")
    )
    status: Mapped[str] = mapped_column(Text, nullable=False, server_default=text("'sending'"))
    failed_attempts: Mapped[int] = mapped_column(
        Integer, nullable=False, server_default=text("0")
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    send_deadline_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False
    )

    __table_args__ = (
        CheckConstraint(_in_clause("status", AUTH_CODE_STATUSES), name="status_allowed"),
        CheckConstraint("failed_attempts >= 0", name="failed_attempts_non_negative"),
        Index("idx_auth_email_codes_email_created", "email", "created_at"),
        Index("idx_auth_email_codes_expires", "expires_at"),
        Index("idx_auth_email_codes_status_deadline", "status", "send_deadline_at"),
    )


class AuthEmailState(Base):
    """同邮箱发送/消费的串行协调点（契约 A.3.2）。"""

    __tablename__ = "auth_email_states"

    email: Mapped[str] = mapped_column(Text, primary_key=True)
    last_accepted_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    latest_code_id: Mapped[Optional[UUID]] = mapped_column(
        PgUUID(as_uuid=True),
        ForeignKey("auth_email_codes.id", ondelete="SET NULL"),
        nullable=True,
    )

    __table_args__ = (Index("idx_auth_email_states_accepted", "last_accepted_at"),)


class AuthRateCounter(Base):
    """固定整点小时窗口的发送计数（契约 A.3.3/A.4.1）。"""

    __tablename__ = "auth_rate_counters"

    scope: Mapped[str] = mapped_column(Text, primary_key=True)
    subject_key: Mapped[str] = mapped_column(Text, primary_key=True)
    window_start: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), primary_key=True
    )
    count: Mapped[int] = mapped_column(Integer, nullable=False, server_default=text("0"))

    __table_args__ = (
        CheckConstraint(_in_clause("scope", AUTH_RATE_SCOPES), name="scope_allowed"),
        CheckConstraint("count >= 0", name="count_non_negative"),
        Index("idx_auth_rate_counters_window", "window_start"),
    )


__all__ = [
    "MENTOR_STATUSES",
    "EMBEDDING_STATUSES",
    "REVIEW_DECISIONS",
    "MESSAGE_ROLES",
    "AUTH_CODE_STATUSES",
    "AUTH_CODE_PURPOSE",
    "AUTH_RATE_SCOPES",
    "Mentor",
    "ReviewRecord",
    "MentorEmbedding",
    "ChatSession",
    "Message",
    "User",
    "UserInterest",
    "AuthSession",
    "AuthEmailCode",
    "AuthEmailState",
    "AuthRateCounter",
    "MentorFavorite",
]


class MentorFavorite(Base):
    """每个账号对同一导师最多保留一条收藏。"""

    __tablename__ = "mentor_favorites"

    user_id: Mapped[UUID] = mapped_column(
        PgUUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), primary_key=True
    )
    mentor_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("mentors.id", ondelete="CASCADE"), primary_key=True
    )
