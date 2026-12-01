import assert from 'node:assert/strict';
import { spawn, execFileSync } from 'node:child_process';
import { mkdtempSync, writeFileSync, rmSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { test } from 'node:test';
import { setTimeout as pause } from 'node:timers/promises';
import { freePortBlock } from '../server/testing/ports.ts';
import { waitForExit } from '../server/testing/cleanup.ts';
import { createPilotConfig, root } from './setup.mjs';
import { createLiveConfig, applyLive } from './connect-live.mjs';

test('live connection applies only employee profiles in a disposable app, without contacting businesses', { timeout: 90000 }, async () => {
  const state = mkdtempSync(join(tmpdir(), 'lead-live-connection-'));
  const port = await freePortBlock([0, 1]);
  const url = `http://127.0.0.1:${port}`;
  const codex = execFileSync('/usr/bin/which', ['codex'], { encoding: 'utf8' }).trim();
  const config = createLiveConfig(createPilotConfig(state, process.execPath, codex), '/nonexistent/fixture/backend');
  delete config.instances.leadLocal;
  writeFileSync(join(state, 'config.json'), JSON.stringify(config), { mode: 0o600 });
  const env = Object.fromEntries(['PATH', 'HOME', 'USER', 'LOGNAME', 'SHELL', 'TMPDIR', 'LANG'].flatMap(k => process.env[k] ? [[k, process.env[k]]] : []));
  Object.assign(env, { OMB_DATA_DIR: state, OMB_PORT: String(port), OMB_WEBHOOK_PORT: String(port + 1), OMB_HELPER_INSTANCE: '', TZ: 'Asia/Baghdad' });
  const child = spawn(process.execPath, ['server/index.ts'], { cwd: root, env, stdio: 'ignore' });
  const get = async path => {
    const res = await fetch(`${url}/api/${path}`, { signal: AbortSignal.timeout(2000) });
    assert.equal(res.ok, true);
    return res.json();
  };
  try {
    const deadline = Date.now() + 60000;
    while (true) {
      try { await get('health'); break; }
      catch (error) { if (child.exitCode !== null || Date.now() >= deadline) throw error; await pause(500); }
    }
    await applyLive(url);
    const { bots } = await get('bots?messages=0');
    for (const [name, server] of [['Aram','lead_management'],['Roj','lead_business'],['Dara','lead_sales']]) {
      const bot = bots.find(b => b.name === name);
      assert.ok(bot, name);
      assert.deepEqual(bot.mcpServers, [server]);
      assert.equal(bot.modelSelection.model, 'gpt-6-luna');
      assert.equal(bot.composio, false);
      assert.equal(bot.approvalMode, 'ask');
      assert.equal(bot.tasks?.some(t => t.busy), false);
    }
    await applyLive(url);
    assert.equal((await get('bots?messages=0')).bots.filter(b => ['Aram','Roj','Dara'].includes(b.name)).length, 3);
  } finally {
    await waitForExit(child, { signal: 'SIGTERM' });
    rmSync(state, { recursive: true, force: true });
  }
});
