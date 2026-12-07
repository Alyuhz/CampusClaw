from __future__ import annotations

import hashlib
import json
import secrets
import sqlite3
import time
from contextlib import contextmanager
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

from flask import Flask, current_app, g
from werkzeug.security import generate_password_hash

from .http import ApiError, not_found
from .mcp_contract import split_reference

MIGRATIONS_DIR = Path(__file__).with_name("migrations")

SEED_USERS = (
    ("teacher-a", "teacher", "class-a"),
    ("student-a", "student", "class-a"),
    ("teacher-b", "teacher", "class-b"),
    ("student-b", "student", "class-b"),
)


def utc_now() -> str:
    return datetime.now(UTC).replace(microsecond=0).isoformat()


def get_db() -> sqlite3.Connection:
    if "db" not in g:
        database = Path(current_app.config["DATABASE_PATH"])
        database.parent.mkdir(parents=True, exist_ok=True)
        connection = sqlite3.connect(database)
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys = ON")
        g.db = connection
    return g.db


def close_db(_error: BaseException | None = None) -> None:
    connection = g.pop("db", None)
    if connection is not None:
        connection.close()


def _seed_users(connection: sqlite3.Connection, app: Flask) -> None:
    passwords = {
        "teacher": app.config["SEED_TEACHER_PASSWORD"],
        "student": app.config["SEED_STUDENT_PASSWORD"],
    }
    hashes: dict[str, str] = {}
    for username, role, class_id in SEED_USERS:
        if role not in hashes:
            hashes[role] = generate_password_hash(passwords[role])
        connection.execute(
            """
            INSERT INTO users(username, password_hash, role, class_id, created_at)
            VALUES (?, ?, ?, ?, ?)
            ON CONFLICT(username) DO NOTHING
            """,
            (username, hashes[role], role, class_id, utc_now()),
        )


def _apply_migrations(connection: sqlite3.Connection) -> None:
    # Serialize both version discovery and DDL across gunicorn workers.
    connection.execute("BEGIN IMMEDIATE")
    try:
        connection.execute(
            "CREATE TABLE IF NOT EXISTS schema_migrations "
            "(version TEXT PRIMARY KEY, applied_at TEXT NOT NULL)"
        )
        applied = {row[0] for row in connection.execute("SELECT version FROM schema_migrations")}
        for migration in sorted(MIGRATIONS_DIR.glob("*.sql")):
            if migration.name in applied:
                continue
            statement = ""
            for line in migration.read_text(encoding="utf-8").splitlines(keepends=True):
                statement += line
                if sqlite3.complete_statement(statement):
                    connection.execute(statement)
                    statement = ""
            if statement.strip():
                raise ValueError(f"Incomplete migration: {migration.name}")
            connection.execute(
                "INSERT INTO schema_migrations(version,applied_at) VALUES(?,?)",
                (migration.name, utc_now()),
            )
        connection.commit()
    except Exception:
        connection.rollback()
        raise


def init_db(app: Flask) -> None:
    with app.app_context():
        connection = get_db()
        _apply_migrations(connection)
        with _write_transaction():
            _seed_users(connection, app)
            _seed_guidance(connection)
            _recover_expired(connection)


def database_is_ready() -> bool:
    try:
        return get_db().execute("SELECT 1").fetchone()[0] == 1
    except sqlite3.Error:
        return False


def get_user_by_username(username: str) -> sqlite3.Row | None:
    return (
        get_db()
        .execute(
            "SELECT id, username, password_hash, role, class_id FROM users WHERE username = ?",
            (username,),
        )
        .fetchone()
    )


def create_session(*, jti: str, user_id: int, expires_at: str, created_at: str) -> None:
    connection = get_db()
    connection.execute(
        """
        INSERT INTO auth_sessions(jti, user_id, expires_at, created_at)
        VALUES (?, ?, ?, ?)
        """,
        (jti, user_id, expires_at, created_at),
    )
    connection.commit()


def get_active_session(jti: str) -> sqlite3.Row | None:
    return (
        get_db()
        .execute(
            """
        SELECT s.jti, s.expires_at, u.id, u.username, u.role, u.class_id
        FROM auth_sessions s
        JOIN users u ON u.id = s.user_id
        WHERE s.jti = ? AND s.revoked_at IS NULL AND s.expires_at > ?
        """,
            (jti, utc_now()),
        )
        .fetchone()
    )


def revoke_session(jti: str) -> None:
    connection = get_db()
    connection.execute(
        "UPDATE auth_sessions SET revoked_at = ? WHERE jti = ? AND revoked_at IS NULL",
        (utc_now(), jti),
    )
    connection.commit()


def list_materials(class_id: str) -> list[sqlite3.Row]:
    return list(
        get_db()
        .execute(
            """
            SELECT id, title, filename, created_at
            FROM materials
            WHERE class_id = ?
            ORDER BY created_at DESC, id DESC
            """,
            (class_id,),
        )
        .fetchall()
    )


def create_material(
    *,
    class_id: str,
    title: str,
    filename: str,
    created_by: int,
    chunks: list[dict[str, Any]],
    session_id: str | None = None,
    event_id: str | None = None,
) -> int:
    connection = get_db()
    connection.execute("BEGIN IMMEDIATE")
    actor = get_active_session(session_id) if session_id else None
    status = 401 if actor is None else (403 if actor["role"] != "teacher" else 0)
    if not status and (actor["class_id"] != class_id or actor["id"] != created_by):
        status = 404
    if status:
        connection.rollback()
        record_operation(
            event_id or secrets.token_hex(16), actor, "materials.upload", "material", status
        )
        raise ApiError(
            code=1100 if status == 401 else (1304 if status == 404 else 1204),
            message="未登录"
            if status == 401
            else ("资源不存在" if status == 404 else "无权执行此操作"),
            status=status,
        )
    created_at = utc_now()
    try:
        cursor = connection.execute(
            """
            INSERT INTO materials(class_id, title, filename, created_by, created_at)
            VALUES (?, ?, ?, ?, ?)
            """,
            (class_id, title, filename, created_by, created_at),
        )
        material_id = int(cursor.lastrowid)
        for chunk in chunks:
            cursor = connection.execute(
                """
                INSERT INTO chunks(
                    material_id, class_id, chunk_index, content, start_line, end_line
                )
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (
                    material_id,
                    class_id,
                    chunk["chunk_index"],
                    chunk["content"],
                    chunk["start_line"],
                    chunk["end_line"],
                ),
            )
            connection.execute(
                "INSERT INTO chunks_fts(rowid, content) VALUES (?, ?)",
                (cursor.lastrowid, chunk["content"]),
            )
        connection.execute(
            "INSERT INTO class_revisions(class_id,revision) VALUES(?,1) "
            "ON CONFLICT(class_id) DO UPDATE SET revision=revision+1",
            (class_id,),
        )
        record_operation(
            event_id or secrets.token_hex(16),
            actor,
            "materials.upload",
            f"material:{material_id}",
            201,
            commit=False,
        )
        connection.commit()
        return material_id
    except Exception:
        connection.rollback()
        raise


def get_material_for_class(material_id: int, class_id: str) -> sqlite3.Row | None:
    row = (
        get_db()
        .execute(
            """
        SELECT id, title, filename, created_at, class_id
        FROM materials
        WHERE id = ?
        """,
            (material_id,),
        )
        .fetchone()
    )
    return row if row is not None and row["class_id"] == class_id else None


def list_chunks(material_id: int, class_id: str) -> list[sqlite3.Row]:
    return list(
        get_db()
        .execute(
            """
            SELECT id, chunk_index, content, start_line, end_line
            FROM chunks
            WHERE material_id = ? AND class_id = ?
            ORDER BY chunk_index
            """,
            (material_id, class_id),
        )
        .fetchall()
    )


def search_chunks_by_fts(class_id: str, fts_query: str, limit: int) -> list[sqlite3.Row]:
    return list(
        get_db()
        .execute(
            """
            SELECT
                c.id, c.material_id, c.chunk_index, c.content, c.start_line, c.end_line,
                m.title, bm25(chunks_fts) AS rank
            FROM chunks_fts
            JOIN chunks c ON c.id = chunks_fts.rowid
            JOIN materials m ON m.id = c.material_id
            WHERE chunks_fts MATCH ? AND c.class_id = ?
            ORDER BY rank, c.id
            LIMIT ?
            """,
            (fts_query, class_id, limit),
        )
        .fetchall()
    )


def search_chunks_by_like(class_id: str, terms: list[str], limit: int) -> list[sqlite3.Row]:
    escaped = [term.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") for term in terms]
    predicates = " OR ".join("c.content LIKE ? ESCAPE '\\'" for _ in escaped)
    return list(
        get_db()
        .execute(
            f"""
            SELECT
                c.id, c.material_id, c.chunk_index, c.content, c.start_line, c.end_line,
                m.title, 0.0 AS rank
            FROM chunks c
            JOIN materials m ON m.id = c.material_id
            WHERE c.class_id = ? AND ({predicates})
            ORDER BY c.id
            LIMIT ?
            """,
            (class_id, *(f"%{term}%" for term in escaped), limit),
        )
        .fetchall()
    )


def issue_csrf(jti: str, binding: str) -> str:
    token = secrets.token_urlsafe(32)
    get_db().execute(
        "INSERT INTO csrf_tokens(token_hash,jti,binding_hash,expires_at) VALUES(?,?,?,?)",
        (
            hashlib.sha256(token.encode()).hexdigest(),
            jti,
            hashlib.sha256(binding.encode()).hexdigest(),
            (datetime.now(UTC) + timedelta(minutes=10)).isoformat(),
        ),
    )
    get_db().commit()
    return token


def consume_csrf(jti: str, binding: str, token: str) -> bool:
    cursor = get_db().execute(
        "UPDATE csrf_tokens SET used_at=? WHERE token_hash=? AND jti=? "
        "AND binding_hash=? AND expires_at>? AND used_at IS NULL",
        (
            utc_now(),
            hashlib.sha256(token.encode()).hexdigest(),
            jti,
            hashlib.sha256(binding.encode()).hexdigest(),
            utc_now(),
        ),
    )
    get_db().commit()
    return cursor.rowcount == 1


def record_operation(
    event_id: str,
    actor: Any,
    operation: str,
    obj: str,
    status: int,
    duration_ms: float = 0,
    usage: Any = None,
    *,
    commit: bool = True,
    skill_id: int | None = None,
) -> None:
    # Values are deliberately restricted to identifiers; no headers or request bodies.
    payload = {
        "actor": {"id": actor["id"], "username": actor["username"]} if actor else None,
        "timestamp": utc_now(),
        "operation": operation[:120],
        "object": obj[:512],
        "result": status,
        "skill_id": skill_id,
        "skill_reason": "selected" if skill_id is not None else "not_applicable",
        "usage_and_duration": {"usage": usage, "duration_ms": duration_ms},
        "event_id": event_id,
    }
    encoded = json.dumps(payload, ensure_ascii=False, separators=(",", ":"))
    if len(encoded.encode()) > 8192:
        raise ValueError("Audit event too large")
    get_db().execute(
        "INSERT INTO operation_logs(event_id,class_id,actor_id,created_at,payload) "
        "VALUES(?,?,?,?,?) ON CONFLICT(event_id) DO NOTHING",
        (
            event_id,
            actor["class_id"] if actor else "",
            actor["id"] if actor else None,
            utc_now(),
            encoded,
        ),
    )
    if commit:
        get_db().commit()


def finish_operation(
    event_id: str,
    actor: Any,
    operation: str,
    status: int,
    duration_ms: float,
    usage: Any = None,
    object_id: int | None = None,
) -> None:
    with _write_transaction() as connection:
        _finish_operation(
            connection,
            event_id,
            actor,
            operation,
            status,
            duration_ms,
            usage,
            f"material:{object_id}" if isinstance(object_id, int) else operation,
        )


def _finish_operation(connection, event_id, actor, operation, status, duration_ms, usage, obj):
    row = connection.execute(
        "SELECT payload FROM operation_logs WHERE event_id=?", (event_id,)
    ).fetchone()
    if row:
        payload = json.loads(row["payload"])
        payload["usage_and_duration"] = {"usage": usage, "duration_ms": duration_ms}
        payload["result"] = status
        connection.execute(
            "UPDATE operation_logs SET payload=? WHERE event_id=?",
            (json.dumps(payload, ensure_ascii=False, separators=(",", ":")), event_id),
        )
    else:
        record_operation(event_id, actor, operation, obj, status, duration_ms, usage, commit=False)
    if current_app.config.get("TELEMETRY_ENABLED"):
        _aggregate_metric(event_id, operation, status, duration_ms / 1000)
    connection.execute("DELETE FROM request_leases WHERE event_id=?", (event_id,))


def query_operations(
    class_id: str, actor_id: int | None, start: str, end: str, limit: int, offset: int
) -> list[dict]:
    rows = (
        get_db()
        .execute(
            "SELECT payload FROM operation_logs WHERE class_id=? AND (? IS NULL OR actor_id=?) "
            "AND created_at>=? AND created_at<=? "
            "ORDER BY created_at DESC,id DESC LIMIT ? OFFSET ?",
            (class_id, actor_id, actor_id, start, end, limit, offset),
        )
        .fetchall()
    )
    return [json.loads(row["payload"]) for row in rows]


CAPABILITIES = {
    "materials.upload": "materials-upload",
    "search.find": "knowledge-search",
    "assistant.ask": "grounded-ask",
    "conversations.send": "grounded-ask",
}
METRIC_BOUNDS = (0.005, 0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1.0, 2.5, 5.0)


def class_revision(class_id: str) -> int:
    row = (
        get_db()
        .execute("SELECT revision FROM class_revisions WHERE class_id=?", (class_id,))
        .fetchone()
    )
    return row[0] if row else 0


def ready_for_traffic() -> bool:
    try:
        applied = {row[0] for row in get_db().execute("SELECT version FROM schema_migrations")}
        expected = {p.name for p in MIGRATIONS_DIR.glob("*.sql")}
        for table in (
            "users",
            "auth_sessions",
            "csrf_tokens",
            "materials",
            "chunks",
            "chunks_fts",
            "operation_logs",
            "class_revisions",
            "metric_totals",
            "metric_receipts",
            "request_leases",
            "class_prompts",
            "prompt_versions",
            "guidance_skills",
            "skill_versions",
            "conversations",
            "conversation_runs",
            "conversation_messages",
        ):
            get_db().execute(f"SELECT 1 FROM {table} LIMIT 1").fetchone()
        return expected <= applied
    except (sqlite3.Error, OSError):
        return False


def _aggregate_metric(event_id: str, operation: str, status: int, seconds: float) -> None:
    capability = CAPABILITIES.get(operation)
    if capability is None:
        return
    cursor = get_db().execute(
        "INSERT INTO metric_receipts(event_id) VALUES(?) ON CONFLICT DO NOTHING", (event_id,)
    )
    if not cursor.rowcount:
        return
    row = (
        get_db()
        .execute(
            "SELECT n,sum_seconds,buckets FROM metric_totals WHERE capability=? AND status=?",
            (capability, status),
        )
        .fetchone()
    )
    buckets = json.loads(row["buckets"]) if row else [0] * (len(METRIC_BOUNDS) + 1)
    for index, bound in enumerate((*METRIC_BOUNDS, float("inf"))):
        buckets[index] += int(seconds <= bound)
    get_db().execute(
        "INSERT INTO metric_totals(capability,status,n,sum_seconds,buckets) VALUES(?,?,?,?,?) "
        "ON CONFLICT(capability,status) DO UPDATE SET n=excluded.n,"
        "sum_seconds=excluded.sum_seconds,buckets=excluded.buckets",
        (
            capability,
            status,
            (row["n"] if row else 0) + 1,
            (row["sum_seconds"] if row else 0) + seconds,
            json.dumps(buckets),
        ),
    )


def begin_lease(event_id: str, capability: str) -> None:
    with get_db():
        get_db().execute("DELETE FROM request_leases WHERE expires<?", (time.time(),))
        get_db().execute(
            "INSERT INTO request_leases(event_id,capability,expires) VALUES(?,?,?)",
            (event_id, capability, time.time() + 30),
        )


def renew_leases(events: list[str]) -> None:
    with get_db():
        get_db().executemany(
            "UPDATE request_leases SET expires=? WHERE event_id=?",
            [(time.time() + 30, event) for event in events],
        )


def metric_snapshot() -> tuple[list[dict], dict[str, int]]:
    totals = [
        dict(row)
        for row in get_db().execute("SELECT * FROM metric_totals ORDER BY capability,status")
    ]
    active = {
        row["capability"]: row["n"]
        for row in get_db().execute(
            "SELECT capability,count(*) n FROM request_leases WHERE expires>? GROUP BY capability",
            (time.time(),),
        )
    }
    return totals, active


@contextmanager
def _write_transaction():
    connection = get_db()
    connection.execute("BEGIN IMMEDIATE")
    with connection:
        yield connection


def _lesson_actor(session_id: str, teacher: bool = False):
    actor = get_active_session(session_id)
    if actor is None:
        raise ApiError(code=1100, message="未登录", status=401)
    if teacher and actor["role"] != "teacher":
        raise ApiError(code=1204, message="无权执行此操作", status=403)
    return actor


def _conflict(message: str):
    return ApiError(code=1409, message=message, status=409)


def _seed_guidance(connection):
    for row in connection.execute("SELECT class_id, MIN(id) AS id FROM users GROUP BY class_id"):
        class_id, actor_id = row["class_id"], row["id"]
        now = utc_now()
        created = connection.execute(
            "INSERT INTO class_prompts VALUES (?,1,?,?,?) ON CONFLICT(class_id) DO NOTHING",
            (class_id, now, now, actor_id),
        )
        if created.rowcount:
            connection.execute(
                "INSERT INTO prompt_versions VALUES (?,1,?,?,?)",
                (class_id, "先了解学生已经尝试的方法，再给一个提示。", now, actor_id),
            )
            _insert_skill(
                connection,
                class_id,
                actor_id,
                {
                    "name": "解题引导",
                    "description": "用本班资料提示下一步",
                    "type": "problem-guidance",
                    "enabled": True,
                    "trigger_terms": "",
                    "instructions": "引导学生整理已知条件并提出下一步，不直接给答案。",
                    "tools": ["knowledge_search"],
                },
            )


def read_prompt(class_id: str):
    row = (
        get_db()
        .execute(
            "SELECT p.body,p.version FROM prompt_versions p JOIN class_prompts c "
            "ON p.class_id=c.class_id AND p.version=c.version WHERE c.class_id=?",
            (class_id,),
        )
        .fetchone()
    )
    if row is None:
        raise ApiError(code=1500, message="本班配置不可用", status=503)
    return dict(row)


def save_prompt(session_id: str, body: str, expected_version: int):
    with _write_transaction() as connection:
        actor = _lesson_actor(session_id, teacher=True)
        class_id = actor["class_id"]
        previous = read_prompt(class_id)
        if previous["version"] != expected_version:
            raise _conflict("提示词已更新，请重新读取")
        if previous["body"] == body:
            return previous
        version = expected_version + 1
        now = utc_now()
        connection.execute(
            "INSERT INTO prompt_versions VALUES (?,?,?,?,?)",
            (class_id, version, body, now, actor["id"]),
        )
        connection.execute(
            "UPDATE class_prompts SET version=?, updated_at=? WHERE class_id=?",
            (version, now, class_id),
        )
        return {"body": body, "version": version}


_SKILL_SELECT = (
    "SELECT s.id,s.version,v.config FROM guidance_skills s JOIN skill_versions v "
    "ON v.class_id=s.class_id AND v.skill_id=s.id AND v.version=s.version "
)


def _skill(row):
    return {"id": row["id"], "version": row["version"], **json.loads(row["config"])}


def get_skill(class_id: str, skill_id: int):
    row = (
        get_db()
        .execute(
            _SKILL_SELECT + "WHERE s.class_id=? AND s.id=?",
            (class_id, skill_id),
        )
        .fetchone()
    )
    if row is None:
        raise not_found()
    return _skill(row)


def list_skills(class_id: str, teacher: bool):
    rows = get_db().execute(
        _SKILL_SELECT + "WHERE s.class_id=? AND (? OR s.enabled=1) ORDER BY s.id",
        (class_id, teacher),
    )
    skills = [_skill(row) for row in rows]
    if not teacher:
        for item in skills:
            item.pop("instructions")
            item.pop("tools")
            item.pop("version")
    return skills


def _insert_skill(connection, class_id, actor_id, config):
    now = utc_now()
    row = connection.execute(
        "INSERT INTO guidance_skills(class_id,name,enabled,version,"
        "created_at,updated_at,created_by)"
        " VALUES (?,?,?,1,?,?,?)",
        (class_id, config["name"], config["enabled"], now, now, actor_id),
    )
    connection.execute(
        "INSERT INTO skill_versions VALUES (?,?,1,?,?,?)",
        (row.lastrowid, class_id, json.dumps(config, ensure_ascii=False), now, actor_id),
    )
    return {"id": row.lastrowid, "version": 1, **config}


def save_skill(session_id: str, config: dict, skill_id=None, expected_version=None):
    with _write_transaction() as connection:
        actor = _lesson_actor(session_id, teacher=True)
        class_id = actor["class_id"]
        if config.get("type") != "problem-guidance":
            raise ApiError(code=1101, message="技能类型或工具无效", status=400)
        previous = None if skill_id is None else get_skill(class_id, skill_id)
        if previous and previous["version"] != expected_version:
            raise _conflict("技能已更新，请重新读取")
        _validate_skill_tools(class_id, config.get("tools"))
        collision = connection.execute(
            "SELECT id FROM guidance_skills WHERE class_id=? AND name=? AND id!=?",
            (class_id, config["name"], skill_id or 0),
        ).fetchone()
        if collision:
            raise _conflict("本班已存在同名技能")
        if previous is None:
            return _insert_skill(connection, class_id, actor["id"], config)
        if previous == {"id": skill_id, "version": expected_version, **config}:
            return previous
        if previous["enabled"] and not config["enabled"]:
            other = connection.execute(
                "SELECT 1 FROM guidance_skills WHERE class_id=? AND enabled=1 AND id!=? LIMIT 1",
                (class_id, skill_id),
            ).fetchone()
            if other is None:
                raise _conflict("至少保留一个启用的解题引导技能")
        version = expected_version + 1
        now = utc_now()
        connection.execute(
            "INSERT INTO skill_versions VALUES (?,?,?,?,?,?)",
            (skill_id, class_id, version, json.dumps(config, ensure_ascii=False), now, actor["id"]),
        )
        connection.execute(
            "UPDATE guidance_skills SET name=?, enabled=?, version=?, updated_at=? "
            "WHERE class_id=? AND id=?",
            (config["name"], config["enabled"], version, now, class_id, skill_id),
        )
        return {"id": skill_id, "version": version, **config}


def _conversation(connection, actor, conversation_id):
    row = connection.execute(
        "SELECT id,skill_id,title,created_at,updated_at FROM conversations "
        "WHERE class_id=? AND owner_id=? AND id=? AND deleted_at IS NULL",
        (actor["class_id"], actor["id"], conversation_id),
    ).fetchone()
    if row is None:
        raise not_found()
    return dict(row)


def create_conversation(session_id, skill_id, title):
    with _write_transaction() as connection:
        actor = _lesson_actor(session_id)
        class_id = actor["class_id"]
        if not get_skill(class_id, skill_id)["enabled"]:
            raise not_found()
        now = utc_now()
        created = connection.execute(
            "INSERT INTO conversations(class_id,owner_id,skill_id,title,created_at,updated_at) "
            "VALUES(?,?,?,?,?,?)",
            (class_id, actor["id"], skill_id, title, now, now),
        )
        return _conversation(connection, actor, created.lastrowid)


def delete_conversation(session_id, conversation_id):
    with _write_transaction() as connection:
        actor = _lesson_actor(session_id)
        _conversation(connection, actor, conversation_id)
        _recover_expired(connection, conversation_id)
        active = connection.execute(
            "SELECT 1 FROM conversation_runs WHERE conversation_id=? AND status='streaming'",
            (conversation_id,),
        ).fetchone()
        if active:
            raise _conflict("请先停止生成，再删除会话")
        connection.execute(
            "DELETE FROM conversation_messages WHERE conversation_id=?", (conversation_id,)
        )
        connection.execute(
            "UPDATE conversations SET deleted_at=?, title='' "
            "WHERE id=? AND class_id=? AND owner_id=?",
            (utc_now(), conversation_id, actor["class_id"], actor["id"]),
        )


def list_conversations(session_id, limit, offset):
    actor = _lesson_actor(session_id)
    rows = get_db().execute(
        "SELECT id,skill_id,title,created_at,updated_at FROM conversations "
        "WHERE class_id=? AND owner_id=? AND deleted_at IS NULL "
        "ORDER BY updated_at DESC,id DESC LIMIT ? OFFSET ?",
        (actor["class_id"], actor["id"], limit, offset),
    )
    return [dict(row) for row in rows]


def conversation_detail(session_id, conversation_id, limit, offset):
    with _write_transaction() as connection:
        actor = _lesson_actor(session_id)
        conversation = _conversation(connection, actor, conversation_id)
        _recover_expired(connection, conversation_id)
        rows = connection.execute(
            "SELECT m.id,m.role,m.content,m.status,m.created_at,r.client_message_id,"
            "r.prompt_version,r.skill_id,r.skill_version,r.citations,r.degraded "
            "FROM conversation_messages m JOIN conversation_runs r ON r.id=m.run_id "
            "WHERE m.class_id=? AND m.conversation_id=? ORDER BY m.id DESC LIMIT ? OFFSET ?",
            (actor["class_id"], conversation_id, limit, offset),
        )
        messages = [dict(row) for row in rows]
        for message in messages:
            message["citations"] = (
                json.loads(message["citations"]) if message["role"] == "assistant" else []
            )
            message["degraded"] = bool(message["degraded"])
        return {**conversation, "messages": messages[::-1]}


def _prior_run(connection, conversation_id, message_id, digest):
    row = connection.execute(
        "SELECT r.*,m.id AS assistant_message_id,m.content FROM conversation_runs r "
        "JOIN conversation_messages m ON m.run_id=r.id AND m.role='assistant' "
        "WHERE r.conversation_id=? AND r.client_message_id=?",
        (conversation_id, message_id),
    ).fetchone()
    if row:
        if row["content_hash"] != digest or row["status"] != "completed":
            raise _conflict("消息编号冲突，请刷新会话或使用新编号")
        return dict(row)
    active = connection.execute(
        "SELECT 1 FROM conversation_runs WHERE conversation_id=? AND status='streaming'",
        (conversation_id,),
    ).fetchone()
    if active:
        raise _conflict("本会话有正在生成的消息")
    return None


def prepare_conversation(session_id, conversation_id, message_id, digest):
    with _write_transaction() as connection:
        actor = _lesson_actor(session_id)
        conversation = _conversation(connection, actor, conversation_id)
        _recover_expired(connection, conversation_id)
        replay = _prior_run(connection, conversation_id, message_id, digest)
        if replay:
            return {"replay": replay}
        skill = get_skill(actor["class_id"], conversation["skill_id"])
        if not skill["enabled"]:
            raise _conflict("此会话的技能已停用，请新建会话")
        rows = connection.execute(
            "SELECT m.role,m.content FROM conversation_messages m "
            "JOIN conversation_runs r ON r.id=m.run_id "
            "WHERE m.class_id=? AND m.conversation_id=? AND r.status='completed' "
            "ORDER BY m.id DESC LIMIT 20",
            (actor["class_id"], conversation_id),
        )
        history = [dict(row) for row in rows][::-1]
        return {"prompt": read_prompt(actor["class_id"]), "skill": skill, "history": history}


def reserve_conversation(
    session_id, conversation_id, message_id, digest, question, setup, citations, degraded, event_id
):
    with _write_transaction() as connection:
        actor = _lesson_actor(session_id)
        conversation = _conversation(connection, actor, conversation_id)
        replay = _prior_run(connection, conversation_id, message_id, digest)
        if replay:
            return replay, True
        current = get_skill(actor["class_id"], conversation["skill_id"])
        if not current["enabled"]:
            raise _conflict("此会话的技能已停用，请新建会话")
        skill, prompt = setup["skill"], setup["prompt"]
        now = utc_now()
        started_at = time.time()
        created = connection.execute(
            "INSERT INTO conversation_runs(class_id,conversation_id,client_message_id,content_hash,"
            "event_id,session_id,status,lease_until,started_at,created_at,prompt_version,skill_id,"
            "skill_version,citations,degraded) VALUES (?,?,?,?,?,?,'streaming',?,?,?,?,?,?,?,?)",
            (
                actor["class_id"],
                conversation_id,
                message_id,
                digest,
                event_id,
                session_id,
                started_at + 30,
                started_at,
                now,
                prompt["version"],
                skill["id"],
                skill["version"],
                json.dumps(citations, ensure_ascii=False),
                degraded,
            ),
        )
        run_id = created.lastrowid
        values = (actor["class_id"], conversation_id, run_id)
        connection.execute(
            "INSERT INTO conversation_messages(class_id,conversation_id,run_id,role,content,"
            "status,created_at) VALUES (?,?,?,'user',?,'completed',?)",
            (*values, question, now),
        )
        assistant = connection.execute(
            "INSERT INTO conversation_messages(class_id,conversation_id,run_id,role,content,"
            "status,created_at) VALUES (?,?,?,'assistant','','streaming',?)",
            (*values, now),
        )
        connection.execute(
            "UPDATE conversations SET updated_at=? WHERE id=?",
            (now, conversation_id),
        )
        record_operation(
            event_id,
            actor,
            "conversations.send",
            f"conversation:{conversation_id}",
            0,
            commit=False,
            skill_id=skill["id"],
        )
        return {
            "id": run_id,
            "assistant_message_id": assistant.lastrowid,
            "started_at": started_at,
            "conversation_id": conversation_id,
            "prompt_version": prompt["version"],
            "skill_id": skill["id"],
            "skill_version": skill["version"],
            "degraded": degraded,
        }, False


def _authorize_run(connection, run_id, session_id):
    actor = _lesson_actor(session_id)
    authorized = connection.execute(
        "SELECT 1 FROM conversation_runs r JOIN conversations c ON c.id=r.conversation_id "
        "WHERE r.id=? AND r.session_id=? AND r.class_id=? AND c.class_id=r.class_id "
        "AND c.owner_id=?",
        (run_id, session_id, actor["class_id"], actor["id"]),
    ).fetchone()
    if authorized is None:
        raise ApiError(code=1100, message="会话身份已失效", status=401)


def renew_conversation(run_id, session_id):
    with _write_transaction() as connection:
        _authorize_run(connection, run_id, session_id)
        now = time.time()
        return (
            connection.execute(
                "UPDATE conversation_runs SET lease_until=? WHERE id=? AND session_id=? "
                "AND status='streaming' AND lease_until>?",
                (now + 30, run_id, session_id, now),
            ).rowcount
            == 1
        )


def finish_conversation(run_id, status, code, content, usage=None):
    with _write_transaction() as connection:
        return _finalize_run(connection, run_id, status, code, content, usage)


def _finalize_run(connection, run_id, status, code, content, usage):
    row = connection.execute(
        "SELECT * FROM conversation_runs WHERE id=? AND status='streaming'",
        (run_id,),
    ).fetchone()
    if row is None:
        return None
    if status == "completed":
        _authorize_run(connection, run_id, row["session_id"])
        if row["lease_until"] <= time.time():
            return None
    duration = max(0, round((time.time() - row["started_at"]) * 1000, 2))
    connection.execute(
        "UPDATE conversation_runs SET status=?,usage=?,duration_ms=? WHERE id=?",
        (status, json.dumps(usage) if usage is not None else None, duration, run_id),
    )
    connection.execute(
        "UPDATE conversation_messages SET content=?,status=? WHERE run_id=? AND role='assistant'",
        (content, status, run_id),
    )
    _finish_operation(
        connection,
        row["event_id"],
        None,
        "conversations.send",
        code,
        duration,
        usage,
        f"conversation:{row['conversation_id']}",
    )
    return duration


def _recover_expired(connection, conversation_id=None):
    rows = connection.execute(
        "SELECT id FROM conversation_runs WHERE status='streaming' AND lease_until<=? "
        "AND (? IS NULL OR conversation_id=?)",
        (time.time(), conversation_id, conversation_id),
    ).fetchall()
    for row in rows:
        _finalize_run(connection, row["id"], "interrupted", 499, "", None)


def _mcp_missing():
    return ApiError(code=1304, message="工具服务不存在", status=404)


def _mcp_server(connection, class_id, server_id):
    row = connection.execute(
        "SELECT * FROM mcp_servers WHERE class_id=? AND id=?", (class_id, server_id)
    ).fetchone()
    if row is None:
        raise _mcp_missing()
    return dict(row)


def mcp_server(class_id, server_id):
    return _mcp_server(get_db(), class_id, server_id)


def list_mcp_servers(class_id):
    return [
        dict(row)
        for row in get_db().execute(
            "SELECT * FROM mcp_servers WHERE class_id=? ORDER BY name, id", (class_id,)
        )
    ]


def register_mcp_server(session_id, name, base_url):
    with _write_transaction() as connection:
        actor = _lesson_actor(session_id, teacher=True)
        try:
            row = connection.execute(
                "INSERT INTO mcp_servers(class_id,name,base_url,created_at) VALUES (?,?,?,?)",
                (actor["class_id"], name, base_url, utc_now()),
            )
        except sqlite3.IntegrityError as error:
            raise _conflict("本班已存在同名工具服务") from error
        return _mcp_server(connection, actor["class_id"], row.lastrowid)


def reset_mcp_server(session_id, server_id):
    with _write_transaction() as connection:
        actor = _lesson_actor(session_id, teacher=True)
        row = _mcp_server(connection, actor["class_id"], server_id)
        connection.execute(
            "UPDATE mcp_servers SET generation=generation+1, connected=0, tools='[]' "
            "WHERE class_id=? AND id=?",
            (actor["class_id"], server_id),
        )
        return {**row, "generation": row["generation"] + 1, "connected": 0, "tools": "[]"}


def connect_mcp_server(session_id, server, tools):
    with _write_transaction() as connection:
        actor = _lesson_actor(session_id, teacher=True)
        row = _mcp_server(connection, actor["class_id"], server["id"])
        if row["generation"] != server["generation"]:
            raise _conflict("工具服务状态已变化")
        connection.execute(
            "UPDATE mcp_servers SET tools=?, connected=1 WHERE id=? AND class_id=?",
            (json.dumps(tools, ensure_ascii=False), row["id"], actor["class_id"]),
        )
        return _mcp_server(connection, actor["class_id"], row["id"])


def resolve_mcp_reference(class_id, reference):
    parts = split_reference(reference)
    if parts is None:
        return None, None
    tool, server = parts
    row = (
        get_db()
        .execute("SELECT * FROM mcp_servers WHERE class_id=? AND name=?", (class_id, server))
        .fetchone()
    )
    if row is None:
        return None, None
    declaration = next((entry for entry in json.loads(row["tools"]) if entry["name"] == tool), None)
    return dict(row), declaration


def _validate_skill_tools(class_id, tools):
    if (
        not isinstance(tools, list)
        or not 1 <= len(tools) <= 3
        or any(not isinstance(tool, str) for tool in tools)
        or len(set(tools)) != len(tools)
        or "knowledge_search" not in tools
    ):
        raise ApiError(code=1101, message="技能工具无效", status=400)
    for reference in tools:
        if reference == "knowledge_search":
            continue
        server, declaration = resolve_mcp_reference(class_id, reference)
        if not server or not server["connected"] or not declaration:
            raise ApiError(code=1101, message="工具引用无效或服务未连接", status=400)


def list_mcp_records(class_id, limit):
    return [
        dict(row)
        for row in get_db().execute(
            "SELECT tool_ref,status,actor_id,conversation_id,run_id,round,created_at "
            "FROM mcp_call_records WHERE class_id=? ORDER BY created_at DESC,id DESC LIMIT ?",
            (class_id, limit),
        )
    ]


def mcp_run_actor(run_id, session_id):
    connection = get_db()
    _authorize_run(connection, run_id, session_id)
    row = connection.execute(
        "SELECT status,lease_until FROM conversation_runs WHERE id=?", (run_id,)
    ).fetchone()
    if row["status"] != "streaming" or row["lease_until"] <= time.time():
        raise _conflict("会话生成已结束")
    return _lesson_actor(session_id)


def record_mcp_attempt(run, session_id, server, reference, status, round_no, attempt, events):
    with _write_transaction() as connection:
        actor = mcp_run_actor(run["id"], session_id)
        current = None
        if server is not None:
            current = connection.execute(
                "SELECT name,generation FROM mcp_servers WHERE id=? AND class_id=?",
                (server["id"], actor["class_id"]),
            ).fetchone()
        if current is None or current["name"] != server["name"]:
            status = "denied"
        else:
            if current["generation"] != server["generation"]:
                status = "denied"
            connection.execute(
                "INSERT INTO mcp_call_records"
                "(class_id, run_id, conversation_id, actor_id, attempt, round, "
                "tool_ref, status, created_at)"
                "VALUES (?,?,?,?,?,?,?,?,?) ON CONFLICT(run_id,attempt) DO NOTHING",
                (
                    actor["class_id"],
                    run["id"],
                    run["conversation_id"],
                    actor["id"],
                    attempt,
                    round_no,
                    reference,
                    status,
                    utc_now(),
                ),
            )
        events.append({"tool": reference, "status": status})
        connection.execute(
            "UPDATE conversation_runs SET mcp_events=? WHERE id=?",
            (json.dumps(events), run["id"]),
        )
        return status


def _grade_student(class_id, student_id):
    row = (
        get_db()
        .execute(
            "SELECT id,username FROM users WHERE id=? AND class_id=? AND role='student'",
            (student_id, class_id),
        )
        .fetchone()
    )
    if row is None:
        raise not_found()
    return row


def grade_students(class_id):
    return [
        dict(row)
        for row in get_db().execute(
            "SELECT u.id,u.username,p.student_number,p.name FROM users u "
            "LEFT JOIN student_grade_profiles p ON p.class_id=u.class_id AND p.student_id=u.id "
            "WHERE u.class_id=? AND u.role='student' ORDER BY u.username,u.id",
            (class_id,),
        )
    ]


def bind_grade_student(session_id, student_id, number, name):
    with _write_transaction() as connection:
        actor = _lesson_actor(session_id, teacher=True)
        student = _grade_student(actor["class_id"], student_id)
        try:
            connection.execute(
                "INSERT INTO student_grade_profiles(class_id,student_id,student_number,name) "
                "VALUES(?,?,?,?)",
                (actor["class_id"], student_id, number, name),
            )
        except sqlite3.IntegrityError as error:
            raise _conflict("该学生账号或学号已绑定") from error
        return {**dict(student), "student_number": number, "name": name}


def import_grades(session_id, event_id, title, year, semester, rows):
    from .grade_import import SUBJECTS, RowErrors

    with _write_transaction() as connection:
        actor = _lesson_actor(session_id, teacher=True)
        class_id = actor["class_id"]
        roster = {
            row["student_number"]: row
            for row in connection.execute(
                "SELECT student_number,student_id,name FROM student_grade_profiles "
                "WHERE class_id=?",
                (class_id,),
            )
        }
        errors = RowErrors()
        for line, number, name, _, _ in rows:
            if number not in roster:
                errors.add(line, "学号", "学号未绑定到本班学生")
            elif roster[number]["name"] != name:
                errors.add(line, "姓名", "姓名与学号绑定不一致")
        if errors.count:
            raise errors
        try:
            exam = connection.execute(
                "INSERT INTO grade_exams(class_id,title,year,semester,created_by,created_at) "
                "VALUES(?,?,?,?,?,?)",
                (class_id, title, year, semester, actor["id"], utc_now()),
            )
        except sqlite3.IntegrityError as error:
            raise _conflict("该学期已导入同名考试") from error
        connection.executemany(
            "INSERT INTO grade_results(class_id,exam_id,student_id,subject,score,maximum) "
            "VALUES(?,?,?,?,?,?)",
            (
                (
                    class_id,
                    exam.lastrowid,
                    roster[number]["student_id"],
                    subject,
                    score,
                    SUBJECTS[subject] * 100,
                )
                for _, number, _, subject, score in rows
            ),
        )
        record_operation(
            event_id,
            actor,
            f"grades.import rows={len(rows)}",
            f"grade-exam:{exam.lastrowid}",
            201,
            commit=False,
        )
        return {
            "id": exam.lastrowid,
            "title": title,
            "year": year,
            "semester": semester,
            "count": len(rows),
        }


def grade_scope(actor, student_id):
    if actor["role"] != "teacher":
        if student_id is not None:
            raise ApiError(code=1204, status=403, message="无权执行此操作")
        return actor["id"]
    if student_id is not None:
        _grade_student(actor["class_id"], student_id)
    return student_id


def grade_terms(class_id, student_id):
    return [
        dict(row)
        for row in get_db().execute(
            "SELECT DISTINCT e.year,e.semester FROM grade_exams e "
            "JOIN grade_results r ON r.exam_id=e.id AND r.class_id=e.class_id "
            "WHERE e.class_id=? AND (? IS NULL OR r.student_id=?) "
            "ORDER BY e.year DESC,e.semester DESC",
            (class_id, student_id, student_id),
        )
    ]


def grade_history(class_id, student_id, year, semester, subject, limit, offset):
    return [
        dict(row)
        for row in get_db().execute(
            "SELECT e.id AS exam_id,e.title,e.year,e.semester,e.created_at,r.subject,"
            "r.score/100.0 AS score,r.maximum/100.0 AS maximum,p.student_number,p.name "
            "FROM grade_results r JOIN grade_exams e ON r.exam_id=e.id AND r.class_id=e.class_id "
            "JOIN student_grade_profiles p ON p.class_id=r.class_id AND p.student_id=r.student_id "
            "WHERE r.class_id=? AND r.student_id=? "
            "AND (? IS NULL OR (e.year=? AND e.semester=?)) AND (? IS NULL OR r.subject=?) "
            "ORDER BY e.year DESC,e.semester DESC,e.id DESC,r.subject LIMIT ? OFFSET ?",
            (class_id, student_id, year, year, semester, subject, subject, limit, offset),
        )
    ]


def grade_analysis(class_id, student_id, year, semester, subject):
    return [
        dict(row)
        for row in get_db().execute(
            "SELECT e.id AS exam_id,e.title,e.year,e.semester,e.created_at,r.subject,"
            "ROUND(AVG(r.score)/100.0,2) AS score,r.maximum/100.0 AS maximum,"
            "ROUND(AVG(r.score*100.0/r.maximum),2) AS percent,COUNT(r.score) AS count "
            "FROM grade_exams e LEFT JOIN grade_results r "
            "ON r.exam_id=e.id AND r.class_id=e.class_id "
            "AND (? IS NULL OR r.student_id=?) AND (? IS NULL OR r.subject=?) "
            "WHERE e.class_id=? AND e.year=? AND e.semester=? "
            "AND (? IS NULL OR EXISTS (SELECT 1 FROM grade_results owned "
            "WHERE owned.class_id=e.class_id AND owned.exam_id=e.id AND owned.student_id=?)) "
            "GROUP BY e.id,r.subject,r.maximum ORDER BY e.created_at,e.id,r.subject",
            (
                student_id,
                student_id,
                subject,
                subject,
                class_id,
                year,
                semester,
                student_id,
                student_id,
            ),
        )
    ]
