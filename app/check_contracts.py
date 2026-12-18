"""Compare bundled production contracts with what gismap.online serves now.

    python -m app.check_contracts
    docker exec gismap-mcp python -m app.check_contracts

Exit 0: identical. 1: drift (review, copy into app/contracts, run tests, release).
2: a fetch failed.
"""
import difflib
import json
import sys
from pathlib import Path

import httpx

from app.service import CONTRACTS, ORIGIN

FILES = {
    "map-v1.schema.json": "/schemas/map-v1.schema.json",
    "renderer-v1.schema.json": "/schemas/renderer-v1.schema.json",
    "briefing-v1.schema.json": "/schemas/briefing-v1.schema.json",
    "manifest.json": "/api/manifest.json",
    "capabilities.json": "/api/capabilities.json",
}


def _lines(raw: bytes) -> list[str]:
    try:
        return json.dumps(json.loads(raw), indent=2, sort_keys=True, ensure_ascii=False).splitlines()
    except ValueError:
        return raw.decode(errors="replace").splitlines()


def main(contracts: Path = CONTRACTS) -> int:
    status = 0
    with httpx.Client(timeout=15, follow_redirects=False, trust_env=False) as client:
        for name, path in FILES.items():
            try:
                response = client.get(ORIGIN + path)
                response.raise_for_status()
                if len(response.content) > 2_000_000:
                    raise ValueError("response too large")
            except (httpx.HTTPError, ValueError) as exc:
                print(f"FETCH FAILED  {name}: {type(exc).__name__}")
                status = 2
                continue
            bundled = (contracts / name).read_bytes()
            if bundled == response.content:
                print(f"same          {name}")
                continue
            print(f"DRIFT         {name}")
            diff = difflib.unified_diff(_lines(bundled), _lines(response.content), "bundled", "live", lineterm="", n=1)
            for line in list(diff)[:60]:
                print("    " + line)
            status = status or 1
    return status


if __name__ == "__main__":
    sys.exit(main())
