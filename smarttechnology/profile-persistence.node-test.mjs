import assert from 'node:assert/strict';
import { test } from 'node:test';
import { execFile } from 'node:child_process';
import { promisify } from 'node:util';
import { createServer } from 'node:http';
import { mkdtempSync, mkdirSync, rmSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { dirname, join } from 'node:path';
import { agentBrowserIntegration, closeBrowserSession } from '../server/browser-engine.ts';

const run = promisify(execFile);
const binary = process.env.OMB_NATIVE_BROWSER_BINARY;
const chrome = process.env.OMB_NATIVE_CHROME_BINARY;

for (const restoreSnapshots of [true, false]) {
  test(`rotating synthetic sign-in with snapshot restore ${restoreSnapshots}`, { skip: !binary || !chrome, timeout: 90_000 }, async () => {
    const folder = mkdtempSync(join(tmpdir(), 'saman-profile-auth-'));
    let current = 0;
    const server = createServer((req, res) => {
      if (req.url === '/login' || req.url === '/refresh') {
        if (req.url === '/refresh' && req.headers['x-test-token'] !== String(current)) {
          res.writeHead(401).end('AUTH REJECTED');
        } else {
          res.writeHead(200).end(String(++current));
        }
        return;
      }
      res.writeHead(200, { 'Content-Type': 'text/html' }).end(`<p id="status">LOADING</p><script>
        fetch(location.pathname === '/seed' ? '/login' : '/refresh', {headers: {'x-test-token': localStorage.getItem('synthetic-token') || ''}})
          .then(async response => { const text = await response.text(); if (response.ok) localStorage.setItem('synthetic-token', text); document.querySelector('#status').textContent = response.ok ? 'AUTH VALID' : text; });
      </script>`);
    });
    await new Promise(resolve => server.listen(0, '127.0.0.1', resolve));
    const origin = `http://127.0.0.1:${server.address().port}`;
    const spec = agentBrowserIntegration({ binaryPath: binary, session: 'auth', encryptionKey: '1'.repeat(64), restoreSnapshots, dataDir: folder, env: { HOME: folder, PATH: process.env.PATH, AGENT_BROWSER_EXECUTABLE_PATH: chrome } });
    const env = { HOME: folder, PATH: process.env.PATH, AGENT_BROWSER_EXECUTABLE_PATH: chrome,
      ...Object.fromEntries(Object.entries(spec.env).filter(([key]) => ['AGENT_BROWSER_SESSION', 'AGENT_BROWSER_PROFILE', 'AGENT_BROWSER_RESTORE', 'AGENT_BROWSER_RESTORE_SAVE', 'AGENT_BROWSER_ENCRYPTION_KEY', 'AGENT_BROWSER_HEADLESS', 'AGENT_BROWSER_HEADED', 'AGENT_BROWSER_CONFIG'].includes(key))) };
    mkdirSync(dirname(env.AGENT_BROWSER_CONFIG), { recursive: true });
    writeFileSync(env.AGENT_BROWSER_CONFIG, '{}\n');
    const command = async (...args) => JSON.parse((await run(binary, [...args, '--json'], { env, timeout: 30_000 })).stdout);
    const status = async () => {
      for (let attempt = 0; attempt < 15; attempt++) {
        const reply = await command('get', 'text', '#status');
        const text = reply.data?.text ?? '';
        if (text !== 'LOADING') return text;
        await new Promise(resolve => setTimeout(resolve, 100));
      }
      throw new Error('Synthetic authentication did not settle');
    };
    try {
      await command('open', `${origin}/seed`);
      assert.equal(await status(), 'AUTH VALID');
      assert.equal(await closeBrowserSession(binary, env), true);
      await command('open', origin);
      assert.equal(await status(), restoreSnapshots ? 'AUTH REJECTED' : 'AUTH VALID');
    } finally {
      await closeBrowserSession(binary, env).catch(() => {});
      await new Promise(resolve => server.close(resolve));
      rmSync(folder, { recursive: true, force: true });
    }
  });
}
