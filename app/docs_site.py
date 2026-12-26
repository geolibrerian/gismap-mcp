"""Server-rendered documentation for mcp.gismap.online: /docs/, /tools/, /examples/,
/llms.txt, /capabilities.json and the sitemap.

Tool pages are built from the registered MCP tools: names, titles, summaries, parameters and
schemas come from the definitions clients see, and sample responses come from running the tool
when the page is first asked for. TOOL_NOTES adds only what a definition cannot say. A tool
without notes still gets a page. No page needs JavaScript to be read.
"""
import asyncio
import inspect
import json
from html import escape

from app import __version__
from app.landing import ENDPOINT, PUBLIC, page
from app.service import build

REPO = "https://github.com/geolibrerian/gismap-mcp"
# When every map link on these pages was last opened in a browser without an issue, and with
# which server. tests/test_production.py opens them; update both after it passes.
TESTED = ("2026-12-19", "0.3.0")

QUAKES = {"version": 1, "title": "Earthquakes, past week", "basemap": "gray-vector", "layers": [
    {"type": "geojson", "url": "https://earthquake.usgs.gov/earthquakes/feed/v1.0/summary/all_week.geojson",
     "title": "USGS earthquakes", "renderer": {"type": "graduated-symbols", "field": "mag"}}]}
FIRES = {"version": 1, "title": "California fires, 2000 to 2010", "basemap": "gray-vector",
         "camera": {"center": [-120, 37.5], "zoom": 5}, "legend": True, "layers": [
    {"type": "feature", "url": "https://services1.arcgis.com/jUJYIo9tSA7EHvfZ/ArcGIS/rest/services/California_Historic_Fire_Perimeters/FeatureServer/0",
     "title": "Fire perimeters", "where": "YEAR_ >= 2000 AND YEAR_ <= 2010", "ignoreServiceScaleRange": True,
     "renderer": {"type": "choropleth", "field": "GIS_ACRES", "method": "quantile", "classes": 5, "ramp": "reds"}}]}
STATES = {"version": 1, "title": "U.S. population density", "basemap": "gray-vector",
          "camera": {"center": [-96, 38], "zoom": 3.5}, "legend": True, "layers": [
    {"type": "geojson", "url": "https://raw.githubusercontent.com/PublicaMundi/MappingAPI/master/data/geojson/us-states.json",
     "title": "People per square mile", "renderer": {"type": "choropleth", "field": "density", "method": "quantile", "classes": 5, "ramp": "blues"}}]}
CORN = {"version": 1, "title": "Corn sales by county", "basemap": "gray-vector", "legend": True, "layers": [
    {"type": "feature", "url": "https://services.arcgis.com/P3ePLMYs2RVChkJx/ArcGIS/rest/services/Corn/FeatureServer/0",
     "title": "Corn sales in dollars",
     "renderer": {"type": "choropleth", "field": "CORN_SALES_IN_DOLLARS", "method": "quantile", "classes": 5, "ramp": "greens", "exclude": [-1]}}]}
FIRE_LAYER = FIRES["layers"][0]
CALIFORNIA_QUAKES = {**QUAKES, "camera": {"center": [-120, 37.5], "zoom": 5.5}}
HEAT = {"type": "heatmap", "field": "mag"}
QUAKE_CHART = {"type": "histogram", "title": "Magnitudes", "layer": 0, "measure": "mag"}

# What a successful map-building tool returns. tests/test_docs_site.py checks the keys.
MAP_OUTPUT = {
    "status": "`prepared`: the map was checked and a link was made.",
    "executionStatus": "`not_opened`: the server never loads or draws the map.",
    "target": "The site that opens the link.",
    "shareUrl": "The map link to give to the user.",
    "config": "The complete map configuration. Send it back to make the next change.",
    "layersConfigured": "How many layers the map has.",
    "chartsConfigured": "How many charts the map has.",
    "requiresBrowser": "Always true: a browser draws the map.",
    "serverStorageUsed": "Always false: the map is in the link.",
    "warnings": "What was not checked, and anything that may draw differently than asked.",
}
MAP_LIMITS = ["The server does not open the dataset, so it cannot tell whether a field name is misspelled or the data is reachable.",
              "Layers must be public HTTPS addresses without passwords, tokens or keys.",
              "A link can be up to 8,192 characters. For larger maps, use `gismap_export_config`."]

TOOL_NOTES = {
    "gismap_create_map": {
        "heading": "Create an interactive map", "uses": ["Turn a request and a public dataset into a map link", "Start a map that you will refine over several requests"],
        "requests": ["Show me this week's earthquakes, sized by magnitude.", "Map California's fire perimeters from 2000 to 2010, colored by acreage."],
        "call": {"config": QUAKES}, "output": MAP_OUTPUT, "limits": MAP_LIMITS,
        "related": ["gismap_style_layer", "gismap_add_layer", "gismap_create_chart", "gismap_validate_config"]},
    "gismap_add_layer": {
        "heading": "Add a layer to a map", "uses": ["Put a second dataset on an existing map, as context or for comparison"],
        "requests": ["Add California's fire perimeters from 2000 to 2010 to the earthquake map."],
        "call": {"config": CALIFORNIA_QUAKES, "layer": FIRE_LAYER}, "output": MAP_OUTPUT,
        "limits": ["The new layer is drawn on top of the others.", "A map can have up to 10 layers.", "3D shapes (`view3d`) need the default map engine, so a heat map on the same map opens as plain points.", *MAP_LIMITS[:2]],
        "related": ["gismap_create_map", "gismap_style_layer"]},
    "gismap_style_layer": {
        "heading": "Style a map layer", "uses": ["Color areas by a number, such as acreage or income", "Size points by value", "Turn points into a heat map", "Draw points as pictures, such as trees, animals or fire trucks"],
        "requests": ["Make it a heat map instead.", "Color the fires by year."],
        "call": {"config": QUAKES, "layer_index": 0, "renderer": HEAT}, "output": MAP_OUTPUT,
        "limits": ["Heat map links add `?engine=arcgis`, because the default map engine cannot draw heat maps.", "Marker pictures work on point layers only. `gismap_get_skill` lists their names.", "Raw ArcGIS renderer JSON is refused. Use the declarative style types.", MAP_LIMITS[0]],
        "related": ["gismap_create_map", "gismap_get_capabilities"]},
    "gismap_set_view": {
        "heading": "Set the map view", "uses": ["Open the map on a chosen place", "Tilt or rotate the map", "Go back to fitting all the data"],
        "requests": ["Center the map on Southern California."],
        "call": {"config": QUAKES, "camera": {"center": [-117.5, 34], "zoom": 7}}, "output": MAP_OUTPUT,
        "limits": ["The whole view is replaced, so send every value you want to keep.", "Place names are not looked up. The assistant supplies the coordinates."],
        "related": ["gismap_create_map"]},
    "gismap_create_chart": {
        "heading": "Add a chart to a map", "uses": ["Show how values are spread with a histogram", "Compare categories with bars, columns or a donut", "Show a trend over dates with a line or area chart"],
        "requests": ["Add a histogram of the magnitudes."],
        "call": {"config": QUAKES, "chart": QUAKE_CHART}, "output": MAP_OUTPUT,
        "limits": ["The browser calculates the chart, so the response contains no values.", "Every type except histogram and kpi needs a `dimension` field.", "A map can have up to 6 charts."],
        "related": ["gismap_create_map", "gismap_style_layer"]},
    "gismap_validate_config": {
        "heading": "Validate a map", "uses": ["Check a draft map before making a link", "Find out which part of a map is refused"],
        "requests": ["Check this map configuration for mistakes."],
        "call": {"config": {"version": 1, "layers": [{"url": "http://example.com/data.geojson"}]}},
        "output": {"valid": "True or false.", "config": "The accepted configuration, when valid.", "executionStatus": "`not_opened`, when valid.", "error": "An error code and message, when not valid."},
        "limits": [MAP_LIMITS[0], "It reports the first problem, not all of them."],
        "related": ["gismap_create_map", "gismap_get_capabilities"]},
    "gismap_generate_share_url": {
        "heading": "Make a map link", "uses": ["Turn a map configuration you edited by hand into a link"],
        "requests": ["Give me a link for this map JSON."],
        "call": {"config": STATES}, "output": MAP_OUTPUT, "limits": ["Anyone with the link can read the configuration inside it.", *MAP_LIMITS],
        "related": ["gismap_create_map", "gismap_export_config"]},
    "gismap_export_config": {
        "heading": "Export a map as JSON", "uses": ["Save a map as a file", "Keep a map that is too large for a link"],
        "requests": ["Give me the map as a JSON file."],
        "call": {"config": QUAKES},
        "output": {"filename": "A suggested file name.", "mediaType": "`application/json`.", "config": "The validated map configuration.", "serverStorageUsed": "Always false: nothing is saved or uploaded."},
        "limits": ["The JSON is in the response. The assistant or the user has to save it."],
        "related": ["gismap_generate_share_url", "gismap_validate_config"]},
    "gismap_describe": {
        "heading": "Describe the server", "uses": ["Find out what the server is for and where the map schema is"],
        "requests": ["What can the GISMap server do?"], "call": {},
        "output": {"application": "The product name.", "target": "The site that opens the maps.", "mode": "Which tool set is enabled.", "liveControl": "Whether live control of an open map is enabled.", "persistentStorage": "Always false.", "schema": "The resource that holds the map schema."},
        "limits": ["It does not list datasets. Use `gismap_get_examples`."], "related": ["gismap_get_capabilities", "gismap_get_skill"]},
    "gismap_get_capabilities": {
        "heading": "Get map capabilities", "uses": ["Check that a layer type, style or basemap exists before using it"],
        "requests": ["Which map styles does GISMap support?"],
        "output": {"production": "The capability document from gismap.online, with `stale` saying whether it is an older copy.", "mcp": "The same answer as `gismap_describe`."},
        "limits": ["It includes features of the website that this server cannot run, such as analysis and briefings."], "related": ["gismap_describe", "gismap_get_examples"]},
    "gismap_get_examples": {
        "heading": "Get example maps and datasets", "uses": ["Find a public dataset that is known to open in GISMap Online"],
        "requests": ["What example datasets does GISMap have?"],
        "output": {"data": "The example catalog from gismap.online.", "stale": "True when it is an older copy."},
        "limits": ["It is a fixed catalog, not a data search."], "related": ["gismap_create_map", "gismap_get_capabilities"]},
    "gismap_get_skill": {
        "heading": "Get the map-building guide", "uses": ["Give an assistant the full instructions for building GISMap links"],
        "requests": ["Read the GISMap guide, then make the map."],
        "output": {"data": "The text of gismap.online/llms.txt.", "stale": "True when it is an older copy."},
        "limits": ["It also describes features that need links written by hand, such as tours and briefings."], "related": ["gismap_get_capabilities", "gismap_describe"]},
}

EXAMPLES = {
    "earthquakes": {
        "title": "Map live earthquakes with an AI assistant", "seo": "Earthquake map with AI and MCP",
        "description": "Ask an AI assistant for a live USGS earthquake map, then turn it into a heat map and add a chart. Includes each prompt, MCP tool call and map link.",
        "intro": "Start with one request, then refine the same map twice. The USGS feed covers the past seven days, so the map is different each time you open it.",
        "steps": [("Show me this week's earthquakes, sized by magnitude.", "gismap_create_map", {"config": QUAKES}),
                  ("Make it a heat map instead.", "gismap_style_layer", {"config": QUAKES, "layer_index": 0, "renderer": HEAT}),
                  ("Go back to the sized points and add a histogram of the magnitudes.", "gismap_create_chart", {"config": QUAKES, "chart": QUAKE_CHART})],
        "notes": ["Each change sends the whole map back, so you can return to an earlier version at any time.", "The heat map shows where recorded earthquakes cluster. It is not a hazard map.", "Magnitudes can be revised by USGS after an event."],
        "source": ("USGS earthquake feed", QUAKES["layers"][0]["url"])},
    "wildfires": {
        "title": "Map historical wildfires with an AI assistant", "seo": "Wildfire map with AI and MCP",
        "description": "Build a map of California wildfire perimeters with an AI assistant: filter by year, color by acreage, then recolor by year. Includes the MCP calls and links.",
        "intro": "This example filters a large public dataset, then changes how it is colored without starting over.",
        "steps": [("Map California's historical wildfire perimeters from 2000 to 2010, colored by acreage.", "gismap_create_map", {"config": FIRES}),
                  ("Color them by year instead.", "gismap_style_layer", {"config": FIRES, "layer_index": 0, "renderer": {"type": "categories", "field": "YEAR_", "maxCategories": 11}})],
        "notes": ["The publisher hides this layer when the map is zoomed out. `ignoreServiceScaleRange` shows it anyway. Without it, the map opens blank.", "The `where` filter runs at the data's publisher, so only matching fires are downloaded.", "Field names such as `GIS_ACRES` and `YEAR_` come from the dataset. They must match exactly.", "These are past fires, not current incidents. Do not use the map for emergency decisions."],
        "source": ("California Historic Fire Perimeters, CAL FIRE and partners", FIRE_LAYER["url"])},
    "geojson": {
        "title": "Map a GeoJSON file with an AI assistant", "seo": "Map a GeoJSON file with AI and MCP",
        "description": "Give an AI assistant the address of any public GeoJSON file and get an interactive, styled map link back. Includes the prompt, MCP tool call and result.",
        "intro": "Any GeoJSON file on the public web can be a map layer, as long as its host lets other websites read it.",
        "steps": [("Map this GeoJSON file and color the states by density: " + STATES["layers"][0]["url"], "gismap_create_map", {"config": STATES})],
        "notes": ["The file's host must send a CORS header that allows gismap.online to read it. GitHub's raw file addresses do.", "Set `type` to `geojson` when the address does not end in .geojson, as here.", "A file on your own computer has no public address. Open it in the GISMap Online app instead.", "This sample file is widely used in mapping tutorials, and its densities are out of date."],
        "source": ("us-states.json, PublicaMundi MappingAPI", STATES["layers"][0]["url"])},
    "arcgis-feature-services": {
        "title": "Map an ArcGIS Feature Service with an AI assistant", "seo": "ArcGIS FeatureServer and MCP",
        "description": "Use an ArcGIS FeatureServer layer with an AI assistant through MCP: style a public service by one of its fields and get a map link, without an API key.",
        "intro": "Give the assistant the address of a public FeatureServer layer. It needs the layer number at the end, such as /FeatureServer/0.",
        "steps": [("Map corn sales by county from this service, and leave out counties that did not disclose a figure: " + CORN["layers"][0]["url"], "gismap_create_map", {"config": CORN})],
        "notes": ["Open the layer's address in a browser to see its fields.", "This service stores -1 where a county's sales were not disclosed. `exclude` keeps those counties out of the color classes and draws them as no data.", "The service must be public. Services that need a sign-in or token are not supported by the MCP server."],
        "source": ("Corn FeatureServer, ArcGIS Online", CORN["layers"][0]["url"])},
}


def slug(name: str) -> str:
    return name.removeprefix("gismap_").replace("_", "-")


def tool_path(name: str) -> str:
    return f"/tools/{slug(name)}/"


def _text(value: str) -> str:
    """Escape, with `code` in backticks."""
    parts = escape(value).split("`")
    return "".join(f"<code>{part}</code>" if i % 2 else part for i, part in enumerate(parts))


def _json(value) -> str:
    return f"<pre><code>{escape(json.dumps(value, indent=2, ensure_ascii=False))}</code></pre>"


def _list(items) -> str:
    return "<ul>" + "".join(f"<li>{_text(item)}</li>" for item in items) + "</ul>"


def _rows(head, rows) -> str:
    cells = "".join(f"<th scope=\"col\">{escape(item)}</th>" for item in head)
    body = "".join("<tr>" + "".join(f"<td>{cell}</td>" for cell in row) + "</tr>" for row in rows)
    return f'<div class="table"><table><thead><tr>{cells}</tr></thead><tbody>{body}</tbody></table></div>'


def _tested() -> str:
    return (f'<p class="small">Map links on this page last opened in a browser on <time datetime="{TESTED[0]}">{TESTED[0]}</time>, '
            f"with server version {TESTED[1]}. This page was generated by version {escape(__version__)}.</p>")


def _call(name, arguments) -> str:
    return _json({"name": name, "arguments": arguments})


async def run_tool(tool, arguments):
    result = tool.fn(**arguments)
    return await result if inspect.isawaitable(result) else result


def _tool_links(tools) -> str:
    return "<ul class=\"links\">" + "".join(
        f'<li><a href="{tool_path(name)}">{escape(tool.title or name)}</a><span><code>{escape(name)}</code>. {escape(summary(tool))}</span></li>'
        for name, tool in tools.items()) + "</ul>"


def summary(tool) -> str:
    return (tool.description or "").strip().split("\n")[0]


def detail(tool) -> str:
    return " ".join((tool.description or "").strip().split("\n")[1:]).strip()


def _article(path, kind, title, description, body, crumbs, seo=None) -> str:
    return page(path=path, title=seo or title, description=description, crumbs=[*crumbs, (title, path)],
                schema={"@type": "TechArticle", "headline": title, "description": description, "url": PUBLIC + path,
                        "about": "Model Context Protocol server for interactive maps"},
                body=f'<section class="doc"><div class="wrap prose"><div class="eyebrow">{escape(kind)}</div>{body}</div></section>')


async def tool_page(name, tool, tools) -> str:
    notes = TOOL_NOTES.get(name, {})
    heading = notes.get("heading") or tool.title or name
    schema = tool.parameters
    required = set(schema.get("required", []))
    inputs = [(f"<code>{escape(key)}</code>", escape(str(spec.get("type", "any"))), "Yes" if key in required else "No", _text(spec.get("description", "")))
              for key, spec in schema.get("properties", {}).items()]
    body = [f"<h1>{escape(heading)}</h1><p class=\"lede\"><code>{escape(name)}</code> {_text(summary(tool))}</p><p>{_text(detail(tool))}</p>"]
    if notes.get("uses"):
        body.append("<h2>When to use it</h2>" + _list(notes["uses"]))
    if notes.get("requests"):
        body.append("<h2>Example requests</h2>" + "".join(f'<blockquote class="prompt">{escape(text)}</blockquote>' for text in notes["requests"]))
    body.append("<h2>Input</h2>" + (_rows(("Name", "Type", "Required", "Description"), inputs) if inputs else "<p>None.</p>"))
    body.append(f"<details><summary>Input schema (JSON)</summary>{_json(schema)}</details>")
    body.append("<h2>Output</h2>")
    if notes.get("output"):
        body.append(_rows(("Name", "Description"), [(f"<code>{escape(key)}</code>", _text(text)) for key, text in notes["output"].items()]))
    if tool.output_schema:
        body.append(f"<details><summary>Output schema (JSON)</summary>{_json(tool.output_schema)}</details>")
    if "call" in notes:
        result = await run_tool(tool, notes["call"])
        body.append(f"<h2>Example</h2><h3>Call</h3>{_call(name, notes['call'])}<h3>Response</h3>{_json(result)}")
        if "shareUrl" in result:
            body.append(f'<p><a class="button" href="{escape(result["shareUrl"])}">Open this map</a></p>')
    if notes.get("limits"):
        body.append("<h2>Limits</h2>" + _list(notes["limits"]))
    related = {item: tools[item] for item in notes.get("related", []) if item in tools}
    if related:
        body.append("<h2>Related tools</h2>" + _tool_links(related))
    body.append(f'<p><a href="/connect/">Connect your assistant</a> to use this tool. No account is needed.</p>{_tested()}')
    description = f"{heading} with the GISMap MCP server. {summary(tool)}"
    if len(description) < 110:
        description += " Inputs, outputs, examples and limits."
    return _article(tool_path(name), "MCP tool", heading, description, "".join(body), [("Tools", "/tools/")], f"{heading}: {name}")


READ_ONLY = "Every tool is read-only: it returns a new map or document and changes nothing."

def tools_index(tools) -> str:
    body = (f'<h1>GIS MCP tools</h1><p class="lede">The {len(tools)} tools an AI assistant can call to create, style, check and share interactive maps.</p>'
            "<p>These pages are generated from the tool definitions the server sends to clients, so they match the version you connect to. "
            f"{READ_ONLY if all(tool.annotations and tool.annotations.readOnlyHint for tool in tools.values()) else ''}</p>"
            f"{_tool_links(tools)}<h2>A typical conversation</h2>"
            "<ol><li><code>gismap_create_map</code> makes the first map and its link.</li><li><code>gismap_style_layer</code>, <code>gismap_add_layer</code> and <code>gismap_create_chart</code> refine it. The assistant sends the whole map back each time.</li><li>You open the link. The earlier links still work.</li></ol>"
            '<p>See it step by step in the <a href="/examples/">examples</a>, or read the <a href="/docs/">developer documentation</a>.</p>')
    return page(path="/tools/", title="GIS MCP tools for AI agents", description="The tools in the GISMap MCP server for creating, styling, validating and sharing interactive maps, with schemas, example calls, responses and limits.",
                crumbs=[("Tools", "/tools/")], schema={"@type": "ItemList", "name": "GISMap MCP tools", "itemListElement": [
                    {"@type": "ListItem", "position": i, "name": name, "url": PUBLIC + tool_path(name)} for i, name in enumerate(tools, 1)]},
                body=f'<section class="doc"><div class="wrap prose">{body}</div></section>')


async def example_page(key, tools) -> str:
    item = EXAMPLES[key]
    steps = []
    for number, (prompt, name, arguments) in enumerate(item["steps"], 1):
        result = await run_tool(tools[name], arguments)
        title = f"Step {number}" if len(item["steps"]) > 1 else "The request"
        steps.append(f'<h2>{title}</h2><blockquote class="prompt">{escape(prompt)}</blockquote>'
                     f'<p>The assistant calls <a href="{tool_path(name)}"><code>{escape(name)}</code></a>:</p>{_call(name, arguments)}'
                     f'<p>The server returns this link:</p><p><a class="button" href="{escape(result["shareUrl"])}">Open this map</a></p>'
                     f'<details><summary>Show the full link</summary><pre><code>{escape(result["shareUrl"])}</code></pre></details>')
    label, url = item["source"]
    body = (f'<h1>{escape(item["title"])}</h1><p class="lede">{escape(item["intro"])}</p>'
            f'<p>First, <a href="/connect/">connect your assistant</a>. The calls below are one correct way to answer each request; your assistant may word them differently.</p>{"".join(steps)}'
            f'<h2>Good to know</h2>{_list(item["notes"])}<h2>Data</h2><p><a href="{escape(url)}">{escape(label)}</a>. The publisher\'s terms apply.</p>{_tested()}')
    return _article(f"/examples/{key}/", "Worked example", item["title"], item["description"], body, [("Examples", "/examples/")], item["seo"])


def examples_index() -> str:
    items = "".join(f'<li><a href="/examples/{key}/">{escape(item["title"])}</a><span>{escape(item["description"])}</span></li>' for key, item in EXAMPLES.items())
    body = (f'<h1>AI mapping examples</h1><p class="lede">Requests you can repeat in your own AI assistant, with the tool calls and the maps they make.</p><ul class="links">{items}</ul>'
            '<p>More examples, including ones written without MCP, are on <a href="https://gismap.online/examples/ai/">GISMap Online</a>.</p>')
    return page(path="/examples/", title="AI mapping examples with MCP", description="Worked examples of AI assistants making interactive maps through the GISMap MCP server: earthquakes, wildfires, GeoJSON files and ArcGIS Feature Services.",
                crumbs=[("Examples", "/examples/")], schema={"@type": "ItemList", "name": "AI mapping examples", "itemListElement": [
                    {"@type": "ListItem", "position": i, "name": item["title"], "url": f"{PUBLIC}/examples/{key}/"} for i, (key, item) in enumerate(EXAMPLES.items(), 1)]},
                body=f'<section class="doc"><div class="wrap prose">{body}</div></section>')


ERRORS = [("INVALID_CONFIG", "The map does not match the schema. The message names the part."), ("INVALID_REFERENCE", "A chart or edit points to a layer that is not on the map."),
          ("UNSAFE_URL", "A layer address is not public HTTPS, or contains a password, token or key."), ("UNSAFE_FILTER", "A `where` filter contains more than a read-only condition."),
          ("UNSAFE_CONTENT", "The map contains HTML or executable content."), ("UNSUPPORTED_CAPABILITY", "The map uses a feature this server does not build, such as a briefing, report or analysis."),
          ("PAYLOAD_TOO_LARGE", "The map is larger than 64 KiB, or one chart is larger than 4,000 characters."), ("SPEC_TOO_LONG", "The link would be longer than 8,192 characters. Export the map as JSON instead."),
          ("DISCOVERY_UNAVAILABLE", "gismap.online could not be reached and there is no saved copy.")]


def docs_page(resources) -> str:
    resource_rows = [(f"<code>{escape(uri)}</code>", escape(text)) for uri, text in RESOURCES.items() if uri in resources]
    body = (f'<h1>GISMap MCP server documentation</h1><p class="lede">How to connect to the server, what it accepts, and what it returns.</p>'
            f'<h2 id="connect">Connection</h2>{_rows(("Setting", "Value"), [("Address", f"<code>{ENDPOINT}</code>"), ("Transport", "Streamable HTTP"), ("Authentication", "None"), ("Session", "None. Every request stands alone."), ("Server version", escape(__version__))])}'
            '<p>There are <a href="/connect/">setup steps for each client</a>. <code>GET /mcp</code> returns 405, because the server never sends messages on its own.</p>'
            '<h2 id="how">How maps are made</h2><p>A map is one JSON object in the <a href="https://gismap.online/schemas/map-v1.schema.json">map-v1 format</a>. The tools check it and put it in a link that opens in GISMap Online. Nothing is stored: to change a map, send the whole configuration back and use the new link.</p>'
            '<p>The server answers with <code>prepared</code> and <code>not_opened</code>. It has checked the structure of the map, not the data or how it draws. Assistants should say so, and people should open the link before relying on it.</p>'
            f'<h2 id="tools">Tools</h2><p>The <a href="/tools/">tool directory</a> has a page for each tool, with its schema, an example call and its limits. The same definitions are in <a href="/capabilities.json">capabilities.json</a>.</p>'
            f'<h2 id="resources">Resources</h2>{_rows(("Resource", "Contents"), resource_rows)}<p>There is also a <code>create_interactive_map</code> prompt that takes a subject.</p>'
            f'<h2 id="errors">Errors</h2>{_rows(("Code", "Meaning"), [(f"<code>{code}</code>", _text(text)) for code, text in ERRORS])}<p>Tool errors give the message. <code>gismap_validate_config</code> and the HTTP endpoints also give the code.</p>'
            f'<h2 id="limits">Limits</h2>{_list(["64 KiB for each request", "10 layers and 6 charts for each map", "8,192 characters for each link", "A request limit shared by all clients. Over it, the server answers 429: wait a second and try again."])}'
            '<h2 id="http">Without an MCP client</h2><p>Two HTTP endpoints do the same checks. Both take a map-v1 object:</p>'
            f'<pre><code>{escape(CURL)}</code></pre><p><code>/api/v1/validate</code> only checks the map.</p>'
            f'<h2 id="source">Source code and help</h2><p>The server is open source under the MIT License: <a href="{REPO}">geolibrerian/gismap-mcp</a>. For help, see <a href="https://gismap.online/support/">support</a>. See also the <a href="https://gismap.online/privacy/">privacy policy</a> and <a href="https://gismap.online/terms/">terms</a>.</p>')
    return _article("/docs/", "Developer documentation", "GISMap MCP server documentation", "Developer documentation for the GISMap MCP server: address, transport, tools, resources, error codes, limits and the HTTP endpoints for making maps.", body, [], "GIS MCP server documentation")


RESOURCES = {"gismap://schemas/map": "The map-v1 schema", "gismap://schemas/layer": "The layer part of the schema", "gismap://schemas/chart": "The chart part of the schema",
             "gismap://capabilities": "What GISMap Online supports", "gismap://examples": "The example catalog", "gismap://manifest": "The website's application manifest"}
CURL = f"""curl -X POST {PUBLIC}/api/v1/maps/build \\
  -H 'Content-Type: application/json' \\
  -d '{{"version":1,"layers":[{{"type":"geojson","url":"{QUAKES["layers"][0]["url"]}"}}]}}'"""


def llms_txt(tools) -> str:
    lines = ["# GISMap Online MCP server", "", "> A free, open-source GIS MCP server. AI assistants use it to create, style, validate and share interactive maps and charts from public geographic data. No account or API key.", "",
             f"- Address: {ENDPOINT}", "- Transport: Streamable HTTP", "- Authentication: none", "",
             "## How to use it", "", "1. Read the `gismap://schemas/map` resource.", "2. Call `gismap_create_map` with a map-v1 configuration that uses public HTTPS data and real field names.",
             "3. Give the user the returned `shareUrl` unchanged.", "4. To change the map, send the whole returned `config` back with `gismap_style_layer`, `gismap_add_layer`, `gismap_set_view` or `gismap_create_chart`.", "",
             "The server prepares links. It does not load data or draw maps, so do not say a map was displayed or checked.", "Briefings, guided tours, reports and analysis are not supported here. See https://gismap.online/llms.txt for links written by hand.", "", "## Tools", ""]
    lines += [f"- [{name}]({PUBLIC}{tool_path(name)}): {summary(tool)}" for name, tool in tools.items()]
    lines += ["", "## Examples", ""] + [f"- [{item['title']}]({PUBLIC}/examples/{key}/): {item['description']}" for key, item in EXAMPLES.items()]
    lines += ["", "## More", "", f"- [Setup for each client]({PUBLIC}/connect/)", f"- [Guides]({PUBLIC}/guides/)", f"- [Documentation]({PUBLIC}/docs/)", f"- [Tool definitions as JSON]({PUBLIC}/capabilities.json)", f"- [Source code]({REPO})", "- [Agent guide](https://gismap.online/guides/ai-agents/)", ""]
    return "\n".join(lines)


def capabilities(tools) -> dict:
    return {"name": "GISMap Online", "version": __version__, "endpoint": ENDPOINT, "transport": "streamable-http", "authentication": "none",
            "documentation": PUBLIC + "/docs/", "limits": {"requestBytes": 65536, "layers": 10, "charts": 6, "linkCharacters": 8192},
            "tools": [{"name": name, "title": tool.title, "description": tool.description, "documentation": PUBLIC + tool_path(name),
                       "annotations": tool.annotations.model_dump(exclude_none=True) if tool.annotations else {},
                       "inputSchema": tool.parameters, "outputSchema": tool.output_schema} for name, tool in tools.items()]}


def sitemap(paths) -> str:
    return ('<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
            + "".join(f"<url><loc>{PUBLIC}{path}</loc></url>\n" for path in paths) + "</urlset>\n")


async def build_pages(tools, resources) -> dict[str, str]:
    """Every documentation page, by path."""
    names = [name for name in TOOL_NOTES if name in tools]
    tools = {name: tools[name] for name in [*names, *sorted(set(tools) - set(names))]}
    pages = {"/docs/": docs_page(resources), "/tools/": tools_index(tools), "/examples/": examples_index()}
    for name, tool in tools.items():
        pages[tool_path(name)] = await tool_page(name, tool, tools)
    for key in EXAMPLES:
        pages[f"/examples/{key}/"] = await example_page(key, tools)
    return pages


def map_links() -> list[str]:
    """Every map link the pages show, for the browser test."""
    from app.guide_pages import WORKFLOW
    from app.mcp_server import mcp
    async def collect():
        tools = await mcp.get_tools()
        calls = [(name, notes["call"]) for name, notes in TOOL_NOTES.items() if "call" in notes]
        calls += [(name, arguments) for item in EXAMPLES.values() for _, name, arguments in item["steps"]]
        calls += WORKFLOW
        results = [await run_tool(tools[name], arguments) for name, arguments in calls]
        return list(dict.fromkeys(result["shareUrl"] for result in results if "shareUrl" in result))
    return asyncio.run(collect())
