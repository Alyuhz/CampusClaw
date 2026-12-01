def test_configured_skill_is_persisted_and_names_unique(app):
    from apitest.guided_assistant_support import identity, write
    from campusclaw import db

    teacher, token = identity(app, "teacher-a")
    config = {"name": "等式", "instructions": "引导学生检查等式"}
    created = write(teacher, token, "/skills", config)
    assert created.status_code == 201
    saved = created.get_json()["data"]
    with app.app_context():
        assert db.get_skill("class-a", saved["id"]) == saved
    assert write(teacher, token, "/skills", config).status_code == 409
    student, token2 = identity(app, "student-a")
    assert write(student, token2, "/skills", config).status_code == 403


if __name__ == "__main__":
    import sys
    from pathlib import Path

    sys.path.insert(
        0,
        str(next(p for p in Path(__file__).resolve().parents if (p / "pyproject.toml").is_file())),
    )
    from apitest.guided_assistant_support import run_file

    run_file(__file__)
