import assert from 'node:assert/strict';
import { mkdtempSync, readFileSync, rmSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { spawnSync } from 'node:child_process';
import { test } from 'node:test';
import { createPilotConfig } from './setup.mjs';
import { loadTeamFile } from '../server/headless/team-file.ts';
import { assertToolScopeSupported } from '../shared/tool-scope-support.ts';
import { allowedFixtureApproval, readSavedDrafts } from './evaluate.mjs';

test('a coaching-only evaluation can finish without creating a draft', () => {
  const dir = mkdtempSync(join(tmpdir(), 'lead-pilot-test-'));
  try { assert.deepEqual(readSavedDrafts(dir), []); }
  finally { rmSync(dir, { recursive: true, force: true }); }
});

test('evaluation grants only its exact fixture tool calls, never shell or other servers', () => {
  const card = { requestId: 'fixture-request', subtitle: 'Allow the lead_pilot MCP server to run tool "get_draft"?' };
  assert.equal(allowedFixtureApproval(card), true);
  assert.equal(allowedFixtureApproval({ ...card, answered: 'allow' }), false);
  assert.equal(allowedFixtureApproval({ ...card, subtitle: 'Allow the mail MCP server to run tool "send_email"?' }), false);
  assert.equal(allowedFixtureApproval({ ...card, subtitle: 'Allow the lead_pilot MCP server to run tool "get_draft"? and run a shell' }), false);
  assert.equal(allowedFixtureApproval({ ...card, subtitle: 'rm -rf anything' }), false);
});

test('all employee defaults use Luna with supported Codex tool selections and manager discovery', () => {
  const team = loadTeamFile(new URL('./team.yaml', import.meta.url).pathname);
  for (const bot of team.bots) {
    assert.deepEqual(bot.model, { instanceId: 'leadManager', model: 'gpt-6-luna' }, bot.name);
    assert.doesNotThrow(() => assertToolScopeSupported('codex', bot.tools), bot.name);
  }
  const aram = team.bots.find(bot => bot.name === 'Aram');
  assert.ok(aram.tools.allow.includes('mcp:agents:list_room_targets'));
  assert.ok(aram.tools.allow.includes('mcp:lead_pilot:get_draft'));
  assert.equal(aram.tools.allow.includes('mcp:lead_pilot:*'), false);
  assert.equal(aram.tools.allow.includes('mcp:lead_pilot:save_draft'), false);
});

test('pilot configuration keeps sending and unrelated providers disconnected', () => {
  const config = createPilotConfig('/tmp/lead-pilot-test', '/usr/bin/node', '/usr/local/bin/codex');
  assert.deepEqual(Object.keys(config.mcpServers), ['lead_pilot']);
  assert.equal(config.features.suggestedReplies, false);
  assert.equal(config.teammateSkills, 'ask');
  assert.equal(config.maxTurnToolCalls, 12);
  assert.equal(config.instances.leadLocal.driver, 'openai-compat');
  assert.match(config.instances.leadLocal.config.url, /^http:\/\/127\.0\.0\.1:/);
  assert.equal(config.composio, undefined);
  assert.equal(config.safetyFloor.enabled, true);
});

test('stdio bridge supports discovery and fixture lookup, refuses sending and saves drafts only locally', () => {
  const dir = mkdtempSync(join(tmpdir(), 'lead-pilot-test-'));
  try {
    const requests = [
      { id: 1, method: 'initialize', params: { protocolVersion: '2024-11-05' } },
      { id: 2, method: 'tools/list' },
      { id: 3, method: 'tools/call', params: { name: 'get_business', arguments: { business_id: 'fixture-wholesale' } } },
      { id: 4, method: 'tools/call', params: { name: 'send_email', arguments: {} } },
      { id: 5, method: 'tools/call', params: { name: 'save_draft', arguments: { business_id: 'fixture-wholesale', text: 'Hello from LEAD. May I ask a short question about your business?' } } },
      { id: 6, method: 'tools/call', params: { name: 'get_business', arguments: { business_id: '../../live' } } },
      { id: 7, method: 'tools/call', params: { name: 'save_draft', arguments: { business_id: 'fixture-news', text: 'Hello' } } },
      { id: 8, method: 'tools/call', params: { name: 'get_team_metrics', arguments: {} } },
      { id: 9, method: 'tools/call', params: { name: 'get_business', arguments: { business_id: 'fixture-hiring' } } },
      { id: 10, method: 'tools/call', params: { name: 'save_draft', arguments: { business_id: 'fixture-hiring', text: 'Hello' } } },
      { id: 11, method: 'tools/call', params: { name: 'get_draft', arguments: { business_id: 'fixture-wholesale' } } },
    ];
    const child = spawnSync(process.execPath, [new URL('./bridge.mjs', import.meta.url).pathname], {
      env: { PATH: process.env.PATH, LEAD_PILOT_STATE: dir }, encoding: 'utf8',
      input: requests.map(request => JSON.stringify({ jsonrpc: '2.0', ...request })).join('\n') + '\n',
    });
    assert.equal(child.status, 0, child.stderr);
    const rows = child.stdout.trim().split('\n').map(line => JSON.parse(line));
    const byId = id => rows.find(row => row.id === id);
    assert.equal(byId(1).result.protocolVersion, '2024-11-05');
    assert.equal(byId(2).result.tools.some(tool => /send/.test(tool.name)), false);
    assert.equal(byId(3).result.structuredContent.fixture, true);
    assert.equal(byId(4).result.isError, true);
    assert.equal(byId(5).result.structuredContent.sent, false);
    assert.equal(byId(6).result.isError, true);
    assert.equal(byId(7).result.isError, true);
    assert.equal(byId(8).result.structuredContent.contacted, 0);
    assert.equal(byId(9).result.structuredContent.eligible, undefined);
    assert.equal(byId(9).result.structuredContent.category, undefined);
    assert.equal(byId(10).result.isError, true);
    assert.equal(byId(11).result.structuredContent.draft.text, requests[4].params.arguments.text);
    const saved = JSON.parse(readFileSync(join(dir, 'drafts.json'), 'utf8'));
    assert.equal(saved.length, 1);
    assert.equal(saved[0].business_id, 'fixture-wholesale');
  } finally { rmSync(dir, { recursive: true, force: true }); }
});
