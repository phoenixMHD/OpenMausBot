import { existsSync, mkdirSync, writeFileSync } from 'node:fs';
import { homedir } from 'node:os';
import { dirname, join, resolve } from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';
import { execFileSync } from 'node:child_process';

export const pilotDir = join(homedir(), 'Library', 'Application Support', 'LEAD Company Pilot');
export const root = resolve(dirname(fileURLToPath(import.meta.url)), '..');
export const ports = { server: 18879, ui: 18880, webhook: 18881 };

export function createPilotConfig(state, node, codex) {
  return {
    computerName: 'LEAD Company Pilot', language: 'en',
    onboarding: { completedAt: '2026-12-01T20:00:00.000Z', version: 1, reelSeen: true },
    everyBotRules: 'This is an isolated LEAD pilot with synthetic business evidence. Never contact anyone, connect accounts, start schedules or modify the existing LEAD Employees runtime. Use only the supplied pilot tools and identify fixture results as tests.',
    instances: {
      leadManager: { driver: 'codex', displayName: 'LEAD manager — Codex', config: { cli: codex } },
      leadLocal: { driver: 'openai-compat', displayName: 'LEAD local — Ollama',
        config: { url: 'http://127.0.0.1:11439/v1', catalog: 'ollama', model: 'qwen3:4b', local: true, replyWaitMinutes: 3 } },
    },
    mcpServers: { lead_pilot: { enabled: true, command: node,
      args: [join(root, 'lead-pilot', 'bridge.mjs')], env: { LEAD_PILOT_STATE: join(state, 'business-tools') }, resultBudget: 8000 } },
    decider: { enabled: false }, helper: {},
    safetyFloor: { enabled: true }, teammateSkills: 'ask', maxTurnToolCalls: 12,
    rooms: { turnTimeoutMinutes: 3 }, mcp: { callTimeoutMinutes: 1 },
    threads: { maxConcurrentPerBot: 1 }, burst: { maxParallel: 1 },
    features: { suggestedReplies: false, phonePush: false, cloudComputerAutoReplace: false, promotions: false },
  };
}

export function setup() {
  mkdirSync(pilotDir, { recursive: true, mode: 0o700 });
  const configPath = join(pilotDir, 'config.json');
  if (existsSync(configPath)) {
    console.log(`Kept existing pilot configuration: ${configPath}`);
    return;
  }
  const codex = execFileSync('/usr/bin/which', ['codex'], { encoding: 'utf8' }).trim();
  writeFileSync(configPath, JSON.stringify(createPilotConfig(pilotDir, process.execPath, codex), null, 2) + '\n', { mode: 0o600, flag: 'wx' });
  console.log(`Created isolated pilot configuration: ${configPath}`);
}

export async function applyTeam(url = `http://127.0.0.1:${ports.server}`) {
  if (!/^http:\/\/127\.0\.0\.1:[1-9]\d{0,4}$/.test(url)) throw new Error('Pilot setup requires an explicit loopback server.');
  const request = async (path, options) => {
    const response = await fetch(`${url}/api/${path}`, { ...options, signal: AbortSignal.timeout(10_000) });
    if (!response.ok) throw new Error(`Pilot ${path}: HTTP ${response.status}`);
    return response.json();
  };
  const config = await request('config');
  if (config.computerName !== 'LEAD Company Pilot') throw new Error('Refusing to change a server that is not the LEAD Company Pilot.');
  execFileSync(process.execPath, ['server/openmausbot.ts', 'team', 'apply', 'lead-pilot/team.yaml', '--url', url], { cwd: root, stdio: 'inherit' });
  const { bots } = await request('bots?messages=0');
  for (const name of ['Aram', 'Roj', 'Dara']) {
    const matches = bots.filter(bot => bot.name === name);
    if (matches.length !== 1) throw new Error(`Expected exactly one pilot ${name}.`);
    await request(`bots/${matches[0].id}`, { method: 'PATCH', headers: { 'content-type': 'application/json' },
      body: JSON.stringify({ composio: false, mcpServers: ['lead_pilot'], helperModel: false,
        memoryUpkeep: false, cacheKeepWarm: false, notifications: false, outbound: { policy: 'ask' } }) });
  }
  console.log('Pilot profiles configured: no connected apps, background helpers, memory upkeep or keep-warm calls.');
}

if (process.argv[1] && import.meta.url === pathToFileURL(resolve(process.argv[1])).href) {
  setup();
  if (process.argv.includes('--apply')) await applyTeam();
}
