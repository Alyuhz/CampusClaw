import importlib.util
from pathlib import Path
from threading import Thread

import pytest

from apitest.guided_assistant_support import PREFIX, identity, write

MCP = "/mcp/servers"
REFERENCE = "formula_hint@campus-tools"


@pytest.fixture(name="tool_server")
def tool_server(app):
    path = Path(__file__).resolve().parents[1] / "mcp-server/server.py"
    spec = importlib.util.spec_from_file_location("mcp_demo", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    credential = "-".join(("local", "mcp", "fixture"))
    server = module.create_server(("127.0.0.1", 0), credential)
    app.config.update(
        MCP_AUTH_TOKEN=credential,
        MCP_BASE_URL=f"http://127.0.0.1:{server.server_port}",
    )
    worker = Thread(target=server.serve_forever, daemon=True)
    worker.start()
    try:
        yield server
    finally:
        server.shutdown()
        server.server_close()
        worker.join()


def register(app):
    client, token = identity(app, "teacher-a")
    response = write(
        client, token, MCP, {"name": "campus-tools", "base_url": app.config["MCP_BASE_URL"]}
    )
    assert response.status_code == 201
    return client, token, f"{MCP}/{response.get_json()['data']['id']}"


def read(client, token, path):
    response = client.get(PREFIX + path, headers=token)
    assert response.status_code == 200
    return response.get_json()["data"]
