"""The landing page, /robots.txt and the layout every page of mcp.gismap.online shares.

The tool list is rendered from the live MCP registry, so the page cannot drift from
what clients see. No external fonts or scripts, and one external image
(the Glama badge in the footer): the page works under a strict CSP.
"""
import base64
import hashlib
import json
from html import escape

from app import __version__
from app.service import build

PUBLIC = "https://mcp.gismap.online"
ENDPOINT = PUBLIC + "/mcp"

GROUPS = [
    ("Discover", "Learn what GISMap supports before building.",
     ["gismap_describe", "gismap_get_capabilities", "gismap_get_examples", "gismap_get_skill"]),
    ("Build", "Create a map from public data and get a link.",
     ["gismap_create_map", "gismap_add_layer", "gismap_create_chart"]),
    ("Refine", "Change an existing map. Every edit returns a complete new map and link.",
     ["gismap_style_layer", "gismap_set_view"]),
    ("Check and share", "Validate, link or export without opening a browser.",
     ["gismap_validate_config", "gismap_generate_share_url", "gismap_export_config"]),
]

EXAMPLE_URL = build({
    "version": 1, "basemap": "gray-vector",
    "layers": [{"type": "geojson",
                "url": "https://earthquake.usgs.gov/earthquakes/feed/v1.0/summary/all_day.geojson"}],
    "camera": {"fit": "layers"},
})["shareUrl"]

COPY_SCRIPT = (
    "document.querySelectorAll('[data-copy]').forEach(function(b){b.addEventListener('click',function(){"
    "navigator.clipboard.writeText(b.getAttribute('data-copy')).then(function(){var t=b.textContent;"
    "b.textContent='Copied';setTimeout(function(){b.textContent=t},1400)})})});"
)
SCRIPT_HASH = "sha256-" + base64.b64encode(hashlib.sha256(COPY_SCRIPT.encode()).digest()).decode()
GLAMA = "https://glama.ai/mcp/connectors/io.github.geolibrerian/gismap-mcp"
CSP = ("default-src 'none'; style-src 'unsafe-inline'; img-src data: https://glama.ai; "
       f"script-src '{SCRIPT_HASH}'; base-uri 'none'; form-action 'none'; frame-ancestors 'none'")
HEADERS = {"Content-Security-Policy": CSP, "X-Content-Type-Options": "nosniff",
           "Referrer-Policy": "strict-origin-when-cross-origin", "Cache-Control": "public, max-age=300"}

TITLE = "GIS MCP Server – AI-Powered Interactive Mapping | GISMap Online"
DESCRIPTION = ("Free remote GIS MCP server for AI assistants. Create, style, validate and share interactive "
               "maps and charts from public geographic data.")

CSS = """
:root{color-scheme:light;--bg:#f4f0e6;--surface:#fffdf8;--ink:#17211e;--muted:#5f6a66;--line:#d9d2c3;
--green:#0c4b3e;--green-2:#176f5d;--amber:#945600;--code:#16221e;--code-ink:#f2efe6}
@media(prefers-color-scheme:dark){:root{color-scheme:dark;--bg:#0b1210;--surface:#111a17;--ink:#f2efe6;
--muted:#a8b2ad;--line:#2a3732;--green:#61c6ad;--green-2:#7bd8c0;--amber:#f1a825;--code:#070c0a}}
*{box-sizing:border-box}
body{margin:0;background:var(--bg);color:var(--ink);
font:16px/1.6 Inter,ui-sans-serif,system-ui,-apple-system,BlinkMacSystemFont,"Segoe UI",sans-serif}
a{color:var(--green-2)}
h1,h2,h3{font-family:Georgia,"Times New Roman",serif;line-height:1.12;margin:0 0 .6rem}
h1{font-size:clamp(2.3rem,6vw,4.2rem);max-width:900px}
h2{font-size:clamp(1.6rem,3vw,2.2rem)}
h3{font-size:1.2rem}
.wrap{width:min(1100px,calc(100% - 40px));margin:auto}
header.top{background:var(--surface);border-bottom:1px solid var(--line)}
header.top .wrap{min-height:64px;display:flex;align-items:center;justify-content:space-between;gap:20px}
.brand{font-weight:800;color:var(--green);text-decoration:none;letter-spacing:.03em}
.top nav{display:flex;gap:20px;flex-wrap:wrap}.top nav a{color:var(--ink);text-decoration:none;font-weight:650}
.hero{padding:clamp(56px,9vw,110px) 0 48px;
background:radial-gradient(circle at 85% 10%,rgba(217,135,0,.15),transparent 34%),linear-gradient(135deg,#f8f4ea,#e7eee8)}
@media(prefers-color-scheme:dark){.hero{background:radial-gradient(circle at 85% 10%,rgba(241,168,37,.12),transparent 34%),linear-gradient(135deg,#111a17,#0b1210)}}
.eyebrow{color:var(--amber);font-size:.78rem;font-weight:800;letter-spacing:.15em;text-transform:uppercase;margin-bottom:.8rem}
.lede{font-size:clamp(1.05rem,2vw,1.3rem);color:var(--muted);max-width:760px;margin:0 0 1.6rem}
.endpoint{display:flex;align-items:stretch;max-width:640px;border:1px solid var(--line);border-radius:9px;overflow:hidden;background:var(--code)}
.endpoint code{flex:1;padding:14px 16px;color:var(--code-ink);font-size:1rem;overflow-wrap:anywhere}
button.copy{border:0;border-left:1px solid #2c3b35;background:var(--green);color:#fff;font:inherit;font-weight:700;padding:0 18px;cursor:pointer}
@media(prefers-color-scheme:dark){button.copy{color:#07100d}}
.small{font-size:.88rem;color:var(--muted)}
main section{padding:52px 0;border-bottom:1px solid var(--line)}
.steps{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,250px),1fr));gap:18px;margin-top:22px}
.card{background:var(--surface);border:1px solid var(--line);border-radius:10px;padding:22px}
.card p{color:var(--muted);margin:.3rem 0 0}
.num{display:inline-grid;place-items:center;width:28px;height:28px;border-radius:50%;background:var(--green);color:var(--surface);font-weight:800;font-size:.85rem;margin-bottom:10px}
pre{margin:.7rem 0 0;padding:14px 16px;border-radius:8px;background:var(--code);color:var(--code-ink);white-space:pre-wrap;overflow-wrap:anywhere;font-size:.88rem;line-height:1.5}
code{font-family:ui-monospace,SFMono-Regular,Menlo,Consolas,monospace}
p code,li code,td code{background:color-mix(in srgb,var(--green) 10%,transparent);padding:1px 5px;border-radius:4px;font-size:.9em}
.clients{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,460px),1fr));gap:18px;margin-top:22px}
.tools{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,240px),1fr));gap:18px;margin-top:22px}
.tools ul{list-style:none;margin:.8rem 0 0;padding:0}
.tools li{padding:9px 0;border-top:1px solid var(--line)}
.tools li code{background:none;padding:0;font-weight:700;color:var(--green);font-size:.88rem}
.tools li span{display:block;color:var(--muted);font-size:.9rem}
.prompts{display:grid;gap:12px;margin-top:20px;max-width:820px}
.prompt{border-left:4px solid var(--amber);background:var(--surface);padding:14px 18px;border-radius:0 8px 8px 0}
.facts{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,220px),1fr));gap:1px;background:var(--line);border:1px solid var(--line);border-radius:9px;overflow:hidden;margin-top:22px}
.fact{background:var(--surface);padding:18px 20px}
.fact strong{display:block;font-size:.78rem;text-transform:uppercase;letter-spacing:.08em;color:var(--muted);margin-bottom:4px}
.button{display:inline-block;border:1px solid var(--green);border-radius:7px;padding:10px 16px;background:var(--green);color:var(--surface);text-decoration:none;font-weight:750;margin-top:14px}
footer{padding:32px 0;color:var(--muted);font-size:.9rem}
footer .wrap{display:flex;flex-wrap:wrap;gap:8px 22px;justify-content:space-between;align-items:center}
footer img{display:block}
.tagline{font:italic 1.3rem/1.4 Georgia,"Times New Roman",serif;margin:0 0 1rem}
.tools li code a{color:inherit}
.crumbs{padding:12px 0;font-size:.85rem;color:var(--muted)}
.crumbs ol{display:flex;flex-wrap:wrap;gap:8px;margin:0;padding:0;list-style:none}
.crumbs li+li:before{content:"/";margin-right:8px}
main section.doc{padding:24px 0 52px;border-bottom:0}
.prose>*{max-width:820px}
.prose h1{font-size:clamp(2rem,5vw,3.1rem)}.prose h2{margin:2.4rem 0 .7rem}.prose h3{margin:1.4rem 0 .4rem}
.prose>.eyebrow{margin-top:8px}
.prose pre{white-space:pre;overflow:auto;max-height:420px}
.prose details{margin:14px 0}.prose summary{cursor:pointer;font-weight:650}
.prose details pre{white-space:pre-wrap}
.prose blockquote.prompt{margin:12px 0;overflow-wrap:anywhere}
.links{list-style:none;padding:0}.links li{padding:12px 0;border-top:1px solid var(--line)}
.links a{font-weight:700}.links span{display:block;color:var(--muted);font-size:.94rem}
.table{overflow-x:auto}table{border-collapse:collapse;width:100%;font-size:.94rem}
th,td{text-align:left;vertical-align:top;padding:9px 14px 9px 0;border-top:1px solid var(--line)}th{border-top:0}
@media(max-width:640px){.table td,.table th{min-width:104px}header.top .wrap{flex-direction:column;align-items:flex-start;padding:14px 0;gap:6px}}
"""


def _tool_groups(tools: dict) -> str:
    seen, cards = set(), []
    groups = [list(g) for g in GROUPS]
    others = [name for name in sorted(tools) if not any(name in g[2] for g in GROUPS)]
    if others:
        groups.append(["More", "Additional tools.", others])
    for title, blurb, names in groups:
        items = []
        for name in names:
            tool = tools.get(name)
            if tool is None or name in seen:
                continue
            seen.add(name)
            desc = (tool.description or "").strip().split("\n")[0]
            path = name.removeprefix("gismap_").replace("_", "-")
            items.append(f"<li><code><a href='/tools/{path}/'>{escape(name)}</a></code><span>{escape(desc)}</span></li>")
        if items:
            cards.append(f'<div class="card"><h3>{escape(title)}</h3><p>{escape(blurb)}</p>'
                         f'<ul>{"".join(items)}</ul></div>')
    return "".join(cards)


def page(*, path: str, title: str, description: str, body: str, schema: dict | list, crumbs: list = ()) -> str:
    """A complete HTML page. `crumbs` are (label, path) pairs after Home; the last is this page."""
    url = PUBLIC + path
    full_title = title if "GISMap" in title else f"{title} | GISMap"
    graph = schema if isinstance(schema, list) else [schema]
    trail = [("Home", "/"), *crumbs]
    breadcrumbs = ""
    if crumbs:
        graph = [*graph, {"@type": "BreadcrumbList", "itemListElement": [
            {"@type": "ListItem", "position": i, "name": label, "item": PUBLIC + href} for i, (label, href) in enumerate(trail, 1)]}]
        breadcrumbs = '<nav class="crumbs wrap" aria-label="Breadcrumb"><ol>' + "".join(
            f'<li aria-current="page">{escape(label)}</li>' if href == path else f'<li><a href="{href}">{escape(label)}</a></li>'
            for label, href in trail) + "</ol></nav>"
    jsonld = json.dumps({"@context": "https://schema.org", "@graph": graph}).replace("</", "<\\/")
    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{escape(full_title)}</title>
<meta name="description" content="{escape(description)}">
<link rel="canonical" href="{url}">
<link rel="describedby" type="text/plain" href="/llms.txt">
<meta property="og:type" content="website">
<meta property="og:site_name" content="GISMap Online">
<meta property="og:title" content="{escape(full_title)}">
<meta property="og:description" content="{escape(description)}">
<meta property="og:url" content="{url}">
<meta property="og:image" content="https://gismap.online/assets/gis-map-online-mark-v2.png">
<meta name="twitter:card" content="summary">
<link rel="icon" href="data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 32 32'%3E%3Crect width='32' height='32' rx='7' fill='%230c4b3e'/%3E%3Cpath d='M16 6a7 7 0 0 0-7 7c0 5.3 7 13 7 13s7-7.7 7-13a7 7 0 0 0-7-7zm0 9.6a2.6 2.6 0 1 1 0-5.2 2.6 2.6 0 0 1 0 5.2z' fill='%23f4f0e6'/%3E%3C/svg%3E">
<script type="application/ld+json">{jsonld}</script>
<style>{CSS}</style>
</head>
<body>
<header class="top"><div class="wrap">
  <a class="brand" href="/">GISMap MCP</a>
  <nav aria-label="Main navigation"><a href="/connect/">Connect</a><a href="/tools/">Tools</a><a href="/examples/">Examples</a><a href="/guides/">Guides</a><a href="/docs/">Docs</a><a href="https://gismap.online/">GISMap Online</a></nav>
</div></header>
{breadcrumbs}
<main>
{body}</main>

<footer><div class="wrap">
  <span>GISMap Online MCP server v{escape(__version__)}</span>
  <span><a href="https://gismap.online/guides/ai-agents/">Agent guide</a> &middot; <a href="https://github.com/geolibrerian/gismap-mcp">Source code</a> &middot; <a href="/llms.txt">llms.txt</a> &middot; <a href="https://gismap.online/privacy/">Privacy</a> &middot; <a href="https://gismap.online/terms/">Terms</a> &middot; <a href="https://gismap.online/support/">Support</a></span>
  <a href="{GLAMA}"><img src="{GLAMA}/badges/score.svg" alt="GISMap Online MCP connector on Glama" width="110" height="20"></a>
</div></footer>
<script>{COPY_SCRIPT}</script>
</body>
</html>"""


def render(tools: dict) -> str:
    cursor = json.dumps({"mcpServers": {"gismap": {"url": ENDPOINT}}}, indent=2)
    schema = {
        "@type": "SoftwareApplication",
        "name": "GISMap Online MCP server", "applicationCategory": "DeveloperApplication",
        "operatingSystem": "Any (remote MCP over Streamable HTTP)", "url": PUBLIC + "/",
        "description": DESCRIPTION, "softwareVersion": __version__,
        "license": "https://github.com/geolibrerian/gismap-mcp/blob/main/LICENSE",
        "sameAs": ["https://github.com/geolibrerian/gismap-mcp"],
        "offers": {"@type": "Offer", "price": "0", "priceCurrency": "USD"},
        "isRelatedTo": {"@type": "WebApplication", "name": "GISMap Online", "url": "https://gismap.online/"},
    }
    return page(path="/", title=TITLE, description=DESCRIPTION, schema=schema, body=f"""<section class="hero"><div class="wrap">
  <div class="eyebrow">Free, open-source GIS MCP server</div>
  <h1>Create Interactive Maps with the GISMap MCP Server</h1>
  <p class="tagline">Ask your AI assistant for a map. Get a real one.</p>
  <p class="lede">Connect Claude, ChatGPT, Cursor or any MCP client to this geospatial MCP server. Your assistant builds an
  interactive map from public geographic data, adds styling and charts, and gives you a link that opens in your browser.
  No account, nothing stored.</p>
  <div class="endpoint"><code>{ENDPOINT}</code><button class="copy" type="button" data-copy="{ENDPOINT}">Copy</button></div>
  <p class="small">Remote server, Streamable HTTP transport, no authentication.</p>
</div></section>

<section><div class="wrap">
  <h2>How it works</h2>
  <div class="steps">
    <div class="card"><span class="num">1</span><h3>You ask</h3><p>"Map California wildfire perimeters since 2000, colored by acreage."</p></div>
    <div class="card"><span class="num">2</span><h3>The assistant builds it</h3><p>It reads GISMap's map format, picks public data, styles layers, adds charts and checks the result against the production schema.</p></div>
    <div class="card"><span class="num">3</span><h3>You open the link</h3><p>The map loads and renders in GISMap Online in your browser. Keep refining it in the same conversation.</p></div>
  </div>
</div></section>

<section id="connect"><div class="wrap">
  <h2>Connect your client</h2>
  <div class="clients">
    <div class="card"><h3>Claude (web and desktop)</h3>
      <p>On the connectors page, select Add custom connector, paste the server URL and choose No sign-in.</p>
      <p><a href="/connect/claude/">Claude steps</a></p></div>
    <div class="card"><h3>Claude Code</h3>
      <p>Run once in your terminal:</p>
      <pre><code>claude mcp add --transport http gismap {ENDPOINT}</code></pre></div>
    <div class="card"><h3>ChatGPT</h3>
      <p>In Business, Enterprise and Edu workspaces, add it as a custom MCP server on the Plugins page.</p>
      <p><a href="/connect/chatgpt/">ChatGPT steps</a></p></div>
    <div class="card"><h3>Codex</h3>
      <p>Run once in your terminal:</p>
      <pre><code>codex mcp add gismap --url {ENDPOINT}</code></pre>
      <p><a href="/connect/codex/">Codex steps</a></p></div>
    <div class="card"><h3>VS Code</h3>
      <p>Add an HTTP server for Copilot from Chat: Open Customizations.</p>
      <p><a href="/connect/vscode/">VS Code steps</a></p></div>
    <div class="card"><h3>Cursor (now Grok Build)</h3>
      <p>Add it to <code>~/.cursor/mcp.json</code>:</p>
      <pre><code>{escape(cursor)}</code></pre>
      <p><a href="/connect/cursor/">Cursor steps</a></p></div>
  </div>
  <p class="small">Another client, or a problem connecting? See <a href="/connect/">all setup guides</a>.</p>
</div></section>

<section id="tools"><div class="wrap">
  <h2>Tools</h2>
  <p class="small">Each edit takes a complete map and returns a complete new map plus its link. There is no hidden session.
  Resources include the map, layer and chart schemas (<code>gismap://schemas/map</code>) and the production capability manifest.
  Each tool has a page with its schema, an example call and its limits: see the <a href="/tools/">tool directory</a>.</p>
  <div class="tools">{_tool_groups(tools)}</div>
</div></section>

<section id="try"><div class="wrap">
  <h2>Try these prompts</h2>
  <div class="prompts">
    <div class="prompt">Make me a map of today's earthquakes from USGS, sized by magnitude.</div>
    <div class="prompt">Show U.S. counties colored by median household income, with a bar chart of the top 10 states.</div>
    <div class="prompt">Map California's historical wildfire perimeters from 2000 to 2010, colored by acreage. Then color them by year instead.</div>
    <div class="prompt">Make a heat map of this week's earthquakes worldwide, weighted by magnitude.</div>
  </div>
  <a class="button" href="{escape(EXAMPLE_URL)}" rel="noopener">See an example map this server built</a>
  <p>Or follow a <a href="/examples/">worked example</a>: <a href="/examples/earthquakes/">earthquakes</a>, <a href="/examples/wildfires/">wildfires</a>, <a href="/examples/geojson/">a GeoJSON file</a> or <a href="/examples/arcgis-feature-services/">an ArcGIS Feature Service</a>.</p>
</div></section>

<section id="privacy"><div class="wrap">
  <h2>What it does and doesn't do</h2>
  <div class="facts">
    <div class="fact"><strong>Storage</strong>None. The map lives in the link itself.</div>
    <div class="fact"><strong>Accounts</strong>None needed. Public and anonymous.</div>
    <div class="fact"><strong>Your data URLs</strong>Never fetched by the server. Data loads in your browser.</div>
    <div class="fact"><strong>Rendering</strong>Happens in GISMap Online, not on the server. Links are reported as prepared, not verified.</div>
    <div class="fact"><strong>Logging</strong>Operational counts only. No prompts or maps are kept.</div>
    <div class="fact"><strong>Limits</strong>Public HTTPS sources only. Links up to 8,192 characters; larger maps export as JSON.</div>
  </div>
</div></section>
""")


ROBOTS = f"User-agent: *\nAllow: /\n\nSitemap: {PUBLIC}/sitemap.xml\n"
