def test_search_returns_persisted_class_chunk(app):
    from apitest.guided_assistant_support import PREFIX, identity, setup
    from campusclaw import db

    student, headers, _cid = setup(app)
    results = student.get(PREFIX + "/search?q=已知条件", headers=headers)
    assert results.status_code == 200
    (hit,) = results.get_json()["data"]["items"]
    with app.app_context():
        assert hit["title"] == db.list_materials("class-a")[0]["title"]
        assert hit["start_line"] == db.list_chunks(hit["material_id"], "class-a")[0]["start_line"]
    other, token = identity(app, "student-b")
    assert other.get(PREFIX + "/search?q=已知条件", headers=token).get_json()["data"]["items"] == []
    assert student.get(PREFIX + "/search?q=已知条件&limit=21", headers=headers).status_code == 400


if __name__ == "__main__":
    import sys
    from pathlib import Path

    sys.path.insert(
        0,
        str(next(p for p in Path(__file__).resolve().parents if (p / "pyproject.toml").is_file())),
    )
    from apitest.guided_assistant_support import run_file

    run_file(__file__)
