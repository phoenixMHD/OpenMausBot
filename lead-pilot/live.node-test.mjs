import assert from 'node:assert/strict';
import { test } from 'node:test';
import { createLiveConfig, salesSoul, readBusinessBrief, knowledgeDefaults } from './connect-live.mjs';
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
  assert.match(cfg.everyBotRules, /lead_knowledge/);
  assert.deepEqual(cfg.newBotDefaults.profile.mcpServers, ['lead_knowledge']);
  assert.equal(cfg.mcpServers.lead_knowledge.env.LEAD_MCP_ROLE,'knowledge');
  assert.match(cfg.everyBotRules, /shared brief/);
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
  assert.match(roj.soul,/continuously records verified commercial businesses across categories/);
  assert.match(roj.soul,/Directory verification does not authorize outreach/);
  assert.ok(!roj.tools.allow.some(t => /dispatch/.test(t)));
  assert.ok(dara.tools.allow.includes('mcp:lead_sales:dispatch_next'));
  assert.ok(!aram.tools.allow.some(t => /dispatch|prepare_outreach/.test(t)));
});

test('sales context identifies LEAD and preserves internal-only customer context',()=>{
 const brief={identity:'LEAD software',strategy:{roles:{manager:'Sales pipeline'},priority:'medical_first',handoff_goal:'qualified_demo_interest'}};
 assert.match(salesSoul('Aram instructions',brief),/LEAD software/);
 assert.match(salesSoul('Aram instructions',brief),/not a public testimonial/);
 assert.throws(()=>salesSoul('',{}),/Incomplete/);
});

test('brief retrieval refuses unscoped commands before executing anything',()=>{
 assert.throws(()=>readBusinessBrief({mcpServers:{lead_management:{command:'/bin/sh',args:['-c','exit 0']}}}),/scoped LEAD backend/);
});

test('knowledge defaults preserve owner choices and grant only shared read tools',()=>{
 const actual=knowledgeDefaults({profile:{title:'Owner title',mcpServers:['calendar'],toolScope:{allow:['native:*']}},skills:[],routines:[]});
 assert.deepEqual(actual.profile.mcpServers,['calendar','lead_knowledge']);
 assert.equal(actual.profile.title,'Owner title');
 assert.ok(actual.profile.toolScope.allow.includes('mcp:lead_knowledge:get_business_knowledge'));
 assert.ok(!actual.profile.toolScope.allow.some(t=>/dispatch|queue_research/.test(t)));
});
