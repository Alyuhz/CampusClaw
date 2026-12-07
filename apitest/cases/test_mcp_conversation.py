from uuid import uuid4

from apitest.guided_assistant_support import frames, identity, send, setup, write
from apitest.mcp_support import REFERENCE, read, register  # noqa: F401
from campusclaw import mcp_client, streaming
from tests.test_guided_conversations import Stub, hint


def test_real_service_call_replay_and_block_after_disconnect(app, tool_server, monkeypatch):
    student, student_token, cid = setup(app)
    teacher, token, path = register(app)
    assert write(teacher, token, path + "/connect", {}).status_code == 200
    skill = read(teacher, token, "/skills")["items"][0]
    edit = f"/skills/{skill['id']}"
    config = {
        "name": skill["name"],
        "instructions": skill["instructions"],
        "tools": ["knowledge_search", REFERENCE],
        "expected_version": skill["version"],
    }
    assert write(teacher, token, edit, config, "PUT").status_code == 200

    decisions = []
    tool_messages = []
    app.config.update(GLM_API_KEY="model-fixture", MCP_MAX_ROUNDS=1)

    def choose(payload):
        decisions.append(payload)
        return [{"function": {"name": "tool_1", "arguments": '{"topic":"triangle_area"}'}}]

    app.config["MCP_MODEL_DECIDER"] = choose

    def model(_question, _setup, _citations, messages):
        tool_messages.extend(messages)
        return Stub(hint())

    app.config["ASSISTANT_MODE_DECIDER"] = lambda *_args: "guided"
    monkeypatch.setattr(streaming, "open_source", model)
    message_id = str(uuid4())
    event_list = frames(send(student, student_token, cid, message_id=message_id).data)
    assert [kind for kind, _ in event_list] == ["meta", "citations", "meta", "delta", "done"]
    assert event_list[2][1]["tools"] == [{"tool": REFERENCE, "status": "success"}]
    assert len(decisions) == 1
    assert "S = bh/2" in tool_messages[-1]["content"]
    assert tool_messages[-1]["role"] == "tool"

    replay = frames(send(student, student_token, cid, message_id=message_id).data)
    assert replay[0][1]["tools"] == event_list[2][1]["tools"]
    assert len(decisions) == 1
    records = read(teacher, token, "/mcp/call-records")["items"]
    assert [(item["tool_ref"], item["status"], item["conversation_id"]) for item in records] == [
        (REFERENCE, "success", cid)
    ]
    assert records[0]["round"] == 1 and records[0]["actor_id"] and records[0]["created_at"]
    other, other_token = identity(app, "teacher-b")
    assert read(other, other_token, "/mcp/call-records")["items"] == []

    def unavailable(*_args, **_kwargs):
        raise mcp_client.MCPError("离线")

    monkeypatch.setattr(mcp_client, "request_tool_server", unavailable)
    error = frames(send(student, student_token, cid).data)
    assert error[2][1]["tools"][0]["status"] == "error" and error[-1][0] == "done"
    assert write(teacher, token, path + "/disconnect", {}).status_code == 200
    denied = frames(send(student, student_token, cid).data)
    assert denied[2][1]["tools"][0]["status"] == "denied" and denied[-1][0] == "done"
    assert len(decisions) == 2
    assert [row["status"] for row in read(teacher, token, "/mcp/call-records")["items"]] == [
        "denied",
        "error",
        "success",
    ]
    current = read(teacher, token, edit)
    config["expected_version"] = current["version"]
    assert write(teacher, token, edit, config, "PUT").status_code == 400
    assert read(teacher, token, edit) == current


def test_invalid_tool_requests_and_cumulative_budget(app, tool_server, monkeypatch):
    student, student_token, cid = setup(app)
    teacher, token, path = register(app)
    assert write(teacher, token, path + "/connect", {}).status_code == 200
    skill = read(teacher, token, "/skills")["items"][0]
    assert (
        write(
            teacher,
            token,
            f"/skills/{skill['id']}",
            {
                "name": skill["name"],
                "instructions": skill["instructions"],
                "tools": ["knowledge_search", REFERENCE],
                "expected_version": skill["version"],
            },
            "PUT",
        ).status_code
        == 200
    )
    requests = []
    decisions = []
    app.config.update(GLM_API_KEY="model-fixture", MCP_MAX_CALLS=2)

    def choose(payload):
        decisions.append(payload)
        calls = [
            ("tool_1", '{"topic":"invalid"}'),
            (REFERENCE, '{"topic":"triangle_area"}'),
            ("tool_1", '{"topic":"triangle_area"}'),
        ]
        return [{"function": {"name": name, "arguments": args}} for name, args in calls]

    app.config["MCP_MODEL_DECIDER"] = choose
    monkeypatch.setattr(mcp_client, "request_tool_server", lambda *a, **k: requests.append(a))
    app.config["ASSISTANT_MODE_DECIDER"] = lambda *_args: "guided"
    monkeypatch.setattr(streaming, "open_source", lambda *a: Stub(hint()))
    result = frames(send(student, student_token, cid).data)
    assert result[-1][0] == "done"
    assert [event["status"] for event in result[2][1]["tools"]] == ["denied", "denied"]
    assert len(decisions) == 1 and requests == []
    assert len(read(teacher, token, "/mcp/call-records")["items"]) == 2


def test_server_rename_during_call_discards_result_and_record(app, tool_server, monkeypatch):
    from campusclaw import db

    student, student_token, cid = setup(app)
    teacher, token, path = register(app)
    assert write(teacher, token, path + "/connect", {}).status_code == 200
    skill = read(teacher, token, "/skills")["items"][0]
    assert (
        write(
            teacher,
            token,
            f"/skills/{skill['id']}",
            {
                "name": skill["name"],
                "instructions": skill["instructions"],
                "tools": ["knowledge_search", REFERENCE],
                "expected_version": skill["version"],
            },
            "PUT",
        ).status_code
        == 200
    )
    app.config["GLM_API_KEY"] = "model-fixture"
    app.config.update(
        MCP_MAX_ROUNDS=1,
        MCP_MODEL_DECIDER=lambda _payload: [
            {"function": {"name": "tool_1", "arguments": '{"topic":"triangle_area"}'}}
        ],
    )
    actual = mcp_client.request_tool_server

    def renamed(base, method, params):
        result = actual(base, method, params)
        with db.get_db() as conn:
            conn.execute(
                "UPDATE mcp_servers SET name=? WHERE class_id=? AND name=?",
                ("renamed", "class-a", "campus-tools"),
            )
        return result

    monkeypatch.setattr(mcp_client, "request_tool_server", renamed)
    messages = []

    def model(_question, _config, _evidence, tool_messages):
        messages.extend(tool_messages)
        return Stub(hint())

    app.config["ASSISTANT_MODE_DECIDER"] = lambda *_args: "guided"
    monkeypatch.setattr(streaming, "open_source", model)
    result = frames(send(student, student_token, cid).data)
    assert result[-1][0] == "done"
    assert result[2][1]["tools"] == [{"tool": REFERENCE, "status": "denied"}]
    assert messages[-1]["content"] == "工具无可用数据。"
    assert read(teacher, token, "/mcp/call-records")["items"] == []


def test_tool_call_without_material_or_guided_mode(app, tool_server, monkeypatch):
    student, student_token, cid = setup(app, evidence=False)
    teacher, token, path = register(app)
    assert write(teacher, token, path + "/connect", {}).status_code == 200
    skill = read(teacher, token, "/skills")["items"][0]
    assert (
        write(
            teacher,
            token,
            f"/skills/{skill['id']}",
            {
                "name": skill["name"],
                "instructions": skill["instructions"],
                "tools": ["knowledge_search", REFERENCE],
                "expected_version": skill["version"],
            },
            "PUT",
        ).status_code
        == 200
    )
    decisions, received = [], []

    def choose(payload):
        decisions.append(payload)
        return [{"function": {"name": "tool_1", "arguments": '{"topic":"triangle_area"}'}}]

    def model(_question, _setup, citations, messages):
        assert citations == []
        received.extend(messages)
        return Stub({"kind": "hint", "text": "三角形面积公式为底乘高的一半。", "references": []})

    app.config.update(
        {
            "GLM_API_KEY": "model-fixture",
            "MCP_MAX_ROUNDS": 1,
            "MCP_MODEL_DECIDER": choose,
            "ASSISTANT_MODE_DECIDER": lambda *_args: "direct",
        }
    )
    monkeypatch.setattr(streaming, "open_source", model)
    result = frames(send(student, student_token, cid, "请用公式提示工具说明三角形面积公式").data)
    assert result[-1][0] == "done" and decisions
    assert result[2][1]["tools"] == [{"tool": REFERENCE, "status": "success"}]
    assert received[-1]["role"] == "tool" and "bh/2" in received[-1]["content"]
    assert read(teacher, token, "/mcp/call-records")["items"][0]["status"] == "success"
