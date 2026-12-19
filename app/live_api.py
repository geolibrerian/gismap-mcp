"""Authenticated REST pairing and outbound browser WebSocket transport."""
import asyncio
from contextlib import suppress
from fastapi import APIRouter, HTTPException, Request, WebSocket, WebSocketDisconnect
from pydantic import ValidationError
from app.live_auth import principal
from app.live_commands import PairRequest, BrowserHello, BrowserResult, StrictModel
from app.service import ConfigError, ORIGIN, REGISTRY
from jsonschema import Draft202012Validator

class RevokeRequest(StrictModel):
    session_id: str


def make_router(broker, verifier, public_url):
    router = APIRouter()
    async def authenticate(token):
        try:
            return principal(await verifier.verify_token(token))
        except ConfigError:
            raise HTTPException(status_code=401, detail="Invalid access token", headers={
                "WWW-Authenticate": f'Bearer resource_metadata="{public_url}/.well-known/oauth-protected-resource/mcp"'}) from None

    async def request_user(request):
        header = request.headers.get("authorization", "")
        if not header.startswith("Bearer "):
            return await authenticate("")
        return await authenticate(header[7:])

    @router.post("/api/v1/sessions/pair")
    async def pair(request: Request, body: PairRequest):
        if request.headers.get("origin") != ORIGIN:
            raise HTTPException(403, "Pairing must be explicitly initiated from GISMap Online.")
        who = await request_user(request)
        result = await broker.create(who, body.permissions)
        from fastapi.responses import JSONResponse
        return JSONResponse(result, headers={"Cache-Control": "no-store"})

    @router.post("/api/v1/sessions/revoke")
    async def revoke(request: Request, body: RevokeRequest):
        return await broker.revoke(body.session_id, await request_user(request))

    @router.websocket("/ws/v1/browser")
    async def browser(socket: WebSocket):
        if socket.headers.get("origin") != ORIGIN or socket.url.query:
            await socket.close(code=1008)
            return
        await socket.accept()
        session = None
        try:
            # Browser WebSockets cannot set Authorization. Credentials are only in
            # the first frame, never in URLs, subprotocols, logs or browser storage.
            raw = await asyncio.wait_for(socket.receive_text(), timeout=5)
            if len(raw.encode()) > 20000:
                raise ValueError()
            hello = BrowserHello.model_validate_json(raw)
            who = await authenticate(hello.token)
            session = await broker.connect(hello.session_id, who, hello.ticket, hello.actions, socket)
            await socket.send_json({"type": "connected", "sessionId": session.id, "permissions": sorted(session.permissions), "expiresAt": session.expires_at})
            while True:
                raw = await asyncio.wait_for(socket.receive_text(), timeout=max(0.01, session.expires_at - broker.clock()))
                if len(raw.encode()) > 16384:
                    raise ValueError()
                broker.resolve(session.id, BrowserResult.model_validate_json(raw))
        except (WebSocketDisconnect, TimeoutError, ValueError, ValidationError, ConfigError, HTTPException, RuntimeError):
            pass
        finally:
            if session:
                await broker.close(session.id)
            else:
                with suppress(RuntimeError, OSError):
                    await socket.close(code=1008)
    return router


async def cleanup_loop(broker):
    while True:
        await asyncio.sleep(1)
        await broker.sweep()


def register_tools(mcp, broker, discovery, identity):
    @mcp.tool(title="Pair a browser session", annotations={"readOnlyHint": False, "destructiveHint": False, "openWorldHint": False})
    async def gismap_pair_session(pairing_code: str) -> dict:
        """Claim a short-lived code shown by a browser after explicit user approval. OAuth user must match."""
        return await broker.claim(identity(), pairing_code)

    @mcp.tool(title="Run a live map action", annotations={"readOnlyHint": False, "destructiveHint": True, "openWorldHint": True})
    async def gismap_live_command(session_id: str, command_id: str, action: str, arguments: dict) -> dict:
        """Execute an approved live action. Reuse command_id only for identical retries; unknown outcomes must not be blindly retried with a new ID."""
        who = identity()
        await broker.authorized(session_id, who)
        manifest = await discovery.get("manifest")
        if manifest["stale"]:
            raise ConfigError("CAPABILITIES_STALE", "Live dispatch requires a fresh production manifest.")
        actions = {item["id"]: item for item in manifest["data"]["actions"] if item.get("validatedExecution") is True}
        supported = set(actions)
        if action in actions:
            schema = actions[action].get("inputSchema")
            if not isinstance(schema, dict):
                raise ConfigError("UNSUPPORTED_CAPABILITY", "Production action has no input contract.")
            try:
                valid = Draft202012Validator(schema, registry=REGISTRY).is_valid(arguments)
            except Exception:
                raise ConfigError("UNSUPPORTED_CAPABILITY", "Production input contract could not be resolved safely.") from None
            if not valid:
                raise ConfigError("INVALID_COMMAND", "Arguments do not match the current production action contract.")
        return await broker.execute(session_id, who, command_id, action, arguments, supported)

    @mcp.tool(title="End a browser session", annotations={"readOnlyHint": False, "destructiveHint": True, "openWorldHint": False})
    async def gismap_revoke_session(session_id: str) -> dict:
        """Immediately revoke this agent's paired browser session and discard in-memory state."""
        return await broker.revoke(session_id, identity())
