def test_skill_list_is_scoped_and_redacted(app):
    from apitest.guided_assistant_support import PREFIX, identity
    from campusclaw import db

    student, token = identity(app, "student-a")
    result = student.get(PREFIX + "/skills", headers=token)
    with app.app_context():
        assert result.get_json()["data"]["items"] == db.list_skills("class-a", False)
    assert "instructions" not in result.get_json()["data"]["items"][0]
    assert app.test_client().get(PREFIX + "/skills").status_code == 401


if __name__ == "__main__":
    import sys
    from pathlib import Path

    sys.path.insert(
        0,
        str(next(p for p in Path(__file__).resolve().parents if (p / "pyproject.toml").is_file())),
    )
    from apitest.guided_assistant_support import run_file

    run_file(__file__)
