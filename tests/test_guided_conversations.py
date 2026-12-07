import json
import queue
import time
from uuid import uuid4

import jwt
import pytest

from apitest.guided_assistant_support import PREFIX, csrf, frames, identity, send, setup, write
from campusclaw import create_app, db, streaming
from campusclaw.http import ApiError


class Stub:
    def __init__(self, *units, usage=None):
        self.units = iter(units)
        self.usage = usage
        self.closed = False

    def next(self, _timeout):
        return next(self.units, None)

    def close(self):
        self.closed = True


def hint(text="先整理题目中给出的量。"):
    return {"kind": "hint", "text": text, "references": [1]}


def history(client, headers, conversation):
    return client.get(f"{PREFIX}/conversations/{conversation}", headers=headers).get_json()["data"][
        "messages"
    ]


def fixture_model(app, monkeypatch, source):
    app.config["GLM_API_KEY"] = "model-fixture-only"
    monkeypatch.setattr(streaming, "open_source", source)
    app.config["ASSISTANT_MODE_DECIDER"] = lambda *_args: "guided"


def test_prompt_snapshot_and_skill_use(app, monkeypatch):
    student, headers, cid = setup(app)
    teacher, token = identity(app, "teacher-a")
    seen = []

    def open_model(question, configs, citations):
        seen.append((question, configs, citations))
        return Stub(hint(), hint("等式两边做同一操作时，会发生什么变化？"))

    fixture_model(app, monkeypatch, open_model)
    first = frames(send(student, headers, cid, "2x+3=7怎么做").data)
    assert first[-1][0] == "done" and first[1][1]["items"][0]["title"] == "一元方程方法"
    body = "每轮先问学生已尝试的方法"
    assert (
        write(teacher, token, "/prompt", {"body": body, "expected_version": 1}, "PUT").status_code
        == 200
    )
    skill = teacher.get(PREFIX + "/skills", headers=token).get_json()["data"]["items"][0]
    payload = {"name": skill["name"], "instructions": "先圈出已知条件", "expected_version": 1}
    assert write(teacher, token, f"/skills/{skill['id']}", payload, "PUT").status_code == 200
    for question in ("方程下一步怎么做？", "然后呢？"):
        result = frames(send(student, headers, cid, question).data)
        assert result[0][1]["prompt_version"] == 2
        assert result[0][1]["skill_version"] == 2
        assert result[1][1]["items"][0]["title"] == "一元方程方法"
        assert [event for event, _ in result].count("delta") == 2
    assert seen[-1][1]["prompt"]["body"] == body
    assert seen[-1][1]["skill"]["instructions"] == "先圈出已知条件"
    assert seen[-1][1]["history"][-2]["content"] == "方程下一步怎么做？"
    assert history(student, headers, cid)[1]["prompt_version"] == 1
    with create_app(dict(app.config)).app_context():
        assert db.read_prompt("class-a") == {"body": body, "version": 2}


def test_configuration_denials(app):
    student, token = identity(app, "student-a")
    teacher, teacher_token = identity(app, "teacher-a")
    skill = teacher.get(PREFIX + "/skills", headers=teacher_token).get_json()["data"]["items"][0]
    routes = [("PUT", "/prompt"), ("POST", "/skills"), ("PUT", f"/skills/{skill['id']}")]
    for method, path in routes:
        assert app.test_client().open(PREFIX + path, method=method, json={}).status_code == 401
        assert student.open(PREFIX + path, method=method, headers=token, json={}).status_code == 403
    with app.app_context():
        jti = jwt.decode(
            token["Authorization"][7:], app.config["JWT_SECRET"], algorithms=["HS256"]
        )["jti"]
        with pytest.raises(ApiError, match="无权") as error:
            db.save_prompt(jti, "不可保存", 1)
        assert error.value.status == 403
        assert db.read_prompt("class-a")["version"] == 1
        assert db.get_skill("class-a", skill["id"]) == skill
        assert (
            sum(
                log["result"] == 403
                for log in db.query_operations("class-a", None, "0000", "9999", 100, 0)
            )
            >= 3
        )


def test_skill_scope_and_disable(app):
    student, token, default_cid = setup(app)
    teacher, teacher_token = identity(app, "teacher-a")
    outsider, outside_token = identity(app, "teacher-b")
    config = {"name": "方程引导", "instructions": "先识别未知量"}
    created = write(teacher, teacher_token, "/skills", config)
    assert created.status_code == 201
    skill = created.get_json()["data"]
    cid = write(student, token, "/conversations", {"skill_id": skill["id"]}).get_json()["data"][
        "id"
    ]
    assert frames(send(student, token, cid).data)[0][1]["skill_id"] == skill["id"]
    path = f"/skills/{skill['id']}"
    denied = outsider.get(PREFIX + path, headers=outside_token)
    missing = outsider.get(PREFIX + "/skills/999999", headers=outside_token)
    assert denied.status_code == missing.status_code == 404 and denied.data == missing.data
    denied = write(outsider, outside_token, path, {**config, "expected_version": 1}, "PUT")
    assert denied.status_code == 404 and denied.data == missing.data
    for skill_id in [skill["id"], 999999]:
        rejected = write(outsider, outside_token, "/conversations", {"skill_id": skill_id})
        assert rejected.status_code == 404 and rejected.data == missing.data
    assert (
        write(teacher, teacher_token, "/skills", {**config, "tools": ["other"]}).status_code == 400
    )
    disabled = write(
        teacher, teacher_token, path, {**config, "enabled": False, "expected_version": 1}, "PUT"
    )
    assert disabled.get_json()["data"]["version"] == 2
    assert send(student, token, cid).status_code == 409
    assert len(history(student, token, cid)) == 2
    default = student.get(PREFIX + "/skills", headers=token).get_json()["data"]["items"]
    assert len(default) == 1 and "instructions" not in default[0]
    default_id = default[0]["id"]
    denied = write(
        teacher,
        teacher_token,
        f"/skills/{default_id}",
        {**config, "name": "解题引导", "expected_version": 1, "enabled": False},
        "PUT",
    )
    assert denied.status_code == 409
    assert send(student, token, default_cid).status_code == 200


def test_conversation_scope_persistence_and_replay(app):
    student, token, cid = setup(app)
    turn = str(uuid4())
    original = frames(send(student, token, cid, message_id=turn).data)
    assert original[0][1]["degraded"] is True
    later = frames(send(student, token, cid, "下一步呢？").data)
    assert later[1][1]["items"]
    repeat = frames(send(student, token, cid, message_id=turn).data)
    assert repeat[0][1]["replayed"] is True
    assert repeat[-1] == original[-1]
    assert send(student, token, cid, "方程另一题", turn).status_code == 409
    messages = history(student, token, cid)
    assert len(messages) == 4
    assert "".join(d["text"] for e, d in original if e == "delta") == messages[1]["content"]
    for username in ["student-b", "teacher-a"]:
        outsider, token2 = identity(app, username)
        assert (
            outsider.get(PREFIX + "/conversations", headers=token2).get_json()["data"]["items"]
            == []
        )
        allowed = outsider.get(f"{PREFIX}/conversations/{cid}", headers=token2)
        unknown = outsider.get(f"{PREFIX}/conversations/999999", headers=token2)
        assert allowed.status_code == unknown.status_code == 404 and allowed.data == unknown.data
        rejected = send(outsider, token2, cid)
        assert rejected.status_code == 404 and rejected.data == unknown.data
    new_app = create_app(dict(app.config))
    student, token = identity(new_app, "student-a")
    assert history(student, token, cid) == messages


def test_auth_parameters_and_no_evidence(app, monkeypatch):
    student, token, cid = setup(app, evidence=False)

    def open_model(question, _setup, citations):
        assert question == "什么是质数？"
        assert citations == []
        return Stub({"kind": "hint", "text": "你好，你想从哪道题开始？", "references": []})

    fixture_model(app, monkeypatch, open_model)
    path = f"{PREFIX}/conversations/{cid}/messages"
    assert app.test_client().post(path, json={}).status_code == 401
    assert student.post(path, headers=token, json={}).status_code == 403
    reused = csrf(student, token)
    assert student.post(path, headers=reused, json={}).status_code == 400
    assert student.post(path, headers=reused, json={}).status_code == 403
    assert send(student, token, cid, "方" * 501).status_code == 400
    assert send(student, token, cid, "  ").status_code == 400
    assert send(student, token, cid, message_id="invalid").status_code == 400
    assert history(student, token, cid) == []
    out = frames(send(student, token, cid, "什么是质数？").data)
    assert out[1] == ("citations", {"items": []})
    assert out[2][1]["text"] == "你好，你想从哪道题开始？"
    assert out[0][1]["degraded"] is False
    assert out[-1][0] == "done"

    app.config["GLM_API_KEY"] = ""
    fallback = frames(send(student, token, cid, "移项怎么理解？").data)
    assert fallback[0][1]["degraded"] is True
    assert fallback[1] == ("citations", {"items": []})
    assert fallback[-1][0] == "done"
    assert write(student, token, "/auth/logout", {}).status_code == 200
    assert student.post(path, headers=token, json={}).status_code == 401


@pytest.mark.parametrize("question", ["你好！", "你是谁", "你能做什么", "1+1等于几"])
def test_basic_chat_uses_model_with_teacher_configuration(app, monkeypatch, question):
    student, token, cid = setup(app, evidence=False)
    teacher, teacher_token = identity(app, "teacher-a")
    body = "请用简短自然的语言，根据问题直接解释。"
    assert (
        write(
            teacher, teacher_token, "/prompt", {"body": body, "expected_version": 1}, "PUT"
        ).status_code
        == 200
    )

    def open_model(text, config, citations):
        assert text == question and citations == []
        messages = streaming.model_payload(text, config, citations)["messages"]
        assert body in messages[0]["content"]
        assert body not in messages[-1]["content"]
        return Stub({"kind": "hint", "text": "这是一条模型回复。", "references": []})

    fixture_model(app, monkeypatch, open_model)
    result = frames(send(student, token, cid, question).data)
    assert result[1] == ("citations", {"items": []})
    assert result[2][1]["text"] == "这是一条模型回复。"
    assert result[-1][0] == "done"


@pytest.mark.parametrize("fault", ["preflight", "upstream", "storage"])
def test_conversation_failure(app, monkeypatch, fault):
    student, token, cid = setup(app)

    def source(*args):
        if fault == "preflight":
            raise streaming.model_error()
        return Stub(hint(), streaming.model_error()) if fault == "upstream" else Stub(hint())

    fixture_model(app, monkeypatch, source)
    original = db.finish_conversation

    def finish(run_id, status, code, content, usage):
        if status == "completed":
            raise OSError("test database fault")
        return original(run_id, status, code, content, usage)

    if fault == "storage":
        monkeypatch.setattr(db, "finish_conversation", finish)
    result = send(student, token, cid)
    if fault == "preflight":
        assert result.status_code == 503 and result.is_json
    else:
        events = [kind for kind, _ in frames(result.data)]
        assert result.status_code == 200 and events[-1] == "error" and "done" not in events
    assert history(student, token, cid)[-1]["status"] == "failed"
    with app.app_context():
        events = db.query_operations("class-a", None, "0000", "9999", 100, 0)
        audit = [row for row in events if row["operation"] == "conversations.send"]
        assert len(audit) == 1 and audit[0]["result"] == 503 and audit[0]["skill_id"]


def test_active_run_cancellation_and_expiry(app, monkeypatch):
    student, token, cid = setup(app)
    instance = Stub(hint())
    fixture_model(app, monkeypatch, lambda *args: instance)
    first = send(student, token, cid, buffered=False)
    assert next(iter(first.response)).startswith(b"id: 1")
    other, token2 = identity(app, "student-a")
    assert send(other, token2, cid).status_code == 409
    with app.app_context():
        events = db.query_operations("class-a", None, "0000", "9999", 100, 0)
        assert sorted(
            row["result"] for row in events if row["operation"] == "conversations.send"
        ) == [0, 409]
    first.close()
    assert instance.closed and history(other, token2, cid)[-1]["status"] == "interrupted"

    older = send(student, token, cid, buffered=False)
    with app.app_context(), db.get_db() as connection:
        connection.execute("UPDATE conversation_runs SET lease_until=0 WHERE status='streaming'")
    assert history(other, token2, cid)[-1]["status"] == "interrupted"
    older.close()
    with app.app_context():
        audit = [
            r
            for r in db.query_operations("class-a", None, "0000", "9999", 100, 0)
            if r["operation"] == "conversations.send"
        ]
        assert sorted(r["result"] for r in audit) == [409, 499, 499]


def test_model_events_and_no_unverified_text(app, monkeypatch):
    student, token, cid = setup(app)
    units = [hint(), {"kind": "final_answer", "text": "不可见", "references": [1]}]
    fixture_model(app, monkeypatch, lambda *args: Stub(*units, usage={"total_tokens": 12}))
    result = frames(send(student, token, cid).data)
    assert result[-1][0] == "error" and result[-1][1]["code"] == 1701
    assert "不可见" not in json.dumps(result, ensure_ascii=False)
    assert history(student, token, cid)[-1]["status"] == "failed"


def test_token_revoked_during_generation(app, monkeypatch):
    student, token, cid = setup(app)
    jti = jwt.decode(token["Authorization"][7:], app.config["JWT_SECRET"], algorithms=["HS256"])[
        "jti"
    ]
    clock = time.monotonic

    class RevokingStub(Stub):
        def next(self, timeout):
            with app.app_context():
                db.revoke_session(jti)
            monkeypatch.setattr(time, "monotonic", lambda: clock() + 5.1)
            raise queue.Empty

    fixture_model(app, monkeypatch, lambda *args: RevokingStub())
    events = frames(send(student, token, cid).data)
    assert events[-1][0] == "error" and events[-1][1]["http_status"] == 401
    new, new_token = identity(app, "student-a")
    assert history(new, new_token, cid)[-1]["status"] == "interrupted"
