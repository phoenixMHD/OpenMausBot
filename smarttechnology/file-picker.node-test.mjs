import assert from 'node:assert/strict';
import { test } from 'node:test';
import { createServer } from 'node:http';
import { mkdtempSync, mkdirSync, writeFileSync, rmSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { dirname, join } from 'node:path';
import { agentBrowserIntegration, closeBrowserSession } from '../server/browser-engine.ts';
import { BrowserRuntime } from '../server/browser-runtime.ts';
import { relayCommand } from '../server/browser-relay.ts';

const binary = process.env.OMB_NATIVE_BROWSER_BINARY;
const chrome = process.env.OMB_NATIVE_CHROME_BINARY;
test('the existing browser uploads through a detached picker without changing its profile', { skip: !binary || !chrome, timeout: 90000 }, async () => {
  const folder = mkdtempSync(join(tmpdir(), 'saman-picker-'));
  const server = createServer((_req, res) => res.writeHead(200, { 'Content-Type': 'text/html' }).end(`<button id="choose" onclick="const f=document.createElement('input');f.type='file';f.onchange=()=>document.querySelector('#result').textContent=f.files[0].name;f.click()">Choose image</button><p id="result">EMPTY</p>`));
  await new Promise(resolve => server.listen(0, '127.0.0.1', resolve));
  const spec = agentBrowserIntegration({ binaryPath: binary, session: 'picker', encryptionKey: '2'.repeat(64), restoreSnapshots: false, dataDir: folder, env: { HOME: folder, PATH: process.env.PATH, AGENT_BROWSER_EXECUTABLE_PATH: chrome } });
  spec.env = Object.fromEntries(Object.entries(spec.env).filter(([key]) => ['PATH', 'AGENT_BROWSER_SESSION', 'AGENT_BROWSER_PROFILE', 'AGENT_BROWSER_RESTORE', 'AGENT_BROWSER_RESTORE_SAVE', 'AGENT_BROWSER_ENCRYPTION_KEY', 'AGENT_BROWSER_HEADLESS', 'AGENT_BROWSER_HEADED', 'AGENT_BROWSER_CONFIG', 'AGENT_BROWSER_EXECUTABLE_PATH'].includes(key)));
  spec.env.HOME = folder;
  mkdirSync(dirname(spec.env.AGENT_BROWSER_CONFIG), { recursive: true });
  writeFileSync(spec.env.AGENT_BROWSER_CONFIG, '{}\n');
  const file = join(folder, 'approved-image.txt'); writeFileSync(file, 'synthetic upload');
  const runtime = new BrowserRuntime({ relayCommand });
  const call = (name, args) => runtime.agentRpc('picker', spec, 'tools/call', { name, arguments: args });
  try {
    const opened = await call('agent_browser_open', { url: `http://127.0.0.1:${server.address().port}` });
    assert.notEqual(opened.isError, true, JSON.stringify(opened));
    assert.match(JSON.stringify(await call('agent_browser_get_text', { selector: 'body' })), /EMPTY/);
    await call('agent_browser_click', { selector: '#choose' });
    const unsupported = await call('agent_browser_upload', { selector: 'input[type=file]', files: [file] });
    assert.equal(unsupported.isError, true);
    const result = await call('agent_browser_upload', { trigger: '#choose', files: [file] });
    assert.notEqual(result.isError, true, JSON.stringify(result));
    const page = await call('agent_browser_get_text', { selector: '#result' });
    assert.match(JSON.stringify(page), /approved-image.txt/);
  } finally {
    await runtime.closeAll();
    await closeBrowserSession(binary, { ...spec.env, HOME: folder, PATH: process.env.PATH, AGENT_BROWSER_EXECUTABLE_PATH: chrome }).catch(() => {});
    await new Promise(resolve => server.close(resolve)); rmSync(folder, { recursive: true, force: true });
  }
});
