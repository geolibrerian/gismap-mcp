"""ASGI entrypoint: uvicorn app.main:app --host 127.0.0.1 --port 8095."""
from contextlib import asynccontextmanager, suppress
import os
import asyncio
import time
from fastapi import FastAPI, Request
from fastapi.responses import HTMLResponse, JSONResponse, PlainTextResponse, RedirectResponse, Response
from starlette.middleware.trustedhost import TrustedHostMiddleware
from app import __version__
from app.mcp_server import mcp, discovery, gismap_get_capabilities, gismap_validate_config
from app.service import ConfigError, build, MAX_BYTES
from app.mcp_server import settings, broker, verifier
from app import landing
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

def _positive(name, default):
    value = float(os.environ.get(name) or default)
    if not 0 < value < float("inf"):
        raise RuntimeError(f"{name} must be a positive number")
    return value

# One bucket for everyone, to protect the process. It is deliberately not per address:
# hosted clients such as ChatGPT and Claude send many people's requests from a few addresses.
# Per-address limits belong at the edge (docs/deploy-si-vm.md).
RATE_BURST = _positive("GISMAP_RATE_BURST", 600)
RATE_PER_SECOND = _positive("GISMAP_RATE_PER_SECOND", 50)
_budget = {"tokens": RATE_BURST, "time": time.monotonic()}

@app.middleware("http")
async def request_guards(request: Request, call_next):
    if request.url.path not in {"/health", "/ready"}:
        now = time.monotonic()
        _budget["tokens"] = min(RATE_BURST, _budget["tokens"] + (now - _budget["time"]) * RATE_PER_SECOND)
        _budget["time"] = now
        if _budget["tokens"] < 1:
            return JSONResponse({"error": "RATE_LIMITED"}, status_code=429, headers={"Retry-After": "1"})
        _budget["tokens"] -= 1
    if request.method == "GET" and request.url.path.rstrip("/") == "/mcp":
        accept = request.headers.get("accept", "")
        if "text/html" in accept and "text/event-stream" not in accept:
            # A person pasted the endpoint into a browser: show them the landing page.
            return RedirectResponse("/", status_code=302)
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

_landing_html: str | None = None

@app.get("/", response_class=HTMLResponse, include_in_schema=False)
async def landing_page():
    global _landing_html
    if _landing_html is None:
        _landing_html = landing.render(await mcp.get_tools())
    return HTMLResponse(_landing_html, headers=landing.HEADERS)

@app.get("/robots.txt", include_in_schema=False)
def robots():
    return PlainTextResponse(landing.ROBOTS)

@app.get("/sitemap.xml", include_in_schema=False)
def sitemap():
    return Response(landing.SITEMAP, media_type="application/xml")

@app.get("/.well-known/openai-apps-challenge", include_in_schema=False)
def openai_challenge():
    """Domain verification for the ChatGPT plugin directory: exactly the token, as plain text."""
    token = os.environ.get("GISMAP_OPENAI_CHALLENGE", "").strip()
    if not token:
        return PlainTextResponse("Not found", status_code=404)
    return PlainTextResponse(token, headers={"Cache-Control": "no-store"})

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
