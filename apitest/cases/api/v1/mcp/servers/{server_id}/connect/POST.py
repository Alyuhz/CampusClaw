from apitest.guided_assistant_support import run_file, write
from apitest.mcp_support import read, register  # noqa: F401
from campusclaw import mcp_client


def test_connect_replaces_catalog_and_discovery_failure_clears_it(app, tool_server, monkeypatch):
    teacher, token, path = register(app)
    for _ in range(2):
        assert write(teacher, token, path + "/connect", {}).get_json()["data"]["connected"]
        assert len(read(teacher, token, path + "/tools")["items"]) == 2

    actual = mcp_client.request_tool_server

    def fail_discovery(url, method, params=None, **options):
        if method == "tools/list":
            raise mcp_client.MCPError("不可达")
        return actual(url, method, params, **options)

    monkeypatch.setattr(mcp_client, "request_tool_server", fail_discovery)
    response = write(teacher, token, path + "/connect", {})
    assert response.status_code == 503 and "工具发现失败" in response.get_json()["message"]
    assert read(teacher, token, path + "/tools")["items"] == []
    assert not read(teacher, token, path)["connected"]


if __name__ == "__main__":
    run_file(__file__)


def test_late_discovery_cannot_replace_disconnection(app, tool_server, monkeypatch):
    from apitest.guided_assistant_support import identity

    teacher, token, path = register(app)
    peer_client, peer_token = identity(app, "teacher-a")
    actual = mcp_client.discover

    def disconnect_during_discovery(url):
        tools = actual(url)
        assert write(peer_client, peer_token, path + "/disconnect", {}).status_code == 200
        return tools

    monkeypatch.setattr(mcp_client, "discover", disconnect_during_discovery)
    assert write(teacher, token, path + "/connect", {}).status_code == 409
    assert read(teacher, token, path + "/tools")["items"] == []
