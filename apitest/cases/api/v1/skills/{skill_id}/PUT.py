def test_skill_update_keeps_immutable_version(app):
    from apitest.guided_assistant_support import identity, write
    from campusclaw import db

    teacher, token = identity(app, "teacher-a")
    with app.app_context():
        expected = db.list_skills("class-a", True)[0]
    body = {"name": expected["name"], "instructions": "先问原因", "expected_version": 1}
    path = f"/skills/{expected['id']}"
    result = write(teacher, token, path, body, "PUT")
    assert result.status_code == 200 and result.get_json()["data"]["version"] == 2
    assert write(teacher, token, path, body, "PUT").status_code == 409
    with app.app_context():
        assert db.get_skill("class-a", expected["id"]) == result.get_json()["data"]
        old = (
            db.get_db()
            .execute("SELECT count(*) FROM skill_versions WHERE skill_id=?", (expected["id"],))
            .fetchone()[0]
        )
        assert old == 2


if __name__ == "__main__":
    import sys
    from pathlib import Path

    sys.path.insert(
        0,
        str(next(p for p in Path(__file__).resolve().parents if (p / "pyproject.toml").is_file())),
    )
    from apitest.guided_assistant_support import run_file

    run_file(__file__)
