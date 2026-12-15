import assert from 'node:assert/strict';
import { spawnSync } from 'node:child_process';
import { fileURLToPath, pathToFileURL } from 'node:url';
import { resolve, join } from 'node:path';
import { homedir } from 'node:os';
import { mkdirSync, copyFileSync, constants, readFileSync, writeFileSync } from 'node:fs';
import { installDaily } from './daily-routine.mjs';

export const metricoolUrl = 'https://ai.metricool.com/mcp';
export const isolationRule = 'The LEAD rules below apply only to LEAD employees. SmartTechnology is independent: its employees must not access LEAD data, knowledge tools, workers or outreach channels.\n\n';
const root = fileURLToPath(new URL('..', import.meta.url));

export async function configure(url, teamFile = fileURLToPath(new URL('team.json', import.meta.url)), workingFolder = join(homedir(), 'Library/Application Support/SmartTechnology/Saman'), daily = false, preserveBrowser = false) {
  if (!/^http:\/\/127\.0\.0\.1:[1-9]\d{0,4}$/.test(url)) throw new Error('An explicit loopback OpenMaus URL is required.');
  const request = async (path, body, method = body ? 'POST' : 'GET') => {
    const response = await fetch(`${url}/api/${path}`, { method, headers: { 'content-type': 'application/json' }, ...(body ? { body: JSON.stringify(body) } : {}), signal: AbortSignal.timeout(15000) });
    if (!response.ok) throw new Error(`${path}: HTTP ${response.status}: ${(await response.text()).slice(0, 300)}`);
    return response.json();
  };
  const before = await request('bots?messages=0');
  const existing = before.bots.filter(bot => bot.name === 'Saman');
  if (existing.length > 1 || existing.some(bot => bot.section !== 'SmartTechnology')) throw new Error('Saman name collision; existing employees were preserved.');
  if (preserveBrowser && existing.length !== 1) throw new Error('Workflow-only refresh requires the existing Saman employee.');
  if (existing.some(bot => bot.busy || bot.tasks?.some(task => task.busy || task.activity === 'waiting-on-you'))) throw new Error('Wait until Saman is idle.');
  const servers = (await request('mcp/servers')).servers;
  const prior = servers.find(server => server.name === 'metricool');
  if (preserveBrowser && !prior) throw new Error('Workflow-only refresh requires the existing Metricool connection.');
  if (prior && (prior.url !== metricoolUrl || !prior.enabled)) throw new Error('Existing Metricool connection differs or is disabled; preserve it for review.');
  if (!prior) {
    await request('mcp/servers', { name: 'metricool', url: metricoolUrl });
    await request('mcp/servers/metricool', { enabled: true }, 'PATCH');
  }
  if (preserveBrowser) {
    const text = readFileSync(new URL('./product-merchandising/SKILL.md', import.meta.url), 'utf8');
    const skill = (await request(`bots/${existing[0].id}/skills`)).skills.find(skill => skill.name === 'product-merchandising');
    const old = skill ? await request(`bots/${existing[0].id}/skills/product-merchandising`) : null;
    if (old?.text !== text) {
      if (skill) await request(`bots/${existing[0].id}/skills/product-merchandising`, undefined, 'DELETE');
      try {
        await request(`bots/${existing[0].id}/skill-template`, { name: 'product-merchandising', description: 'Verified product feeds, native Stories and Marketplace listings', warnings: [], source: 'smarttechnology/product-merchandising/SKILL.md', text, enabled: skill?.enabled ?? true });
      } catch (error) {
        if (old?.text) await request(`bots/${existing[0].id}/skill-template`, { name: 'product-merchandising', description: skill.description, warnings: [], source: skill.source, text: old.text, enabled: skill.enabled });
        throw error;
      }
    }
  } else {
    const applied = spawnSync(process.execPath, ['--experimental-strip-types', 'server/openmausbot.ts', 'team', 'apply', teamFile, '--url', url, '--json'], { cwd: root, encoding: 'utf8', timeout: 90000 });
    if (applied.status !== 0) throw new Error(`Team installation stopped: ${applied.stderr || applied.stdout}`);
  }
  const config = await request('config');
  if (preserveBrowser && config.everyBotRules && !config.everyBotRules.startsWith(isolationRule)) throw new Error('Restore the existing team isolation before refreshing this workflow.');
  if (config.everyBotRules && !config.everyBotRules.startsWith(isolationRule)) await request('config', { everyBotRules: isolationRule + config.everyBotRules }, 'PATCH');
  let after = await request('bots?messages=0');
  const saman = after.bots.find(bot => bot.name === 'Saman' && bot.section === 'SmartTechnology');
  assert.ok(saman, 'Saman was not created');
  mkdirSync(workingFolder, { recursive: true, mode: 0o700 });
  try { copyFileSync(new URL('workflow-defaults.json', import.meta.url), join(workingFolder, 'workflow.json'), constants.COPYFILE_EXCL); }
  catch (error) { if (error.code !== 'EEXIST') throw error; }
  const workflowPath = join(workingFolder, 'workflow.json');
  const workflow = JSON.parse(readFileSync(workflowPath, 'utf8'));
  const renderer = { command: process.execPath, script: join(root, 'smarttechnology/render-reel.mjs'), storyboard_supported: true, storyboard_duration_seconds: 15 };
  const collector = { command: 'python3', script: join(root, 'smarttechnology/collect_products.py') };
  const imagePreparer = { command: process.execPath, script: join(root, 'smarttechnology/prepare-image.mjs'), method: 'native_luna_background_exact_product', image_api_calls: 0 };
  const posterRenderer = { command: process.execPath, script: join(root, 'smarttechnology/render-poster.mjs'), format: '1080x1350', story_format: '1080x1920', native_sorani_text: true };
  const nativeRepublisher = { command: 'python3', script: join(root, 'smarttechnology/native_repurpose.py') };
  const routes = {};
  for (const key of ['facebook_story', 'instagram_story', 'facebook_marketplace']) {
    routes[key] = { enabled: false, account_url: null, location: null, pilot_authorized: false,
      pilot: { passed: false }, ...workflow.repurpose?.routes?.[key] };
  }
  const repurpose = { enabled: false, ...workflow.repurpose, routes };
  const videoProcessing = workflow.video_processing ?? JSON.parse(readFileSync(new URL('workflow-defaults.json', import.meta.url), 'utf8')).video_processing;
  const motionRenderer = { command: process.execPath, script: join(root, 'smarttechnology/render-motion.mjs'), method: 'layered_local_motion_graphics', video_api_calls: 0 };
  const videoReviewer = { command: process.execPath, script: join(root, 'smarttechnology/review-video.mjs'), method: 'single_bounded_jpeg_sheet' };
  const audioPreparer = { command: process.execPath, script: join(root, 'smarttechnology/prepare-audio.mjs'), catalog: join(workingFolder, 'audio/catalog.json') };
  const defaultAudioSelection = JSON.parse(readFileSync(new URL('workflow-defaults.json', import.meta.url), 'utf8')).audio_selection;
  const audioSelection = preserveBrowser ? (workflow.audio_selection ?? defaultAudioSelection)
    : { ...defaultAudioSelection, ...workflow.audio_selection, policy: defaultAudioSelection.policy, fallback: defaultAudioSelection.fallback, preview_fallback: defaultAudioSelection.preview_fallback };
  const dailySettings = { enabled: false, discovery_batch: 3, channel_pilots: {}, ...workflow.daily, command: 'python3', script: join(root, 'smarttechnology/daily_products.py') };
  const inbox = { enabled: false, mode: 'capture_and_draft', asset_id: null, business_id: null, url: null, ...workflow.inbox };
  const nextWorkflow = { ...workflow, renderer, collector, image_preparer: imagePreparer, poster_renderer: posterRenderer, native_republisher: nativeRepublisher, repurpose, video_processing: videoProcessing, motion_renderer: motionRenderer, video_reviewer: videoReviewer, audio_preparer: audioPreparer, audio_selection: audioSelection, inbox, daily: dailySettings };
  if (JSON.stringify(workflow) !== JSON.stringify(nextWorkflow)) writeFileSync(workflowPath, JSON.stringify(nextWorkflow, null, 2) + '\n', { mode: 0o600 });
  const patch = { cwd: workingFolder, mcpServers: ['metricool'], composio: false, helperModel: false, memoryUpkeep: false, cacheKeepWarm: false, notifications: false,
    ...(daily ? { approvalMode: 'full', outbound: { policy: 'allow' }, computer: null, browser: true, browserProfile: null } : {}) };
  if (!preserveBrowser && Object.entries(patch).some(([key, value]) => JSON.stringify(saman[key]) !== JSON.stringify(value))) await request(`bots/${saman.id}`, patch, 'PATCH');
  after = await request('bots?messages=0');
  const protectedProfile = bot => Object.fromEntries(['id', 'name', 'section', 'soul', 'modelSelection', 'toolScope', 'mcpServers', 'composio', 'approvalMode'].map(key => [key, bot[key]]));
  for (const bot of before.bots.filter(bot => bot.name !== 'Saman')) assert.deepEqual(protectedProfile(after.bots.find(row => row.id === bot.id)), protectedProfile(bot), `Existing profile changed: ${bot.name}`);
  const routine = daily ? await installDaily(request, saman.id, workingFolder, dailySettings.script) : null;
  return { employee_id: saman.id, team: 'SmartTechnology', metricool: 'configured; sign-in and read-only probe required', publishing: 'gated_by_daily_ledger_and_per_network_pilot', routine_id: routine?.id ?? null, existing_employees_preserved: true };
}

if (process.argv[1] && import.meta.url === pathToFileURL(resolve(process.argv[1])).href) {
  const index = process.argv.indexOf('--url');
  if (index < 0) throw new Error('Use --url http://127.0.0.1:PORT');
  console.log(JSON.stringify(await configure(process.argv[index + 1], undefined, undefined, process.argv.includes('--daily'), process.argv.includes('--workflow-only'))));
}
