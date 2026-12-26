import copy
import json
from urllib.parse import unquote
import httpx
import pytest
from fastapi.testclient import TestClient
from fastmcp import Client
from app.service import ConfigError, build, validate
from app.discovery import Discovery
from app.main import app
from app.mcp_server import mcp, gismap_add_layer, gismap_style_layer

BASE = {"version": 1, "layers": [{"url": "https://example.com/data.geojson", "type": "geojson"}], "basemap": "gray-vector"}

def test_roundtrip_and_immutable_tools():
    original = copy.deepcopy(BASE)
    result = gismap_add_layer(BASE, {"url": "https://example.org/second.geojson"})
    assert json.loads(unquote(result["shareUrl"].split("json:")[1])) == result["config"]
    assert len(result["config"]["layers"]) == 2
    assert BASE == original
    assert result["executionStatus"] == "not_opened"

@pytest.mark.parametrize("url", ["http://example.com/a", "https://127.0.0.1/a", "https://localhost/a", "https://user:pass@example.com/a", "https://example.com/a?TOKEN=secret", "https://10.0.0.1/a", "https://[::1]/a"])
def test_unsafe_urls(url):
    with pytest.raises(ConfigError):
        validate({"layers": [{"url": url}]})

@pytest.mark.parametrize("change", [{"evil": True}, {"camera": {"center": [181, 0]}}, {"title": "<script>alert(1)</script>"}, {"charts": [{"type": "bar", "layer": 4, "dimension": "name"}]}, {"layers": [{"url": "https://example.com/a", "where": "1=1; DROP TABLE x"}]}])
def test_invalid_configs(change):
    with pytest.raises(ConfigError):
        validate(BASE | change)

def test_limits_and_unknown_layer():
    with pytest.raises(ConfigError):
        validate({"layers": BASE["layers"] * 11})
    with pytest.raises(ConfigError):
        gismap_style_layer(BASE, -1, {"type": "auto"})
    with pytest.raises(ConfigError, match="8192"):
        build(BASE | {"description": "🌍" * 1900})

async def test_mcp_protocol():
    async with Client(mcp) as client:
        assert len(await client.list_tools()) == 12
        assert len(await client.list_resources()) >= 6
        result = await client.call_tool("gismap_create_map", {"config": BASE})
        assert not result.is_error
        assert result.data["executionStatus"] == "not_opened"

async def test_manifest_cache_and_failure():
    count = 0
    async def handler(request):
        nonlocal count
        count += 1
        if count == 1:
            return httpx.Response(200, json={"manifestVersion": "1", "actions": []}, headers={"etag": "abc"})
        assert request.headers["if-none-match"] == "abc"
        return httpx.Response(503)
    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        d = Discovery(client)
        assert not (await d.get("manifest"))["stale"]
        await d.get("manifest")
        assert count == 1
        _, data, etag = d.cache["manifest"]
        d.cache["manifest"] = (0, data, etag)
        assert (await d.get("manifest"))["stale"]

def test_http():
    with TestClient(app) as client:
        assert client.get("/health").status_code == 200
        assert client.post("/api/v1/maps/build", json=BASE).json()["shareUrl"].startswith("https://gismap.online/")
        assert client.post("/api/v1/maps/build", json=BASE, headers={"origin": "https://evil.example"}).status_code == 403
        assert client.post("/api/v1/maps/build", content="x" * 65537).status_code == 413
        response = client.post("/mcp", json={"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {"protocolVersion": "2025-03-26", "capabilities": {}, "clientInfo": {"name": "test", "version": "1"}}}, headers={"accept": "application/json, text/event-stream"})
        assert response.status_code == 200
        assert "serverInfo" in response.text

def test_chart_compatibility_and_reference():
    result = build(BASE | {"charts": [{"type": "bar", "layer": 0, "dimension": "category"}]})
    assert result["chartsConfigured"] == 1
    with pytest.raises(ConfigError) as error:
        validate(BASE | {"charts": [{"type": "bar", "layer": 2, "dimension": "category"}]})
    assert error.value.code == "INVALID_REFERENCE"

async def test_manifest_revalidation_and_invalid_initial():
    requests = []
    async def handler(request):
        requests.append(request)
        if len(requests) == 1:
            return httpx.Response(200, json={"manifestVersion": "1", "actions": []}, headers={"etag": "v1"})
        return httpx.Response(304)
    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        d = Discovery(client)
        await d.get("manifest")
        _, data, etag = d.cache["manifest"]
        d.cache["manifest"] = (0, data, etag)
        assert not (await d.get("manifest"))["stale"]
        assert requests[-1].headers["if-none-match"] == "v1"
    async with httpx.AsyncClient(transport=httpx.MockTransport(lambda r: httpx.Response(200, json={}))) as client:
        with pytest.raises(ConfigError):
            await Discovery(client).get("manifest")

def test_get_mcp_is_refused_not_held_open():
    # No lifespan needed: the guard answers before the MCP app is reached.
    response = TestClient(app).get("/mcp", headers={"Accept": "text/event-stream"})
    assert response.status_code == 405
    assert response.headers["allow"] == "POST"

def test_browser_get_mcp_redirects_to_landing_page():
    response = TestClient(app).get("/mcp", headers={"Accept": "text/html,application/xhtml+xml,*/*;q=0.8"}, follow_redirects=False)
    assert response.status_code == 302 and response.headers["location"] == "/"

def test_landing_page_links_to_glama_listing():
    response = TestClient(app).get("/")
    listing = "https://glama.ai/mcp/connectors/io.github.geolibrerian/gismap-mcp"
    assert f'<a href="{listing}"><img src="{listing}/badges/score.svg"' in response.text
    assert "img-src data: https://glama.ai;" in response.headers["content-security-policy"]

def test_landing_page_lists_every_registered_tool():
    import asyncio
    response = TestClient(app).get("/")
    assert response.status_code == 200 and response.headers["content-type"].startswith("text/html")
    assert "script-src 'sha256-" in response.headers["content-security-policy"]
    assert "https://mcp.gismap.online/mcp" in response.text
    for name in asyncio.run(mcp.get_tools()):
        assert f">{name}</a></code>" in response.text

async def test_every_tool_has_title_labels_and_a_full_description():
    async with Client(mcp) as client:
        tools = await client.list_tools()
    for tool in tools:
        hints = tool.annotations
        assert tool.title, tool.name
        assert (hints.readOnlyHint, hints.destructiveHint, hints.openWorldHint) == (True, False, False), tool.name
        summary, _, detail = tool.description.partition("\n\n")
        assert "\n" not in summary and len(detail) > 80, tool.name
        for name, schema in tool.inputSchema["properties"].items():
            assert schema.get("description"), f"{tool.name}.{name}"

HEAT = {"url": "https://example.com/quakes.geojson", "type": "geojson", "renderer": {"type": "heatmap", "field": "mag"}}

def test_heat_map_links_ask_for_the_engine_that_draws_them():
    assert build(BASE)["shareUrl"].startswith("https://gismap.online/#map=json:")
    result = gismap_style_layer(BASE, 0, HEAT["renderer"])
    assert result["shareUrl"].startswith("https://gismap.online/?engine=arcgis#map=json:")
    assert len(result["warnings"]) == 1
    assert json.loads(unquote(result["shareUrl"].split("json:")[1])) == result["config"]

@pytest.mark.parametrize("other", [{"url": "https://example.com/a", "type": "pointcloud"}, {"url": "https://example.com/a", "type": "model"}, {"url": "https://example.com/scan.LAZ"}, {"url": "https://example.com/a.geojson", "type": "geojson", "view3d": {"type": "hexagons"}}])
def test_heat_map_with_a_maplibre_only_layer_keeps_the_default_engine_and_warns(other):
    result = build(BASE | {"layers": [HEAT, other]})
    assert result["shareUrl"].startswith("https://gismap.online/#map=json:")
    assert "Heat maps cannot be drawn" in result["warnings"][1]

def test_openai_challenge_is_the_exact_token_or_404(monkeypatch):
    path = "/.well-known/openai-apps-challenge"
    monkeypatch.delenv("GISMAP_OPENAI_CHALLENGE", raising=False)
    assert TestClient(app).get(path).status_code == 404
    monkeypatch.setenv("GISMAP_OPENAI_CHALLENGE", "abc-123")
    response = TestClient(app).get(path)
    assert response.text == "abc-123" and response.headers["content-type"].startswith("text/plain")

def test_shared_request_limit(monkeypatch):
    from app import main
    client = TestClient(app)
    monkeypatch.setitem(main._budget, "tokens", 1.5)
    monkeypatch.setitem(main._budget, "time", main.time.monotonic())
    monkeypatch.setattr(main, "RATE_PER_SECOND", 0.001)
    assert client.get("/version").status_code == 200
    blocked = client.get("/version")
    assert blocked.status_code == 429 and blocked.headers["retry-after"] == "1"
    assert client.get("/health").status_code == 200


@pytest.mark.parametrize("where", ["YEAR_ <= 2010 AND GIS_ACRES >= 10000", "A < 5 AND B > 3", "A <> 1 AND B > 2", "A <5 AND B> 3"])
def test_filters_with_comparisons_are_not_mistaken_for_html(where):
    layer = {"type": "feature", "url": "https://example.com/FeatureServer/0", "where": where}
    assert validate({"version": 1, "layers": [layer]})["layers"][0]["where"] == where


@pytest.mark.parametrize("title", ["<b>x</b>", "<script>x</script>", "</p>", "<!-- x -->", "<IMG src=x onerror=y>", "javascript:alert(1)"])
def test_html_in_text_is_still_refused(title):
    with pytest.raises(ConfigError):
        validate({"version": 1, "title": title, "layers": [{"type": "geojson", "url": "https://example.com/a.geojson"}]})


@pytest.mark.parametrize("renderer", [
    {"type": "simple", "marker": "fire", "size": 14},
    {"type": "graduated-symbols", "field": "mag", "marker": "quake"},
    {"type": "categories", "field": "SPECIES", "markers": {"Oak": "broadleaf", "Trout": "fish"}},
    {"type": "simple", "marker": "christmastree"}])
def test_marker_pictures_are_accepted_and_kept_in_the_link(renderer):
    result = gismap_style_layer(BASE, 0, renderer)
    assert json.loads(unquote(result["shareUrl"].split("json:")[1]))["layers"][0]["renderer"] == renderer


@pytest.mark.parametrize("renderer", [
    {"type": "simple", "marker": "unicorn"},
    {"type": "choropleth", "field": "mag", "marker": "fire"},
    {"type": "categories", "field": "SPECIES", "markers": {"Oak": "unicorn"}}])
def test_unknown_or_misplaced_markers_are_refused(renderer):
    with pytest.raises(ConfigError) as error:
        gismap_style_layer(BASE, 0, renderer)
    assert error.value.code == "INVALID_CONFIG"


@pytest.mark.parametrize("extra", [
    {"view3d": {"type": "columns", "field": "mag", "color": "heat", "height": 2}},
    {"view3d": {"type": "hexagons", "statistic": "mean", "field": "mag", "size": 5000}},
    {"view3d": {"type": "grid", "showFlat": True}},
    {"view3d": {"type": "arcs", "to": {"x": "dest_lon", "y": "dest_lat"}}},
    {"animatedEffect": {"type": "fire", "border": True, "interior": True, "interiorColorBy": {"field": "YEAR_", "ramp": "ice"},
                        "colorBy": {"field": "GIS_ACRES", "ramp": "heat"}, "sizeBy": {"field": "GIS_ACRES"},
                        "filter": {"field": "YEAR_", "op": "gte", "value": 2020}}}])
def test_3d_shapes_and_data_driven_effects_open_in_the_default_engine(extra):
    layer = {"url": "https://example.com/second.geojson", "type": "geojson", **extra}
    result = gismap_add_layer(BASE, layer)
    assert result["shareUrl"].startswith("https://gismap.online/#map=json:")
    assert json.loads(unquote(result["shareUrl"].split("json:")[1]))["layers"][1] == layer
    assert len(result["warnings"]) == 1


@pytest.mark.parametrize("extra", [
    {"view3d": {"type": "pyramids"}}, {"view3d": {"type": "columns", "colour": "heat"}}, {"view3d": {"type": "arcs", "to": {"x": "lon"}}},
    {"animatedEffect": {"type": "fire", "sizeBy": {}}}, {"animatedEffect": {"type": "fire", "filter": {"field": "YEAR_", "op": "like", "value": "2%"}}}])
def test_malformed_3d_shapes_and_effects_are_refused(extra):
    with pytest.raises(ConfigError) as error:
        gismap_add_layer(BASE, {"url": "https://example.com/second.geojson", **extra})
    assert error.value.code == "INVALID_CONFIG"


async def test_tool_descriptions_mention_markers_and_3d_with_examples_that_validate():
    async with Client(mcp) as client:
        tools = {tool.name: tool for tool in await client.list_tools()}
    style, add = tools["gismap_style_layer"], tools["gismap_add_layer"]
    for text, name in ((style.inputSchema["properties"]["renderer"]["description"], "renderer"), (add.inputSchema["properties"]["layer"]["description"], "view3d")):
        examples = [json.JSONDecoder().raw_decode(text, i)[0] for i in range(len(text)) if text.startswith('{"type"', i)]
        assert examples
        for example in examples:
            validate({"layers": [{"url": "https://example.com/a.geojson", name: example}]})
    assert "marker" in style.description and "view3d" in add.description


def test_every_version_number_agrees():
    import tomllib
    from pathlib import Path
    from app import __version__
    root = Path(__file__).parent.parent
    assert tomllib.loads((root / "pyproject.toml").read_text())["project"]["version"] == __version__
    assert json.loads((root / "server.json").read_text())["version"] == __version__
