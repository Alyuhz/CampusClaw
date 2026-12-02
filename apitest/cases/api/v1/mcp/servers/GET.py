from apitest.guided_assistant_support import PREFIX, identity, run_file
from apitest.mcp_support import MCP, read, register  # noqa: F401


def test_list_has_token_flag_and_cross_class_404(app, tool_server):
    teacher, token, path = register(app)
    detail = read(teacher, token, path)
    assert detail["has_token"]
    assert set(detail) == {"id", "name", "base_url", "connected", "has_token"}
    assert app.config["MCP_AUTH_TOKEN"] not in str(read(teacher, token, MCP))
    other, other_token = identity(app, "teacher-b")
    assert read(other, other_token, MCP)["items"] == []
    forbidden = other.get(PREFIX + path, headers=other_token)
    missing = other.get(PREFIX + MCP + "/999", headers=other_token)
    assert forbidden.status_code == missing.status_code == 404
    assert forbidden.data == missing.data


if __name__ == "__main__":
    run_file(__file__)
