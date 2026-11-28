# Optional live control

Live control is an independent, disabled-by-default addition. This repository does not modify or deploy GISMap Online. Its browser adapter must be integrated into a user-approved AI Agent Connection UI by the frontend owner before production use.

## Configure an OAuth resource server

Set these environment variables before starting the server:

```sh
export GISMAP_ENABLE_LIVE_CONTROL=true
export GISMAP_OAUTH_ISSUER=https://your-authorization-server.example/issuer
export GISMAP_OAUTH_JWKS_URI=https://your-authorization-server.example/issuer/jwks
uvicorn app.main:app --host 127.0.0.1 --port 8000 --workers 1 --no-access-log --ws-max-size 32768
```

Use an OAuth 2.1 authorization server that supports interactive user authorization for your browser and MCP clients. Configure its clients, redirect URLs, PKCE and consent there; this application neither implements login nor mints tokens. Issuer configuration must match `iss` exactly. The production resource and JWT audience are fixed to `https://mcp.gismap.online/mcp`. Keys must use RS256; signed tokens must contain `sub`, `client_id` (or `azp`), `exp`, `iss`, `aud` and OAuth scopes. Missing or mismatched claims fail closed.

The required baseline scope is `app:describe`. Request `map:read` and/or `map:write` as needed. Both the browser and agent must authenticate as the same stable `sub`; each keeps its own OAuth client identity. The server exposes RFC 9728 resource metadata at `/.well-known/oauth-protected-resource/mcp` and sends the discovery URL in unauthorized MCP responses. It verifies signatures with the configured JWKS and checks audience, issuer, expiry and scopes. This follows the MCP resource-server model: https://modelcontextprotocol.io/specification/2025-11-25/basic/authorization.

Enabling live control protects the entire `/mcp` endpoint, including the original stateless tools. The stateless REST map-builder and public health/discovery endpoints remain public and never grant live access. Setting live control to false restores the original anonymous MCP endpoint and removes all live routes and tools. Missing OAuth configuration when enabled prevents startup.

## User-approved browser pairing

1. The production GISMap browser UI authenticates the user using its OAuth client, displays the requested permissions, and obtains explicit consent. Importing `browser/adapter.mjs` has no connection side effects.
2. After consent, call `connectGISMapMCP({ token, permissions, approved: true, onPairing, onStatus })`. `onPairing` must display the short-lived code to the user; use text rendering, not HTML. The caller must keep the returned `disconnect()` control immediately available. Handle rejected promises and show connection errors. Do not persist tokens or codes.
3. The adapter POSTs `/api/v1/sessions/pair` with a bearer token and `{ "approved": true, "permissions": ["map:read", "map:write"] }`. This endpoint requires the exact production browser Origin. The response is `no-store` and contains a 256-bit random pairing code, a separate single-use browser ticket, an application session ID and expiry.
4. The browser opens `wss://mcp.gismap.online/ws/v1/browser`. Its first frame contains `token`, `session_id`, `ticket`, and its action allowlist. No credentials are placed in URLs or WebSocket subprotocols. The handshake must arrive within five seconds. Origin, OAuth identity and ticket binding are validated before any commands are sent.
5. The user gives the code to their authorized agent. The agent invokes `gismap_pair_session(pairing_code)`. The code expires after two minutes, can be used once, and can only be claimed by the same user with all browser-approved scopes. There is no session listing/discovery tool.
6. The agent sends `gismap_live_command(session_id, command_id, action, arguments)` with a stable unique command ID. The broker checks ownership, scopes, the browser's allowlist and the fresh production manifest before relay. A stale manifest blocks new dispatch.
7. Either participant may revoke using its authenticated session identity. The MCP tool is `gismap_revoke_session`; REST is `POST /api/v1/sessions/revoke` with `{ "session_id": "..." }`. Socket closure also revokes the session.

The adapter is fixed to the production origins; it never attaches forks or localhost installations. The frontend integration should explain that disconnect prevents further commands but cannot undo an already executing browser operation. Browser map data stays intact after disconnect, expiry or server restart.

## Supported actions and privacy

| Action | Scope | Arguments / result |
| --- | --- | --- |
| `layer.add` | `map:write` | Public HTTPS layer config; result is acknowledgement only |
| `layer.style` | `map:write` | `{layer: id, renderer: declarativeSpec}`; acknowledgement |
| `layer.remove` | `map:write` | `{layer: id}`; acknowledgement |
| `layer.list` | `map:read` | Empty arguments; returns only session-created layer IDs |
| `map.camera.inspect` | `map:read` | Empty arguments; returns longitude, latitude, zoom, tilt, heading |

The supplied adapter can style/remove only layers created by that session. It refuses to adopt an already loaded layer with the same URL. Existing files, private datasets, feature records, titles, source URLs and raw browser error messages are not returned. Read access includes the current camera coordinates and must be explained in the consent UI. A read-only session cannot enumerate existing private layers. To manage a new public layer and inspect its ID, approve both read and write.

Every action is schema-checked server-side; the adapter also checks action/scope and validates layer/renderer specs through the published browser API. There is no arbitrary JavaScript, HTML, SQL, shell, dataset download, export or publication command. Public-source URLs are loaded by GISMap Online, not by the broker.

## Wire protocol and limits

A server command is `{type:"command", id, action, arguments}`. A browser reply is `{type:"result", id, status:"success"|"error", result:{...}}`. Results are validated against small projections; arbitrary payloads and error text are refused.

- One worker; 100 sessions total and at most five per user. In-memory state only; restart revokes all sessions.
- Two-minute pairing window; thirty-minute maximum session and idle lifetime, capped by both participants' token expiry. No refresh/reconnect reuse: explicitly pair again.
- One in-flight command per session, 256 command IDs retained for its entire lifetime, 32 KiB arguments and 16 KiB result frames.
- Thirty-second send/response timeout. Unknown, cancelled and disconnected outcomes are marked `unknown`; they are never reported as successful or automatically retried. Retrying an identical command ID returns the recorded outcome; different arguments with the same ID fail. A new ID could duplicate a side effect, so inspect state first.
- The application sweeps expired sessions every second. Layer operations already running in the browser may finish after timeout/revoke; there is no claimed rollback or cancellation guarantee.
- HTTP requests retain the existing global token bucket. Configure per-user/IP limits, maximum WebSocket connections, TLS, frame/body limits and handshake timeouts at the trusted reverse proxy before public exposure. Disable request-body and credential logging. The 5-second application handshake timeout is not a complete edge DoS policy.
- Use Redis/Valkey and distributed identity-bound routing before scaling to multiple workers. Do not enable multiple Uvicorn workers with this broker.

## Verification and remaining integration

`python -m pytest -q` covers the broker, real JWT validation, OAuth discovery and an authenticated MCP → WebSocket → MCP round trip. `node --test browser/adapter.test.mjs` checks the adapter's consent, permissions, ownership and replay behavior. The opt-in production browser test also exercises the adapter against the published GISMap API with synthetic data: it adds, lists, styles and removes a session-owned layer while refusing to remove a pre-existing layer. This verifies API compatibility, not deployment of a live production connection.

Production live operation still requires: configured OAuth clients/issuer, deployed TLS endpoint, frontend consent/status/disconnect UI using the supplied adapter, and an end-to-end test with real user-authorized browser and agent tokens. No production issuer, live service or frontend connection has been deployed as part of this change.
