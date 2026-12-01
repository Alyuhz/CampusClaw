def test_sse_presents_scoped_references_and_saved_message(app):
    from apitest.guided_assistant_support import frames, send, setup
    from campusclaw import db

    student, token, cid = setup(app)
    response = send(student, token, cid)
    ev = frames(response.data)
    assert [event for event, _ in ev] == ["meta", "citations", "delta", "delta", "done"]
    message_id = ev[-1][1]["message_id"]
    with app.app_context():
        row = (
            db.get_db()
            .execute("SELECT content,status FROM conversation_messages WHERE id=?", (message_id,))
            .fetchone()
        )
        material_id = ev[1][1]["items"][0]["material_id"]
        assert db.get_material_for_class(material_id, "class-a") is not None
        assert db.get_material_for_class(material_id, "class-b") is None
        assert row["content"] == "".join(data["text"] for event, data in ev if event == "delta")
        assert row["status"] == "completed"


if __name__ == "__main__":
    import sys
    from pathlib import Path

    sys.path.insert(
        0,
        str(next(p for p in Path(__file__).resolve().parents if (p / "pyproject.toml").is_file())),
    )
    from apitest.guided_assistant_support import run_file

    run_file(__file__)
