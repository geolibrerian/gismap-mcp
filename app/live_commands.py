"""Small declarative action allowlist, separate from production's broader browser API."""
from typing import Literal
from pydantic import BaseModel, ConfigDict, Field, ValidationError
from app.service import ConfigError, validate

ACTIONS = {"layer.add": "map:write", "layer.style": "map:write", "layer.remove": "map:write",
           "layer.list": "map:read", "map.camera.inspect": "map:read"}

class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

class PairRequest(StrictModel):
    permissions: list[Literal["map:read", "map:write"]] = Field(min_length=1, max_length=2)
    approved: Literal[True]

class BrowserHello(StrictModel):
    token: str = Field(min_length=1, max_length=16384)
    session_id: str = Field(min_length=1, max_length=128)
    ticket: str = Field(min_length=1, max_length=128)
    actions: list[str] = Field(max_length=5)

class BrowserResult(StrictModel):
    type: Literal["result"]
    id: str = Field(min_length=1, max_length=128)
    status: Literal["success", "error"]
    result: dict = Field(default_factory=dict)

class LayerRef(StrictModel):
    layer: str = Field(min_length=1, max_length=160, pattern=r"^[A-Za-z0-9_:.\-]+$")

class StyleArgs(LayerRef):
    renderer: dict

class Camera(StrictModel):
    longitude: float = Field(ge=-180, le=180)
    latitude: float = Field(ge=-90, le=90)
    zoom: float = Field(ge=0, le=24)
    tilt: float = Field(ge=0, le=90)
    heading: float = Field(ge=-360, le=360)

class LayerIds(StrictModel):
    ids: list[str] = Field(max_length=100)


def command_args(action, arguments):
    if action not in ACTIONS:
        raise ConfigError("UNSUPPORTED_CAPABILITY", "This live action is not allowed.")
    try:
        if action == "layer.add":
            if not arguments.keys() <= {"url", "type", "title", "where", "renderer", "opacity", "visible", "ignoreServiceScaleRange"}:
                raise ValueError()
            validate({"layers": [arguments]})
        elif action == "layer.style":
            StyleArgs.model_validate(arguments)
            validate({"layers": [{"url": "https://example.com/validation", "renderer": arguments["renderer"]}]})
        elif action == "layer.remove":
            LayerRef.model_validate(arguments)
        elif arguments:
            raise ValueError()
    except (ValidationError, ValueError) as exc:
        if isinstance(exc, ConfigError):
            raise
        raise ConfigError("INVALID_COMMAND", "Invalid arguments for the selected action.") from None
    return arguments


def result_data(action, result):
    """Permit only small state projections; no raw layer features or arbitrary error text."""
    try:
        if action == "layer.list":
            data = LayerIds.model_validate(result).model_dump()
            if any(len(value) > 160 for value in data["ids"]):
                raise ValueError()
            return data
        if action == "map.camera.inspect":
            return Camera.model_validate(result).model_dump()
        if result:
            raise ValueError()
        return {}
    except (ValidationError, ValueError):
        raise ConfigError("INVALID_BROWSER_RESULT", "Browser result does not match the permitted state projection.") from None
