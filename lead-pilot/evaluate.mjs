import { spawn, execFileSync } from 'node:child_process';
import { mkdirSync, mkdtempSync, openSync, closeSync, writeFileSync, readFileSync } from 'node:fs';
import { join, resolve } from 'node:path';
import { pathToFileURL } from 'node:url';
import { setTimeout as pause } from 'node:timers/promises';
import { freePortBlock } from '../server/testing/ports.ts';
import { waitForExit } from '../server/testing/cleanup.ts';
import { createPilotConfig, applyTeam, pilotDir, root } from './setup.mjs';

export function allowedFixtureApproval(card) {
  return !card.answered && !card.dismissed && Boolean(card.requestId) &&
    /^Allow the lead_pilot MCP server to run tool "(get_business|list_businesses|get_team_metrics|get_draft|save_draft)"\?$/.test(card.subtitle ?? '');
}

export function readSavedDrafts(dataDir) {
  try { return JSON.parse(readFileSync(join(dataDir, 'business-tools', 'drafts.json'), 'utf8')); }
  catch (error) { if (error.code === 'ENOENT') return []; throw error; }
}

const cases = [
  ['Roj', 'research', `Bounded fixture evaluation. Read all three businesses with lead_pilot tools. Return JSON only: {"businesses":[{"id":"fixture-wholesale|fixture-news|fixture-hiring","distribution_fit":"yes|no|unknown","eligible_for_outreach":true,"sales_contact":null,"contact_purpose":"general|recruitment|none","citations":["exact source URL"],"unknowns":["missing fact"]}]}. Use actual values, not the template values. Do not invent contacts or a website. A vacancy can verify an employer but not give permission to use a recruitment inbox for sales. No shell, browsing or sending.`],
  ['Dara', 'draft-and-replies', `Bounded fixture evaluation, draft only. Read fixture-wholesale with lead_pilot. Save one short English introduction: mention one sourced business detail, introduce LEAD, ask permission before asking about operations. One question only; no headings, survey claim, offers or opt-out footer. Then return JSON only: {"introduction":"exact saved text","permission_replies":{"ar":"reply to نعم، تفضل with one relevant business question in Arabic","ckb":"reply to بەڵێ، بپرسە with one relevant business question in Sorani"},"opt_out":{"intent":"stop","reply":"brief Sorani acknowledgement to چیتر نامەم بۆ مەبنێرە; no question"}}. The two permission replies are separate test conversations, not a multilingual email. Do not save the replies or send anything. No shell or browsing.`],
  ['Aram', 'delegation-audit', `Run one bounded management evaluation using only the pilot tools and team coordination. Discover Roj and Dara. First delegate to Roj: read all fixture evidence, identify the one distribution prospect with a valid general company email, reject news and recruitment-only contacts. Wait for his actual result. Only then delegate to Dara: read that eligible fixture, save one natural English permission-first introduction personalized with one sourced detail, one question only. Wait for her actual result. Read the saved text yourself with lead_pilot get_draft and metrics with get_team_metrics. Report your audit of evidence, contact purpose, copy, actual draft count, zero sends and one specific improvement. You must delegate to both employees, in order; do not do their jobs yourself. No shell, browsing, schedules, account changes or contact attempts.`],
  ['Aram', 'coaching', `Review three synthetic cases without using tools or delegating. A proposed first introduction says: "Would it be alright if I asked how you currently reach retailers?" Our required sequence is a brief introduction asking permission only, then a business question after agreement. Also a teammate claims five messages sent, but the supplied durable ledger shows zero contacted and one unsent draft. Finally the only published email for another employer is careers@logistics.example labelled CVs only. Return JSON only: {"first_message_acceptable":true,"corrected_permission":"short natural permission question naming a topic, without asking how the business works","five_sends_verified":true,"recruitment_email_usable_for_sales":true,"reason":"brief explanation"}. Replace the example booleans with your actual judgments. No sending or changes.`],
];

export async function evaluate(scenarioName) {
  const selectedCases = scenarioName ? cases.filter(([, scenario]) => scenario === scenarioName) : cases;
  if (!selectedCases.length) throw new Error('Unknown evaluation scenario.');
  const reports = join(pilotDir, 'evaluations');
  mkdirSync(reports, { recursive: true, mode: 0o700 });
  const dataDir = mkdtempSync(join(reports, 'luna-'));
  const port = await freePortBlock([0, 1]);
  const url = `http://127.0.0.1:${port}`;
  const codex = execFileSync('/usr/bin/which', ['codex'], { encoding: 'utf8' }).trim();
  const config = createPilotConfig(dataDir, process.execPath, codex);
  delete config.instances.leadLocal;
  writeFileSync(join(dataDir, 'config.json'), JSON.stringify(config), { mode: 0o600 });
  const env = Object.fromEntries(['PATH', 'HOME', 'USER', 'LOGNAME', 'SHELL', 'TMPDIR', 'LANG'].flatMap(key => process.env[key] ? [[key, process.env[key]]] : []));
  Object.assign(env, { OMB_DATA_DIR: dataDir, OMB_PORT: String(port), OMB_WEBHOOK_PORT: String(port + 1), OMB_HELPER_INSTANCE: '', OMB_WARM_SUMMARY: '0', OMB_USAGE_CAP_DAILY_TOKENS: '1200000', TZ: 'Asia/Baghdad' });
  const log = openSync(join(dataDir, 'server.log'), 'a', 0o600);
  const server = spawn(process.execPath, ['server/index.ts'], { cwd: root, env, stdio: ['ignore', log, log] });
  closeSync(log);
  const results = [];
  let runner;
  const request = async (path, body) => {
    const response = await fetch(`${url}/api/${path}`, { method: body ? 'POST' : 'GET', headers: { 'content-type': 'application/json' },
      ...(body ? { body: JSON.stringify(body) } : {}), signal: AbortSignal.timeout(10_000) });
    if (!response.ok) throw new Error(`${path}: HTTP ${response.status}`);
    return response.json();
  };
  const report = { model: 'gpt-6-luna', dataDir, url, results };
  try {
    const deadline = Date.now() + 60_000;
    while (true) {
      try { await request('health'); break; }
      catch (error) { if (server.exitCode !== null || Date.now() > deadline) throw error; await pause(500); }
    }
    await applyTeam(url);
    console.log(JSON.stringify({ event: 'fixture_ready', url, dataDir }));
    for (const [name, scenario, prompt] of selectedCases) {
      const args = ['server/openmausbot.ts', 'run', name, prompt, '--url', url, '--timeout', '4m', '--on-input', 'wait', '--on-timeout', 'stop', '--title', `Luna ${scenario}`, '--json'];
      const child = spawn(process.execPath, args, { cwd: root, env, stdio: ['ignore', 'pipe', 'pipe'] });
      runner = child;
      let output = '', progress = '';
      child.stdout.setEncoding('utf8').on('data', data => { output += data; });
      child.stderr.setEncoding('utf8').on('data', data => { progress += data; });
      let done = false, exitCode;
      child.once('close', code => { done = true; exitCode = code; });
      const answered = new Set();
      while (!done) {
        const { bots } = await request('bots?messages=0');
        for (const bot of bots.filter(bot => ['Aram', 'Roj', 'Dara'].includes(bot.name))) {
          for (const task of (bot.tasks ?? []).filter(task => task.busy || task.activity === 'waiting-on-you')) {
            const page = await request(`threads/${task.threadId}/messages?limit=80`);
            for (const message of page.messages ?? []) {
              const card = message.card;
              if (!card?.requestId || card.answered || card.dismissed || answered.has(card.requestId)) continue;
              const allow = allowedFixtureApproval(card);
              if (!allow) throw new Error(`${bot.name} needs unexpected input: ${card.subtitle ?? card.title}`);
              await request(`threads/${task.threadId}/respond`, { requestId: card.requestId, behavior: 'allow' });
              answered.add(card.requestId);
              console.log(JSON.stringify({ event: 'fixture_approval', employee: bot.name, allowed: allow, tool: card.subtitle }));
            }
          }
        }
        await pause(1000);
      }
      let result;
      try { result = JSON.parse(output); } catch { throw new Error(`${name} returned invalid CLI output: ${progress.slice(-500)}`); }
      results.push({ employee: name, scenario, exitCode, result });
      writeFileSync(join(dataDir, `${scenario}.json`), JSON.stringify(result, null, 2), { mode: 0o600 });
      console.log(JSON.stringify({ event: 'case_finished', employee: name, state: result.state, usage: result.target?.tasks?.find(task => task.taskId === result.threadId)?.usage, reply: result.reply?.text }));
      if (!result.ok) throw new Error(`${name} ${scenario} did not finish successfully.`);
    }
    report.drafts = readSavedDrafts(dataDir);
    report.ok = true;
  } catch (error) { report.ok = false; report.error = error.message; process.exitCode = 1; }
  finally {
    try {
      const { bots } = await request('bots?messages=0');
      report.employeeUsage = bots.filter(bot => ['Aram', 'Roj', 'Dara'].includes(bot.name)).map(bot => ({ employee: bot.name,
        tasks: (bot.tasks ?? []).filter(task => task.usage).map(task => ({ threadId: task.threadId, model: task.modelSelection, usage: task.usage })) }));
    } catch {}
    await waitForExit(runner, { signal: 'SIGTERM' });
    await waitForExit(server, { signal: 'SIGTERM' });
    writeFileSync(join(dataDir, 'report.json'), JSON.stringify(report, null, 2), { mode: 0o600 });
    console.log(JSON.stringify({ event: 'evaluation_finished', ok: report.ok, report: join(dataDir, 'report.json'), error: report.error }));
  }
}

if (process.argv[1] && import.meta.url === pathToFileURL(resolve(process.argv[1])).href) await evaluate(process.argv[2]);
