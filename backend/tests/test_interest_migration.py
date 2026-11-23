"""Run the #96 revision over a pre-existing account in a temporary schema."""

from pathlib import Path
from uuid import uuid4

from alembic.config import Config
from alembic.migration import MigrationContext
from alembic.operations import Operations
from alembic.script import ScriptDirectory
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.session import get_engine
from app.services.interests import read_interests

MIGRATIONS = Path(__file__).resolve().parents[1] / "migrations"


def test_existing_account_keeps_identity_and_gets_empty_interests(client):
    config = Config()
    config.set_main_option("script_location", str(MIGRATIONS))
    revision = ScriptDirectory.from_config(config).get_revision("20261123_0003")
    assert revision is not None

    def migrate(conn):
        with Operations.context(MigrationContext.configure(conn)):
            revision.module.upgrade()

    async def verify():
        schema = f"issue96_{uuid4().hex}"
        account_id = uuid4()
        engine = get_engine()
        async with engine.connect() as conn:
            transaction = await conn.begin()
            try:
                await conn.execute(text(f'CREATE SCHEMA "{schema}"'))
                await conn.execute(text(f'SET LOCAL search_path TO "{schema}", public'))
                await conn.execute(text("CREATE TABLE users (LIKE public.users INCLUDING ALL)"))
                await conn.execute(
                    text(
                        "INSERT INTO users (id, email, display_name) "
                        "VALUES (:id, 'legacy@stu.pku.edu.cn', '历史账号')"
                    ),
                    {"id": account_id},
                )
                await conn.run_sync(migrate)

                account = await conn.scalar(
                    text("SELECT display_name FROM users WHERE id = :id"),
                    {"id": account_id},
                )
                assert account == "历史账号"
                assert await conn.scalar(text("SELECT count(*) FROM user_interests")) == 0
                async with AsyncSession(bind=conn) as session:
                    assert await read_interests(session, account_id) == []
            finally:
                await transaction.rollback()

    client.portal.call(verify)
