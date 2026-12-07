"""Explain captured production SELECT statements, not separately invented SQL."""

import json
import re
from pathlib import Path

import jwt

from apitest.cases.test_account_grade_import import upload
from apitest.guided_assistant_support import identity
from campusclaw import db
from tests.test_api import upload_material


def test_hot_query_plans_use_indexes(app):
    teacher, token = identity(app, "teacher-a")
    assert upload(teacher, token).status_code == 201
    assert upload_material(teacher, token, "查询计划", "数据库事务与并发").status_code == 201
    _, student = identity(app, "student-a")
    encoded = student["Authorization"].removeprefix("Bearer ")
    session = jwt.decode(encoded, app.config["JWT_SECRET"], algorithms=["HS256"])["jti"]
    report = {}
    with app.app_context():
        connection = db.get_db()
        actor = db.get_user_by_username("student-a")
        cases = {
            "conversation_list": lambda: db.list_conversations(session, 20, 0),
            "grade_history": lambda: db.grade_history("class-a", actor["id"], 2026, 2, None, 20, 0),
            "search_fts": lambda: db.search_chunks_by_fts("class-a", '"数据库"', 5),
            "search_like": lambda: db.search_chunks_by_like("class-a", ["数据库"], 5),
        }
        for name, action in cases.items():
            statements = []
            connection.set_trace_callback(statements.append)
            try:
                action()
            finally:
                connection.set_trace_callback(None)
            plans = []
            for sql in statements:
                # FTS5 shadow/config tables belong to SQLite internals, not business reads.
                if "chunks_fts_" in sql or not sql.lstrip().upper().startswith("SELECT"):
                    continue
                details = [row[3] for row in connection.execute("EXPLAIN QUERY PLAN " + sql)]
                plans.extend(details)
                for detail in details:
                    if re.match(r"SCAN\s", detail):
                        assert "VIRTUAL TABLE INDEX" in detail or "USING" in detail, detail
            assert plans and any("INDEX" in detail or "PRIMARY KEY" in detail for detail in plans)
            report[name] = plans
    target = Path(__file__).resolve().parents[1] / "reports/quality/sql-plans.json"
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(report, ensure_ascii=False, indent=2))
