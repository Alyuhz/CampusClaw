import json
from http.client import HTTPException
from urllib.error import HTTPError
from urllib.request import HTTPRedirectHandler, ProxyHandler, Request, build_opener
from uuid import uuid4

from flask import current_app

from .mcp_contract import PROTOCOL, TOOL_NAME


class MCPError(ValueError):
    pass


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *_args, **_kwargs):
        return None


def request_tool_server(base_url, method, params=None, *, notification=False):
    config = current_app.config
    credentials = config["MCP_AUTH_TOKEN"]
    if base_url != config["MCP_BASE_URL"] or not credentials:
        raise MCPError("工具服务地址未授权或令牌未配置")
    request_id = uuid4().hex
    message = {"jsonrpc": "2.0", "method": method, "params": params or {}}
    if not notification:
        message["id"] = request_id
    request = Request(
        base_url + "/mcp",
        data=json.dumps(message, allow_nan=False).encode(),
        headers={"Content-Type": "application/json", "Authorization": "Bearer " + credentials},
    )
    try:
        with build_opener(ProxyHandler({}), NoRedirect()).open(request, timeout=3) as response:
            if notification:
                if response.status != 202:
                    raise MCPError("初始化通知未被接受")
                return None
            payload = response.read(32769)
        if len(payload) > 32768:
            raise MCPError("工具服务响应过长")
        reply = json.loads(payload)
    except HTTPError as error:
        error.close()
        raise MCPError("工具服务拒绝请求") from error
    except (OSError, HTTPException, json.JSONDecodeError, UnicodeError, RecursionError) as error:
        raise MCPError("工具服务不可达或响应无效") from error
    if (
        not isinstance(reply, dict)
        or reply.get("jsonrpc") != "2.0"
        or reply.get("id") != request_id
        or "error" in reply
        or not isinstance(reply.get("result"), dict)
    ):
        raise MCPError("工具服务响应无效")
    return reply["result"]


def discover(base_url):
    try:
        result = request_tool_server(
            base_url,
            "initialize",
            {
                "protocolVersion": PROTOCOL,
                "capabilities": {},
                "clientInfo": {"name": "CampusClaw", "version": "1.0.0"},
            },
        )
        capabilities = result.get("capabilities")
        if (
            result.get("protocolVersion") != PROTOCOL
            or not isinstance(capabilities, dict)
            or not isinstance(capabilities.get("tools"), dict)
        ):
            raise MCPError("工具协议或能力不匹配")
        request_tool_server(base_url, "notifications/initialized", notification=True)
    except MCPError as error:
        raise MCPError(f"握手失败：{error}") from error
    try:
        result = request_tool_server(base_url, "tools/list")
        tools = result.get("tools")
        if not isinstance(tools, list) or not 1 <= len(tools) <= 16 or result.get("nextCursor"):
            raise MCPError("工具目录无效")
        checked = [validate_declaration(item) for item in tools]
        if len({item["name"] for item in checked}) != len(checked):
            raise MCPError("工具名称重复")
        return checked
    except MCPError as error:
        raise MCPError(f"工具发现失败：{error}") from error


def validate_declaration(item):
    try:
        name, description, schema = (item[key] for key in ("name", "description", "inputSchema"))
        if not TOOL_NAME.fullmatch(name) or not 1 <= len(description.strip()) <= 240:
            raise ValueError
        properties = schema["properties"]
        required = schema["required"]
        if (
            schema.keys() != {"type", "properties", "required", "additionalProperties"}
            or schema["type"] != "object"
            or schema["additionalProperties"] is not False
            or not isinstance(properties, dict)
            or not isinstance(required, list)
            or len(required) != len(properties)
            or set(required) != properties.keys()
        ):
            raise ValueError
        for key, rule in properties.items():
            if not TOOL_NAME.fullmatch(key):
                raise ValueError
            if rule["type"] == "string":
                if (
                    rule.keys() != {"type", "enum"}
                    or not isinstance(rule["enum"], list)
                    or not rule["enum"]
                    or not all(isinstance(value, str) for value in rule["enum"])
                ):
                    raise ValueError
            elif (
                rule["type"] != "number"
                or rule.keys() != {"type", "minimum", "maximum"}
                or type(rule["minimum"]) not in (int, float)
                or type(rule["maximum"]) not in (int, float)
                or not -1e12 <= rule["minimum"] <= rule["maximum"] <= 1e12
            ):
                raise ValueError
    except (AttributeError, KeyError, TypeError, ValueError) as error:
        raise MCPError("工具声明无效") from error
    return {"name": name, "description": description, "inputSchema": schema}
