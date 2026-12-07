"""A long search reader must not block the audit writer committing."""

import sqlite3

import pytest

from campusclaw import db


def test_reader_snapshot_does_not_block_writer_commit(app):
    with app.app_context():
        assert db.get_db().execute("PRAGMA synchronous").fetchone()[0] == 2
    reader = sqlite3.connect(app.config["DATABASE_PATH"], timeout=0.1)
    writer = sqlite3.connect(app.config["DATABASE_PATH"], timeout=0.1)
    try:
        reader.execute("BEGIN")
        assert reader.execute("SELECT username FROM users WHERE username='teacher-a'").fetchone()
        writer.execute("UPDATE users SET username='teacher-a-updated' WHERE username='teacher-a'")
        writer.commit()
        # The current reader keeps its snapshot until its transaction ends.
        assert reader.execute("SELECT username FROM users WHERE username='teacher-a'").fetchone()
        reader.rollback()
        assert reader.execute(
            "SELECT username FROM users WHERE username='teacher-a-updated'"
        ).fetchone()
        assert reader.execute("PRAGMA synchronous").fetchone()[0] == 2
        assert reader.execute("PRAGMA journal_mode").fetchone()[0] == "wal"
    finally:
        reader.close()
        writer.close()


def test_wal_startup_retries_busy_but_preserves_real_errors(app, monkeypatch):
    with app.app_context():
        connection = db.get_db()
        attempts = []

        class BusyOnce:
            def execute(self, sql):
                attempts.append(sql)
                if len(attempts) == 1:
                    error = sqlite3.OperationalError("database is locked")
                    error.sqlite_errorcode = sqlite3.SQLITE_BUSY
                    raise error
                return connection.execute(sql)

        db._enable_wal(BusyOnce())
        assert attempts == ["PRAGMA journal_mode=WAL"] * 2

        class Broken:
            def execute(self, sql):
                raise sqlite3.OperationalError("disk unavailable")

        with pytest.raises(sqlite3.OperationalError, match="disk unavailable"):
            db._enable_wal(Broken())

        class AlwaysBusy:
            def execute(self, sql):
                error = sqlite3.OperationalError("database is locked")
                error.sqlite_errorcode = sqlite3.SQLITE_BUSY
                raise error

        moments = iter((0, 10))
        monkeypatch.setattr(db.time, "monotonic", lambda: next(moments))
        with pytest.raises(sqlite3.OperationalError, match="database is locked"):
            db._enable_wal(AlwaysBusy())
