import assert from 'node:assert/strict';
import { spawnSync } from 'node:child_process';
import { mkdirSync, readFileSync, writeFileSync } from 'node:fs';
import { fileURLToPath, pathToFileURL } from 'node:url';
import { join, resolve } from 'node:path';

const root = fileURLToPath(new URL('..', import.meta.url));
const routineName = 'Saman — daily SmartTechnology products';
const profileFields = ['id','name','section','soul','modelSelection','toolScope','mcpServers','composio','approvalMode','browser','browserProfile','chiefOfStaff'];
const protectedProfile = bot => Object.fromEntries(profileFields.map(key=>[key,bot[key]]));

export function customerCarePrompt(folder) {
  return `You are Narin. Run one incoming-enquiry check in ${folder}, using your compact context command and customer-care skill. Keep the shared browser/login and all existing reply gates. Aim for ten minutes active work; give a route at most ninety seconds and one recovery before recording its actual platform error. No discovery, posts, cold messages, account changes, automation/routine tools or health-check chat. Schedules are already managed by the host; do not query them.
1. Open the configured Meta inbox and verify the selected Page/business IDs against the evidenced identity binding. Close only transient menus covering the list, without changing accounts.
2. Inspect BOTH Messenger and Instagram lists BEFORE handling individual messages. Explicitly click Messenger and confirm the observed URL path is /latest/inbox/messenger before reading it; All messages is NOT Messenger coverage. Then click Instagram and confirm /latest/inbox/instagram_direct. Preserve each returned actual URL as coverage[channel].route_url; never invent or rewrite it. Use the observed channel tabs, a fresh snapshot after navigation, and Use agent_browser_eval with expression (() => { const t = document.body.innerText; const end = t.indexOf("Assign this conversation"); return end < 0 ? {status:"unclassified", reason:"Inbox list boundary missing"} : {url:location.href, list_text:t.slice(0,end)}; })(). This reads only rendered text. Preserve the exact returned list_text in that channel coverage and derive visible_rows ONLY from it. Never extract rows from whole body text, snapshots or selected conversation history. If the boundary is missing, record unknown coverage with null enquiry count rather than inventing rows. After a channel switch, confirm the list has finished changing; if the same rows persist across channels, re-read once before assigning a channel. Do not mix sidebar, selected-thread or previous-channel text into that channel list. In the current English Meta inbox, the selected conversation starts at its repeated heading followed by "Assign this conversation". End list extraction there: names, handles and dates after "Assign this conversation" belong to the open conversation history, NEVER to visible_rows. Do not count those historical senders as separate threads. Enumerate each visible row's participant, preview and latest timestamp; classify owner test, old/off-topic, fresh potential product enquiry or unknown. Old rows can be classified from their previews/dates without reopening their history. A selected conversation is not the list: do not finish after the owner test thread. An unread badge does not establish a new sales enquiry and does not excuse skipping that channel.
3. Use inbox_channel_contract from compact context: Messenger message and inspected_threads channel is facebook; only its report coverage key is messenger. Instagram uses instagram for both. Correct a channel metadata error and rerun the failed local helper once, preserving the failed input and actual observation. Open fresh potential enquiries to read context. Owner-test identity excludes sales metrics, not message handling: inspect the latest inbound in the visible owner thread even if its preview repeats. Compare with owner_test_conversation from compact context. Use the customer-care message_time_script target/hover/capture procedure and incoming-time helper to resolve the exact message tooltip; never the seen timestamp. Include incoming_time_evidence_path and incoming_time_evidence_sha256 in reply reservations. Record new inbound text through record-enquiry, including expired tests with draft null and a precise hold. Save inspected_threads entries {channel,thread_id,latest_inbound_text,latest_inbound_at}. Unknown incoming time stays null with unknown counts and a hold. Matched-product reply packages also require quote_evidence_path and quote_evidence_sha256 from a fresh exact-product quote. Preserve human answers and failed/uncertain intents. A direct-message channel needs its passed pilot or explicit owner_authorized_untested record; never invent a pilot pass. Independently read back its first real send; failure/uncertainty holds further untested-channel sends. Comments remain draft-only.
4. Write the report as JSON using a quoted shell heredoc (cat > source-checks/inbox-current.json <<'JSON'); never paste JSON null/true/false into Python code. Run the configured daily helper inbox-report --state with your state folder and --input source-checks/inbox-current.json. It validates, saves atomically and reads back inbox-check.json; on a formatting error correct it once before returning. Use these exact keys: observed_at; verified_business; coverage.messenger and coverage.instagram, each with status (checked/blocked/unattempted), visible_rows (each with participant, preview, latest, classification) and evidence plus exact list_text and route_url; inspected_threads; counts with relevant_enquiries (integer or null), drafts and sent (integers); unknowns and holds. Do not substitute rows for visible_rows or new_relevant_incoming for relevant_enquiries. Count zero relevant enquiries only for actually checked lists. An unopened channel is unfinished work, not a platform blocker: continue it within budget before returning. If genuinely blocked, name the observed error and keep its counts null. Report comments/WhatsApp as excluded or unobserved unless actually inspected. A completed engine turn is not a completed inbox scan.`;
}

export function nativeDailyPrompt(folder, workers) {
  return `You are Saman, SmartTechnology's team/creative lead. Finish ONE distinct unposted product pair in ${folder} per native Meta slot. Read compact context and team-lead skill. Never change schedules, models, accounts, pricing or LEAD. Narin's separate inbox schedule is unchanged. No hourly health checks. The existing ten-per-account daily cap and all duplicate, source and media gates apply.
1. Read prepared-feed-packages.json and existing artwork progress first. Resume an unfinished product rather than starting over. Choose ONLY from compact context preparation_candidates, which excludes saved stock/pricing holds and all prior intents; prefer its previously reviewed candidate first. Select an existing unposted catalogue product with an approved pricing rule and clear source facts. Refresh its exact quote, not twenty new products on every slot. Discovery via DAILY_HELPER prepare is needed only if no suitable saved candidate remains; wait with write_stdin until the command exits. A failed discovery does not invalidate a separately successful exact quote. Save the actual quote/source_check, never invent freshness. Do not retry an uncertain publication or consume a pilot authorization; no ordinary routine may consume a pilot.
2. Finish media before a browser handoff. FIRST run node "${join(root,'smarttechnology/prepare-artwork.mjs')}" next "${folder}". It selects the qualified saved queue, refreshes the exact source, supplies a correctly shaped fact-only brief, renders and saves both unapproved drafts. Do not substitute discovery or stop after a quote. If the fact-only draft needs copy changes, write a private brief JSON with headline, subline, two or three specifications as OBJECTS [{label:"EXACT_SOURCE_LABEL",value:"EXACT_SOURCE_VALUE"}], never strings, copied EXACTLY from unambiguous source rows (for translated display labels, also retain source_label), and captions:{facebook,instagram} without prices (the helper appends the current approved price). No SKU codes, option lists, unsupported claims or inferred configuration. Run node "${join(root,'smarttechnology/prepare-artwork.mjs')}" build "${folder}" PRODUCT_ID BRIEF.json NEW_PRIVATE_DIRECTORY. This refreshes stock/price, isolates the exact source, renders the poster and saves BOTH unapproved drafts plus source/cutout/poster hashes. The output directory's parent must already exist. Read its completion; do not stop after choosing a product or fetching its quote.
3. Visually compare source, cutout and poster at full and phone size. Write VISUAL_REVIEW.json with source_matches,background_removed,edges_clean,copy_and_price_correct all true ONLY when observed; include detailed observations and the exact bundle.hashes. Run node "${join(root,'smarttechnology/prepare-artwork.mjs')}" approve "${folder}" BUNDLE.json VISUAL_REVIEW.json. It writes complete source-checks/prepared-feed-packages.json. A command error, white panel, halo, damaged edge or ambiguous variant is an item-specific hold: preserve evidence, attempt one supported correction and select another eligible candidate in this SAME slot. Opaque catalogue photos are forbidden. Missing artwork with no attempted render is unfinished work, never a source or approval hold. Aim for a complete reviewed pair within twenty minutes; never repost an old product to meet the target.
4. Before any browser handoff, use list_bots to confirm Narin (${workers.customer_care}) is idle; if she is busy save the reviewed packages for the next slot, without navigating. Coordinate ONE task to Azad (${workers.publisher}): verify actual Meta identity and scheduling controls, save a fresh snapshot, reconcile existing exact scheduled/uncertain Meta intents without resubmitting, read the complete packages and remaining_by_network, then upload/reserve/schedule the eligible pair 20–30 minutes ahead today and independently read back each result. Share the saved browser sequentially only. End your turn after accepted coordinate_bots for automatic continuation. Stories/Marketplace remain separately gated.
5. On return verify actual publisher-check.json and per-intent receipts; scheduled is not published. Save team-daily-result.json with actual source_check, media attempts, package count, scheduled/published/uncertain outcomes and remaining_by_network. An engine completion is not task completion. Never report success with an unfinished product; preserve its exact artifact paths and next action for the next slot. No repeat writes or chained AI checkbacks.`;
}

export function specialistDailyPrompt(folder, workers, inboxMode = 'pending') {
  return `You are Saman, SmartTechnology's team/creative lead. Work only in ${folder}. Read workflow.json and your smarttechnology-team-lead skill. Existing product rules, quotas, pilots and uncertain-write holds remain mandatory. Use narrow sequential handoffs, not the former all-in-one browser workflow. Never delegate both browser workers at once. They share your saved browser; after an accepted coordinate_bots handoff, end your turn for automatic continuation. Use exact ids below; do not create employees or another scheduler.
1. Customer care mode is ${inboxMode}. ${['daily','several'].includes(inboxMode) ? `Call coordinate_bots for Narin (${workers.customer_care}) with one task: complete BOTH Messenger and Instagram visible-list checks from your customer-care skill before handling eligible incoming enquiries and save inbox-check.json in ${folder}; only send through existing passed inbound gates. On return read that dated evidence.` : 'Do not schedule Narin yet: her incoming-message trigger/cadence is awaiting owner choice. Record this hold without treating it as zero incoming messages.'}
2. Run the configured daily helper prepare once with stdout redirected to source-checks/team-prepare-current.json. Use exactly: python3 "${join(root,'smarttechnology/daily_products.py')}" prepare --state "${folder}" > source-checks/team-prepare-current.json . Do not substitute plan for prepare or use the read-only zsh variable status. A null source_check means preparation did not run: correct the command before advancing; an actual failed source_check is a recorded hold. Quota holds apply to publication, not local artwork preparation for source-eligible products. Preserve that full output locally, but read only source_check, date, holds and relevant ranked product fields through compact context; do not dump accumulated sales/history into model context. If exec_command returns session_id, use write_stdin until exit; never end while preparation is running. Preserve its exact source_check. Prepare reviewed image/caption packages for eligible ranked products using the current owner-approved source/media/commercial rules and existing compositor. Save source-checks/prepared-feed-packages.json using your team-lead skill before handing off; prepare one eligible product pair, not all candidates. Reuse only matching accepted artwork from workflow.daily.reviewed_artwork_receipts. Missing packages without an actual failed preparation attempt means unfinished work. No paid image fallback or bypass of owner-started image restrictions. Existing source/image holds are concrete preparation results, not permission to fabricate.
3. Call coordinate_bots for Azad (${workers.publisher}) with one task: refresh the actual Metricool quota, read source-checks/prepared-feed-packages.json and existing intents, publish/reconcile only what your product-publisher skill and deterministic gates permit, and save publisher-check.json in ${folder}. Never write posts yourself. On return read that dated evidence and native outcomes; scheduled is not published.
4. Read sales_summary and the actual source/publisher/customer files. Save team-daily-result.json with observed_at, each job status, exact source_check, evidence paths, actual published/sent/held outcomes and owner decisions. Old/missing evidence means incomplete. A teammate's completed status alone is not proof. At most one narrow corrective handoff for a read/preparation mistake; never automatically repeat a failed/uncertain write. Preserve the pending native Stories/Marketplace jobs; their new specialist is deferred. Do not change other employees, accounts or business settings.
Report only meaningful work/results or a new owner decision. No hourly AI health-check messages. Work is daily/startup; resume from existing evidence and reservations after interruptions rather than creating duplicates.`;
}

export async function configureSpecialists(url, folder, { activate = false, inboxMode = 'pending' } = {}) {
  if (!/^http:\/\/127\.0\.0\.1:[1-9]\d{0,4}$/.test(url)) throw new Error('An explicit loopback URL is required.');
  if (!['pending','daily','several'].includes(inboxMode)) throw new Error('Choose pending, daily or several inbox mode.');
  folder = resolve(folder);
  const api = async (path, body, method = body ? 'POST' : 'GET') => {
    const r = await fetch(`${url}/api/${path}`, {method,headers:{'content-type':'application/json'},...(body ? {body:JSON.stringify(body)} : {}),signal:AbortSignal.timeout(15000)});
    if (!r.ok) throw new Error(`${path}: HTTP ${r.status}: ${(await r.text()).slice(0,250)}`);
    return r.json();
  };
  const before = (await api('bots?messages=0')).bots;
  const template = JSON.parse(readFileSync(new URL('./specialists.json',import.meta.url),'utf8'));
  for (const entry of template.bots) {
    const found=before.filter(bot=>bot.name.toLowerCase()===entry.name.toLowerCase());
    if (found.length>1 || found.some(bot=>bot.section!=='SmartTechnology')) throw new Error(`${entry.name} name collision; preserve existing employees.`);
    if (found.some(bot=>bot.busy || bot.tasks?.some(task=>task.busy))) throw new Error(`Wait until ${entry.name} is idle.`);
  }
  const saman=before.find(bot=>bot.name==='Saman' && bot.section==='SmartTechnology');
  if (!saman || !saman.modelSelection) throw new Error('Existing configured Saman is required.');
  if (saman.browserProfile==='guest') throw new Error('A saved persistent Saman browser is required.');
  const workflowPath=join(folder,'workflow.json');
  const workflow=JSON.parse(readFileSync(workflowPath,'utf8'));
  if (activate) {
    if (workflow.daily?.provider==='meta' && !['facebook','instagram'].every(n=>workflow.daily.meta?.channel_pilots?.[n]?.passed===true && workflow.daily.meta.channel_pilots[n].intent_id)) throw new Error('Native Meta scheduling/publication pilots are required before hourly activation.');
    const acceptance=workflow.specialists?.acceptance;
    const expected=workflow.specialists?.workers;
    if (!acceptance?.passed || !acceptance.evidence_path || !expected || JSON.stringify(acceptance.workers)!==JSON.stringify(expected) || JSON.stringify(acceptance.model)!==JSON.stringify(saman.modelSelection) || acceptance.browser_profile!==saman.browserProfile) throw new Error('Fresh specialist acceptance for these workers, model and browser is required before activation.');
  }
  const routines=(await api('routines')).routines.filter(row=>row.botId===saman.id && row.name===routineName);
  if (routines.length>1) throw new Error('Duplicate Saman routines; preserve for review.');
  if ((await api('routines')).runs.some(run=>['queued','running'].includes(run.status) && template.bots.some(entry=>before.find(bot=>bot.id===run.botId)?.name===entry.name))) throw new Error('Wait for active SmartTechnology runs.');
  const servers=(await api('mcp/servers')).servers;
  if (!servers.some(server=>server.name==='metricool' && server.enabled && server.url==='https://ai.metricool.com/mcp')) throw new Error('Preserve and restore the existing Metricool connection first.');
  mkdirSync(join(folder,'source-checks'),{recursive:true,mode:0o700});
  const backup=join(folder,'source-checks/specialist-setup-before.json');
  try {writeFileSync(backup,JSON.stringify({profiles:before.filter(bot=>template.bots.some(entry=>entry.name===bot.name)).map(protectedProfile),routine:routines[0] ?? null},null,2),{flag:'wx',mode:0o600});} catch(error) {if(error.code!=='EEXIST')throw error;}
  if (routines[0]?.enabled) await api('routines/'+routines[0].id,{enabled:false},'PATCH');
  const cfg=await api('config');
  const profile=saman.browserProfile || `bot-${saman.id}`;
  if (!(cfg.browserProfiles ?? []).some(item=>item.id===profile)) {
    if (saman.browserProfile) throw new Error('Existing shared browser profile is missing.');
    await api('config',{browserProfiles:[...(cfg.browserProfiles ?? []),{id:profile,name:'SmartTechnology'}]},'PATCH');
  }
  template.defaults.model=`${saman.modelSelection.instanceId}/${saman.modelSelection.model}`;
  template.defaults.effort='high';
  for (const entry of template.bots) {
    entry.cwd=folder;entry.browser={enabled:true,profile};
    const role=entry.name==='Saman' ? 'manager' : entry.name==='Azad' ? 'publisher' : 'customer_care';
    entry.soul+=` Business settings live at ${join(folder,'workflow.json')}. Start by running python3 "${join(root,'smarttechnology/employee_context.py')}" --state "${folder}" --role ${role}. This compact context supplies exact helper paths, configured brand/account and prior job ids. Then perform your scoped live checks. Do not cat the whole accumulated ledger, helper source or workflow: query only the fields needed. Execute the absolute daily_helper path from the context, never guess a local daily_products.py. sharedBotFolder contains skills, not business state; the configured project/current working folder is ${folder}. Save reports there. A guessed missing filename does not block independent live browser/MCP checks.`;
    for (const skill of entry.skills) skill.file=fileURLToPath(new URL(skill.file,import.meta.url));
  }
  const manifest=join(folder,'source-checks/specialist-team-applied.json');
  writeFileSync(manifest,JSON.stringify(template,null,2),{mode:0o600});
  const apply=spawnSync(process.execPath,['--experimental-strip-types','server/openmausbot.ts','team','apply',manifest,'--url',url,'--json'],{cwd:root,encoding:'utf8',timeout:90000});
  if (apply.status!==0) throw new Error(`Specialist setup stopped: ${(apply.stderr || apply.stdout).slice(0,1800)}`);
  const after=(await api('bots?messages=0')).bots;
  const workers={publisher:after.find(bot=>bot.name==='Azad' && bot.section==='SmartTechnology').id,customer_care:after.find(bot=>bot.name==='Narin' && bot.section==='SmartTechnology').id};
  for (const entry of template.bots) {
    const bot=after.find(item=>item.name===entry.name && item.section==='SmartTechnology');
    await api('bots/'+bot.id,{mcpServers:entry.name==='Narin' ? [] : ['metricool'],composio:false,helperModel:false,memoryUpkeep:false,cacheKeepWarm:false,notifications:false,outbound:{policy:'allow'}},'PATCH');
  }
  const updated=(await api('bots?messages=0')).bots;
  for (const bot of before.filter(bot=>!template.bots.some(entry=>entry.name===bot.name))) assert.deepEqual(protectedProfile(updated.find(row=>row.id===bot.id)),protectedProfile(bot),`Protected employee changed: ${bot.name}`);
  const shared=cfg.browserProfiles?.find(item=>item.id===profile);
  const browserSession=shared?.partitionId || profile;
  workflow.specialists={...workflow.specialists,manager:saman.id,workers,browser_profile:profile,browser_session:browserSession,state_folder:folder,merchandising_skill:fileURLToPath(new URL('./product-merchandising/SKILL.md',import.meta.url)),inbox_mode:inboxMode,instant_inbox_trigger:'unavailable_in_current_metricool_connector',native_worker:'deferred',setup_status:activate ? 'enabled_after_acceptance' : 'configured_pending_acceptance'};
  writeFileSync(workflowPath,JSON.stringify(workflow,null,2)+'\n',{mode:0o600});
  const body={name:routineName,botId:saman.id,target:'bot',runOn:'maus',enabled:activate,schedule:{type:'cron',expression:workflow.daily?.provider==='meta' ? '20 9-18 * * *' : '0 9 * * *',timeZone:'Asia/Baghdad'},runOnStartup:true,overlap:'skip',continuity:false,durationMinutes:0,timeoutMinutes:null,prompt:workflow.daily?.provider==='meta' ? nativeDailyPrompt(folder,workers) : specialistDailyPrompt(folder,workers,inboxMode)};
  if(routines[0]?.modelSelection)body.modelSelection=routines[0].modelSelection;
  const result=routines[0] ? await api('routines/'+routines[0].id,body,'PATCH') : await api('routines',body);
  const careName='Narin — SmartTechnology inbox';
  const careRoutines=(await api('routines')).routines.filter(row=>row.botId===workers.customer_care && row.name===careName);
  if (careRoutines.length>1) throw new Error('Duplicate Narin inbox routines; preserve for review.');
  let careRoutine=careRoutines[0];
  if (inboxMode==='several') {
    const careBody={name:careName,botId:workers.customer_care,target:'bot',runOn:'maus',enabled:activate,schedule:{type:'cron',expression:'0 14,19 * * *',timeZone:'Asia/Baghdad'},runOnStartup:false,overlap:'skip',continuity:false,durationMinutes:0,timeoutMinutes:null,prompt:customerCarePrompt(folder)};
    careRoutine=(careRoutine ? await api('routines/'+careRoutine.id,careBody,'PATCH') : await api('routines',careBody)).routine;
  } else if (careRoutine?.enabled) careRoutine=(await api('routines/'+careRoutine.id,{enabled:false},'PATCH')).routine;

  return {manager:saman.id,workers,browser_profile:profile,browser_session:browserSession,routine:result.routine.id,inbox_routine:careRoutine?.id ?? null,enabled:activate,inbox_mode:inboxMode,existing_employees_preserved:true};
}

if (process.argv[1] && import.meta.url===pathToFileURL(resolve(process.argv[1])).href) {
  const value=name=>process.argv[process.argv.indexOf(name)+1];
  if(!process.argv.includes('--url') || !process.argv.includes('--state'))throw new Error('Use --url and --state.');
  console.log(JSON.stringify(await configureSpecialists(value('--url'),value('--state'),{activate:process.argv.includes('--activate'),inboxMode:process.argv.includes('--inbox-several') ? 'several' : process.argv.includes('--inbox-daily') ? 'daily' : 'pending'})));
}
