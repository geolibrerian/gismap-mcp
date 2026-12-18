"""ASGI entrypoint: uvicorn app.main:app --host 127.0.0.1 --port 8095."""
from contextlib import asynccontextmanager, suppress
import os
import asyncio
import time
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from starlette.middleware.trustedhost import TrustedHostMiddleware
from app import __version__
from app.mcp_server import mcp, discovery, gismap_get_capabilities, gismap_validate_config
from app.service import ConfigError, build, MAX_BYTES
from app.mcp_server import settings, broker, verifier
from app.live_api import make_router, cleanup_loop
from starlette.middleware.cors import CORSMiddleware

mcp_app = mcp.http_app(path="/mcp", stateless_http=True)

@asynccontextmanager
async def lifespan(app):
    async with mcp_app.lifespan(app):
        task = asyncio.create_task(cleanup_loop(broker)) if settings.enabled else None
        try:
            yield
        finally:
            if task:
                task.cancel()
                with suppress(asyncio.CancelledError):
                    await task
            for sid in list(broker.sessions):
                await broker.close(sid)

app = FastAPI(title="GISMap MCP", version=__version__, lifespan=lifespan)
app.add_middleware(TrustedHostMiddleware, allowed_hosts=["localhost", "127.0.0.1", "testserver", "mcp.gismap.online"])

_budget = {"tokens": 120.0, "time": time.monotonic()}

@app.middleware("http")
async def request_guards(request: Request, call_next):
    if request.url.path not in {"/health", "/ready"}:
        now = time.monotonic()
        _budget["tokens"] = min(120.0, _budget["tokens"] + (now - _budget["time"]) * 2)
        _budget["time"] = now
        if _budget["tokens"] < 1:
            return JSONResponse({"error": "RATE_LIMITED"}, status_code=429, headers={"Retry-After": "1"})
        _budget["tokens"] -= 1
    if request.method == "GET" and request.url.path.rstrip("/") == "/mcp":
        # Stateless server: there are no server-initiated messages, so refuse the
        # optional SSE stream (MCP Streamable HTTP allows 405) instead of holding it open.
        return JSONResponse({"error": "METHOD_NOT_ALLOWED"}, status_code=405, headers={"Allow": "POST"})
    if request.headers.get("origin") not in (None, "https://gismap.online", "https://mcp.gismap.online"):
        return JSONResponse({"error": "ORIGIN_NOT_ALLOWED"}, status_code=403)
    if request.method in ("POST", "PUT", "PATCH"):
        body = bytearray()
        async for chunk in request.stream():
            body.extend(chunk)
            if len(body) > MAX_BYTES:
                return JSONResponse({"error": "PAYLOAD_TOO_LARGE"}, status_code=413)
        request._body = bytes(body)
    return await call_next(request)

@app.exception_handler(ConfigError)
async def config_error(request, exc):
    return JSONResponse({"error": {"code": exc.code, "message": str(exc)}}, status_code={"UNAUTHORIZED": 401, "FORBIDDEN": 403, "SESSION_UNAVAILABLE": 404, "SESSION_LIMIT": 429}.get(exc.code, 422))

@app.get("/health")
def health():
    return {"status": "ok"}

@app.get("/ready")
async def ready():
    try:
        result = await discovery.get("manifest")
        return JSONResponse({"ready": True, "manifestStale": result["stale"]})
    except ConfigError:
        return JSONResponse({"ready": False}, status_code=503)

@app.get("/version")
def version():
    return {"version": __version__, "build": os.environ.get("GISMAP_MCP_BUILD")}

@app.get("/capabilities")
async def capabilities():
    return await gismap_get_capabilities()

@app.post("/api/v1/validate")
def validate_config(config: dict):
    return gismap_validate_config(config)

@app.post("/api/v1/maps/build")
def build_map(config: dict):
    return build(config)

if settings.enabled:
    app.add_middleware(CORSMiddleware, allow_origins=["https://gismap.online"],
        allow_methods=["POST"], allow_headers=["Authorization", "Content-Type"])
    app.include_router(make_router(broker, verifier, settings.public_url))

app.mount("/", mcp_app)
