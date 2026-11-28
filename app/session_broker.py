"""In-memory, single-worker broker. Sessions and secrets are lost on restart."""
import asyncio
import hashlib
import json
import secrets
import time
from dataclasses import dataclass, field
from app.live_auth import Principal
from app.live_commands import ACTIONS, command_args, result_data
from app.service import ConfigError


def digest(value):
    return hashlib.sha256(value.encode()).hexdigest()

@dataclass
class Command:
    fingerprint: str
    action: str
    future: asyncio.Future

@dataclass
class Session:
    id: str
    browser: Principal
    permissions: frozenset[str]
    pair_hash: str
    ticket_hash: str
    pair_until: float
    expires_at: float
    agent: Principal | None = None
    socket: object = None
    actions: frozenset[str] = frozenset()
    touched: float = field(default_factory=time.time)
    commands: dict[str, Command] = field(default_factory=dict)

class Broker:
    def __init__(self, *, timeout=30, clock=time.time):
        self.sessions = {}
        self.timeout = timeout
        self.clock = clock

    def _check_principal(self, who):
        if who.expires_at <= self.clock():
            raise ConfigError("UNAUTHORIZED", "Access token expired.")

    async def sweep(self):
        for sid, session in list(self.sessions.items()):
            if session.expires_at <= self.clock() or self.clock() - session.touched >= 1800 or (not session.agent and session.pair_until <= self.clock()):
                await self.close(sid)

    async def create(self, browser, permissions):
        self._check_principal(browser)
        await self.sweep()
        permissions = frozenset(permissions)
        if not permissions or not permissions <= {"map:read", "map:write"} or not permissions <= browser.scopes:
            raise ConfigError("FORBIDDEN", "Requested permissions exceed the browser token's scopes.")
        if len(self.sessions) >= 100 or sum(s.browser.subject == browser.subject for s in self.sessions.values()) >= 5:
            raise ConfigError("SESSION_LIMIT", "Session capacity reached.")
        pair, ticket, sid = secrets.token_urlsafe(32), secrets.token_urlsafe(32), secrets.token_urlsafe(24)
        now = self.clock()
        self.sessions[sid] = Session(sid, browser, permissions, digest(pair), digest(ticket), now + 120,
                                    min(now + 1800, browser.expires_at), touched=now)
        return {"sessionId": sid, "pairingCode": pair, "browserTicket": ticket, "pairingExpiresIn": 120,
                "permissions": sorted(permissions), "expiresAt": self.sessions[sid].expires_at}

    async def claim(self, agent, pairing_code):
        self._check_principal(agent)
        await self.sweep()
        session = next((s for s in self.sessions.values() if s.pair_hash and secrets.compare_digest(s.pair_hash, digest(pairing_code))), None)
        if not session or session.agent or session.browser.subject != agent.subject or not session.permissions <= agent.scopes:
            raise ConfigError("INVALID_PAIRING", "Pairing code is invalid, expired, already used or belongs to another user.")
        session.agent = agent
        session.pair_hash = ""
        session.expires_at = min(session.expires_at, agent.expires_at)
        session.touched = self.clock()
        return {"sessionId": session.id, "permissions": sorted(session.permissions), "connected": session.socket is not None}

    async def connect(self, sid, browser, ticket, actions, socket):
        self._check_principal(browser)
        await self.sweep()
        s = self.sessions.get(sid)
        if not s or (s.browser.subject, s.browser.client_id) != (browser.subject, browser.client_id) or not s.ticket_hash or not secrets.compare_digest(s.ticket_hash, digest(ticket)) or s.socket:
            raise ConfigError("UNAUTHORIZED", "Invalid browser connection.")
        if not set(actions) <= ACTIONS.keys():
            raise ConfigError("UNSUPPORTED_CAPABILITY", "Unsupported browser action registry.")
        s.ticket_hash = ""
        s.socket, s.actions = socket, frozenset(actions)
        s.expires_at = min(s.expires_at, browser.expires_at)
        s.touched = self.clock()
        return s

    async def authorized(self, sid, agent):
        self._check_principal(agent)
        await self.sweep()
        s = self.sessions.get(sid)
        if not s or not s.agent or (s.agent.subject, s.agent.client_id) != (agent.subject, agent.client_id):
            raise ConfigError("SESSION_UNAVAILABLE", "No authorized session with this identifier.")
        return s

    async def execute(self, sid, agent, command_id, action, arguments, supported):
        s = await self.authorized(sid, agent)
        if not isinstance(command_id, str) or not 1 <= len(command_id) <= 128:
            raise ConfigError("INVALID_COMMAND", "Supply a stable command ID of 1–128 characters.")
        command_args(action, arguments)
        if ACTIONS[action] not in s.permissions or ACTIONS[action] not in agent.scopes:
            raise ConfigError("FORBIDDEN", "This session does not authorize the action.")
        if not s.socket:
            raise ConfigError("SESSION_UNAVAILABLE", "Browser is disconnected.")
        if action not in s.actions or action not in supported:
            raise ConfigError("UNSUPPORTED_CAPABILITY", "Action is not supported by the production manifest and paired browser.")
        payload = json.dumps(arguments, sort_keys=True, allow_nan=False)
        if len(payload.encode()) > 32768:
            raise ConfigError("PAYLOAD_TOO_LARGE", "Command exceeds 32 KiB.")
        fingerprint = digest(action + payload)
        existing = s.commands.get(command_id)
        if existing:
            if existing.fingerprint != fingerprint:
                raise ConfigError("COMMAND_ID_CONFLICT", "Command ID already belongs to different arguments.")
            return await asyncio.shield(existing.future)
        # Keep every ID for the session lifetime. Never evict an ID and risk replay.
        if len(s.commands) >= 256:
            raise ConfigError("COMMAND_LIMIT", "Session command limit reached; pair a new session.")
        if any(not c.future.done() for c in s.commands.values()):
            raise ConfigError("SESSION_BUSY", "Wait for the pending command before sending another.")
        future = asyncio.get_running_loop().create_future()
        s.commands[command_id] = Command(fingerprint, action, future)
        s.touched = self.clock()
        try:
            await asyncio.wait_for(s.socket.send_json({"type": "command", "id": command_id, "action": action, "arguments": arguments}), timeout=self.timeout)
            return await asyncio.wait_for(asyncio.shield(future), timeout=self.timeout)
        except (TimeoutError, OSError, RuntimeError):
            if not future.done():
                future.set_result({"status": "unknown", "code": "COMMAND_TIMEOUT", "executionStatus": "unknown", "retrySafe": False})
            return future.result()
        except asyncio.CancelledError:
            if not future.done():
                future.set_result({"status": "unknown", "code": "REQUEST_CANCELLED", "retrySafe": False})
            raise

    def resolve(self, sid, message):
        s = self.sessions.get(sid)
        if not s:
            return
        command = s.commands.get(message.id)
        if not command or command.future.done():
            return
        if s.expires_at <= self.clock():
            command.future.set_result({"status": "unknown", "code": "SESSION_EXPIRED", "retrySafe": False})
            return
        if message.status == "error":
            result = {"status": "error", "code": "BROWSER_COMMAND_FAILED", "executionStatus": "unknown"}
        else:
            result = {"status": "success", "executionStatus": "executed", "result": result_data(command.action, message.result)}
        command.future.set_result(result)
        s.touched = self.clock()

    async def revoke(self, sid, who):
        self._check_principal(who)
        s = self.sessions.get(sid)
        identities = [] if not s else [s.browser] + ([s.agent] if s.agent else [])
        if not any((p.subject, p.client_id) == (who.subject, who.client_id) for p in identities):
            raise ConfigError("SESSION_UNAVAILABLE", "No authorized session with this identifier.")
        await self.close(sid)
        return {"revoked": True}

    async def close(self, sid):
        s = self.sessions.pop(sid, None)
        if not s:
            return
        for c in s.commands.values():
            if not c.future.done():
                c.future.set_result({"status": "unknown", "code": "SESSION_CLOSED", "retrySafe": False})
        if s.socket:
            try:
                await s.socket.close(code=1000)
            except (RuntimeError, OSError):
                pass
