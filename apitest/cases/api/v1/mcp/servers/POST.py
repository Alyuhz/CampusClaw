from apitest.guided_assistant_support import identity, run_file, write
from apitest.mcp_support import MCP, read, register


def test_register_isolated_server(app):
    teacher, token, path = register(app)
    assert read(teacher, token, path)["has_token"] is False
    student, denied = identity(app, "student-a")
    response = write(
        student, denied, MCP, {"name": "blocked", "base_url": app.config["MCP_BASE_URL"]}
    )
    assert response.status_code == 403
    response = write(teacher, token, MCP, {"name": "blocked", "base_url": "http://outside.invalid"})
    assert response.status_code == 400
    assert len(read(teacher, token, MCP)["items"]) == 1


if __name__ == "__main__":
    run_file(__file__)
