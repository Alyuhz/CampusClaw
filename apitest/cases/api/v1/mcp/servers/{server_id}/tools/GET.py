from apitest.guided_assistant_support import PREFIX, identity, run_file, write
from apitest.mcp_support import MCP, read, register  # noqa: F401


def test_catalog_schema_and_authorization(app, tool_server):
    teacher, token, path = register(app)
    assert write(teacher, token, path + "/connect", {}).status_code == 200
    assert {tool["name"] for tool in read(teacher, token, path + "/tools")["items"]} == {
        "formula_hint",
        "unit_convert",
    }
    student, student_token = identity(app, "student-a")
    assert student.get(PREFIX + path + "/tools", headers=student_token).status_code == 403
    other, other_token = identity(app, "teacher-b")
    wrong = other.get(PREFIX + path + "/tools", headers=other_token)
    missing = other.get(PREFIX + MCP + "/999/tools", headers=other_token)
    assert wrong.status_code == missing.status_code == 404
    assert wrong.data == missing.data


if __name__ == "__main__":
    run_file(__file__)
