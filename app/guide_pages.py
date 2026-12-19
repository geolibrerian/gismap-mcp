"""Server-rendered /connect/ (setup for each client) and /guides/ pages.

Setup steps change often. Each client records where its steps come from and whether we ran
them, and the page says so. Update CHECKED after reading the sources again.
"""
import json
from html import escape

from app.docs_site import FIRES, QUAKES, _article, _call, _json, _list, _rows, _tested, _text, run_tool, tool_path
from app.landing import ENDPOINT, PUBLIC, page

CHECKED = "2026-12-19"
FIRST_REQUEST = "Use GISMap to map this week's earthquakes, sized by magnitude."


def _pre(value) -> str:
    return f"<pre><code>{escape(value)}</code></pre>"


def _steps(items) -> str:
    return "<ol>" + "".join(f"<li>{_text(item)}</li>" for item in items) + "</ol>"


_MCP_SERVERS = json.dumps({"mcpServers": {"gismap": {"url": ENDPOINT}}}, indent=2)
_COPILOT = json.dumps({"mcpServers": {"gismap": {"type": "http", "url": ENDPOINT, "tools": ["*"]}}}, indent=2)
_TEAM = json.dumps({"mcpServers": {"gismap": {"type": "http", "url": ENDPOINT}}}, indent=2)
_CODEX = f'[mcp_servers.gismap]\nurl = "{ENDPOINT}"'

# short, title, description, intro, body, notes, sources (label, url), ran (what we ran ourselves, or "")
CLIENTS = {
    "claude": {
        "short": "Claude", "title": "Connect Claude to GISMap", "seo": "Connect Claude to a GIS MCP server",
        "summary": "Claude on the web and desktop, and Claude Code.",
        "description": "Add the GISMap MCP server to Claude as a custom connector, or to Claude Code with one command, then ask Claude for an interactive map.",
        "intro": "Add GISMap once as a custom connector, and Claude can make map links in any conversation where it is turned on.",
        "body": ("<h2>Claude on the web and desktop</h2>" + _steps([
            "Open the connectors page: `claude.ai/customize/connectors`.", "Select + Add, then Add custom connector.",
            f"Enter `{ENDPOINT}` and select Continue.", "Check the name, for example GISMap. Under Sign-in method, choose No sign-in.", "Select Add."])
            + "<p>On Team and Enterprise plans, an owner adds it in Organization settings, under Connectors. Members then find it on their own connectors page.</p>"
            "<h2>Use it in a chat</h2><p>Select + at the lower left of the chat, then Connectors, and make sure GISMap is on. Then ask:</p>"
            f'<blockquote class="prompt">{escape(FIRST_REQUEST)}</blockquote>'
            "<h2 id=\"claude-code\">Claude Code</h2><p>Run this in your terminal:</p>" + _pre(f"claude mcp add --transport http gismap {ENDPOINT}")
            + "<p>That adds it for you in the current project. Add <code>--scope user</code> for every project, or <code>--scope project</code> to share it with your team in <code>.mcp.json</code>:</p>" + _pre(_TEAM)
            + "<p>To check it, run <code>claude mcp get gismap</code>. The status should be Connected. Inside a session, use <code>/mcp</code>.</p>"),
        "notes": ["Claude's free plan allows one custom connector.", "In `.mcp.json`, keep `\"type\": \"http\"`. Claude Code treats an address without a type as an error.", "Claude asks before it uses a tool. GISMap's tools are read-only."],
        "sources": [("Claude custom connectors", "https://support.claude.com/en/articles/11175166-get-started-with-custom-connectors-using-remote-mcp"), ("Claude Code and MCP", "https://code.claude.com/docs/en/mcp")],
        "ran": "We ran the Claude Code commands with version 2.1.353, and the status was Connected. The web and desktop steps come from Anthropic's documentation."},
    "chatgpt": {
        "short": "ChatGPT", "title": "Connect ChatGPT to GISMap", "seo": "Connect ChatGPT to a GIS MCP server",
        "summary": "ChatGPT on the web, for Business, Enterprise and Edu workspaces.",
        "description": "Add the GISMap MCP server to ChatGPT as a custom plugin, so that it can create and style interactive maps. Includes plan limits and an option without MCP.",
        "intro": "ChatGPT adds an MCP server as a plugin. Your plan and workspace role decide whether you can do this.",
        "body": ("<h2>Before you start</h2><p>OpenAI lists custom MCP servers for Business, Enterprise and Edu workspaces, in ChatGPT on the web. An admin may need to add it or give you permission.</p>"
            "<h2>Add the server</h2>" + _steps(["Open `chatgpt.com/plugins`.", "Select the plus button, then Add custom MCP server.", "Enter GISMap as the name.",
            f"Under Connection, enter `{ENDPOINT}` as the server URL.", "Under authentication, choose No authentication.", "Read the risk warning and confirm it if you agree.", "Select Create as a plugin. Check the tools it found, then install the plugin."])
            + '<h2>Use it in a chat</h2><p>Start a new conversation, type @ and select GISMap. Then ask:</p><blockquote class="prompt">Map this week\'s earthquakes, sized by magnitude.</blockquote>'
            '<h2>Without MCP</h2><p>On other plans, ChatGPT can still write a GISMap link itself, because the whole map is in the address. Follow <a href="https://gismap.online/chatgpt-map-generator/">Create interactive maps with ChatGPT</a>. Check those links more carefully, because nothing has validated them.</p>'),
        "notes": ["After a server update, a workspace admin may need to refresh the plugin's tools.", "If ChatGPT cannot find the tools, check that the address ends in `/mcp`."],
        "sources": [("ChatGPT developer mode and MCP", "https://help.openai.com/en/articles/12584461-developer-mode-apps-and-full-mcp-connectors-in-chatgpt-beta"), ("Connect from ChatGPT", "https://developers.openai.com/apps-sdk/deploy/connect-chatgpt")],
        "ran": ""},
    "cursor": {
        "short": "Cursor (now Grok Build)", "title": "Connect Cursor or Grok Build to GISMap", "seo": "Connect Cursor to a GIS MCP server",
        "summary": "The editor and its terminal tool, with one settings file.",
        "description": "Add the GISMap MCP server to Cursor, renamed Grok Build in November 2026, with a short mcp.json file, then make interactive maps from the editor.",
        "intro": "Cursor was renamed Grok Build in November 2026. Its MCP settings are still in the .cursor folder, so the same file works under both names.",
        "body": ("<h2>Add the server</h2><p>Put this in <code>~/.cursor/mcp.json</code> for every project, or in <code>.cursor/mcp.json</code> inside one project:</p>" + _pre(_MCP_SERVERS)
            + "<p>If the file already lists other servers, add only the <code>gismap</code> entry inside <code>mcpServers</code>.</p>"
            "<h2>Check it</h2><p>Open Customize in the sidebar. GISMap should be in the list and turned on.</p>"
            f'<h2>Use it</h2><p>Ask the agent:</p><blockquote class="prompt">{escape(FIRST_REQUEST)}</blockquote><p>It asks for approval before it runs a tool. Select the arrow beside the tool name to see what it will send.</p>'),
        "notes": ["Hosted cloud agents do not read `~/.cursor/mcp.json`. Add the server in the web app for those.", "The terminal tool also reads `.cursor/mcp.json`.", "On a team plan, an admin's allowlist can block servers."],
        "sources": [("Grok Build and MCP", "https://docs.grok.com/build/agents-window/mcp")], "ran": ""},
    "vscode": {
        "short": "VS Code", "title": "Connect VS Code to GISMap", "seo": "Connect VS Code to a GIS MCP server",
        "summary": "GitHub Copilot chat in Visual Studio Code.",
        "description": "Add the GISMap MCP server to GitHub Copilot in VS Code from the Command Palette or a settings file, and check that the tools work in chat.",
        "intro": "Copilot in VS Code can use GISMap's tools in chat, which is useful when your data or code is already open in the editor.",
        "body": ("<h2>Add the server</h2>" + _steps(["In a chat session, select the Copilot harness.", "Run Chat: Open Customizations from the Command Palette, then select MCP Servers.", "Select Add Server (+), then HTTP.",
            f"Enter `{ENDPOINT}`, and `gismap` as the server ID.", "Select Global, then Copilot Global."])
            + "<p>Or put this in <code>~/.copilot/mcp-config.json</code>:</p>" + _pre(_COPILOT)
            + f'<h2>Check it</h2><p>Adding the server does not prove that chat can use it, so make a map:</p><blockquote class="prompt">{escape(FIRST_REQUEST)}</blockquote><p>You should see a GISMap tool run and get a gismap.online link back.</p>'
            "<h2>If you have a .vscode/mcp.json file</h2><p>Older setups use <code>.vscode/mcp.json</code>, with <code>servers</code> instead of <code>mcpServers</code>. Microsoft now calls that format deprecated and plans to remove it in February 2027. Use the steps above for new setups.</p>"),
        "notes": ["Your organization's Copilot policy can turn MCP servers off.", "Run MCP: List Servers to see what is configured."],
        "sources": [("MCP servers in VS Code", "https://code.visualstudio.com/docs/copilot/customization/mcp-servers"), ("MCP configuration reference", "https://code.visualstudio.com/docs/agents/reference/mcp-configuration")], "ran": ""},
    "codex": {
        "short": "Codex", "title": "Connect Codex to GISMap", "seo": "Connect OpenAI Codex to a GIS MCP server",
        "summary": "The Codex command line, editor extension and ChatGPT desktop app.",
        "description": "Add the GISMap MCP server to OpenAI Codex with one command or two lines of config.toml, and use it from the command line, editor or desktop app.",
        "intro": "Codex can use GISMap to turn a dataset or a result you are working on into a map link.",
        "body": ("<h2>Command line</h2>" + _pre(f"codex mcp add gismap --url {ENDPOINT}") + "<p>Or add this to <code>~/.codex/config.toml</code>:</p>" + _pre(_CODEX)
            + "<p>To check it, run <code>codex mcp list</code>, or type <code>/mcp</code> in a session.</p>"
            "<h2>Editor extension and ChatGPT desktop app</h2>" + _steps(["In the extension, open the gear menu. In the desktop app, open Settings.", "Select MCP servers, then Add server.", f"Enter `gismap` as the name, choose Streamable HTTP, and enter `{ENDPOINT}`.", "Save, then select Restart."])
            + '<h2>Use it</h2><blockquote class="prompt">Use GISMap to map the GeoJSON file at &lt;public HTTPS address&gt;, colored by its population field.</blockquote><p>The file must be at a public address. GISMap cannot read files in your project folder.</p>'),
        "notes": ["GISMap needs no sign-in, so you can skip `codex mcp login`.", "For briefings and tours, which this server cannot make, install the GISMap skill from gismap.online/skills/."],
        "sources": [("Codex and MCP", "https://learn.chatgpt.com/docs/extend/mcp?surface=cli")], "ran": ""},
}

# From each project's README on CHECKED. name, url, good for, runs, needs, caution
SERVERS = [
    ("GISMap", "/", "Making an interactive map or chart to share, from public data", "Hosted. Nothing to install", "No account or key", "Does not analyze data, look up addresses or read private data"),
    ("Mapbox", "https://github.com/mapbox/mcp-server", "Finding addresses and places, routes, travel times and areas within reach", "Hosted, or on your computer", "A Mapbox access token", "Uses your Mapbox account"),
    ("OpenStreetMap", "https://github.com/jagan-shanmugam/open-streetmap-mcp", "Finding places and directions, and exploring a neighborhood", "On your computer", "A Python tool runner (uvx)", "A community project"),
    ("GIS MCP", "https://github.com/mahdin75/gis-mcp", "Analysis: buffers, overlays, projections, rasters and spatial statistics", "On your computer, or in Docker", "Python", "A community project, marked beta"),
    ("QGIS MCP", "https://github.com/jjsantos01/qgis_mcp", "Working in a QGIS project on your own computer", "On your computer, inside QGIS", "QGIS 3 and a plugin", "Can run any Python code in QGIS. Save your work first"),
]
_FIRE = FIRES["layers"][0]
# Valid, but the publisher hides this layer at the opening zoom, so it opens blank.
BLANK = {**FIRES, "layers": [{key: value for key, value in _FIRE.items() if key != "ignoreServiceScaleRange"}]}
BIG = {**FIRES, "title": "California's largest fires, 2000 to 2010", "layers": [
    {**_FIRE, "title": "Fires of 10,000 acres or more", "where": _FIRE["where"] + " AND GIS_ACRES >= 10000 AND STATE = 'CA'"}]}
FIRE_CHART = {"type": "column", "title": "Acres burned by year", "layer": 0, "dimension": "YEAR_",
              "measure": {"field": "GIS_ACRES", "aggregation": "sum"}}
# The calls in the workflow guide that should draw, in order.
WORKFLOW = [("gismap_create_map", {"config": FIRES}), ("gismap_create_map", {"config": BIG}),
            ("gismap_create_chart", {"config": BIG, "chart": FIRE_CHART})]


def connect_page(key) -> str:
    item = CLIENTS[key]
    sources = ", ".join(f'<a href="{escape(url)}">{escape(label)}</a>' for label, url in item["sources"])
    others = " &middot; ".join(f'<a href="/connect/{other}/">{escape(entry["short"])}</a>' for other, entry in CLIENTS.items() if other != key)
    ran = item["ran"] or "The steps come from the client's own documentation. We have not run them ourselves."
    body = (f'<h1>{escape(item["title"])}</h1><p class="lede">{escape(item["intro"])}</p>'
            f'<p>The address is <code>{ENDPOINT}</code>. It needs no account, key or sign-in.</p>{item["body"]}'
            f'<h2>Good to know</h2>{_list(item["notes"])}'
            '<h2>What to expect</h2><p>You get a link that opens the map in GISMap Online. The server checks how the map is written, not the data, so open the link before you rely on it. '
            'Try the <a href="/examples/">worked examples</a> next, or see <a href="/connect/#trouble">fixes for common problems</a>.</p>'
            f'<p class="small">{escape(ran)} Checked <time datetime="{CHECKED}">{CHECKED}</time> against: {sources}. Menus can change.</p><p>Other clients: {others}</p>')
    return _article(f"/connect/{key}/", "Setup", item["title"], item["description"], body, [("Connect", "/connect/")], item["seo"])


def connect_index() -> str:
    items = "".join(f'<li><a href="/connect/{key}/">{escape(item["short"])}</a><span>{escape(item["summary"])}</span></li>' for key, item in CLIENTS.items())
    body = (f'<h1>Connect your AI assistant</h1><p class="lede">Add one address, and your assistant can make interactive maps.</p>{_pre(ENDPOINT)}<ul class="links">{items}</ul>'
            f'<h2>Another MCP client</h2>{_rows(("Setting", "Value"), [("Address", f"<code>{ENDPOINT}</code>"), ("Transport", "Streamable HTTP, sometimes called HTTP"), ("Authentication", "None")])}'
            '<p>GISMap has no local version to install. A client that only runs local servers needs a bridge to remote ones.</p>'
            f'<h2 id="trouble">Common problems</h2>{_rows(("What you see", "What to do"), [
                ("The client cannot connect", "Check that the address starts with https and ends in <code>/mcp</code>. At work, a network filter or an admin policy may block it."),
                ("It asks for a key or sign-in", "Choose no authentication. GISMap has no accounts."),
                ("Opening the address in a browser shows this website", "That is expected. The address is for MCP clients."),
                ("The assistant writes a link without using a tool", "Ask it to use GISMap, and check that the server is turned on in that chat."),
                ("The map opens, but a layer is missing", "The data may be private, offline or blocked for other websites. Open the layer&#39;s own address to check."),
                ("The server answers 429", "Too many requests at once. Wait a second and try again."),
            ])}<p>Still stuck? See <a href="https://gismap.online/support/">support</a>.</p>')
    return page(path="/connect/", title="Connect an AI assistant to a GIS MCP server", description="Set up the GISMap MCP server in Claude, ChatGPT, Cursor, VS Code or Codex. One address, no account or key, plus fixes for common connection problems.",
                crumbs=[("Connect", "/connect/")], schema={"@type": "ItemList", "name": "Connect an AI assistant to GISMap", "itemListElement": [
                    {"@type": "ListItem", "position": i, "name": item["short"], "url": f"{PUBLIC}/connect/{key}/"} for i, (key, item) in enumerate(CLIENTS.items(), 1)]},
                body=f'<section class="doc"><div class="wrap prose">{body}</div></section>')


async def servers_guide(tools) -> str:
    result = await run_tool(tools["gismap_create_map"], {"config": QUAKES})
    rows = [(f'<a href="{escape(url)}">{escape(name)}</a>', escape(good), escape(runs), escape(needs), escape(caution)) for name, url, good, runs, needs, caution in SERVERS]
    title = GUIDES["geospatial-mcp-servers"]["title"]
    body = (f'<h1>{title}</h1><p class="lede">Geospatial MCP servers do very different jobs. Choose by the result you need: a place, an analysis, a QGIS project or a map to share.</p>'
            '<p>We make GISMap, one of the servers here. We read the other projects\' own descriptions but have not tested them. This is a short list, not a full directory.</p>'
            f'<h2>Compare by job</h2>{_rows(("Server", "Good for", "Where it runs", "Needs", "Know first"), rows)}'
            '<h2>Four questions to ask</h2><h3>What comes back?</h3><p>Some servers return numbers or coordinates, some change a project on your computer, and some return a map. If someone else must see the result, a server that returns a link or file saves a step.</p>'
            '<h3>Where does your data go?</h3><p>A local server can read your files without uploading them, but the assistant still sees what the tools return. With a hosted server, read what it stores. GISMap stores nothing: the map, including the data addresses, is in the link.</p>'
            '<h3>What can it change?</h3><p>A server that runs code or edits projects can also break things. Look for tools marked read-only, keep approval prompts on, and work on a copy.</p>'
            '<h3>How will you check the answer?</h3><p>Ask for something you can verify. An assistant can call the right tool with the wrong field or projection and still sound sure.</p>'
            '<h2>Use two together</h2><p>These servers can work in one conversation. For example, an analysis server can work out which areas matter and you can publish the result as GeoJSON at a public address. GISMap can then turn that address into a styled map. GISMap cannot read the first server\'s local files.</p>'
            f'<h2>Try a server in one request</h2><p>A good first test needs no setup and is easy to check. For a map-making server, try:</p><blockquote class="prompt">Show me this week\'s earthquakes, sized by magnitude.</blockquote><p>With GISMap connected, the assistant calls <a href="{tool_path("gismap_create_map")}"><code>gismap_create_map</code></a> and returns this map. Compare it with the <a href="https://earthquake.usgs.gov/earthquakes/map/">USGS map</a>.</p>'
            f'<p><a class="button" href="{escape(result["shareUrl"])}">Open this map</a></p><p>To repeat it, <a href="/connect/">connect your assistant</a>.</p>'
            f'<p class="small">Server details read from each project\'s page on <time datetime="{CHECKED}">{CHECKED}</time>.</p>{_tested()}')
    return _article("/guides/geospatial-mcp-servers/", "Guide", title, GUIDES["geospatial-mcp-servers"]["description"], body, [("Guides", "/guides/")], GUIDES["geospatial-mcp-servers"]["seo"])


async def workflow_guide(tools) -> str:
    blank = (await run_tool(tools["gismap_create_map"], {"config": BLANK}))["shareUrl"]
    links = [(await run_tool(tools[name], arguments))["shareUrl"] for name, arguments in WORKFLOW]
    button = lambda link, label: f'<p><a class="button" href="{escape(link)}">{label}</a></p>'
    layer = _FIRE["url"]
    tool = f'<a href="{tool_path("gismap_create_map")}"><code>gismap_create_map</code></a>'
    title = GUIDES["ai-mapping-workflows"]["title"]
    body = (f'<h1>{title}</h1><p class="lede">An AI assistant can return a map link in seconds. The link can be valid and the map still blank, or drawn and still the wrong answer. This example has both problems, and shows how to find and fix them.</p>'
            '<h2>1. Start with a question</h2><p>Say what the reader should learn, not only which data to use.</p><blockquote class="prompt">Where did California\'s largest wildfires burn between 2000 and 2010?</blockquote>'
            f'<h2>2. Read the data before mapping it</h2><p>Ask the assistant to open the layer\'s description and list its fields, or do it yourself: <a href="{escape(layer)}?f=pjson">the fire layer\'s description</a>. Here the year is in <code>YEAR_</code> and the size is in <code>GIS_ACRES</code>. Both must be spelled exactly like that.</p><p>The GISMap server does not read the data, so it cannot catch a wrong field name.</p>'
            f'<h2>3. Make the first map</h2><p>The assistant calls {tool} with the fields it found:</p>{_call("gismap_create_map", {"config": BLANK})}{button(blank, "Open the first map")}'
            '<h2>4. Open it, and find the first problem</h2><p>The map is blank. The server accepted the request, because nothing in it is wrong. But this publisher hides the layer when the map is zoomed out further than 1:12,500,000, and the map opens just beyond that. The Layers panel says so.</p>'
            '<p>This is why the server says a map is <code>prepared</code> and not that it was drawn. Someone, or an agent that can use a browser, has to look.</p>'
            f'<h2>5. Fix what does not draw</h2><blockquote class="prompt">The fires are hidden at this zoom. Show them at every zoom level.</blockquote><p>The assistant adds one setting to the layer and calls {tool} again:</p>{_json({"ignoreServiceScaleRange": True})}{button(links[0], "Open the map with fires")}'
            '<h2>6. Ask whether it answers the question</h2><p>Now it draws, but it shows 3,112 fires. The question was about the largest ones. Only 120 of them burned 10,000 acres or more.</p><p>Select the largest shape and there is another surprise. It is the Biscuit fire of 2002, at about 501,000 acres, and its <code>STATE</code> field says it started in Oregon. The file is called California fires, but it includes a few that crossed the border. Filter for both:</p>'
            f'<blockquote class="prompt">Show only fires of 10,000 acres or more that started in California.</blockquote>{_json({"where": BIG["layers"][0]["where"]})}{button(links[1], "Open the map of the largest fires")}<p>That leaves 119 fires. You chose the cutoff, so tell the reader what it is. Here it is in the layer\'s title.</p>'
            f'<h2>7. Add a second view, and check a number</h2><blockquote class="prompt">Add a chart of the acres burned each year.</blockquote><p><a href="{tool_path("gismap_create_chart")}"><code>gismap_create_chart</code></a> adds the chart, and your browser calculates it. Check at least one value against the source. In this data the largest year is 2008, with 40 fires and about 1.11 million acres.</p>{button(links[2], "Open the map and chart")}'
            f'<h2>8. Share it with its limits</h2><p>Before you send the link:</p>{_list(["Open it in a private window, as a reader would.", "Check the title, legend and units.", "Name the publisher. Here it is CAL FIRE, with its partner agencies.", "Say what was left out. Here, fires under 10,000 acres and fires that started in other states are missing from the map and the chart."])}'
            '<h2>A prompt you can reuse</h2><blockquote class="prompt">Map &lt;question&gt; using &lt;layer address&gt;. First read the layer\'s description and tell me the fields, units, zoom limits and missing-value codes. Make the map, then list what you checked and what you could not check.</blockquote>'
            f'<p>More maps to copy: <a href="/examples/">worked examples</a>. Not connected yet? <a href="/connect/">Connect your assistant</a>.</p><p class="small">Fire counts and acres queried from the service on <time datetime="{CHECKED}">{CHECKED}</time>. Data: <a href="{escape(layer)}">California Historic Fire Perimeters</a>.</p>{_tested()}')
    return _article("/guides/ai-mapping-workflows/", "Guide", title, GUIDES["ai-mapping-workflows"]["description"], body, [("Guides", "/guides/")], GUIDES["ai-mapping-workflows"]["seo"])


GUIDES = {
    "geospatial-mcp-servers": {"title": "How to choose a geospatial MCP server", "seo": "Geospatial MCP servers compared", "render": servers_guide,
        "description": "Compare geospatial MCP servers by the job they do: finding places, GIS analysis, working in QGIS or sharing maps, with questions to ask before you connect."},
    "ai-mapping-workflows": {"title": "Make a map with AI, and check that it is right", "seo": "AI mapping workflow with a real example", "render": workflow_guide,
        "description": "An AI mapping workflow on real wildfire data: read the fields, find out why a valid map opens blank, fix it, check a number and share it with its limits."},
}


def guides_index() -> str:
    items = "".join(f'<li><a href="/guides/{key}/">{escape(item["title"])}</a><span>{escape(item["description"])}</span></li>' for key, item in GUIDES.items())
    body = (f'<h1>Guides to AI mapping</h1><p class="lede">Choose the right tools, and make maps you can trust.</p><ul class="links">{items}</ul>'
            '<p>For single requests with their tool calls, see the <a href="/examples/">examples</a>. For maps without MCP, see the <a href="https://gismap.online/guides/ai-agents/">agent guide on GISMap Online</a>.</p>')
    return page(path="/guides/", title="Guides to AI mapping with MCP", description="Guides to mapping with AI assistants: how to choose a geospatial MCP server, and a workflow for making a map and checking that it is right.",
                crumbs=[("Guides", "/guides/")], schema={"@type": "ItemList", "name": "AI mapping guides", "itemListElement": [
                    {"@type": "ListItem", "position": i, "name": item["title"], "url": f"{PUBLIC}/guides/{key}/"} for i, (key, item) in enumerate(GUIDES.items(), 1)]},
                body=f'<section class="doc"><div class="wrap prose">{body}</div></section>')


async def build_pages(tools) -> dict[str, str]:
    pages = {"/connect/": connect_index(), "/guides/": guides_index()}
    pages |= {f"/connect/{key}/": connect_page(key) for key in CLIENTS}
    for key, item in GUIDES.items():
        pages[f"/guides/{key}/"] = await item["render"](tools)
    return pages
