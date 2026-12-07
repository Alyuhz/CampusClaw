import copy
import json
from uuid import uuid4

import pytest

from apitest.cases.test_grades import HEADER, bind, student_id, upload
from apitest.guided_assistant_support import PREFIX, frames, identity, send, write
from campusclaw import db, learning_model, streaming
from campusclaw.http import ApiError
from campusclaw.learning_evidence import evidence
from tests.test_guided_conversations import Stub

ROOT = "/learning"
NOTE = {
    "subject": "数学",
    "question": "解方程 3x+6=15",
    "own_answer": "两边只减去了 3",
    "cause": "移项时常数看错了",
    "tags": ["等式性质"],
}


def read(client, headers, path):
    return client.get(PREFIX + ROOT + path, headers=headers)


def post(client, headers, path, body):
    return write(client, headers, ROOT + path, body)


def plan(snapshot):
    course = snapshot["courses"][0]
    notes = snapshot["notes"]
    topics = [{"note_id": notes[0]["id"], "tag": notes[0]["tags"][0]}] if notes else []
    return {
        "days": [
            {
                "day": day,
                "items": [
                    {
                        "subject": course["subject"],
                        "activity": "recall",
                        "minutes": 20,
                        "exam_refs": [course["points"][-1]["id"]],
                        "topics": topics,
                    }
                ],
            }
            for day in range(1, 8)
        ]
    }


def prepare(app):
    teacher, token = identity(app, "teacher-a")
    sid = student_id(teacher, token)
    assert bind(teacher, token, sid).status_code == 201
    for title, math, english in (("第一次", 110, 130), ("第二次", 120, 120), ("第三次", 125, 110)):
        raw = (HEADER + f"00123,测试同学,数学,{math}\n00123,测试同学,英语,{english}\n").encode()
        assert upload(teacher, token, raw, title=title).status_code == 201
    return identity(app, "student-a")


def advice_body(**extra):
    return {"year": 2026, "semester": 2, "request_id": str(uuid4()), **extra}


def model(kind, snapshot):
    if kind == "advice":
        return plan(snapshot)
    if kind == "practice":
        return {
            "subject": snapshot["subject"],
            "question": "一袋有若干枚棋子，添入六枚后共有十六枚，原有几枚？请列出等式。",
            "answer": "设原有 x 枚，则 x+6=16，所以 x=10。",
            "rubric": "建立等式，再在两边同时减去相同的数。",
        }
    return {
        "outcome": "needs_review",
        "feedback": "请检查等式两边是否做了同一操作。",
        "next_step": "先写下表示总量的等式。",
    }


def test_learning_advice_evidence_plan_and_private_access(app):
    student, headers = prepare(app)
    calls = []

    def provider(kind, snapshot):
        calls.append((kind, snapshot))
        return model(kind, snapshot)

    app.config["LEARNING_MODEL"] = provider
    body = advice_body()
    result = post(student, headers, "/advice", body)
    assert result.status_code == 201
    advice = result.get_json()["data"]
    assert advice["status"] == "completed"
    courses = {row["subject"]: row for row in advice["evidence"]["courses"]}
    assert courses["数学"]["change"] == 5
    assert courses["英语"]["declining"]
    assert advice["evidence"]["priorities"][0] == "英语"
    assert len(advice["content"]["days"]) == 7
    assert "student_number" not in json.dumps(calls) and "测试同学" not in json.dumps(calls)
    replay = post(student, headers, "/advice", body)
    assert replay.status_code == 200 and replay.get_json()["data"]["id"] == advice["id"]
    assert len(calls) == 1
    altered = post(student, headers, "/advice", {**body, "subject": "数学"})
    assert altered.status_code == 409
    other, other_headers = identity(app, "student-b")
    path = f"/advice/{advice['id']}"
    denied = read(other, other_headers, path)
    absent = read(other, other_headers, "/advice/999")
    assert denied.status_code == absent.status_code == 404 and denied.data == absent.data
    teacher, teacher_headers = identity(app, "teacher-a")
    assert read(teacher, teacher_headers, path).status_code == 403
    assert post(other, other_headers, "/advice", advice_body()).status_code == 400
    assert len(calls) == 1


def test_notes_practice_feedback_solution_and_delete_invalidation(app):
    student, headers = prepare(app)
    app.config["LEARNING_MODEL"] = model
    note = post(student, headers, "/notes", NOTE).get_json()["data"]
    note_path = f"/notes/{note['id']}"
    updated = write(
        student,
        headers,
        ROOT + note_path,
        {
            **NOTE,
            "expected_version": 1,
            "status": "mastered",
        },
        "PUT",
    )
    assert updated.status_code == 200
    assert (
        write(
            student, headers, ROOT + note_path, {**NOTE, "expected_version": 1}, "PUT"
        ).status_code
        == 409
    )
    assert len(read(student, headers, "/notes?status=mastered").get_json()["data"]["items"]) == 1
    other, token = identity(app, "student-b")
    assert read(other, token, note_path).data == read(other, token, "/notes/999").data
    generated = post(student, headers, note_path + "/practices", {"request_id": str(uuid4())})
    assert generated.status_code == 201
    practice = generated.get_json()["data"]
    assert practice["question"] != NOTE["question"]
    assert "answer" not in practice and "rubric" not in practice and "snapshot" not in practice
    detail = read(student, headers, f"/practices/{practice['id']}").get_json()["data"]
    assert detail == practice
    feedback = post(
        student,
        headers,
        f"/practices/{practice['id']}/feedback",
        {
            "request_id": str(uuid4()),
            "answer": "x+6=16",
        },
    )
    assert feedback.status_code == 201
    assert feedback.get_json()["data"]["content"]["outcome"] == "needs_review"
    assert read(student, headers, note_path).get_json()["data"]["status"] == "mastered"
    solution = post(student, headers, f"/practices/{practice['id']}/solution", {}).get_json()[
        "data"
    ]
    assert "x=10" in solution["answer"]
    advice = post(student, headers, "/advice", advice_body(subject="数学")).get_json()["data"]
    assert advice["content"]["days"][0]["items"][0]["topics"] == [
        {"note_id": note["id"], "tag": "等式性质"}
    ]
    conversation = post(student, headers, f"/advice/{advice['id']}/conversation", {}).get_json()[
        "data"
    ]["conversation_id"]
    removed = write(student, headers, ROOT + note_path, {"expected_version": 2}, "DELETE")
    assert removed.status_code == 200
    assert read(student, headers, note_path).status_code == 404
    assert read(student, headers, f"/practices/{practice['id']}").status_code == 404
    assert (
        read(student, headers, f"/advice/{advice['id']}").get_json()["data"]["status"]
        == "invalidated"
    )
    with app.app_context():
        actor = db.get_user_by_username("student-a")
        assert db.conversation_advice(actor, conversation) is None


def test_advice_continue_chat_snapshot_stale_and_recreate(app, monkeypatch):
    student, headers = prepare(app)
    app.config["LEARNING_MODEL"] = model
    advice = post(student, headers, "/advice", advice_body()).get_json()["data"]
    path = f"/advice/{advice['id']}/conversation"
    cid = post(student, headers, path, {}).get_json()["data"]["conversation_id"]
    assert post(student, headers, path, {}).get_json()["data"]["conversation_id"] == cid
    app.config.update(GLM_API_KEY="model-fixture", ASSISTANT_MODE_DECIDER=lambda *_args: "direct")
    seen = []

    def source(question, setup, citations):
        seen.append(setup["learning_context"])
        assert not citations
        return Stub(
            {"kind": "hint", "text": "根据原建议，先复看最近一次数学考试。", "references": []}
        )

    monkeypatch.setattr(streaming, "open_source", source)
    result = frames(send(student, headers, cid, "我的数学该怎么复习？").data)
    assert result[-1][0] == "done" and seen[0]["evidence"] == advice["evidence"]
    teacher, token = identity(app, "teacher-a")
    assert (
        upload(
            teacher, token, (HEADER + "00123,测试同学,数学,140\n").encode(), title="新增"
        ).status_code
        == 201
    )
    old = read(student, headers, f"/advice/{advice['id']}").get_json()["data"]
    assert old["stale"] and old["evidence"] == advice["evidence"]
    assert write(student, headers, f"/conversations/{cid}", None, "DELETE").status_code == 200
    assert post(student, headers, path, {}).get_json()["data"]["conversation_id"] != cid


def test_invalid_model_outputs_and_unconfigured_model(app):
    student, headers = prepare(app)
    app.config["LEARNING_MODEL"] = lambda kind, snapshot: {"days": [{"made_up_score": 999}]}
    result = post(student, headers, "/advice", advice_body())
    assert result.status_code == 503
    history = read(student, headers, "/advice").get_json()["data"]["items"]
    assert history[0]["status"] == "failed"
    row = read(student, headers, f"/advice/{history[0]['id']}").get_json()["data"]
    assert row["content"] is None
    app.config["LEARNING_MODEL"] = lambda kind, snapshot: {
        "subject": snapshot["subject"],
        "question": snapshot["question"],
        "answer": "原样",
        "rubric": "原样",
    }
    note = post(student, headers, "/notes", NOTE).get_json()["data"]
    assert (
        post(
            student, headers, f"/notes/{note['id']}/practices", {"request_id": str(uuid4())}
        ).status_code
        == 503
    )
    del app.config["LEARNING_MODEL"]
    app.config["GLM_API_KEY"] = ""
    assert post(student, headers, "/advice", advice_body()).status_code == 503


def test_plan_rejects_unknown_tags_and_bad_duration():
    snapshot = evidence(
        [
            {
                "subject": "数学",
                "count": 1,
                "exam_id": 1,
                "title": "测试",
                "score": 0,
                "maximum": 150,
                "percent": 0,
            }
        ],
        [],
    )
    good = plan(snapshot)
    assert learning_model.validate("advice", good, snapshot) == good
    for field, bad in (
        ("minutes", 121),
        ("topics", [{"note_id": 999, "tag": "函数"}]),
        ("exam_refs", ["exam-999-数学"]),
    ):
        invalid = copy.deepcopy(good)
        invalid["days"][0]["items"][0][field] = bad
        with pytest.raises(ApiError):
            learning_model.validate("advice", invalid, snapshot)
    assert snapshot["courses"][0]["change"] is None


def test_compact_model_plan_and_rubric_normalization():
    snapshot = evidence(
        [
            {
                "exam_id": 1,
                "title": "合成考试",
                "subject": "数学",
                "score": 110,
                "maximum": 150,
                "percent": 73.33,
                "imported_at": "2026-12-07",
                "count": 1,
            }
        ],
        [],
    )
    compact = {"days": [[day, "数学", "recall", 20, []] for day in range(1, 8)]}
    expanded = learning_model.expand_plan(compact, snapshot)
    assert learning_model.validate_plan(expanded, snapshot) == expanded
    assert expanded["days"][0]["items"][0]["exam_refs"] == [
        snapshot["courses"][0]["points"][-1]["id"]
    ]
    result = learning_model.validate_practice(
        {
            "subject": "数学",
            "question": "解方程4x-8=24",
            "answer": "x=8",
            "rubric": ["两边同时加8", "两边同时除以4"],
        },
        NOTE,
    )
    assert result["rubric"] == "两边同时加8\n两边同时除以4"
