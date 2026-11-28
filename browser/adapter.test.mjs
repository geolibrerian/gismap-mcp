import test from 'node:test';
import assert from 'node:assert/strict';
import {createCommandExecutor, connectGISMapMCP} from './adapter.mjs';

function mock() {
  const layers = [{id: 'private-existing', url: 'https://example.org/private'}];
  let adds = 0;
  return {
    get adds() {return adds;},
    mapSpec: {validate: () => ({valid: true})},
    layers: {
      get: key => layers.find(l => l.id === key || l.url === key),
      list: () => layers,
      add: async (url) => {adds++; const layer = {id: `new-${adds}`, url}; layers.push(layer); return layer;},
      update: async () => {},
      remove: async id => {const i = layers.findIndex(l => l.id === id); layers.splice(i, 1);},
    },
    camera: {get: () => ({center: [-122, 37], zoom: 8, tilt: 0, heading: 0})},
  };
}
const command = (id, action, args = {}) => ({type: 'command', id, action, arguments: args});

test('only session-created layers are readable and writable; duplicate commands do not repeat', async () => {
  const api = mock();
  const executor = createCommandExecutor(api, ['map:read', 'map:write']);
  assert.equal((await executor.execute(command('1', 'layer.remove', {layer: 'private-existing'}))).status, 'error');
  const add = command('2', 'layer.add', {url: 'https://example.org/new', type: 'geojson'});
  assert.equal((await executor.execute(add)).status, 'success');
  await executor.execute(add);
  assert.equal(api.adds, 1);
  assert.deepEqual((await executor.execute(command('3', 'layer.list'))).result, {ids: ['new-1']});
  await assert.rejects(executor.execute(command('2', 'layer.list')));
  assert.equal((await executor.execute(command('4', 'layer.remove', {layer: 'new-1'}))).status, 'success');
  assert.equal(api.layers.list()[0].id, 'private-existing');
});

test('scope checks, arbitrary commands and disconnect fail closed', async () => {
  const executor = createCommandExecutor(mock(), ['map:read']);
  await assert.rejects(executor.execute(command('1', 'layer.add', {url:'https://example.com/a'})));
  await assert.rejects(executor.execute(command('2', 'eval', {code:'alert(1)'})));
  assert.equal((await executor.execute(command('3', 'map.camera.inspect'))).result.longitude, -122);
  executor.stop();
  await assert.rejects(executor.execute(command('4', 'layer.list')));
});

test('adapter cannot connect outside explicitly approved production origin', async () => {
  await assert.rejects(connectGISMapMCP({approved: true, token:'secret', permissions:['map:read']}));
});
