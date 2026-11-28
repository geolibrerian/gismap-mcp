# Implementation status

This is the initial release requested in section 22 of the supplied architecture document. The document is design input, not authority to modify the GISMap frontend, deploy services, access credentials or publish repositories.

Implemented: twelve stateless tools, FastMCP Streamable HTTP, shared REST services, public discovery with bounded conditional retrieval and stale cache reporting, map-v1 schema validation, layers/renderers/camera/charts, readable URLs, portable JSON export, resources/prompt, non-root container deployment, protocol and security regression tests.

Production contracts were retrieved directly from the deployed site. The manifest is an in-page action registry (`manifestVersion`, `actions`, `engines`), not the proposal's illustrative `capabilities` dictionary. The capability tool preserves that distinction. Server startup does not depend on production availability; readiness checks production manifest access.

## Compatibility correction

The production map-v1 schema retrieved 2026-11-28 incorrectly uses the layer-format enumeration for `$defs.chart.properties.type.enum`. Its own property description and `/llms.txt` document chart names. The downloaded file is preserved exactly; `service.py` corrects only this specific duplicated enum at runtime to the seven chart types in the property's description. Tests assert a real bar chart passes validation and invalid layer references fail. Remove this correction after the public schema is fixed and revalidated.

## Remaining work

- Full live-session control, authenticated pairing, OAuth, WebSockets, command permissions and workflows are later phases and have no routes/tools here.
- Raw ArcGIS renderers, arbitrary analysis/SQL, briefings and reports are refused in this release. Other future tools are not advertised.
- Compression is not implemented; larger configurations remain exportable JSON with explicit instructions for user-controlled hosting.
- Discovery refresh is lazy every five minutes, not a background scheduler. Schemas are versioned snapshots, not hot-swapped executable contracts.
- Dataset field metadata and CORS are verified only by the browser. The MCP process fetches no user-provided URLs.
- No deployment, DNS changes, GitHub remote or production frontend changes were performed. Docker configuration is provided but requires a Docker host for deployment testing.
- Performance/load targets and mobile compatibility have not been benchmarked. Production tests are opt-in and use synthetic intercepted data, so they do not establish third-party dataset uptime.
