import asyncio
import json
import re
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app import __version__, docs_site, guide_pages, landing
from app.main import app
from app.mcp_server import mcp

client = TestClient(app)
TOOLS = asyncio.run(mcp.get_tools())
PATHS = re.findall(r"<loc>https://mcp\.gismap\.online([^<]+)</loc>", client.get("/sitemap.xml").text)


def test_search_metadata_is_complete_and_unique():
    titles, descriptions = set(), set()
    for path in PATHS:
        html = client.get(path).text
        title = re.search(r"<title>(.*?)</title>", html)[1]
        description = re.search(r'name="description" content="(.*?)"', html)[1]
        assert len(title) <= 65 and 70 <= len(description) <= 160, path
        assert html.count("<h1>") == 1, path
        assert f'<link rel="canonical" href="https://mcp.gismap.online{path}">' in html
        json.loads(re.search(r'<script type="application/ld\+json">(.*?)</script>', html, re.S)[1])
        titles.add(title)
        descriptions.add(description)
    assert len(titles) == len(descriptions) == len(PATHS)


def test_every_tool_has_a_page_made_from_its_definition():
    for name, tool in TOOLS.items():
        assert name in docs_site.TOOL_NOTES, f"write notes for {name}"
        path = docs_site.tool_path(name)
        assert path in PATHS
        html = client.get(path).text
        assert docs_site.escape(json.dumps(tool.parameters, indent=2, ensure_ascii=False)) in html
        for key in tool.parameters["properties"]:
            assert f"<td><code>{key}</code></td>" in html
    assert set(docs_site.TOOL_NOTES) <= set(TOOLS)


@pytest.mark.parametrize("name", [name for name, notes in docs_site.TOOL_NOTES.items() if "call" in notes])
async def test_documented_outputs_are_what_the_tool_returns(name):
    notes = docs_site.TOOL_NOTES[name]
    result = await docs_site.run_tool(TOOLS[name], notes["call"])
    if name == "gismap_validate_config":
        assert result["valid"] is False and set(result) <= set(notes["output"])
    else:
        assert set(result) == set(notes["output"])


def test_documented_error_codes_exist():
    source = "".join(p.read_text() for p in (Path(docs_site.__file__).parent).glob("*.py") if p.name != "docs_site.py")
    for code, _ in docs_site.ERRORS:
        assert f'"{code}"' in source, code


def test_internal_links_resolve():
    for path in PATHS:
        html = client.get(path).text
        for href in set(re.findall(r"href=[\"'](/[^\"'#]*)", html)):
            assert client.get(href, follow_redirects=False).status_code == 200, f"{href} on {path}"


def test_discovery_files():
    assert client.get("/robots.txt").text == "User-agent: *\nAllow: /\n\nSitemap: https://mcp.gismap.online/sitemap.xml\n"
    assert not {"/mcp", "/health", "/ready", "/version", "/capabilities"} & set(PATHS)
    data = client.get("/capabilities.json").json()
    assert [tool["name"] for tool in data["tools"]] == list(TOOLS)
    assert data["tools"][0]["inputSchema"] and data["version"] == __version__
    # Registry versions must match the server, or the listing describes another release.
    assert client.get("/server.json").json()["version"] == __version__
    text = client.get("/llms.txt").text
    assert landing.ENDPOINT in text and all(name in text for name in TOOLS)


def test_head_redirects_and_unknown_pages():
    for path in [*PATHS, "/robots.txt", "/sitemap.xml", "/llms.txt", "/health"]:
        response = client.head(path)
        assert response.status_code == 200 and not response.content, path
    response = client.get("/tools/create-map", follow_redirects=False)
    assert response.status_code == 301 and response.headers["location"] == "/tools/create-map/"
    assert client.get("/tools/nothing/").status_code == 404


def test_every_client_page_gives_the_address_and_its_sources():
    for key, item in guide_pages.CLIENTS.items():
        html = client.get(f"/connect/{key}/").text
        assert landing.ENDPOINT in html and guide_pages.CHECKED in html
        assert item["sources"] and all(docs_site.escape(url) in html for _, url in item["sources"])
        # Setup we did not run must say so.
        assert ("We have not run them ourselves" in html) != bool(item["ran"])
        assert "**" not in html
