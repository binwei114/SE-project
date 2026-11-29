"""Align the interest foreign key name with ORM metadata."""

from alembic import op

revision = "20261123_0004"
down_revision = "20261123_0003"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        "ALTER TABLE user_interests RENAME CONSTRAINT "
        "fk_user_interests_user_id_users TO fk_user_interests_user_id"
    )


def downgrade() -> None:
    op.execute(
        "ALTER TABLE user_interests RENAME CONSTRAINT "
        "fk_user_interests_user_id TO fk_user_interests_user_id_users"
    )
