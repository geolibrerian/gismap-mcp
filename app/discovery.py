"""Bounded retrieval only from fixed production documentation paths."""
import asyncio
import json
import time
import httpx
from app.service import ORIGIN, ConfigError

PATHS = {"manifest": "/api/manifest.json", "capabilities": "/api/capabilities.json",
         "examples": "/api/catalog.json", "skill": "/llms.txt"}

class Discovery:
    def __init__(self, client=None):
        self.client = client
        self.cache = {}
        self.lock = asyncio.Lock()

    async def get(self, name):
        async with self.lock:
            old = self.cache.get(name)
            if old and time.monotonic() - old[0] < 300:
                return {"data": old[1], "stale": False}
            headers = {"If-None-Match": old[2]} if old and old[2] else {}
            async def fetch(client):
                async with client.stream("GET", ORIGIN + PATHS[name], headers=headers) as response:
                    if response.status_code == 304 and old:
                        return old[1], old[2]
                    response.raise_for_status()
                    body = bytearray()
                    async for chunk in response.aiter_bytes():
                        body.extend(chunk)
                        if len(body) > 1_000_000:
                            raise ValueError("Document too large")
                    data = body.decode() if name == "skill" else json.loads(body)
                    if name == "manifest" and (not isinstance(data, dict) or not isinstance(data.get("actions"), list) or not data.get("manifestVersion")):
                        raise ValueError("Incompatible manifest")
                    if name == "capabilities" and (not isinstance(data, dict) or not isinstance(data.get("map"), dict)):
                        raise ValueError("Incompatible capabilities")
                    return data, response.headers.get("etag")
            try:
                if self.client:
                    data, etag = await fetch(self.client)
                else:
                    async with httpx.AsyncClient(timeout=10, follow_redirects=False, trust_env=False) as client:
                        data, etag = await fetch(client)
                self.cache[name] = (time.monotonic(), data, etag)
                return {"data": data, "stale": False}
            except (httpx.HTTPError, ValueError):
                if old:
                    return {"data": old[1], "stale": True}
                raise ConfigError("DISCOVERY_UNAVAILABLE", "Production documentation is unavailable; retry later.") from None
