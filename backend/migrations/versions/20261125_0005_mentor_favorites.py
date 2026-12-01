"""Add account-owned mentor favorites."""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import UUID

revision = "20261125_0005"
down_revision = "20261123_0004"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "mentor_favorites",
        sa.Column("user_id", UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("mentor_id", sa.BigInteger(), sa.ForeignKey("mentors.id", ondelete="CASCADE"), nullable=False),
        sa.PrimaryKeyConstraint("user_id", "mentor_id"),
    )


def downgrade():
    op.drop_table("mentor_favorites")
