"""Exercise the interest DDL over a pre-existing account in a temporary schema."""

from pathlib import Path
from uuid import uuid4

from alembic.config import Config
from alembic.migration import MigrationContext
from alembic.operations import Operations
from alembic.script import ScriptDirectory
from sqlalchemy import inspect, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import UserInterest
from app.db.session import get_engine
from app.services.interests import read_interests

MIGRATIONS = Path(__file__).resolve().parents[1] / "migrations"
CREATE_REVISION = "20261123_0003"
RENAME_REVISION = "20261123_0004"


def migration_scripts():
    config = Config()
    config.set_main_option("script_location", str(MIGRATIONS))
    return ScriptDirectory.from_config(config)


def test_interest_migrations_share_one_head():
    scripts = migration_scripts()
    heads = scripts.get_heads()
    assert len(heads) == 1
    revisions = [revision.revision for revision in scripts.walk_revisions("base", heads[0])]
    assert revisions[0] == heads[0]
    assert CREATE_REVISION in revisions
    assert RENAME_REVISION in revisions


def test_existing_account_defaults_cascade_and_migration_round_trip(client):
    scripts = migration_scripts()
    create = scripts.get_revision(CREATE_REVISION).module
    rename = scripts.get_revision(RENAME_REVISION).module

    def migrate(conn, *, upgrade):
        with Operations.context(MigrationContext.configure(conn)):
            if upgrade:
                create.upgrade()
                rename.upgrade()
            else:
                rename.downgrade()
                create.downgrade()

    async def verify():
        schema = f"issue96_{uuid4().hex}"
        account_id = uuid4()
        account = {"id": account_id}
        async with get_engine().connect() as conn:
            transaction = await conn.begin()
            try:
                await conn.execute(text(f'CREATE SCHEMA "{schema}"'))
                await conn.execute(text(f'SET LOCAL search_path TO "{schema}", public'))
                await conn.execute(text("CREATE TABLE users (LIKE public.users INCLUDING ALL)"))
                insert_account = text(
                    "INSERT INTO users (id, email, display_name) "
                    "VALUES (:id, 'legacy@stu.pku.edu.cn', '历史账号')"
                )
                await conn.execute(insert_account, account)
                await conn.run_sync(migrate, upgrade=True)

                fks = await conn.run_sync(
                    lambda sync_conn: inspect(sync_conn).get_foreign_keys("user_interests", schema=schema)
                )
                assert len(fks) == 1
                assert fks[0]["name"] == next(iter(UserInterest.__table__.foreign_keys)).constraint.name
                assert fks[0]["referred_table"] == "users"
                assert fks[0]["options"]["ondelete"] == "CASCADE"
                assert await conn.scalar(text("SELECT count(*) FROM user_interests")) == 0
                async with AsyncSession(bind=conn) as session:
                    assert await read_interests(session, account_id) == []

                default = await conn.scalar(
                    text("INSERT INTO user_interests (user_id) VALUES (:id) RETURNING tags"),
                    account,
                )
                assert default == []
                await conn.execute(text("DELETE FROM users WHERE id = :id"), account)
                assert await conn.scalar(text("SELECT count(*) FROM user_interests")) == 0
                await conn.execute(insert_account, account)

                table = {"name": f"{schema}.user_interests"}
                await conn.run_sync(migrate, upgrade=False)
                assert await conn.scalar(text("SELECT to_regclass(:name)"), table) is None
                await conn.run_sync(migrate, upgrade=True)
                assert await conn.scalar(text("SELECT to_regclass(:name)"), table) is not None
                assert await conn.scalar(
                    text("SELECT display_name FROM users WHERE id = :id"), account
                ) == "历史账号"
            finally:
                await transaction.rollback()

    client.portal.call(verify)
