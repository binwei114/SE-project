"""init: mentors / review_records / mentor_embeddings / sessions / messages

依据 `docs/spec/database_schema.md` v1.0（现 v1.1，§1–§6 未动）的 DDL 落地：
表、CHECK 约束、GIN/HNSW 索引、updated_at 触发器一次建好。

注意：向量维度在这里写死 `vector(1024)`（迁移必须可重放，不随环境变量变化）。
如后续更换 embedding provider 维度，需新增一条迁移改写该列，并同步
`docs/spec/database_schema.md` 与 `EMBEDDING_DIM`。

Revision ID: 20261101_0001
Revises:
Create Date: 2026-11-01

"""

from __future__ import annotations

import pgvector.sqlalchemy
import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "20261101_0001"
down_revision = None
branch_labels = None
depends_on = None

EMBEDDING_DIM = 1024

MENTOR_STATUSES = "('pending', 'approved', 'rejected', 'withdrawn')"
EMBEDDING_STATUSES = "('not_applicable', 'pending', 'ready', 'failed')"
REVIEW_DECISIONS = "('submit', 'approve', 'reject', 'withdraw', 'restore')"
MESSAGE_ROLES = "('user', 'assistant')"


def upgrade() -> None:
    op.execute("CREATE EXTENSION IF NOT EXISTS vector")

    op.create_table(
        "mentors",
        sa.Column("id", sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column("name", sa.Text(), nullable=False),
        sa.Column("title", sa.Text(), nullable=False),
        sa.Column("college", sa.Text(), nullable=False),
        sa.Column("major", sa.Text(), server_default=sa.text("''"), nullable=False),
        sa.Column(
            "research_directions",
            postgresql.ARRAY(sa.Text()),
            server_default=sa.text("'{}'::text[]"),
            nullable=False,
        ),
        sa.Column(
            "topics",
            postgresql.ARRAY(sa.Text()),
            server_default=sa.text("'{}'::text[]"),
            nullable=False,
        ),
        sa.Column("description", sa.Text(), server_default=sa.text("''"), nullable=False),
        sa.Column("homepage_url", sa.Text(), nullable=True),
        sa.Column(
            "papers",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'[]'::jsonb"),
            nullable=False,
        ),
        sa.Column(
            "tags",
            postgresql.ARRAY(sa.Text()),
            server_default=sa.text("'{}'::text[]"),
            nullable=False,
        ),
        sa.Column("status", sa.Text(), server_default=sa.text("'pending'"), nullable=False),
        sa.Column(
            "embedding_status",
            sa.Text(),
            server_default=sa.text("'not_applicable'"),
            nullable=False,
        ),
        sa.Column("created_by", sa.Text(), server_default=sa.text("'anonymous'"), nullable=False),
        sa.Column("source_url", sa.Text(), nullable=True),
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
        sa.CheckConstraint("btrim(name) <> ''", name="ck_mentors_name_not_blank"),
        sa.CheckConstraint("btrim(title) <> ''", name="ck_mentors_title_not_blank"),
        sa.CheckConstraint("btrim(college) <> ''", name="ck_mentors_college_not_blank"),
        sa.CheckConstraint(f"status IN {MENTOR_STATUSES}", name="ck_mentors_status_allowed"),
        sa.CheckConstraint(
            f"embedding_status IN {EMBEDDING_STATUSES}",
            name="ck_mentors_embedding_status_allowed",
        ),
        sa.CheckConstraint(
            "cardinality(research_directions) >= 1", name="ck_mentors_research_directions_min"
        ),
        sa.PrimaryKeyConstraint("id", name="pk_mentors"),
    )
    op.create_index("idx_mentors_status", "mentors", ["status"])
    op.create_index("idx_mentors_college", "mentors", ["college"])
    op.create_index(
        "idx_mentors_directions_gin",
        "mentors",
        ["research_directions"],
        postgresql_using="gin",
    )
    op.create_index("idx_mentors_tags_gin", "mentors", ["tags"], postgresql_using="gin")

    op.create_table(
        "review_records",
        sa.Column("id", sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column("mentor_id", sa.BigInteger(), nullable=False),
        sa.Column("decision", sa.Text(), nullable=False),
        sa.Column("reason", sa.Text(), server_default=sa.text("''"), nullable=False),
        sa.Column("reviewer", sa.Text(), server_default=sa.text("'anonymous'"), nullable=False),
        sa.Column("previous_status", sa.Text(), nullable=True),
        sa.Column("new_status", sa.Text(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            f"decision IN {REVIEW_DECISIONS}", name="ck_review_records_decision_allowed"
        ),
        sa.CheckConstraint(
            f"new_status IN {MENTOR_STATUSES}", name="ck_review_records_new_status_allowed"
        ),
        sa.ForeignKeyConstraint(
            ["mentor_id"],
            ["mentors.id"],
            name="fk_review_records_mentor_id",
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_review_records"),
    )
    op.create_index(
        "idx_review_records_mentor", "review_records", ["mentor_id", "created_at"]
    )

    op.create_table(
        "mentor_embeddings",
        sa.Column("mentor_id", sa.BigInteger(), nullable=False),
        sa.Column("embedding", pgvector.sqlalchemy.Vector(EMBEDDING_DIM), nullable=False),
        sa.Column("model", sa.Text(), nullable=False),
        sa.Column(
            "source_fields",
            postgresql.ARRAY(sa.Text()),
            server_default=sa.text("'{}'::text[]"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["mentor_id"],
            ["mentors.id"],
            name="fk_mentor_embeddings_mentor_id",
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("mentor_id", name="pk_mentor_embeddings"),
    )
    op.execute(
        "CREATE INDEX idx_mentor_embeddings_hnsw "
        "ON mentor_embeddings USING hnsw (embedding vector_cosine_ops)"
    )

    op.create_table(
        "sessions",
        sa.Column(
            "session_id",
            postgresql.UUID(as_uuid=True),
            server_default=sa.text("gen_random_uuid()"),
            nullable=False,
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "last_active_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("session_id", name="pk_sessions"),
    )
    op.create_index("idx_sessions_expires", "sessions", ["expires_at"])

    op.create_table(
        "messages",
        sa.Column("id", sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column("session_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("role", sa.Text(), nullable=False),
        sa.Column("content", sa.Text(), nullable=False),
        sa.Column(
            "citations",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'[]'::jsonb"),
            nullable=False,
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(f"role IN {MESSAGE_ROLES}", name="ck_messages_role_allowed"),
        sa.ForeignKeyConstraint(
            ["session_id"],
            ["sessions.session_id"],
            name="fk_messages_session_id",
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_messages"),
    )
    op.create_index("idx_messages_session", "messages", ["session_id", "created_at"])

    op.execute(
        """
        CREATE OR REPLACE FUNCTION set_updated_at()
        RETURNS TRIGGER AS $$
        BEGIN
            NEW.updated_at = now();
            RETURN NEW;
        END;
        $$ LANGUAGE plpgsql
        """
    )
    op.execute(
        "CREATE TRIGGER trg_mentors_updated_at "
        "BEFORE UPDATE ON mentors "
        "FOR EACH ROW EXECUTE FUNCTION set_updated_at()"
    )


def downgrade() -> None:
    op.execute("DROP TRIGGER IF EXISTS trg_mentors_updated_at ON mentors")
    op.execute("DROP FUNCTION IF EXISTS set_updated_at()")

    op.drop_index("idx_messages_session", table_name="messages")
    op.drop_table("messages")

    op.drop_index("idx_sessions_expires", table_name="sessions")
    op.drop_table("sessions")

    op.execute("DROP INDEX IF EXISTS idx_mentor_embeddings_hnsw")
    op.drop_table("mentor_embeddings")

    op.drop_index("idx_review_records_mentor", table_name="review_records")
    op.drop_table("review_records")

    op.drop_index("idx_mentors_tags_gin", table_name="mentors")
    op.drop_index("idx_mentors_directions_gin", table_name="mentors")
    op.drop_index("idx_mentors_college", table_name="mentors")
    op.drop_index("idx_mentors_status", table_name="mentors")
    op.drop_table("mentors")

    # 扩展保留：同库可能有其他使用者，删除属于破坏性操作
