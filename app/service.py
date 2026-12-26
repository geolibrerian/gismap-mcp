"""Validate the public map-v1 contract without fetching user data or executing code."""
import copy
import ipaddress
import json
import re
from pathlib import Path
from urllib.parse import parse_qsl, quote, urlsplit

from jsonschema import Draft202012Validator
from referencing import Registry, Resource

ORIGIN = "https://gismap.online"
CONTRACTS = Path(__file__).parent / "contracts"
SCHEMAS = {p.name: json.loads(p.read_text()) for p in CONTRACTS.glob("*.schema.json")}
REGISTRY = Registry().with_resources((s["$id"], Resource.from_contents(s)) for s in SCHEMAS.values())
SCHEMA = SCHEMAS["map-v1.schema.json"]
# Production schema accidentally repeats layer types in chart.type (2026-11-28).
# Keep the downloaded evidence untouched on disk; normalize this documented defect.
if SCHEMA["$defs"]["chart"]["properties"]["type"]["enum"] == SCHEMA["$defs"]["layer"]["properties"]["type"]["enum"]:
    SCHEMA["$defs"]["chart"]["properties"]["type"]["enum"] = ["bar", "column", "donut", "line", "area", "histogram", "kpi"]
VALIDATOR = Draft202012Validator(SCHEMA, registry=REGISTRY)
MAX_BYTES = 65536
# Extensions that arcgis-auto detects as pointcloud or model (map-v1 layer.type).
MAPLIBRE_ONLY_FILES = (".las", ".laz", ".xyz", ".glb", ".gltf", ".obj", ".ply")

class ConfigError(ValueError):
    def __init__(self, code, message):
        self.code = code
        super().__init__(message)


def public_url(value):
    try:
        u = urlsplit(value)
        host = u.hostname or ""
        if u.scheme != "https" or not host or u.username or u.password or u.fragment or u.port not in (None, 443):
            raise ValueError
        if host.lower().rstrip('.').endswith(("localhost", ".local", ".internal")) or "." not in host:
            raise ValueError
        try:
            if not ipaddress.ip_address(host).is_global:
                raise ValueError
        except ValueError as exc:
            if re.fullmatch(r"[\d.:a-fA-F]+", host):
                raise ValueError from exc
        if any(re.search(r"token|key|password|secret|signature|credential|auth", k, re.I) for k, _ in parse_qsl(u.query)):
            raise ValueError
    except ValueError:
        raise ConfigError("UNSAFE_URL", "Use public HTTPS URLs without credentials, fragments or private hosts.") from None


def validate(config):
    try:
        raw = json.dumps(config, ensure_ascii=False, allow_nan=False)
    except (ValueError, TypeError, RecursionError):
        raise ConfigError("INVALID_CONFIG", "Configuration must contain finite JSON values.") from None
    if len(raw.encode()) > MAX_BYTES:
        raise ConfigError("PAYLOAD_TOO_LARGE", "Configuration exceeds 64 KiB.")
    errors = list(VALIDATOR.iter_errors(config))
    if errors:
        e = errors[0]
        # Do not echo potentially secret values in errors.
        raise ConfigError("INVALID_CONFIG", f"Invalid property at /{'/'.join(map(str, e.absolute_path))}: {e.validator}")
    if config.get("analysis") or config.get("briefing") or config.get("report"):
        raise ConfigError("UNSUPPORTED_CAPABILITY", "Analysis, briefings and reports are outside the initial MCP release.")
    def inspect(value, depth=0):
        if depth > 30:
            raise ConfigError("INVALID_CONFIG", "Maximum nesting exceeded.")
        if isinstance(value, dict):
            for k, v in value.items():
                if k.lower() in {"javascript", "script", "html", "expression", "expressioninfo", "valueexpression"}:
                    raise ConfigError("UNSAFE_CONTENT", "Executable content is not supported.")
                inspect(v, depth + 1)
        elif isinstance(value, list):
            for v in value:
                inspect(v, depth + 1)
        # A tag has a letter, /, ! or ? right after <, so filters such as "A <= 5 AND B > 3" pass.
        elif isinstance(value, str) and re.search(r"<[a-z/!?][^>]*>|javascript:|data:text/html", value, re.I):
            raise ConfigError("UNSAFE_CONTENT", "HTML and executable content are not supported.")
    inspect(config)
    for layer in config["layers"]:
        public_url(layer["url"])
        where = layer.get("where", "")
        if re.search(r";|--|/\*|\b(select|insert|update|delete|drop|attach|copy|install|load|pragma)\b", where, re.I):
            raise ConfigError("UNSAFE_FILTER", "Only a read-only attribute predicate is supported.")
        if layer.get("renderer", {}).get("type") == "arcgis":
            raise ConfigError("UNSUPPORTED_CAPABILITY", "Raw ArcGIS renderers are not supported; use declarative renderer types.")
    for chart in config.get("charts", []):
        if len(json.dumps(chart, ensure_ascii=False)) > 4000:
            raise ConfigError("PAYLOAD_TOO_LARGE", "Chart definition exceeds 4000 characters.")
        if chart["type"] not in {"histogram", "kpi"} and not chart.get("dimension"):
            raise ConfigError("INVALID_CONFIG", "This chart type requires a dimension field.")
        layer = chart.get("layer", 0)
        if isinstance(layer, int):
            valid = 0 <= layer < len(config["layers"])
        else:
            valid = layer in [item["url"] for item in config["layers"]]
        if not valid:
            raise ConfigError("INVALID_REFERENCE", "Chart must refer to a configured layer.")
    return copy.deepcopy(config)


def engine_query(config):
    """Pick the map engine a link must ask for, as (query string, warning or None).

    GISMap Online opens links with MapLibre, which cannot draw a heat map: the layer falls
    back to plain points with a notice. The ArcGIS engine draws it, but not point clouds,
    3D models or `view3d` shapes, so a map that mixes them keeps the default engine and says
    what is lost.
    """
    layers = config["layers"]
    if not any(layer.get("renderer", {}).get("type") == "heatmap" for layer in layers):
        return "", None
    for layer in layers:
        path = urlsplit(layer["url"]).path.lower()
        if layer.get("view3d") or layer.get("type") in {"pointcloud", "model"} or (
                layer.get("type", "arcgis-auto") == "arcgis-auto" and path.endswith(MAPLIBRE_ONLY_FILES)):
            return "", "Heat maps cannot be drawn together with point cloud, 3D model or `view3d` layers; the heat map layer will open as plain points."
    return "?engine=arcgis", None


def build(config):
    config = validate(config)
    engine, engine_warning = engine_query(config)
    encoded = quote(json.dumps(config, ensure_ascii=False, separators=(",", ":")), safe="~()*!.'-")
    url = ORIGIN + "/" + engine + "#map=json:" + encoded
    if len(url) > 8192:
        raise ConfigError("SPEC_TOO_LONG", "URL exceeds 8192 characters. Export JSON and host it on a user-controlled HTTPS service; no storage fallback is used.")
    return {"status": "prepared", "executionStatus": "not_opened", "target": ORIGIN,
            "shareUrl": url, "config": config, "layersConfigured": len(config["layers"]),
            "chartsConfigured": len(config.get("charts", [])), "requiresBrowser": True,
            "serverStorageUsed": False, "warnings": ["Dataset fields, CORS, availability and browser rendering have not been checked."]
            + ([engine_warning] if engine_warning else [])}
