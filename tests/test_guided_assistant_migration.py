import shutil

from apitest.guided_assistant_support import identity
from campusclaw import create_app, db
from scripts.delivery_common import ROOT
from tests.test_api import upload_material


def test_existing_database_upgrade_and_isolated_rollback(app, tmp_path, monkeypatch):
    migrations = tmp_path / "old-migrations"
    migrations.mkdir()
    for source in (ROOT / "campusclaw/migrations").glob("00[1-3]*"):
        shutil.copyfile(source, migrations / source.name)
    monkeypatch.setattr(db, "MIGRATIONS_DIR", migrations)
    # Simulate the old binary's complete baseline in an isolated database.
    database = tmp_path / "upgrade.sqlite3"
    with app.app_context():
        with db.get_db() as source:
            import sqlite3
            from contextlib import closing

            with closing(sqlite3.connect(database)) as target:
                source.backup(target)
    config = {**app.config, "DATABASE_PATH": database}
    old = create_app(config)
    teacher, token = identity(old, "teacher-a")
    assert upload_material(teacher, token, "旧教材", "方程方法").status_code == 201
    tables = [
        "mcp_call_records",
        "mcp_servers",
        "conversation_messages",
        "conversation_runs",
        "conversations",
        "skill_versions",
        "guidance_skills",
        "prompt_versions",
        "class_prompts",
    ]

    def rollback():
        with old.app_context(), db.get_db() as connection:
            for table in tables:
                connection.execute(f"DROP TABLE {table}")
            connection.execute(
                "DELETE FROM schema_migrations WHERE version IN (?, ?, ?)",
                ("004_guided_conversations.sql", "005_mcp.sql", "006_conversation_deletion.sql"),
            )
            assert db.list_materials("class-a")[0]["title"] == "旧教材"

    rollback()
    monkeypatch.setattr(db, "MIGRATIONS_DIR", ROOT / "campusclaw/migrations")
    upgraded = create_app(config)
    with upgraded.app_context():
        assert db.ready_for_traffic()
        assert db.list_mcp_servers("class-a") == []
        assert db.read_prompt("class-a")["version"] == 1
        assert db.list_skills("class-a", False)[0]["name"] == "解题引导"
        assert db.list_materials("class-a")[0]["title"] == "旧教材"
    rollback()
