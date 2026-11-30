"""Shared finance MCP server (official MCP Python SDK, streamable-http). Tool-level enforcement:
every request must carry a delegated bearer token; each tool call re-authorizes (grant, revocation, lifecycle).
Run: python -m aldw.mcp_server --db DB --port N"""
from __future__ import annotations
import argparse, json
from mcp.server.fastmcp import FastMCP, Context
from .domain import Denied
from .store import Store
from . import finance
from .enforce import authorize


def build(store: Store):
    mcp = FastMCP("aldw-shared-finance", stateless_http=True, json_response=True)

    def guard(ctx: Context, tool: str):
        h = ctx.request_context.request.headers
        tok = (h.get("authorization") or "").replace("Bearer ", "")
        try:
            authorize(store, tok, tool=tool, deployment=h.get("x-aldw-deployment"), layer="MCP-TOOL")
        except Denied as e:
            raise ValueError(f"DENIED:{e.code}")

    def mk(name):
        def fn(ctx: Context) -> str:
            guard(ctx, name)
            return json.dumps(finance.TOOLS[name]({}))
        fn.__name__ = name
        mcp.tool(name=name, description=f"Synthetic finance read tool: {name}")(fn)
    for n in finance.TOOL_NAMES: mk(n)
    return mcp


class AuthGate:
    """ASGI gate: reject requests lacking a valid delegated token before MCP session handling."""
    def __init__(self, app, store): self.app, self.store = app, store
    async def __call__(self, scope, receive, send):
        if scope["type"] == "http":
            h = {k.decode().lower(): v.decode() for k, v in scope["headers"]}
            try:
                authorize(self.store, h.get("authorization", "").replace("Bearer ", ""), deployment=h.get("x-aldw-deployment"), layer="MCP-HTTP")
            except Denied as e:
                body = json.dumps({"error": e.code}).encode()
                await send({"type": "http.response.start", "status": 401 if e.code.startswith("TOKEN") else 403,
                            "headers": [(b"content-type", b"application/json"), (b"content-length", str(len(body)).encode())]})
                await send({"type": "http.response.body", "body": body}); return
        await self.app(scope, receive, send)


def main():
    import uvicorn
    ap = argparse.ArgumentParser(); ap.add_argument("--db", required=True); ap.add_argument("--port", type=int, required=True)
    a = ap.parse_args(); store = Store(a.db)
    app = AuthGate(build(store).streamable_http_app(), store)
    uvicorn.run(app, host="127.0.0.1", port=a.port, log_level="warning")

if __name__ == "__main__":
    main()
