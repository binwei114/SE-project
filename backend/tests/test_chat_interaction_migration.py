"""#128 `messages.interaction` 迁移往返与旧消息兼容测试。"""

from __future__ import annotations

import json
from pathlib import Path
from uuid import uuid4

from alembic.config import Config
from alembic.migration import MigrationContext
from alembic.operations import Operations
from alembic.script import ScriptDirectory
from sqlalchemy import inspect, text

from app.db.session import get_engine

MIGRATIONS = Path(__file__).resolve().parents[1] / "migrations"
REVISION = "20261214_0006"
PARENT_REVISION = "20261125_0005"


def migration_scripts() -> ScriptDirectory:
    config = Config()
    config.set_main_option("script_location", str(MIGRATIONS))
    return ScriptDirectory.from_config(config)


def test_chat_interaction_migration_has_single_head():
    scripts = migration_scripts()
    heads = scripts.get_heads()
    assert len(heads) == 1
    assert heads[0] == REVISION

    revision = scripts.get_revision(REVISION)
    assert revision.down_revision == PARENT_REVISION

    revisions = [item.revision for item in scripts.walk_revisions("base", heads[0])]
    assert revisions[0] == REVISION
    assert PARENT_REVISION in revisions


def test_old_messages_survive_upgrade_downgrade_upgrade(client):
    scripts = migration_scripts()
    migration = scripts.get_revision(REVISION).module

    def migrate(conn, *, upgrade: bool) -> None:
        with Operations.context(MigrationContext.configure(conn)):
            if upgrade:
                migration.upgrade()
            else:
                migration.downgrade()

    async def verify() -> None:
        schema = f"issue128_{uuid4().hex}"
        session_id = uuid4()
        citation = {
            "mentor_id": 12,
            "mentor_name": "秦朗",
            "field": "research_directions",
            "snippet": "研究方向：计算机体系结构与工程",
            "url": "/mentors/12",
            "reason": "方向一致",
        }
        async with get_engine().connect() as conn:
            transaction = await conn.begin()
            try:
                await conn.execute(text(f'CREATE SCHEMA "{schema}"'))
                await conn.execute(
                    text(f'SET LOCAL search_path TO "{schema}", public')
                )
                await conn.execute(
                    text(
                        """
                        CREATE TABLE sessions (
                            session_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
                            user_id UUID,
                            created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
                            last_active_at TIMESTAMPTZ NOT NULL DEFAULT now(),
                            expires_at TIMESTAMPTZ NOT NULL
                        )
                        """
                    )
                )
                await conn.execute(
                    text(
                        """
                        CREATE TABLE messages (
                            id BIGSERIAL PRIMARY KEY,
                            session_id UUID NOT NULL
                                REFERENCES sessions(session_id) ON DELETE CASCADE,
                            role TEXT NOT NULL CHECK (role IN ('user', 'assistant')),
                            content TEXT NOT NULL,
                            citations JSONB NOT NULL DEFAULT '[]'::jsonb,
                            created_at TIMESTAMPTZ NOT NULL DEFAULT now()
                        )
                        """
                    )
                )
                await conn.execute(
                    text(
                        "CREATE INDEX idx_messages_session "
                        "ON messages (session_id, created_at)"
                    )
                )
                await conn.execute(
                    text(
                        "INSERT INTO sessions (session_id, expires_at) "
                        "VALUES (:sid, now() + interval '7 days')"
                    ),
                    {"sid": session_id},
                )
                await conn.execute(
                    text(
                        "INSERT INTO messages (session_id, role, content, citations) "
                        "VALUES (:sid, 'user', '旧问题', '[]'::jsonb)"
                    ),
                    {"sid": session_id},
                )
                await conn.execute(
                    text(
                        "INSERT INTO messages (session_id, role, content, citations) "
                        "VALUES (:sid, 'assistant', '旧回答', CAST(:citations AS jsonb))"
                    ),
                    {
                        "sid": session_id,
                        "citations": json.dumps([citation], ensure_ascii=False),
                    },
                )
                assert await conn.scalar(text("SELECT count(*) FROM messages")) == 2

                # 升级：新增 interaction 列，旧消息默认 {}
                await conn.run_sync(migrate, upgrade=True)
                columns = await conn.run_sync(
                    lambda sync_conn: [
                        column["name"]
                        for column in inspect(sync_conn).get_columns(
                            "messages", schema=schema
                        )
                    ]
                )
                assert "interaction" in columns
                rows = (
                    await conn.execute(
                        text(
                            "SELECT role, content, citations, interaction "
                            "FROM messages ORDER BY id"
                        )
                    )
                ).all()
                assert rows[0][0] == "user"
                assert rows[0][1] == "旧问题"
                assert rows[0][2] == []
                assert rows[0][3] == {}
                assert rows[1][0] == "assistant"
                assert rows[1][1] == "旧回答"
                assert rows[1][2] == [citation]
                assert rows[1][3] == {}

                # 升级后可写入完整 interaction
                new_interaction = {
                    "schema_version": 1,
                    "suggested_replies": ["选项一"],
                    "reply_selection_mode": "single",
                    "no_relevant_info": False,
                    "guidance_state": {"phase": "explore", "summary": "新消息"},
                }
                await conn.execute(
                    text(
                        "INSERT INTO messages "
                        "(session_id, role, content, citations, interaction) "
                        "VALUES (:sid, 'assistant', '新回答', '[]'::jsonb, "
                        "CAST(:interaction AS jsonb))"
                    ),
                    {
                        "sid": session_id,
                        "interaction": json.dumps(new_interaction, ensure_ascii=False),
                    },
                )
                inserted = await conn.scalar(
                    text("SELECT interaction FROM messages WHERE content = '新回答'")
                )
                assert inserted == new_interaction

                # 回退：删除 interaction 列，旧正文与引用保持一致
                await conn.run_sync(migrate, upgrade=False)
                columns_down = await conn.run_sync(
                    lambda sync_conn: [
                        column["name"]
                        for column in inspect(sync_conn).get_columns(
                            "messages", schema=schema
                        )
                    ]
                )
                assert "interaction" not in columns_down
                rows_down = (
                    await conn.execute(
                        text(
                            "SELECT role, content, citations FROM messages "
                            "WHERE content IN ('旧问题', '旧回答') ORDER BY id"
                        )
                    )
                ).all()
                assert [tuple(row) for row in rows_down] == [
                    ("user", "旧问题", []),
                    ("assistant", "旧回答", [citation]),
                ]

                # 再升级：列恢复为默认 {}，旧正文与引用仍一致
                await conn.run_sync(migrate, upgrade=True)
                columns_final = await conn.run_sync(
                    lambda sync_conn: [
                        column["name"]
                        for column in inspect(sync_conn).get_columns(
                            "messages", schema=schema
                        )
                    ]
                )
                assert "interaction" in columns_final
                rows_final = (
                    await conn.execute(
                        text(
                            "SELECT content, citations, interaction "
                            "FROM messages ORDER BY id"
                        )
                    )
                ).all()
                assert [tuple(row) for row in rows_final] == [
                    ("旧问题", [], {}),
                    ("旧回答", [citation], {}),
                    ("新回答", [], {}),
                ]
            finally:
                await transaction.rollback()

    client.portal.call(verify)
