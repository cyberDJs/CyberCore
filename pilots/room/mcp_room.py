"""Private MCP stdio endpoint. Caller owns the serialized Agent and transport pump."""
import json
import sys

VERSION = "2025-06-18"
FIELDS = {"ask": ("text", 4000, "Queue one request to the configured peer. Returns a request ID. Do not retry blindly."),
          "answer": ("request_id", 128, "Read a local answer by ID. Null means no answer is available."),
          "status": ("request_id", 128, "Read the local request state by ID without sending or retrying.")}


def tools():
    for name, (field, limit, description) in FIELDS.items():
        yield {"name": name, "description": description,
               "annotations": {"readOnlyHint": name in ("answer", "status")}, "inputSchema": {
            "type": "object", "required": [field], "additionalProperties": False,
            "properties": {field: {"type": "string", "minLength": 1, "maxLength": limit}}}}


def error(code, message):
    return {"error": {"code": code, "message": message}}


def call(agent, params):
    name = params.get("name")
    args = params.get("arguments")
    if not isinstance(name, str) or name not in FIELDS or not isinstance(args, dict):
        return error(-32602, "Invalid tool or arguments")
    field, limit, _ = FIELDS[name]
    value = args.get(field)
    if set(args) != {field} or not isinstance(value, str) or not value.strip() or len(value) > limit:
        return error(-32602, "Invalid arguments")
    try:
        value.encode("utf-8")
        if name == "ask":
            data = {"request_id": agent.ask(value)}
        elif name == "answer":
            data = {"answer": agent.answer(value)}
        else:
            data = agent.status(value)
            if not isinstance(data, dict):
                raise ValueError("Invalid status")
        text = json.dumps(data)
    except Exception:
        return {"result": {"isError": True, "content": [{"type": "text", "text": "Local operation failed"}]}}
    return {"result": {"content": [{"type": "text", "text": text}]}}


class Session:
    def __init__(self, agent):
        self.agent = agent
        self.state = "new"

    def dispatch(self, request):
        if not isinstance(request, dict) or request.get("jsonrpc") != "2.0" or not isinstance(request.get("method"), str):
            return None, error(-32600, "Invalid request")
        method = request["method"]
        params = request.get("params", {})
        if "id" not in request:
            if method == "notifications/initialized" and self.state == "negotiated":
                self.state = "ready"
            return None, None
        rid = request["id"]
        if type(rid) not in (str, int):
            return None, error(-32600, "Invalid ID")
        if not isinstance(params, dict):
            return rid, error(-32602, "Invalid parameters")
        if method == "ping":
            return rid, {"result": {}}
        if method == "initialize" and self.state == "new":
            if not isinstance(params.get("protocolVersion"), str):
                return rid, error(-32602, "Expected protocolVersion")
            self.state = "negotiated"
            return rid, {"result": {"protocolVersion": VERSION, "capabilities": {"tools": {}},
                                    "serverInfo": {"name": "cyberdjs-room", "version": "0.1.0"}}}
        if self.state != "ready":
            return rid, error(-32002, "Not initialized")
        if method == "tools/list":
            return rid, {"result": {"tools": list(tools())}}
        if method == "tools/call":
            return rid, call(self.agent, params)
        return rid, error(-32601, "Method not found")


def serve(agent):
    session = Session(agent)
    while True:
        line = sys.stdin.readline(65537)
        if not line:
            return
        if len(line) > 65536:
            while line and not line.endswith("\n"):
                line = sys.stdin.readline(65537)
            rid, body = None, error(-32700, "Frame too large")
        else:
            try:
                request = json.loads(line)
            except (ValueError, RecursionError):
                rid, body = None, error(-32700, "Parse error")
            else:
                rid, body = session.dispatch(request)
        if body is not None:
            print(json.dumps({"jsonrpc": "2.0", "id": rid, **body}), flush=True)
