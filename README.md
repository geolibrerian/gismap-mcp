# GISMap MCP

Independent Python MCP server for **GISMap Online Smart Maps**. Includes the specification's Phase 1: twelve stateless tools, Streamable HTTP at `/mcp`, discovery, strict map configuration checks, and shareable links. GISMap Online performs data loading and rendering in the user's browser. No map database, dataset downloads, GIS engine, frontend source dependency or production credentials.

## Run

Requires Python 3.12+.

```sh
python3 -m venv .venv
. .venv/bin/activate
pip install -e '.[test]'
uvicorn app.main:app --host 127.0.0.1 --port 8095 --no-access-log
```

Connect a Streamable HTTP MCP client to `http://127.0.0.1:8095/mcp`. Remote deployment should expose `https://mcp.gismap.online/mcp` through a TLS reverse proxy or Cloudflare Tunnel. Client configuration syntax varies; select HTTP transport and provide this URL.

```sh
docker compose up --build -d
curl http://127.0.0.1:8095/health
curl -X POST http://127.0.0.1:8095/api/v1/maps/build \
  -H 'Content-Type: application/json' \
  -d '{"version":1,"basemap":"gray-vector","layers":[{"type":"geojson","url":"https://earthquake.usgs.gov/earthquakes/feed/v1.0/summary/all_day.geojson"}],"camera":{"fit":"layers"}}'
```

## Tools

- `gismap_describe`, `gismap_get_capabilities`, `gismap_get_examples`, `gismap_get_skill`
- `gismap_create_map`, `gismap_add_layer`, `gismap_style_layer`, `gismap_set_view`, `gismap_create_chart`
- `gismap_validate_config`, `gismap_generate_share_url`, `gismap_export_config`

All twelve are labelled read-only and non-destructive (MCP tool annotations): they return a new document and change nothing.

Every modification takes a complete config and returns a new config and URL. Layer indexes are zero-based. Read `gismap://schemas/map`, `gismap://schemas/layer`, and `gismap://schemas/chart` first. Additional resources expose the production manifest, capabilities and examples. A reusable `create_interactive_map` prompt guides creation.

`GET /.well-known/openai-apps-challenge` returns `GISMAP_OPENAI_CHALLENGE` as plain text for OpenAI's domain verification, or 404 when it is not set.

The website is server-rendered and needs no JavaScript: `/`, `/connect/` (setup for each client), `/docs/`, `/tools/` (a page for each tool), `/examples/` and `/guides/`, plus `/robots.txt`, `/sitemap.xml`, `/llms.txt`, `/capabilities.json` and `/server.json`. Tool pages are built from the registered tools and their sample responses come from running them (`app/docs_site.py`). When you add a tool, add its notes there. After changing an example, run the browser test below and update `TESTED`. Setup steps and their sources are in `app/guide_pages.py`; read the sources again and update `CHECKED` when clients change.

`GET /` is a landing page (setup for Claude, Claude Code, VS Code and Cursor; tool list rendered from the live registry; example prompts; privacy facts), for people. A browser that opens `/mcp` is redirected there; MCP clients still get 405. REST endpoints: `/health`, `/ready`, `/version`, `/capabilities`, `/api/v1/validate`, `/api/v1/maps/build`. POST bodies are the map-v1 object directly. MCP build errors are tool errors; validation returns a structured error code; REST build errors return HTTP 422 with a code.

## Production contract

The proposal's illustrative canonical schema is **not** the deployed format. This implementation uses the actual [map-v1 schema](https://gismap.online/schemas/map-v1.schema.json) directly, avoiding a lossy parallel model. For example, camera is `{ "center": [-119.5,37.2], "zoom": 5.8, "tilt": 45 }`; layer URLs are directly in `layers`; linked charts use `layer`, `dimension`, and `measure`. Arbitrary `engine` and proposed loading settings are not accepted by that contract.

Public schemas and discovery snapshots were retrieved on 2026-11-28 (all but briefing-v1 refreshed 2026-12-25) and are bundled in `app/contracts`. JSON Schema references resolve locally and cannot cause network retrieval. Runtime discovery refreshes on demand after five minutes with ETags, keeps the last valid response on errors, and reports `stale`. First-fetch failure is explicit; bundled discovery snapshots are test/reference evidence, not silently presented as fresh production state. Schemas remain pinned for reproducibility; review contract changes before updating them.

URLs use the published `#map=json:<encodeURIComponent(JSON)>` format with a conservative 8192-character total URL limit. Maps with a `heatmap` layer add `?engine=arcgis` before the `#`, because the site's default MapLibre engine cannot draw heat maps; maps that also have a point cloud, 3D model or `view3d` layer keep the default engine and return a warning. Oversized maps return `SPEC_TOO_LONG`; export JSON instead and host it on a user-controlled CORS-enabled HTTPS service if desired. There is no silent storage or unsupported compression fallback.

Results say `prepared` and `not_opened`. Schema validity does not prove real field names, CORS, data availability, successful rendering or correct analysis. The server never inspects arbitrary dataset URLs. Published browser capabilities are clearly separate from the twelve remote tools.

## Deployment and boundaries

Production runs on the GISMap SI VM as a Docker container (`gismap-mcp:portal-<commit>`, built on the VM) in its own Compose project, `gismap-mcp`, published on `127.0.0.1:8095` and through the VM's existing Cloudflare Tunnel as `https://mcp.gismap.online/mcp`. It shares no container, network, volume or env file with GISMap SI. See [docs/deploy-si-vm.md](docs/deploy-si-vm.md) for preflight, `deploy/deploy.sh`, the tunnel route and rollback. `python -m app.check_contracts` (also an hourly systemd timer that runs it inside the container) reports when gismap.online's schemas or capabilities drift from the bundled snapshots. `GET /mcp` returns 405: the server is stateless and never pushes messages.


The production origin is fixed in code. Live control is disabled by default. SQL execution, analysis, reports and briefings remain outside this release. The server cannot modify the GISMap frontend. The default configuration service remains anonymous. Optional live control requires an external OAuth authorization server, verified user tokens, explicit browser approval and the integration adapter; see `docs/live-control.md`.

Input is limited to 64 KiB; public layer URLs must be HTTPS without embedded credentials or sensitive query keys. Literal private hosts, unsafe filters, executable content and raw ArcGIS renderers are refused. DNS is not resolved for layer URLs because they are never fetched server-side; publishers and browser access still need user verification. Documentation requests use a fixed path allowlist, no redirects, a timeout and a 1 MB response limit. No arbitrary URL inspection endpoint is exposed.

HTTP Host and Origin checks are enabled. A process-wide token bucket, shared by all clients, allows a burst of 600 requests and replenishes at 50/second (`GISMAP_RATE_BURST`, `GISMAP_RATE_PER_SECOND`). Add per-client rate limits and connection timeouts at the edge before public exposure; multi-worker deployments need shared limits. Disable body/access logging at the proxy. The container runs without root, writable application storage or Linux capabilities. No externally hosted endpoint has been deployed by this repository.

## Tests

```sh
python -m pytest -q
node --test browser/adapter.test.mjs
# Optional production checks (network and Chromium required):
playwright install chromium
GISMAP_PRODUCTION_TESTS=1 python -m pytest -m production -q
# open every map link in the documentation, with installed Chrome
GISMAP_PRODUCTION_TESTS=1 GISMAP_BROWSER=chrome python -m pytest -m production -k documented -q
```

Tests cover MCP discovery/tool calls and HTTP initialization, URL round trips, immutable edits, input limits, unsafe URLs/filters, schema and chart references, HTTP guards and cached-manifest outages. Production browser tests use a synthetic public GeoJSON fixture served by Playwright interception, never a real user session, and run with no MCP service active.

See `docs/implementation.md` for acceptance status and remaining phases.

## Optional live control (0.2.0)

Adds an OAuth-protected MCP interface with `gismap_pair_session`, `gismap_live_command` and `gismap_revoke_session`, an in-memory session broker, authenticated WebSocket transport and a separately integrated browser adapter. Enable only after configuring your identity provider and integrating the adapter into GISMap's explicit AI Agent Connection UI. The production frontend has not been changed and live control is not currently deployed.

See `docs/live-control.md` for configuration, pairing, permission boundaries, transport messages and operating limits. Use one Uvicorn worker; sessions are process-local. Existing stateless tools and links continue to work with live control disabled.

## License

[MIT](LICENSE)
