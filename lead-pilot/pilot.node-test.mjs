import assert from 'node:assert/strict';
import { mkdtempSync, readFileSync, rmSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { spawnSync } from 'node:child_process';
import { test } from 'node:test';
import { createPilotConfig } from './setup.mjs';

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
    const saved = JSON.parse(readFileSync(join(dir, 'drafts.json'), 'utf8'));
    assert.equal(saved.length, 1);
    assert.equal(saved[0].business_id, 'fixture-wholesale');
  } finally { rmSync(dir, { recursive: true, force: true }); }
});
