def test_created_conversation_owner_in_database(app):
    from apitest.guided_assistant_support import identity, write
    from campusclaw import db

    student, token = identity(app, "student-a")
    with app.app_context():
        skill = db.list_skills("class-a", False)[0]["id"]
        other = db.list_skills("class-b", False)[0]["id"]
    result = write(student, token, "/conversations", {"skill_id": skill, "title": "课堂会话"})
    assert result.status_code == 201
    cid = result.get_json()["data"]["id"]
    assert write(student, token, "/conversations", {"skill_id": other}).status_code == 404
    with app.app_context():
        row = db.get_db().execute("SELECT * FROM conversations WHERE id=?", (cid,)).fetchone()
        assert row["class_id"] == "class-a" and row["title"] == "课堂会话"
        assert row["owner_id"] == db.get_user_by_username("student-a")["id"]


if __name__ == "__main__":
    import sys
    from pathlib import Path

    sys.path.insert(
        0,
        str(next(p for p in Path(__file__).resolve().parents if (p / "pyproject.toml").is_file())),
    )
    from apitest.guided_assistant_support import run_file

    run_file(__file__)
