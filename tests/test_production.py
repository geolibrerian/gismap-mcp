"""Opt-in production tests, using synthetic data and no real user sessions."""
import os
import pytest
from playwright.async_api import async_playwright
from app.discovery import Discovery
from app.service import build

pytestmark = [pytest.mark.production, pytest.mark.skipif(os.getenv("GISMAP_PRODUCTION_TESTS") != "1", reason="opt-in production test")]

async def test_live_manifest():
    result = await Discovery().get("manifest")
    assert result["data"]["scope"] == "in-page"
    assert not result["stale"]

async def test_generated_map_opens_and_reopens():
    config = {"version": 1, "title": "MCP synthetic contract test", "basemap": "gray-vector",
        "camera": {"center": [-122.4, 37.8], "zoom": 8},
        "layers": [{"url": "https://example.com/mcp-test.geojson", "type": "geojson", "title": "Synthetic points", "renderer": {"type": "simple", "color": "#3366ff"}},
                   {"url": "https://example.com/mcp-test-2.geojson", "type": "geojson", "title": "Second points"}],
        "charts": [{"type": "bar", "layer": 0, "dimension": "category"}]}
    fixture = {"type": "FeatureCollection", "features": [{"type": "Feature", "properties": {"category": "test", "value": 1}, "geometry": {"type": "Point", "coordinates": [-122.4, 37.8]}}]}
    async with async_playwright() as p:
        browser = await p.chromium.launch(args=["--use-gl=angle", "--use-angle=swiftshader", "--enable-unsafe-swiftshader"])
        page = await browser.new_page()
        await page.route("https://example.com/mcp-test*.geojson*", lambda route: route.fulfill(json=fixture, headers={"Access-Control-Allow-Origin": "*"}))
        url = build(config)["shareUrl"]
        for _ in range(2):
            await page.goto(url, wait_until="domcontentloaded", timeout=60000)
            await page.wait_for_function("window.gisMapOnline && document.documentElement.dataset.gismapState === 'ready'", timeout=120000)
            state = await page.evaluate("() => gisMapOnline.describe().state")
            current = await page.evaluate("() => gisMapOnline.mapSpec.fromCurrent()")
            assert len(current["layers"]) == 2, state
            assert current["basemap"] == config["basemap"]
            assert len(current.get("charts", [])) == 1, current
            assert current["layers"][0]["renderer"]["color"] == "#3366ff"
            assert not await page.evaluate("() => gisMapOnline.mapSpec.issues()")
            await page.goto("about:blank")
        # Exercise the integration module against the published browser API.
        # No MCP endpoint or production frontend file is changed.
        from pathlib import Path
        await page.goto(url, wait_until="domcontentloaded", timeout=60000)
        await page.wait_for_function("window.gisMapOnline && document.documentElement.dataset.gismapState === 'ready'", timeout=120000)
        adapter_source = (Path(__file__).parents[1] / "browser" / "adapter.mjs").read_text()
        result = await page.evaluate("""async source => {
            const moduleUrl = URL.createObjectURL(new Blob([source], {type: 'text/javascript'}));
            const {createCommandExecutor} = await import(moduleUrl);
            URL.revokeObjectURL(moduleUrl);
            const api = gisMapOnline;
            const executor = createCommandExecutor(api, ['map:read', 'map:write']);
            const existing = String(api.layers.list()[0].id);
            const command = (id, action, args = {}) => ({type:'command', id, action, arguments:args});
            const privateAttempt = await executor.execute(command('private', 'layer.remove', {layer:existing}));
            const added = await executor.execute(command('add', 'layer.add', {url:'https://example.com/mcp-test-3.geojson', type:'geojson'}));
            const listed = await executor.execute(command('list', 'layer.list'));
            const owned = listed.result.ids[0];
            const styled = await executor.execute(command('style', 'layer.style', {layer:owned, renderer:{type:'simple', color:'#ff6633'}}));
            const removed = await executor.execute(command('remove', 'layer.remove', {layer:owned}));
            executor.stop();
            return {privateAttempt, added, listed, styled, removed, remaining:api.layers.list().length};
        }""", adapter_source)
        assert result['privateAttempt']['status'] == 'error', result
        assert result['added']['status'] == 'success', result
        assert len(result['listed']['result']['ids']) == 1, result
        assert result['styled']['status'] == 'success', result
        assert result['removed']['status'] == 'success', result
        assert result['remaining'] == 2, result
        await browser.close()
