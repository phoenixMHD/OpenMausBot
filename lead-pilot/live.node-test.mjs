import assert from 'node:assert/strict';
import { test } from 'node:test';
import { createLiveConfig } from './connect-live.mjs';
import { loadTeamFile } from '../server/headless/team-file.ts';
import { assertToolScopeSupported } from '../shared/tool-scope-support.ts';

test('live config scopes each employee to the existing ledger and sender without credentials', () => {
  const cfg = createLiveConfig({ mcpServers: { lead_pilot: { enabled: true } }, instances: {} }, '/tmp/backend');
  assert.equal(cfg.computerName, 'LEAD Company');
  assert.equal(cfg.mcpServers.lead_pilot.enabled, false);
  for (const [name, role] of [['lead_business', 'researcher'], ['lead_sales', 'representative'], ['lead_management', 'manager']]) {
    const server = cfg.mcpServers[name];
    assert.equal(server.command, '/tmp/backend/.venv/bin/python');
    assert.deepEqual(server.args, ['-m', 'lead_employees.live_mcp']);
    assert.deepEqual(server.env, { LEAD_MCP_ROLE: role });
    assert.equal(server.enabled, true);
  }
  assert.match(cfg.everyBotRules, /100/);
  assert.match(cfg.everyBotRules, /five/);
  assert.match(cfg.everyBotRules, /RamsPharma/);
});

test('live team keeps Luna and role-specific tools, no account or schedule tools', () => {
  const team = loadTeamFile(new URL('./team-live.yaml', import.meta.url).pathname);
  assert.deepEqual(team.bots.map(b => b.name), ['Aram', 'Roj', 'Dara']);
  for (const bot of team.bots) {
    assert.equal(bot.model.model, 'gpt-6-luna');
    assert.doesNotThrow(() => assertToolScopeSupported('codex', bot.tools));
    assert.ok(!bot.tools.allow.some(t => /lead_pilot|schedule|credential/.test(t)));
  }
  const roj = team.bots.find(b => b.name === 'Roj');
  const dara = team.bots.find(b => b.name === 'Dara');
  const aram = team.bots.find(b => b.name === 'Aram');
  assert.ok(roj.tools.allow.includes('mcp:lead_business:queue_research'));
  assert.ok(!roj.tools.allow.some(t => /dispatch/.test(t)));
  assert.ok(dara.tools.allow.includes('mcp:lead_sales:dispatch_next'));
  assert.ok(!aram.tools.allow.some(t => /dispatch|prepare_outreach/.test(t)));
});
