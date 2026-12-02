from apitest.guided_assistant_support import run_file, write
from apitest.mcp_support import read, register  # noqa: F401


def test_disconnect_clears_discovered_tools(app, tool_server):
    teacher, token, path = register(app)
    assert write(teacher, token, path + "/connect", {}).status_code == 200
    for _ in range(2):
        result = write(teacher, token, path + "/disconnect", {})
        assert result.status_code == 200
        assert not result.get_json()["data"]["connected"]
        assert read(teacher, token, path + "/tools")["items"] == []


if __name__ == "__main__":
    run_file(__file__)
