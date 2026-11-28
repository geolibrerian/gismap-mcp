"""Optional OAuth resource-server configuration. Never issue or accept DIY tokens."""
import os
import time
from dataclasses import dataclass
from urllib.parse import urlsplit
from fastmcp.server.auth import RemoteAuthProvider
from fastmcp.server.auth.providers.jwt import JWTVerifier
from app.service import ConfigError

@dataclass(frozen=True)
class LiveSettings:
    enabled: bool = False
    issuer: str = ""
    jwks_uri: str = ""
    public_url: str = "https://mcp.gismap.online"

    @classmethod
    def from_env(cls):
        enabled = os.getenv("GISMAP_ENABLE_LIVE_CONTROL", "false").lower() == "true"
        settings = cls(enabled, os.getenv("GISMAP_OAUTH_ISSUER", ""), os.getenv("GISMAP_OAUTH_JWKS_URI", ""))
        if enabled:
            for value in (settings.issuer, settings.jwks_uri):
                parsed = urlsplit(value)
                if parsed.scheme != "https" or not parsed.hostname or parsed.username or parsed.password or parsed.fragment:
                    raise ValueError("Live control requires configured HTTPS OAuth issuer and JWKS URLs.")
        return settings

@dataclass(frozen=True)
class Principal:
    subject: str
    client_id: str
    scopes: frozenset[str]
    expires_at: int


def principal(token):
    claims = token.claims if token else {}
    subject = claims.get("sub")
    client = claims.get("client_id") or claims.get("azp")
    expiry = claims.get("exp")
    if not isinstance(subject, str) or not subject or not isinstance(client, str) or not client:
        raise ConfigError("UNAUTHORIZED", "A user-bound access token with a client identity is required.")
    if type(expiry) not in (int, float) or expiry <= time.time():
        raise ConfigError("UNAUTHORIZED", "An unexpired access token is required.")
    return Principal(subject, client, frozenset(token.scopes), int(expiry))


class UserTokenVerifier(JWTVerifier):
    async def verify_token(self, token):
        result = await super().verify_token(token)
        try:
            principal(result)
        except ConfigError:
            return None
        return result


def make_auth(settings):
    if not settings.enabled:
        return None, None
    verifier = UserTokenVerifier(jwks_uri=settings.jwks_uri, issuer=settings.issuer,
        audience=settings.public_url + "/mcp", algorithm="RS256", required_scopes=["app:describe"])
    return verifier, RemoteAuthProvider(token_verifier=verifier,
        authorization_servers=[settings.issuer], base_url=settings.public_url, resource_name="GISMap MCP")
