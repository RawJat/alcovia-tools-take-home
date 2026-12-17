"""Tool registry and the single dispatch path every call goes through:
identity -> argument validation -> handler (under one lock) -> envelope."""
from ..access import resolve_caller
from ..errors import ToolError, invalid, not_found
from ..schema import validate

TOOLS = {}  # name -> {"name", "description", "input_schema", "handler"}


def tool(name, description, properties, required=()):
    def register(fn):
        TOOLS[name] = {
            "name": name,
            "description": " ".join(description.split()),
            "input_schema": {
                "type": "object",
                "properties": properties,
                "required": list(required),
                "additionalProperties": False,
            },
            "handler": fn,
        }
        return fn
    return register


def describe_tools() -> list:
    return [{k: t[k] for k in ("name", "description", "input_schema")} for t in TOOLS.values()]


def call_tool(store, name, body) -> dict:
    """Run one tool call and return the {ok, data|error} envelope. Never raises."""
    try:
        if name not in TOOLS:
            raise not_found(f"Unknown tool '{name}'. See GET /tools.")
        if not isinstance(body, dict):
            raise invalid("Request body must be a JSON object with caller_id, role and args.")
        args = body.get("args") if body.get("args") is not None else {}
        if not isinstance(args, dict):
            raise invalid("'args' must be an object.")
        with store.lock:
            caller = resolve_caller(store, body.get("caller_id"), body.get("role"))
            clean = validate(TOOLS[name]["input_schema"], args)
            data = TOOLS[name]["handler"](store, caller, clean)
        return {"ok": True, "data": data}
    except ToolError as e:
        return {"ok": False, "error": {"code": e.code, "message": e.message}}


def student_id_property(extra=""):
    return {
        "type": "string",
        "minLength": 1,
        "maxLength": 20,
        "description": ("Student id such as 'ST001'. Get it from list_students. " + extra).strip(),
    }
