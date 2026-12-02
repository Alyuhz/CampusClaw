"""Read-only teaching tools served over the course JSON-RPC transport."""

import hmac
import json
import math
import os
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

PROTOCOL_VERSION = "2025-03-26"
LIMIT = 32 * 1024
FORMULAS = {
    "triangle_area": "三角形面积等于底乘对应高的一半，S = bh/2。",
    "circle_area": "圆面积等于圆周率乘半径的平方，S = πr²。",
    "speed": "平均速率等于总路程除以总时间，v = s/t。",
}
UNITS = {
    "mm": ("length", 0.001),
    "cm": ("length", 0.01),
    "m": ("length", 1),
    "km": ("length", 1000),
    "g": ("mass", 0.001),
    "kg": ("mass", 1),
    "s": ("time", 1),
    "min": ("time", 60),
    "h": ("time", 3600),
}


def declaration(name, description, properties):
    return {
        "name": name,
        "description": description,
        "inputSchema": {
            "type": "object",
            "properties": properties,
            "required": list(properties),
            "additionalProperties": False,
        },
    }


UNIT = {"type": "string", "enum": list(UNITS)}
TOOLS = [
    declaration(
        "formula_hint",
        "适用于三角形面积、圆面积和平均速率，返回通用公式，不代题目数值。",
        {"topic": {"type": "string", "enum": list(FORMULAS)}},
    ),
    declaration(
        "unit_convert",
        "用于长度、质量或时间的同维度单位换算，不用于其他单位。",
        {
            "value": {"type": "number", "minimum": -1e12, "maximum": 1e12},
            "from_unit": UNIT,
            "to_unit": UNIT,
        },
    ),
]


def run_tool(params):
    name, args = params.get("name"), params.get("arguments")
    if not isinstance(args, dict):
        raise ValueError("arguments must be an object")
    if name == "formula_hint":
        topic = args.get("topic")
        if args.keys() != {"topic"} or not isinstance(topic, str) or topic not in FORMULAS:
            raise ValueError("invalid formula topic")
        result = FORMULAS[topic]
    elif name == "unit_convert":
        if args.keys() != {"value", "from_unit", "to_unit"}:
            raise ValueError("value, from_unit and to_unit are required")
        value, source, target = args["value"], args["from_unit"], args["to_unit"]
        if (
            type(value) not in (int, float)
            or not -1e12 <= value <= 1e12
            or not math.isfinite(value)
        ):
            raise ValueError("value must be a finite number between -1e12 and 1e12")
        if not all(isinstance(unit, str) and unit in UNITS for unit in (source, target)):
            raise ValueError("unknown unit")
        source_dimension, source_scale = UNITS[source]
        target_dimension, target_scale = UNITS[target]
        if source_dimension != target_dimension:
            raise ValueError("units must have the same dimension")
        result = f"{value * source_scale / target_scale:.12g} {target}"
    else:
        raise ValueError("unknown tool")
    return {"content": [{"type": "text", "text": result}]}


def reject_constant(_value):
    raise ValueError("invalid JSON number")


def error(request_id, code, message):
    return {"jsonrpc": "2.0", "id": request_id, "error": {"code": code, "message": message}}


def dispatch(body):
    try:
        request = json.loads(body, parse_constant=reject_constant)
    except (ValueError, RecursionError):
        return 200, error(None, -32700, "Invalid JSON")
    if not isinstance(request, dict):
        return 200, error(None, -32600, "Expected a JSON-RPC request object")
    request_id = request.get("id")
    method = request.get("method")
    if (
        request.get("jsonrpc") != "2.0"
        or not isinstance(method, str)
        or type(request_id) not in (int, str, type(None))
    ):
        return 200, error(None, -32600, "Invalid JSON-RPC request")
    if method == "notifications/initialized" and "id" not in request:
        return 202, None
    if "id" not in request:
        return 200, error(None, -32600, "Request id required")
    params = request.get("params", {})
    if not isinstance(params, dict):
        return 200, error(request_id, -32602, "params must be an object")
    if method == "initialize":
        result = {
            "protocolVersion": PROTOCOL_VERSION,
            "capabilities": {"tools": {}},
            "serverInfo": {"name": "campus-tools", "version": "1.0.0"},
        }
    elif method == "tools/list":
        result = {"tools": TOOLS}
    elif method == "tools/call":
        try:
            result = run_tool(params)
        except ValueError as exc:
            return 200, error(request_id, -32602, str(exc))
    else:
        return 200, error(request_id, -32601, "Unknown method")
    return 200, {"jsonrpc": "2.0", "id": request_id, "result": result}


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *_args):
        # Never log requester-controlled URLs or headers.
        return

    def reply(self, status, content):
        body = json.dumps(content, ensure_ascii=False).encode() if content is not None else b""
        self.send_response(status)
        if body:
            self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        if self.path == "/health":
            self.reply(200, {"status": "ok"})
        else:
            self.reply(404, {"message": "Not found"})

    def do_POST(self):
        if self.path != "/mcp":
            self.reply(404, {"message": "Not found"})
            return
        supplied = self.headers.get("Authorization", "").encode()
        if not hmac.compare_digest(supplied, self.server.authorization):
            self.reply(401, error(None, -32001, "Valid Bearer token required"))
            return
        try:
            length = int(self.headers.get("Content-Length", ""))
        except ValueError:
            length = -1
        if not 0 <= length <= LIMIT:
            self.reply(400, error(None, -32600, "Invalid request length"))
            return
        self.connection.settimeout(3)
        try:
            body = self.rfile.read(length)
        except TimeoutError:
            self.reply(408, error(None, -32600, "Request timed out"))
            return
        self.reply(*dispatch(body))


def create_server(address, token):
    if not token.strip():
        raise ValueError("MCP_AUTH_TOKEN is required")
    server = ThreadingHTTPServer(address, Handler)
    server.authorization = f"Bearer {token}".encode()
    return server


if __name__ == "__main__":
    with create_server(("0.0.0.0", 8090), os.environ.get("MCP_AUTH_TOKEN", "")) as server:
        server.serve_forever()
