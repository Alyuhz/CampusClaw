def test_detail_matches_assistant_database_history(app):
    from apitest.guided_assistant_support import PREFIX, identity, send, setup
    from campusclaw import db

    student, token, cid = setup(app)
    assert send(student, token, cid).status_code == 200
    detail = student.get(f"{PREFIX}/conversations/{cid}", headers=token).get_json()["data"]
    with app.app_context():
        row = (
            db.get_db()
            .execute("SELECT content,status FROM conversation_messages WHERE role='assistant'")
            .fetchone()
        )
        assert (detail["messages"][-1]["content"], detail["messages"][-1]["status"]) == tuple(row)
    other, headers = identity(app, "student-b")
    assert other.get(f"{PREFIX}/conversations/{cid}", headers=headers).status_code == 404


if __name__ == "__main__":
    import sys
    from pathlib import Path

    sys.path.insert(
        0,
        str(next(p for p in Path(__file__).resolve().parents if (p / "pyproject.toml").is_file())),
    )
    from apitest.guided_assistant_support import run_file

    run_file(__file__)
