import json

from flask import Blueprint, current_app, g, request

from . import db, mcp_client
from .auth import auth_required
from .guidance import invalid, json_fields, positive, string
from .http import ApiError, api_response
from .mcp_contract import SERVER_NAME

bp = Blueprint("mcp", __name__, url_prefix="/api/v1/mcp")


def summary(server):
    return {
        "id": server["id"],
        "name": server["name"],
        "base_url": server["base_url"],
        "connected": bool(server["connected"]),
        "has_token": bool(current_app.config["MCP_AUTH_TOKEN"])
        and server["base_url"] == current_app.config["MCP_BASE_URL"],
    }


@bp.get("/servers")
@auth_required("teacher")
def listing():
    return api_response(
        {"items": [summary(row) for row in db.list_mcp_servers(g.user["class_id"])]}
    )


@bp.post("/servers")
@auth_required("teacher")
def register():
    data = json_fields(("name", "base_url"))
    name = string(data, "name", 1, 32)
    base_url = string(data, "base_url", 1, 200)
    if not SERVER_NAME.fullmatch(name) or base_url != current_app.config["MCP_BASE_URL"]:
        raise ApiError(code=1101, message="工具服务名称或登记地址无效", status=400)
    return api_response(summary(db.register_mcp_server(g.token_id, name, base_url)), status=201)


@bp.get("/servers/<int:server_id>")
@auth_required("teacher")
def detail(server_id):
    return api_response(summary(db.mcp_server(g.user["class_id"], positive(server_id))))


@bp.post("/servers/<int:server_id>/connect")
@auth_required("teacher")
def connect(server_id):
    row = db.reset_mcp_server(g.token_id, positive(server_id))
    try:
        tools = mcp_client.discover(row["base_url"])
    except mcp_client.MCPError as error:
        raise ApiError(code=1500, message=str(error), status=503) from error
    return api_response(summary(db.connect_mcp_server(g.token_id, row, tools)))


@bp.post("/servers/<int:server_id>/disconnect")
@auth_required("teacher")
def disconnect(server_id):
    return api_response(summary(db.reset_mcp_server(g.token_id, positive(server_id))))


@bp.get("/servers/<int:server_id>/tools")
@auth_required("teacher")
def tools(server_id):
    server = db.mcp_server(g.user["class_id"], positive(server_id))
    return api_response({"items": json.loads(server["tools"])})


@bp.get("/call-records")
@auth_required("teacher")
def call_records():
    limit = request.args.get("limit", "20")
    if not limit.isascii() or not limit.isdecimal() or len(limit) > 3 or not 1 <= int(limit) <= 100:
        raise invalid()
    return api_response({"items": db.list_mcp_records(g.user["class_id"], int(limit))})
