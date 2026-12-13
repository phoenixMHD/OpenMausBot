import assert from 'node:assert/strict';
import { spawn, execFileSync } from 'node:child_process';
import { mkdtempSync, writeFileSync, readFileSync, rmSync, mkdirSync } from 'node:fs';
import { pathToFileURL } from 'node:url';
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
  const brief={version:'fixture-sales-v1',identity:'LEAD software',strategy:{priority:'medical_first',handoff_goal:'qualified_demo_interest',roles:{manager:'Manage sales',researcher:'Find distributors',representative:'Earn demo interest'}}};
  const backend=join(state,'fixture-backend');
  mkdirSync(join(backend,'.venv/bin'),{recursive:true});
  const toolFile=join(state,'knowledge-tools.json');
  writeFileSync(toolFile,JSON.stringify(['get_business_brief','get_business_knowledge'].map(name=>({name,inputSchema:{type:'object',properties:{}}}))));
  writeFileSync(join(backend,'.venv/bin/python'),'#!/usr/bin/env node\nprocess.env.FAKE_MCP_TOOLS_FILE='+JSON.stringify(toolFile)+';import('+JSON.stringify(pathToFileURL(join(root,'server/testing/fake-mcp-server.ts')).href)+');\n',{mode:0o700});
  const config = createLiveConfig(createPilotConfig(state, process.execPath, codex), backend);
  delete config.instances.leadLocal;
  delete config.mcpServers.lead_knowledge;
  config.newBotDefaults.profile.title="Retained default title";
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
    await applyLive(url, brief, config);
    const { bots } = await get('bots?messages=0');
    for (const [name, server] of [['Aram','lead_management'],['Roj','lead_business'],['Dara','lead_sales']]) {
      const bot = bots.find(b => b.name === name);
      assert.ok(bot, name);
      assert.deepEqual(bot.mcpServers, [server,'lead_knowledge']);
      assert.equal(bot.modelSelection.model, 'gpt-6-luna');
      assert.equal(bot.composio, false);
      assert.equal(bot.approvalMode, 'ask');
      assert.equal(bot.tasks?.some(t => t.busy), false);
      assert.match(bot.soul,/fixture-sales-v1/);
      assert.match(bot.soul,/qualified_demo_interest/);
    }
    assert.equal((await get('mcp/servers')).servers.find(s=>s.name==='lead_knowledge').enabled,true);
    const defaults=JSON.parse(readFileSync(join(state,'config.json'),'utf8'));
    assert.equal(defaults.newBotDefaults.profile.title,'Retained default title');
    assert.deepEqual(defaults.newBotDefaults.profile.mcpServers,['lead_knowledge']);
    const future=await fetch(url+'/api/bots',{method:'POST',headers:{'content-type':'application/json'},body:JSON.stringify({name:'Future Operations',modelSelection:bots.find(b=>b.name==='Aram').modelSelection,computer:'off',helperModel:false})});
    assert.equal(future.ok,true,await future.clone().text());
    const futureBot=(await get('bots?messages=0')).bots.find(b=>b.name==='Future Operations');
    assert.deepEqual(futureBot.mcpServers,['lead_knowledge']);
    const first=await get('bots?messages=0');
    const room=first.groups.find(g=>g.name==='LEAD Pilot Review');
    assert.deepEqual(room.defaultResponder,{kind:'member',botId:first.bots.find(b=>b.name==='Aram').id});
    await applyLive(url, brief, config);
    assert.equal((await get('bots?messages=0')).bots.filter(b => ['Aram','Roj','Dara'].includes(b.name)).length, 3);
  } finally {
    await waitForExit(child, { signal: 'SIGTERM' });
    rmSync(state, { recursive: true, force: true });
  }
});
