import json
from concurrent.futures import ThreadPoolExecutor

from apitest.guided_assistant_support import PREFIX, identity, setup, write
from campusclaw import db


def test_rename_owned_conversation_validation_and_idempotency(app):
    student, headers, cid = setup(app, evidence=False)
    path = f"/conversations/{cid}"
    body = {"title": "数学复习", "expected_title": "解题会话"}
    assert app.test_client().patch(PREFIX + path, json=body).status_code == 401
    assert student.patch(PREFIX + path, headers=headers, json=body).status_code == 403
    first = write(student, headers, path, body, "PATCH")
    assert first.status_code == 200
    saved = first.get_json()["data"]
    assert saved["title"] == "数学复习"
    assert write(student, headers, path, body, "PATCH").get_json()["data"] == saved
    assert student.get(PREFIX + path, headers=headers).get_json()["data"]["title"] == "数学复习"
    for title in ("", "  ", "x" * 81, "a\nb", None, 3):
        invalid = {"title": title, "expected_title": "数学复习"}
        assert write(student, headers, path, invalid, "PATCH").status_code == 400
    maximum = {"title": "x" * 80, "expected_title": "数学复习"}
    assert write(student, headers, path, maximum, "PATCH").status_code == 200
    assert write(student, headers, path, body, "PATCH").status_code == 409
    for username in ("student-b", "teacher-a"):
        other, token = identity(app, username)
        foreign = write(other, token, path, body, "PATCH")
        missing = write(other, token, "/conversations/999999", body, "PATCH")
        assert foreign.status_code == 404 and foreign.data == missing.data
    assert write(student, headers, path, {}, "DELETE").status_code == 200
    assert write(student, headers, path, body, "PATCH").status_code == 404
    with app.app_context():
        logs = (
            db.get_db()
            .execute(
                "SELECT payload FROM operation_logs WHERE payload LIKE '%conversations.rename%'"
            )
            .fetchall()
        )
        assert logs
        for log in logs:
            payload = json.loads(log["payload"])
            if payload["result"] == 200:
                assert payload["object"] == f"conversation:{cid}"
            assert "数学复习" not in log["payload"]


def test_concurrent_rename_and_atomic_audit(app, monkeypatch):
    student, headers, cid = setup(app, evidence=False)
    path = f"/conversations/{cid}"

    def rename(title):
        client, token = identity(app, "student-a")
        return write(client, token, path, {"title": title, "expected_title": "解题会话"}, "PATCH")

    with ThreadPoolExecutor(max_workers=2) as pool:
        responses = list(pool.map(rename, ("复习一", "复习二")))
    assert sorted(response.status_code for response in responses) == [200, 409]
    previous = student.get(PREFIX + path, headers=headers).get_json()["data"]["title"]
    original = db.record_operation

    def fail_audit(*args, **kwargs):
        if args[2] == "conversations.rename":
            raise RuntimeError("simulated audit unavailable")
        return original(*args, **kwargs)

    monkeypatch.setattr(db, "record_operation", fail_audit)
    failed = write(student, headers, path, {"title": "未落库", "expected_title": previous}, "PATCH")
    assert failed.status_code == 503
    assert student.get(PREFIX + path, headers=headers).get_json()["data"]["title"] == previous
