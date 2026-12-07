from apitest.guided_assistant_support import frames, identity, send, setup, write
from campusclaw import streaming
from tests.test_guided_conversations import Stub, hint


def test_current_turn_mode_overrides_previous_homework(app, monkeypatch):
    student, token, cid = setup(app)
    teacher, teacher_token = identity(app, "teacher-a")
    seen = []
    style = "请先解释概念，语言简短。"
    assert (
        write(
            teacher, teacher_token, "/prompt", {"body": style, "expected_version": 1}, "PUT"
        ).status_code
        == 200
    )

    def classify(question, history):
        seen.append((question, history))
        return "guided" if not history else "direct"

    def open_source(question, configs, citations):
        assert configs["prompt"]["body"] == style
        if configs["mode"] == "guided":
            assert citations and "方程" in question
            return Stub(hint("先把等式两边都减去相同的常数。"))
        assert not citations
        return Stub({"kind": "hint", "text": "我是 CampusClaw 的课程助手。", "references": []})

    app.config["GLM_API_KEY"] = "model-fixture"
    app.config["ASSISTANT_MODE_DECIDER"] = classify
    monkeypatch.setattr(streaming, "open_source", open_source)
    first = frames(send(student, token, cid, "请给出方程作业的完整答案").data)
    second = frames(send(student, token, cid, "你可以帮我干什么").data)
    assert first[-1][0] == second[-1][0] == "done"
    assert second[0][1]["prompt_version"] == 2
    assert second[1] == ("citations", {"items": []})
    assert "课程助手" in second[2][1]["text"]
    assert seen[1][1][0]["content"] == seen[0][0]


def test_direct_echo_retries_once_and_rejects_continued_echo(app, monkeypatch):
    student, token, cid = setup(app, evidence=False)
    app.config["GLM_API_KEY"] = "model-fixture"
    app.config["ASSISTANT_MODE_DECIDER"] = lambda *_args: "direct"
    calls = []

    def open_source(question, configs, _citations):
        calls.append(configs.get("retry", False))
        return Stub({"kind": "hint", "text": question + "？", "references": []})

    monkeypatch.setattr(streaming, "open_source", open_source)
    result = frames(send(student, token, cid, "你是什么身份").data)
    assert calls == [False, True]
    assert result[-1][0] == "error"
    assert all(event != "delta" for event, _ in result)


def test_class_facts_without_evidence_do_not_call_generator(app, monkeypatch):
    student, token, cid = setup(app, evidence=False)
    app.config["GLM_API_KEY"] = "model-fixture"
    app.config["ASSISTANT_MODE_DECIDER"] = lambda *_args: "class_facts"

    def unexpected(*_args):
        raise AssertionError("class facts without evidence used the generator")

    monkeypatch.setattr(streaming, "open_source", unexpected)
    result = frames(send(student, token, cid, "下次本班考试是什么时候").data)
    assert result[1] == ("citations", {"items": []})
    assert "没有找到相关依据" in result[2][1]["text"]
    assert result[-1][0] == "done"
