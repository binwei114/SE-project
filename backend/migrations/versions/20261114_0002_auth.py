"""auth: users / auth_sessions / auth_email_codes / auth_email_states / auth_rate_counters

依据 `docs/spec/phase3/auth_contract.md` 附录 A.4 落地第三阶段认证数据模型：
登录用户、登录记录（可撤销）、邮箱验证码、同邮箱协调行、固定小时窗口计数，
并为业务对话 `sessions` 增加 `user_id` 归属字段（历史匿名对话保持 NULL）。

本迁移**不删除**任何现有导师、审核记录或对话数据；回退见
`docs/spec/phase3/backend_auth_b1.md` 的“迁移与回退”一节。

Revision ID: 20261114_0002
Revises: 20261101_0001
Create Date: 2026-11-14

"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "20261114_0002"
down_revision = "20261101_0001"
branch_labels = None
depends_on = None

AUTH_CODE_STATUSES = "('sending', 'active', 'consumed', 'invalidated', 'failed')"
AUTH_RATE_SCOPES = "('email_send', 'ip_send')"


def upgrade() -> None:
    op.create_table(
        "users",
        sa.Column(
            "id",
            postgresql.UUID(as_uuid=True),
            server_default=sa.text("gen_random_uuid()"),
            nullable=False,
        ),
        sa.Column("email", sa.Text(), nullable=False),
        sa.Column("display_name", sa.Text(), nullable=False),
        sa.Column("email_verified_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("id", name="pk_users"),
        sa.UniqueConstraint("email", name="uq_users_email"),
        # CHECK 约束名交给 `ck_%(table_name)s_%(constraint_name)s` 命名约定前缀，
        # 与 `app/db/models.py` 的 Base.metadata 保持一致
        sa.CheckConstraint("email = lower(btrim(email))", name="email_normalized"),
        sa.CheckConstraint(
            "btrim(display_name) <> ''", name="display_name_not_blank"
        ),
    )

    op.create_table(
        "auth_email_codes",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("email", sa.Text(), nullable=False),
        sa.Column("code_hash", sa.Text(), nullable=False),
        sa.Column("purpose", sa.Text(), server_default=sa.text("'login'"), nullable=False),
        sa.Column(
            "status", sa.Text(), server_default=sa.text("'sending'"), nullable=False
        ),
        sa.Column(
            "failed_attempts", sa.Integer(), server_default=sa.text("0"), nullable=False
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("send_deadline_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id", name="pk_auth_email_codes"),
        sa.CheckConstraint(
            f"status IN {AUTH_CODE_STATUSES}", name="status_allowed"
        ),
        sa.CheckConstraint(
            "failed_attempts >= 0", name="failed_attempts_non_negative"
        ),
    )
    op.create_index(
        "idx_auth_email_codes_email_created",
        "auth_email_codes",
        ["email", "created_at"],
    )
    op.create_index("idx_auth_email_codes_expires", "auth_email_codes", ["expires_at"])
    op.create_index(
        "idx_auth_email_codes_status_deadline",
        "auth_email_codes",
        ["status", "send_deadline_at"],
    )

    op.create_table(
        "auth_email_states",
        sa.Column("email", sa.Text(), nullable=False),
        sa.Column("last_accepted_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("latest_code_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.ForeignKeyConstraint(
            ["latest_code_id"],
            ["auth_email_codes.id"],
            name="fk_auth_email_states_latest_code_id",
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("email", name="pk_auth_email_states"),
    )
    op.create_index(
        "idx_auth_email_states_accepted", "auth_email_states", ["last_accepted_at"]
    )

    op.create_table(
        "auth_sessions",
        sa.Column(
            "id",
            postgresql.UUID(as_uuid=True),
            server_default=sa.text("gen_random_uuid()"),
            nullable=False,
        ),
        sa.Column("user_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("token_hash", sa.Text(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(
            ["user_id"], ["users.id"], name="fk_auth_sessions_user_id", ondelete="RESTRICT"
        ),
        sa.PrimaryKeyConstraint("id", name="pk_auth_sessions"),
        sa.UniqueConstraint("token_hash", name="uq_auth_sessions_token_hash"),
    )
    op.create_index("idx_auth_sessions_expires", "auth_sessions", ["expires_at"])
    op.create_index("idx_auth_sessions_user", "auth_sessions", ["user_id"])

    op.create_table(
        "auth_rate_counters",
        sa.Column("scope", sa.Text(), nullable=False),
        sa.Column("subject_key", sa.Text(), nullable=False),
        sa.Column("window_start", sa.DateTime(timezone=True), nullable=False),
        sa.Column("count", sa.Integer(), server_default=sa.text("0"), nullable=False),
        sa.PrimaryKeyConstraint(
            "scope", "subject_key", "window_start", name="pk_auth_rate_counters"
        ),
        sa.CheckConstraint(
            f"scope IN {AUTH_RATE_SCOPES}", name="scope_allowed"
        ),
        sa.CheckConstraint("count >= 0", name="count_non_negative"),
    )
    op.create_index(
        "idx_auth_rate_counters_window", "auth_rate_counters", ["window_start"]
    )

    # 业务归属：历史匿名对话为 NULL，新登录对话写当前用户；不删除任何现有对话
    op.add_column(
        "sessions", sa.Column("user_id", postgresql.UUID(as_uuid=True), nullable=True)
    )
    op.create_foreign_key(
        "fk_sessions_user_id", "sessions", "users", ["user_id"], ["id"], ondelete="RESTRICT"
    )
    op.create_index("idx_sessions_user", "sessions", ["user_id"])


def downgrade() -> None:
    op.drop_index("idx_sessions_user", table_name="sessions")
    op.drop_constraint("fk_sessions_user_id", "sessions", type_="foreignkey")
    op.drop_column("sessions", "user_id")

    op.drop_index("idx_auth_rate_counters_window", table_name="auth_rate_counters")
    op.drop_table("auth_rate_counters")

    op.drop_index("idx_auth_sessions_user", table_name="auth_sessions")
    op.drop_index("idx_auth_sessions_expires", table_name="auth_sessions")
    op.drop_table("auth_sessions")

    op.drop_index("idx_auth_email_states_accepted", table_name="auth_email_states")
    op.drop_table("auth_email_states")

    op.drop_index("idx_auth_email_codes_status_deadline", table_name="auth_email_codes")
    op.drop_index("idx_auth_email_codes_expires", table_name="auth_email_codes")
    op.drop_index("idx_auth_email_codes_email_created", table_name="auth_email_codes")
    op.drop_table("auth_email_codes")

    op.drop_table("users")
