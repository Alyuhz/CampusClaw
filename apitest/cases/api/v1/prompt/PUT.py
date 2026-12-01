def test_prompt_version_validation_and_conflict(app):
    from apitest.guided_assistant_support import identity, write
    from campusclaw import db

    teacher, token = identity(app, "teacher-a")
    updated = {"body": "先问未知量是什么", "expected_version": 1}
    assert write(teacher, token, "/prompt", updated, "PUT").get_json()["data"]["version"] == 2
    assert write(teacher, token, "/prompt", updated, "PUT").status_code == 409
    for invalid in (" ", "字" * 2001):
        assert (
            write(
                teacher, token, "/prompt", {"body": invalid, "expected_version": 2}, "PUT"
            ).status_code
            == 400
        )
    same = write(teacher, token, "/prompt", {**updated, "expected_version": 2}, "PUT")
    assert same.get_json()["data"]["version"] == 2
    with app.app_context():
        assert db.read_prompt("class-a") == same.get_json()["data"]


if __name__ == "__main__":
    import sys
    from pathlib import Path

    sys.path.insert(
        0,
        str(next(p for p in Path(__file__).resolve().parents if (p / "pyproject.toml").is_file())),
    )
    from apitest.guided_assistant_support import run_file

    run_file(__file__)
