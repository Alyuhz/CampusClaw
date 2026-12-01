def test_teacher_prompt_read_has_same_version_as_database(app):
    from apitest.guided_assistant_support import PREFIX, identity
    from campusclaw import db

    teacher, token = identity(app, "teacher-a")
    student, student_token = identity(app, "student-a")
    read = teacher.get(PREFIX + "/prompt", headers=token)
    with app.app_context():
        assert read.get_json()["data"] == db.read_prompt("class-a")
    assert student.get(PREFIX + "/prompt", headers=student_token).status_code == 403


if __name__ == "__main__":
    import sys
    from pathlib import Path

    sys.path.insert(
        0,
        str(next(p for p in Path(__file__).resolve().parents if (p / "pyproject.toml").is_file())),
    )
    from apitest.guided_assistant_support import run_file

    run_file(__file__)
