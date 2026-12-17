import json

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from .store import Store
from .tools import TOOLS, call_tool, describe_tools

app = FastAPI(title="Alcovia assistant tools")
store = Store()


@app.get("/tools")
def list_tools():
    return describe_tools()


@app.post("/reset")
def reset():
    store.reset()
    return {"ok": True, "data": {"reset": True}}


@app.post("/tools/{name}")
async def run_tool(name: str, request: Request):
    try:
        body = json.loads(await request.body() or b"null")
    except (ValueError, RecursionError):  # bad JSON/UTF-8/number, or nesting deeper than Python can parse
        body = None  # call_tool turns a non-object body into invalid_request
    result = call_tool(store, name, body)
    status = 404 if name not in TOOLS else 200
    return JSONResponse(result, status_code=status)
