/** Optional production-side integration. Importing this module never connects.
 * The host must supply an OAuth access token after its own interactive login and
 * call connect only after showing permissions and receiving explicit approval.
 */
const ORIGIN = 'https://gismap.online';
const SERVER = 'https://mcp.gismap.online';
const SCOPES = Object.freeze({
  'layer.add': 'map:write', 'layer.style': 'map:write', 'layer.remove': 'map:write',
  'layer.list': 'map:read', 'map.camera.inspect': 'map:read',
});

export function createCommandExecutor(api, permissions) {
  const allowed = new Set(permissions);
  const owned = new Set();
  const completed = new Map();
  let active = true;
  let busy = false;
  return {
    stop() { active = false; },
    async execute(command) {
      if (!active) throw new Error('Disconnected');
      if (!command || command.type !== 'command' || typeof command.id !== 'string' || command.id.length > 128 || !command.id || !Object.hasOwn(SCOPES, command.action) || !allowed.has(SCOPES[command.action])) throw new Error('Unauthorized command');
      const fingerprint = JSON.stringify([command.action, command.arguments]);
      if (completed.has(command.id)) {
        const old = completed.get(command.id);
        if (old.fingerprint !== fingerprint) throw new Error('Command ID conflict');
        return old.result;
      }
      if (busy || completed.size >= 256) throw new Error('Command limit');
      busy = true;
      const response = { type: 'result', id: command.id, status: 'error', result: {} };
      // Reserve before invoking any handler, including handlers that fail after a side effect.
      completed.set(command.id, { fingerprint, result: response });
      try {
        const args = command.arguments;
        if (!args || typeof args !== 'object' || Array.isArray(args)) throw new Error('Invalid arguments');
        switch (command.action) {
          case 'layer.add': {
            const allowedKeys = ['url', 'type', 'title', 'where', 'renderer', 'opacity', 'visible', 'ignoreServiceScaleRange'];
            if (Object.keys(args).some(k => !allowedKeys.includes(k))) throw new Error('Invalid layer');
            if (!api.mapSpec.validate({ layers: [args] }).valid) throw new Error('Invalid layer');
            // Never adopt or mutate a pre-existing layer, even if its public URL matches.
            if (api.layers.get(args.url)) throw new Error('Layer already exists');
            const { url, ...options } = args;
            const layer = await api.layers.add(url, options);
            owned.add(String(layer.id));
            break;
          }
          case 'layer.style':
          case 'layer.remove': {
            if (!owned.has(args.layer)) throw new Error('Only session-created layers are writable');
            if (command.action === 'layer.style') {
              if (!api.mapSpec.validate({ layers: [{ url: 'https://example.com/validation', renderer: args.renderer }] }).valid) throw new Error('Invalid renderer');
              await api.layers.update(args.layer, { renderer: args.renderer });
            } else {
              await api.layers.remove(args.layer);
              owned.delete(args.layer);
            }
            break;
          }
          case 'layer.list':
            response.result = { ids: api.layers.list().map(l => String(l.id)).filter(id => owned.has(id)) };
            break;
          case 'map.camera.inspect': {
            const camera = api.camera.get();
            response.result = { longitude: camera.center[0], latitude: camera.center[1], zoom: camera.zoom, tilt: camera.tilt, heading: camera.heading };
            break;
          }
        }
        response.status = 'success';
      } catch {
        response.status = 'error';
        response.result = {};
      } finally { busy = false; }
      return response;
    },
  };
}

export async function connectGISMapMCP({ token, permissions, approved, api = globalThis.gisMapOnline, onPairing, onStatus = () => {} }) {
  if (globalThis.location?.origin !== ORIGIN || approved !== true) throw new Error('Explicit production-browser approval required');
  if (!Array.isArray(permissions) || !permissions.length || permissions.some(p => !['map:read', 'map:write'].includes(p))) throw new Error('Invalid permissions');
  if (typeof onPairing !== 'function') throw new Error('Host must display the pairing code');
  await api.ready;
  const response = await fetch(`${SERVER}/api/v1/sessions/pair`, {
    method: 'POST', headers: { Authorization: `Bearer ${token}`, 'Content-Type': 'application/json' },
    body: JSON.stringify({ approved: true, permissions }), credentials: 'omit', cache: 'no-store',
  });
  if (!response.ok) throw new Error('Pairing failed');
  const pairing = await response.json();
  const executor = createCommandExecutor(api, permissions);
  const socket = new WebSocket('wss://mcp.gismap.online/ws/v1/browser');
  const timer = setTimeout(() => disconnect(), Math.max(0, pairing.expiresAt * 1000 - Date.now()));
  let connected = false;
  async function disconnect() {
    executor.stop(); clearTimeout(timer); socket.close();
    try {
      await fetch(`${SERVER}/api/v1/sessions/revoke`, {
        method: 'POST', headers: { Authorization: `Bearer ${token}`, 'Content-Type': 'application/json' },
        body: JSON.stringify({ session_id: pairing.sessionId }), credentials: 'omit', cache: 'no-store',
      });
    } finally { onStatus('disconnected'); }
  }
  socket.onopen = () => socket.send(JSON.stringify({ token, session_id: pairing.sessionId, ticket: pairing.browserTicket, actions: Object.keys(SCOPES).filter(action => permissions.includes(SCOPES[action])) }));
  socket.onmessage = async event => {
    try {
      if (typeof event.data !== 'string' || new TextEncoder().encode(event.data).length > 40000) throw new Error('Oversized command');
      const message = JSON.parse(event.data);
      if (message.type === 'connected' && !connected) {
        connected = true; onStatus('waiting-for-agent');
        onPairing({ code: pairing.pairingCode, expiresIn: pairing.pairingExpiresIn, permissions });
        return;
      }
      if (!connected) throw new Error('Not connected');
      const result = await executor.execute(message);
      if (socket.readyState === WebSocket.OPEN) socket.send(JSON.stringify(result));
      onStatus(result.status === 'success' ? 'command-completed' : 'command-failed');
    } catch { await disconnect(); }
  };
  socket.onclose = () => { executor.stop(); clearTimeout(timer); onStatus('disconnected'); };
  socket.onerror = () => { executor.stop(); onStatus('connection-error'); };
  return { disconnect, sessionId: pairing.sessionId };
}
