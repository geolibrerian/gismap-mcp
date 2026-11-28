import asyncio
import time
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from fastmcp import FastMCP, Client
from fastmcp.server.auth import AccessToken
from app.live_auth import Principal, principal, LiveSettings, make_auth, UserTokenVerifier
from app.live_commands import BrowserResult, command_args
from app.session_broker import Broker
from app.live_api import make_router, register_tools
from app.service import ConfigError

SCOPES = frozenset({'app:describe', 'map:read', 'map:write'})
def user(subject='alice', client='agent', scopes=SCOPES, expiry=None):
    return Principal(subject, client, scopes, expiry or int(time.time()) + 3600)

class Socket:
    def __init__(self):
        self.sent = []
        self.closed = False
    async def send_json(self, message):
        self.sent.append(message)
    async def close(self, code=1000):
        self.closed = True

async def paired(broker, scopes=('map:read', 'map:write')):
    browser = user(client='browser')
    pair = await broker.create(browser, scopes)
    await broker.claim(user(), pair['pairingCode'])
    socket = Socket()
    await broker.connect(pair['sessionId'], browser, pair['browserTicket'], ['layer.list', 'layer.add'], socket)
    return pair, socket

async def test_pairing_identity_replay_permissions():
    b = Broker()
    pair = await b.create(user(client='browser'), ['map:read'])
    with pytest.raises(ConfigError):
        await b.claim(user('mallory'), pair['pairingCode'])
    await b.claim(user(), pair['pairingCode'])
    with pytest.raises(ConfigError):
        await b.claim(user(), pair['pairingCode'])
    with pytest.raises(ConfigError):
        await b.authorized(pair['sessionId'], user(client='other-agent'))
    with pytest.raises(ConfigError):
        await b.create(user(scopes=frozenset({'map:read'})), ['map:write'])

async def test_ticket_binding_and_replay():
    b = Broker()
    browser = user(client='browser')
    pair = await b.create(browser, ['map:read'])
    with pytest.raises(ConfigError):
        await b.connect(pair['sessionId'], user(client='wrong'), pair['browserTicket'], ['layer.list'], Socket())
    await b.connect(pair['sessionId'], browser, pair['browserTicket'], ['layer.list'], Socket())
    with pytest.raises(ConfigError):
        await b.connect(pair['sessionId'], browser, pair['browserTicket'], ['layer.list'], Socket())

async def test_command_roundtrip_idempotency_conflict():
    b = Broker(timeout=.1)
    pair, socket = await paired(b)
    sid = pair['sessionId']
    task = asyncio.create_task(b.execute(sid, user(), '1', 'layer.list', {}, {'layer.list'}))
    await asyncio.sleep(.01)
    assert len(socket.sent) == 1
    b.resolve(sid, BrowserResult(type='result', id='1', status='success', result={'ids': ['a']}))
    assert (await task)['result'] == {'ids': ['a']}
    assert (await b.execute(sid, user(), '1', 'layer.list', {}, {'layer.list'}))['status'] == 'success'
    assert len(socket.sent) == 1
    with pytest.raises(ConfigError) as exc:
        await b.execute(sid, user(), '1', 'layer.add', {'url': 'https://example.com/a'}, {'layer.add'})
    assert exc.value.code == 'COMMAND_ID_CONFLICT'

async def test_timeout_never_reexecutes_and_disconnect_resolves():
    b = Broker(timeout=.01)
    pair, socket = await paired(b)
    args = (pair['sessionId'], user(), '1', 'layer.list', {}, {'layer.list'})
    assert (await b.execute(*args))['executionStatus'] == 'unknown'
    await b.execute(*args)
    assert len(socket.sent) == 1
    task = asyncio.create_task(b.execute(pair['sessionId'], user(), '2', 'layer.list', {}, {'layer.list'}))
    await asyncio.sleep(0)
    await b.close(pair['sessionId'])
    assert (await task)['code'] == 'SESSION_CLOSED'
    assert socket.closed

async def test_expiry_revocation_isolation():
    now = [time.time()]
    b = Broker(clock=lambda: now[0])
    pair, socket = await paired(b)
    with pytest.raises(ConfigError):
        await b.revoke(pair['sessionId'], user('bob'))
    now[0] += 1801
    await b.sweep()
    assert not b.sessions and socket.closed
    pair = await b.create(user(expiry=int(now[0]+4000)), ['map:read'])
    now[0] += 121
    with pytest.raises(ConfigError):
        await b.claim(user(expiry=int(now[0]+4000)), pair['pairingCode'])

async def test_scope_capability_and_invalid_browser_result():
    b = Broker(timeout=.1)
    pair, _ = await paired(b, ['map:read'])
    with pytest.raises(ConfigError) as exc:
        await b.execute(pair['sessionId'], user(), '1', 'layer.add', {'url': 'https://example.com/a'}, {'layer.add'})
    assert exc.value.code == 'FORBIDDEN'
    with pytest.raises(ConfigError):
        await b.execute(pair['sessionId'], user(), '1', 'layer.list', {}, set())
    task = asyncio.create_task(b.execute(pair['sessionId'], user(), '2', 'layer.list', {}, {'layer.list'}))
    await asyncio.sleep(.01)
    with pytest.raises(ConfigError):
        b.resolve(pair['sessionId'], BrowserResult(type='result', id='2', status='success', result={'features': [{'secret': 1}]}))
    await b.close(pair['sessionId'])
    await task

@pytest.mark.parametrize('action,args', [('eval', {'code': 'alert(1)'}), ('layer.add', {'url': 'https://localhost/x'}), ('layer.remove', {'layer': '../private'}), ('layer.style', {'layer': 'a', 'renderer': {'type': 'arcgis', 'json': {}}}), ('layer.list', {'extra': True})])
def test_command_allowlist(action, args):
    with pytest.raises(ConfigError):
        command_args(action, args)

class Verifier:
    async def verify_token(self, token):
        if token != 'valid':
            return None
        return AccessToken(token=token, client_id='browser', scopes=list(SCOPES), claims={'sub': 'alice', 'client_id': 'browser', 'exp': int(time.time())+3600})

def test_pairing_rest_and_websocket_authentication():
    b = Broker()
    app = FastAPI()
    app.include_router(make_router(b, Verifier(), 'https://mcp.gismap.online'))
    with TestClient(app) as client:
        payload = {'permissions': ['map:read'], 'approved': True}
        assert client.post('/api/v1/sessions/pair', json=payload).status_code == 403
        headers = {'origin': 'https://gismap.online'}
        assert client.post('/api/v1/sessions/pair', json=payload, headers=headers).status_code == 401
        headers['authorization'] = 'Bearer valid'
        response = client.post('/api/v1/sessions/pair', json=payload, headers=headers)
        assert response.headers['cache-control'] == 'no-store'
        pair = response.json()
        with client.websocket_connect('/ws/v1/browser', headers={'origin': 'https://gismap.online'}) as ws:
            ws.send_json({'token': 'valid', 'session_id': pair['sessionId'], 'ticket': pair['browserTicket'], 'actions': ['layer.list']})
            assert ws.receive_json()['type'] == 'connected'
        assert not b.sessions
        with pytest.raises(Exception):
            with client.websocket_connect('/ws/v1/browser', headers={'origin': 'https://evil.example'}):
                pass

async def test_live_tools_require_identity_and_fresh_manifest():
    b = Broker()
    pair, _ = await paired(b)
    class Discovery:
        async def get(self, name):
            return {'stale': True, 'data': {'actions': []}}
    mcp = FastMCP('test')
    register_tools(mcp, b, Discovery(), lambda: user())
    async with Client(mcp) as client:
        assert len(await client.list_tools()) == 3
        result = await client.call_tool('gismap_live_command', {'session_id': pair['sessionId'], 'command_id': '1', 'action': 'layer.list', 'arguments': {}}, raise_on_error=False)
        assert result.is_error
        await client.call_tool('gismap_revoke_session', {'session_id': pair['sessionId']})
        assert not b.sessions


def test_settings_fail_closed(monkeypatch):
    monkeypatch.setenv('GISMAP_ENABLE_LIVE_CONTROL', 'true')
    monkeypatch.delenv('GISMAP_OAUTH_ISSUER', raising=False)
    monkeypatch.delenv('GISMAP_OAUTH_JWKS_URI', raising=False)
    with pytest.raises(ValueError):
        LiveSettings.from_env()
    assert make_auth(LiveSettings()) == (None, None)

async def test_real_jwt_verification_and_oauth_metadata():
    import jwt
    from cryptography.hazmat.primitives.asymmetric import rsa
    from cryptography.hazmat.primitives import serialization
    from fastmcp.server.auth import RemoteAuthProvider
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    private = key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption())
    public = key.public_key().public_bytes(serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo).decode()
    verifier = UserTokenVerifier(public_key=public, issuer='https://auth.example.com', audience='https://mcp.gismap.online/mcp', algorithm='RS256', required_scopes=['app:describe'])
    claims = {'sub':'alice', 'client_id':'agent', 'iss':'https://auth.example.com', 'aud':'https://mcp.gismap.online/mcp', 'exp':int(time.time())+60, 'scope':'app:describe map:read'}
    encode = lambda c: jwt.encode(c, private, algorithm='RS256')
    assert await verifier.verify_token(encode(claims))
    for changes in [{'aud':'other'}, {'iss':'https://evil.example'}, {'exp':int(time.time())-1}, {'scope':'map:read'}, {'sub':None}, {'client_id':None}]:
        assert await verifier.verify_token(encode(claims | changes)) is None
    assert await verifier.verify_token(jwt.encode(claims, 'attacker-controlled-secret-at-least-32-bytes', algorithm='HS256')) is None
    auth = RemoteAuthProvider(token_verifier=verifier, authorization_servers=['https://auth.example.com'], base_url='https://mcp.gismap.online')
    server = FastMCP('protected', auth=auth)
    http_app = server.http_app(path='/mcp', stateless_http=True)
    with TestClient(http_app) as client:
        response = client.post('/mcp', json={})
        assert response.status_code == 401
        assert 'resource_metadata' in response.headers['www-authenticate']
        metadata = client.get('/.well-known/oauth-protected-resource/mcp').json()
        assert metadata['resource'] == 'https://mcp.gismap.online/mcp'
        assert metadata['authorization_servers'] == ['https://auth.example.com/']

async def test_capacity_busy_and_token_expiry():
    b = Broker(timeout=.1)
    pair, _ = await paired(b)
    for _ in range(4):
        await b.create(user(client='browser'), ['map:read'])
    with pytest.raises(ConfigError) as error:
        await b.create(user(client='browser'), ['map:read'])
    assert error.value.code == 'SESSION_LIMIT'
    with pytest.raises(ConfigError):
        await b.authorized(pair['sessionId'], user(expiry=int(time.time())-1))
    task = asyncio.create_task(b.execute(pair['sessionId'], user(), '1', 'layer.list', {}, {'layer.list'}))
    await asyncio.sleep(.01)
    with pytest.raises(ConfigError) as error:
        await b.execute(pair['sessionId'], user(), '2', 'layer.list', {}, {'layer.list'})
    assert error.value.code == 'SESSION_BUSY'
    await b.close(pair['sessionId'])
    await task

def test_authenticated_mcp_to_browser_roundtrip():
    """Real MCP HTTP auth -> claim -> command -> WebSocket result -> MCP reply."""
    import json
    import jwt
    from contextlib import asynccontextmanager
    from concurrent.futures import ThreadPoolExecutor
    from cryptography.hazmat.primitives.asymmetric import rsa
    from cryptography.hazmat.primitives import serialization
    from fastmcp.server.auth import RemoteAuthProvider
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    private = key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption())
    public = key.public_key().public_bytes(serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo).decode()
    verifier = UserTokenVerifier(public_key=public, issuer='https://auth.example.com', audience='https://mcp.gismap.online/mcp', required_scopes=['app:describe'])
    def token(client):
        return jwt.encode({'sub':'alice', 'client_id':client, 'iss':'https://auth.example.com', 'aud':'https://mcp.gismap.online/mcp', 'exp':int(time.time())+60, 'scope':'app:describe map:read'}, private, algorithm='RS256')
    from fastmcp.server.dependencies import get_access_token
    b = Broker(timeout=2)
    class Discovery:
        async def get(self, name):
            return {'stale':False, 'data':{'actions':[{'id':'layer.list', 'validatedExecution':True, 'inputSchema':{'type':'object','additionalProperties':False}}]}}
    auth = RemoteAuthProvider(token_verifier=verifier, authorization_servers=['https://auth.example.com'], base_url='https://mcp.gismap.online')
    mcp = FastMCP('roundtrip', auth=auth)
    register_tools(mcp, b, Discovery(), lambda: principal(get_access_token()))
    http_app = mcp.http_app(path='/mcp', stateless_http=True)
    @asynccontextmanager
    async def lifespan(app):
        async with http_app.lifespan(app):
            yield
    app = FastAPI(lifespan=lifespan)
    app.include_router(make_router(b, verifier, 'https://mcp.gismap.online'))
    app.mount('/', http_app)
    browser_token, agent_token = token('browser'), token('agent')
    with TestClient(app) as client:
        pair = client.post('/api/v1/sessions/pair', headers={'origin':'https://gismap.online', 'authorization':f'Bearer {browser_token}'}, json={'approved':True, 'permissions':['map:read']}).json()
        def call(name, arguments):
            response = client.post('/mcp', headers={'authorization':f'Bearer {agent_token}', 'accept':'application/json, text/event-stream'}, json={'jsonrpc':'2.0','id':1,'method':'tools/call','params':{'name':name,'arguments':arguments}})
            assert response.status_code == 200, response.text
            payload = json.loads(next(line[6:] for line in response.text.splitlines() if line.startswith('data: ')))
            assert not payload['result'].get('isError'), payload
            return payload['result']
        with client.websocket_connect('/ws/v1/browser', headers={'origin':'https://gismap.online'}) as ws:
            ws.send_json({'token':browser_token,'session_id':pair['sessionId'],'ticket':pair['browserTicket'],'actions':['layer.list']})
            assert ws.receive_json()['type'] == 'connected'
            call('gismap_pair_session', {'pairing_code':pair['pairingCode']})
            with ThreadPoolExecutor() as executor:
                result = executor.submit(call, 'gismap_live_command', {'session_id':pair['sessionId'],'command_id':'roundtrip','action':'layer.list','arguments':{}})
                command = ws.receive_json()
                assert command['id'] == 'roundtrip'
                ws.send_json({'type':'result','id':'roundtrip','status':'success','result':{'ids':['session-layer']}})
                assert 'session-layer' in str(result.result(timeout=5))
            call('gismap_revoke_session', {'session_id':pair['sessionId']})
        assert not b.sessions
