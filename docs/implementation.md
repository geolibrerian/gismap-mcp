# Implementation status

This is the initial release requested in section 22 of the supplied architecture document. The document is design input, not authority to modify the GISMap frontend, deploy services, access credentials or publish repositories.

Implemented: twelve stateless tools, FastMCP Streamable HTTP, shared REST services, public discovery with bounded conditional retrieval and stale cache reporting, map-v1 schema validation, layers/renderers/camera/charts, readable URLs, portable JSON export, resources/prompt, non-root container deployment, protocol and security regression tests.

Production contracts were retrieved directly from the deployed site. The manifest is an in-page action registry (`manifestVersion`, `actions`, `engines`), not the proposal's illustrative `capabilities` dictionary. The capability tool preserves that distinction. Server startup does not depend on production availability; readiness checks production manifest access.

## Compatibility correction

The production map-v1 schema (retrieved 2026-11-28, still so on 2026-12-17) incorrectly uses the layer-format enumeration for `$defs.chart.properties.type.enum`. Its own property description and `/llms.txt` document chart names. The downloaded file is preserved exactly; `service.py` corrects only this specific duplicated enum at runtime to the seven chart types in the property's description. Tests assert a real bar chart passes validation and invalid layer references fail. Remove this correction after the public schema is fixed and revalidated.

## Remaining work

- Optional live-session control is implemented in 0.2.0 with external OAuth token validation, pairing, WebSockets, command permissions and an integration adapter. Production OAuth/adapter installation is still required. Workflows remain a later phase.
- Raw ArcGIS renderers, arbitrary analysis/SQL, briefings and reports are refused in this release. Other future tools are not advertised.
- Compression is not implemented; larger configurations remain exportable JSON with explicit instructions for user-controlled hosting.
- Discovery refresh is lazy every five minutes, not a background scheduler. Schemas are versioned snapshots, not hot-swapped executable contracts.
- Dataset field metadata and CORS are verified only by the browser. The MCP process fetches no user-provided URLs.
- No deployment, DNS changes, GitHub remote or production frontend changes were performed. Production deployment is a Docker container on the GISMap SI VM; see docs/deploy-si-vm.md.
- Performance/load targets and mobile compatibility have not been benchmarked. Production tests are opt-in and use synthetic intercepted data, so they do not establish third-party dataset uptime.

## 0.2.0 verification

Live transport tests cover RSA-signed access tokens, issuer/audience/expiry/scope failures, OAuth protected-resource discovery, same-user pairing, client-bound sessions, replay prevention, timeouts, disconnection, session limits, expiry and a full authenticated MCP-to-WebSocket command round trip. JavaScript tests cover permission enforcement, session-owned layer isolation, duplicate IDs and explicit connection approval. The server cannot confirm production live-control readiness until an OAuth issuer and the browser-side integration are deployed.

Verification for this release: 36 local Python tests, 3 JavaScript adapter tests and 2 opt-in production tests passed. The production browser test checks both Smart Map reopening and the adapter against real published API methods with synthetic intercepted data.
