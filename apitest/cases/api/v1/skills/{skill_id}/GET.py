def test_lookup_matches_database_and_hides_other_class(app):
    from apitest.guided_assistant_support import PREFIX, identity
    from campusclaw import db

    teacher, token = identity(app, "teacher-a")
    outside, other = identity(app, "teacher-b")
    with app.app_context():
        expected = db.list_skills("class-a", True)[0]
    path = f"/skills/{expected['id']}"
    assert teacher.get(PREFIX + path, headers=token).get_json()["data"] == expected
    rejected = outside.get(PREFIX + path, headers=other)
    unknown = outside.get(PREFIX + "/skills/999999", headers=other)
    assert rejected.status_code == 404 and rejected.data == unknown.data


if __name__ == "__main__":
    import sys
    from pathlib import Path

    sys.path.insert(
        0,
        str(next(p for p in Path(__file__).resolve().parents if (p / "pyproject.toml").is_file())),
    )
    from apitest.guided_assistant_support import run_file

    run_file(__file__)
