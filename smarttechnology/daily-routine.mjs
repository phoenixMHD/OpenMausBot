export const dailyRoutineName = 'Saman — daily SmartTechnology products';

export function dailyPrompt(folder, script) {
  return `Run SmartTechnology's daily product workflow in your configured local folder: ${folder}.
Read workflow.json and the installed product-merchandising skill. Use its existing helpers and detailed procedures; preserve all owner settings, history, saved sign-ins and protected/uncertain jobs. Work only for SmartTechnology, never LEAD or another employee. Use exact absolute paths from this folder. No new suppliers, accounts, permissions, subscriptions or business rules.

Aim to finish within 20 minutes of active work, allowing at most three minutes and one recovery per browser route. Use a fresh execution and durable files. Ordinary local shell/file tools work without a desktop grant. Keep browser tasks in your own mounted browser. A failed route holds only that route; continue the other lanes. A completed model turn is not a passed business run.

MANDATORY INDEPENDENT LANES: execute A, B, C, D in order. Save each lane immediately after observing it. Never end after a loading page, a quota hold or source preparation. A blank Metricool page never blocks opening the Meta inbox. A feed quota hold never blocks the inbox or native-route checks.

A. QUOTA
Use the mounted metricool MCP server, not codex_apps. Its getBrandSettings and getScheduledPosts schemas do not need link_id; another connector's reauthentication error does not invalidate this connection. Verify the configured brand/account, and read this Baghdad month's actual scheduled posts.
Call agent_browser_open with a nonempty url built from the verified getBrandSettings result: https://app.metricool.com/planner/calendar?blogId= followed by the verified configured brand ID, then &userId= followed by its verified userId. Open this direct Calendar route rather than the root landing page, which can remain blank. Empty arguments only launch a blank tab. If the initial result has no elements, take a fresh snapshot, screenshot, then one further snapshot before holding this route; do not stop the whole run. An idle-closed browser preserves its native sign-ins. Never clear its profile or reuse stale OAuth callback URLs. Navigate to Planning > Calendar and call agent_browser_get_text with selector body; the interactive tree omits the quota banner. The wording is “You have posted N out of your M available posts in your plan this month”. Optional billing errors do not prove logout. Do not visit billing.
Write metricool.json now: {brand_id,identity_verified,observed_at,connections:[network names],quota:{month,limit,published,evidence}|null,posts:[{id,uuid,network,status,detail,native_url}],blocker:null|string}. Use real current evidence, no tokens/brand hash. Unverified quota holds feeds, not B/C/D. The helper uses the maximum of the banner and verified publication ledger.

B. INBOX: complete this lane BEFORE starting supplier preparation.
When enabled, call agent_browser_open with the nonempty workflow.inbox.url, independently of Metricool. Verify SmartTechnology's actual Meta Business Suite inbox. Inspect All messages and its conversation list, visible channel tabs and filters; a selected owner conversation does not represent coverage of the whole inbox. Inspect new incoming Facebook/Instagram messages and comments, and preserve already-answered threads. Do not ask the owner to restore a view solely because one conversation is selected. A loading page gets the bounded snapshot/screenshot recovery above. Read the skill's inbox procedure before any reply.
Use the committed record-enquiry helper for relevant observed enquiries, current source-verified details and a next action. In capture_and_draft mode or an unpassed channel, draft only. Only reply_verified and a passed exact channel may send within the helper's inbound window. Refresh a saved product using quote before any price/availability answer; no guessed warranty, delivery timing, discounts or stock promises. Verify the exact recipient and latest inbound immediately before reserving and clicking Send once. Save the native read-back through reply-result; uncertain/failed replies never retry. No cold DMs, comment-to-DM conversion or automatic follow-ups. Owner tests remain excluded from business metrics. Orders/actual costs require owner confirmation and reference through record-order.
Write inbox-check.json now with observed_at, actual coverage, new incoming/relevant/draft/sent counts, evidence paths and blockers. Counts are null when unobserved, not zero. Missing optional trigger_info/check_back tools do not prevent local work or prove this standing routine is absent.

C. SOURCE/FEEDS
Run exactly one configured batch: python3 "${script}" prepare --state "${folder}" . Redirect its bounded JSON output to a current evidence file. If exec_command returns a session_id, use write_stdin with that session_id until exit and read the result. A running process is not failure: never finish your turn while preparation is still running, and never start another batch instead of waiting. Record a true error's exit status/output. Preserve the exact source_check from this batch, distinguishing attempted/observed/new/held; prepared does not mean new.
Use the helper plan and ranked products. All pricing, fresh-source checks, monthly/daily allowance, paired-network spacing, passed network pilots, approved media and SKU deduplication are deterministic gates. Stay on Metricool Free: daily preparation, roughly ten paired feed days monthly. Follow the skill's image-only feed procedure: verified supplier product pixels and original logo, approved Sorani wording/pricing, no public SKU codes, no invented chip/specs/discounts. Use Luna for the artwork only through the permitted image route; do not bypass owner-started image restrictions. Do not generate reels or extra network variants.
NEVER schedule without a successful saved reservation. Use the skill's supported upload and exact staged-draft promotion procedure if needed; preserve native post fields and reuse existing exact staging drafts. Create/update each reserved post once, then record its actual native receipt. Timeout/uncertain/failed outcomes remain held; do not repeat a successful network when another fails. Reconcile saved intents rather than recreating posts. Scheduling/SMTP-style acceptance is not native publication.

D. NATIVE
Always run workflow.native_republisher's plan even when feeds are held. Follow the skill's Native Stories and Marketplace procedure. Honor saved route holds; never automatically resend any published, uncertain or failed job. Use only verified published feed parents and the approved account identity, fresh eligibility/composer observation and route pilot. Refresh native-accounts.json only from real observations. For a ready Story, render/review the exact story-format PNG, use the observed native upload control (detached picker: arm agent_browser_upload with trigger Add photo/video, never Share), verify preview/destination, reserve immediately before Share, then record the exact native read-back through result. Cancel only an unsent stuck composer and hold that upload without creating an intent. One Story per product/network. Native Stories do not spend/release Metricool slots. A Page's Marketplace ineligibility stays held; do not substitute a personal profile or invent a city/category/condition.
Write native-daily-check.json now with observed_at, actual plan, attempted routes, native outcomes/evidence and concrete holds. If a feed from this run is pending, one supported check_back 15 minutes later may reconcile only its exact IDs and ready derivatives; no new source batch or chained check-back. If unavailable, next daily/startup run recovers the saved work.

FINISH
If weekly_review_due, follow the skill's one-change weekly review using actual native metrics/enquiries/orders, sample size and an explicit measured or unproven result. Do not infer sales from reactions, labels or quotes. No unrelated code/config changes.
Save daily-run-result.json with observed_at and lanes keyed quota/inbox/source/native, each status and real evidence_path or concrete blocker, the exact source_check, actual publication/reply outcomes and enquiry/order counts. Read it back and complete any unattempted lane before finishing. A saved placeholder saying “not reached” is incomplete, not an attempted route. Never invent evidence or call this passed when work was skipped.
Give a short factual result: checked/new/held products, scheduled/published/failed/uncertain by network, actual inbox coverage, confirmed enquiries/orders and remaining blockers. Keep unknown counts unknown. For an unchanged previously reported blocker with no new result, reply exactly NOTHING NEW. Genuine missing authentication/pricing is NEEDS INPUT; preserve work and avoid repeated sign-in requests. This is the existing OpenMausBot daily/startup routine, not Codex automations.peek.`;
}

export async function installDaily(request, botId, folder, script, enabled = true) {
  const { routines } = await request('routines');
  const matches = routines.filter(row => row.botId === botId && row.name === dailyRoutineName);
  if (matches.length > 1) throw new Error('Duplicate Saman daily routines; preserve for review.');
  const body = {
    name: dailyRoutineName, botId, target: 'bot', runOn: 'maus', enabled,
    schedule: { type: 'cron', expression: '0 9 * * *', timeZone: 'Asia/Baghdad' },
    runOnStartup: true, overlap: 'skip', continuity: false, durationMinutes: 0, timeoutMinutes: null,
    prompt: dailyPrompt(folder, script),
  };
  const result = matches[0]
    ? await request(`routines/${matches[0].id}`, body, 'PATCH')
    : await request('routines', body);
  return result.routine;
}
