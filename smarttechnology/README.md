# SmartTechnology product employee

Saman is a separate SmartTechnology Product Merchandiser using the installed Luna
engine, an explicitly selected Metricool connection, and the product-merchandising
skill. The LEAD employee profiles, shared knowledge and workers are preserved.

Apply the committed configuration with:

```sh
node smarttechnology/configure.mjs --url http://127.0.0.1:18879
```

The installer uses the existing supported team-file and owner APIs. Repeating it
preserves the same employee and room. It never runs a model, schedules a routine,
generates billable media or publishes. Metricool's official OAuth connection is
`https://ai.metricool.com/mcp`; complete sign-in through Apps after installation.
The Codex chat's Metricool connection does not automatically authorize OpenMaus.

For the currently active Saman browser, owner configuration can set
`browserEngine.restoreSnapshots` to `false` to keep sign-ins in its existing
Chrome profile. Agent-browser 0.39's snapshot restore loads the live site before
replaying old storage, which can invalidate a rotating sign-in token. The native
profile regression test reproduces that failure using synthetic credentials and
verifies that profile-only persistence survives restart. Existing snapshots are
preserved but not replayed; signed-in-site controls still read and clear the
actual Chrome profile. The default remains unchanged for other installations.

The saved workflow uses JibalZone's Kurdish laptop/computer collection as its
initial partner source. The private working folder is
`~/Library/Application Support/SmartTechnology/Saman`; the installer preserves
existing business settings while updating the installed tool paths.

## Private collection and local media

```sh
python3 smarttechnology/collect_products.py --max-products 3
node smarttechnology/prepare-image.mjs SOURCE_PHOTO ACTUAL_LOGO NEW_SCENE.png LUNA_BACKGROUND.png
node smarttechnology/render-reel.mjs NEW_SCENE.png NEW_REEL.mp4 STORYBOARD.json
node smarttechnology/render-motion.mjs EMPTY_BACKGROUND.png PRODUCT_CUTOUT.png ORIGINAL_LOGO.png NEW_MOTION.mp4 STORYBOARD.json
node smarttechnology/review-video.mjs NEW_MOTION.mp4 NEW_REVIEW_DIRECTORY
node smarttechnology/review-video.mjs --check REVIEW_DIRECTORY
node smarttechnology/prepare-audio.mjs PRIVATE_AUDIO_CATALOG.json instagram NEW_AUDIO_PLAN.json
node smarttechnology/prepare-audio.mjs PRIVATE_AUDIO_CATALOG.json instagram PRIVATE_PREVIEW_PLAN.json --preview
```

The collector reads robots.txt, uses public HTTPS URLs on the approved supplier,
discovers unseen product URLs first and records selected SKU, condition, stock,
source prices/currencies, specifications, photos and dated evidence. The owner’s explicit IQD preference selects the current displayed IQD price, retaining USD metadata separately; it performs no exchange-rate conversion and leaves out-of-stock holds intact. Repeated
batches update the source observation without replacing owner notes. Immutable
run observations remain in private state. Failed images remain explicit holds;
they do not erase the rest of the product information. Sale prices and publishing
are never performed by this collector. Its explicit batch bound is not a daily
business/posting quota.

Luna now uses the native Codex `image_generation` tool to create photorealistic
EMPTY backgrounds. This route was verified in Saman's own Luna session on Codex
CLI 0.171.0-alpha.13; it needs no separately configured image API key, but consumes
the connected Codex account's allowance. Do not silently fall back to a paid API
or to the rejected procedural office template if the native tool is unavailable.
Reuse appropriate approved backgrounds rather than generating one for every item.

For white catalogue photographs the compositor removes only near-white background connected to the image border, retaining separate pictured accessories. Other photos use Apple's installed Vision foreground mask to place the real
supplier product and original logo over the supplied background. It never asks an
image model to redraw those objects. Ambiguous foregrounds are held. Product
cut-outs are saved beside scenes for fidelity checks. Backgrounds and outputs live
in Saman's private workspace, outside Git. The rejected procedural template has been removed; a supplied background is now required. A full AI product render
was rejected in the pilot because it altered fine product details and the logo.

Verify actual generated file paths before copying them into the working folder;
a placeholder filename is not a saved artifact. The owner-started native image
pilot passed; scheduled/unattended native generation has not yet been accepted.
The separate API-backed OpenMaus image tools retain their existing restrictions.

Luna directs the normal video as a 15-second, three-scene JSON storyboard:
product reveal, verified specifications, then a Sorani inbox invitation. Pass the
storyboard as the renderer's third argument. Native CoreText title cards preserve
Sorani joining and LTR numeric units, with short fades, gentle camera motion and
a silent AAC track. The output is verified as 1080×1920 H.264/AAC. This is an
animated product edit, not connected text-to-video footage generation. No video
API or music/speech service is enabled. Calling without a storyboard preserves
the existing silent 10-second preview for compatibility.

Storyboards are bounded to three five-second scenes and short single-line text;
unknown cameras, voice modes, duration changes, hidden bidi/control text and output
overwrite are refused. The native font/image and rendered frames must be inspected:
format checks alone do not establish readable Sorani or faithful product content.

Saman also has the installed `product-motion-graphics` skill. Its default local
motion renderer accepts the background, exact transparent product cut-out and
original logo as separate layers. It adds eased arrival, independent product
floating, rising/fading text, a decorative stage and branding, keeping the earlier
renderer available. Rendering uses existing FFmpeg and macOS CoreText only: no
new subscription, Remotion runtime, video API or music/speech provider. Remotion
guidance was evaluated but its company runtime licensing is not assumed to be
free. A genuine 360-degree view still requires verified multi-angle assets or an
accurate licensed model. Previews remain unapproved until the owner reviews them.

The video reviewer independently seeks each scene timestamp and writes six JPEG
frames, one bounded contact sheet and a manifest tied to the video's hash. Saman
views the single sheet before writing a separate visual report; it is not a
metadata-only approval. This avoids the earlier multi-input extraction command
that repeated the first frame, and reduces image payloads instead of replaying
three full-resolution PNG tool results. Provider rejection still leaves the
render for review and never triggers posting or a duplicate render.
The final check validates the model's saved report against the actual video hash,
requires observations and preserves owner/publishing holds. It normalizes the
observed trailing-brace/newline serialization mistakes; invalid content or a
changed video is refused without replacing the report.

`product-audio-selection` researches relevant current commercial trends and keeps
dated source/licence evidence in Saman's private audio catalog. The local helper
requires same-day platform-matching trend records with direct rank evidence for
production, choosing the highest eligible rank. Missing/stale evidence holds
production. The private catalog copies `target_region` and `trend_region_order`
from workflow settings: Iraq first, then an available global chart, Saudi Arabia,
UAE and US. Ranks are compared within the selected region, never across charts.
The actual source scope remains attached to the track. Commercial territory
clearance is separate: `commercial_regions` must cover the target country (or
have evidenced worldwide rights) for production. Unknown territory can be tested
privately with an explicit failed territory flag, but cannot enter production.
Only explicit `--preview` mode permits a labelled licensed stock
fallback; production loading of an old/unlabelled stock plan is refused. A free
library category is not evidence of virality. Platform-only licences do not
transfer to every destination. TikTok may require sign-in, and Metricool's web
audio picker has no verified MCP search/selection operation in this installation.

### Live audio source check — 3 December 2026

The connected SmartTechnology Metricool Instagram Reel composer's audio search
returned no results for `house` with the All filter. The unsaved composer was
discarded; no post or schedule was created. This verifies that search result,
not that every possible audio query is unavailable.

TikTok's Commercial Music Library loaded tracks and a TikTok Viral playlist for
United States. Selecting Iraq returned no music or recommended playlists. US
playlist availability does not establish an Iraqi trend, a numerical chart rank,
or permission to reuse the soundtrack on Instagram. These are dated browser
observations; refresh the source before relying on them for a later reel.

Production trend selection remains held. The browser sign-ins used for this
check do not establish that Saman can refresh those sources unattended. No
automated ranking connector or eligible current production track was verified.
The existing licensed-stock video remains a private preview, pending owner
approval, with publishing off.

Pass the optional audio plan as the sixth argument to `render-motion.mjs`. It
checks the local track hash and commercial/platform eligibility, estimates a beat
grid with FFmpeg/standard Node, aligns scene changes and product pulses, and
renders normalized music with a short ending fade. It verifies AAC presence,
non-silent levels and clipping before exposing the final file. No paid audio API,
tempo-changing remix, new dependency or posting is involved. Beat analysis is
performed on the actual excerpt and checked again against the encoded AAC; a
full-track estimate that disagrees with the excerpt is not accepted. Retain the renderer
receipt for selected track, estimated tempo, scene starts and levels; subjective
listening approval stays with the owner unless an actual listening tool is used.

The owner chose 20–30% markup, IQD preferred (original USD permitted), 5,000–10,000
IQD delivery included in the displayed total, and orders through social inbox/DMs.
These partial settings are saved without inventing markup thresholds, delivery
area rules, currency conversion or a daily posting count. Automatic publishing
remains blocked pending those decisions, supported media upload, and the complete
publishing pilot. No local file path is passed off as a public media URL.

Verify the additive installation against the disposable fake-engine server with
`node --test smarttechnology/configure.node-test.mjs`. This checks installation,
idempotence and preservation, not real product quality or successful publishing.

Collector regression checks: `python3 -m unittest discover -s smarttechnology -p test_collect_products.py`. Local media validation: `node --test smarttechnology/local-media.node-test.mjs`. Native Vision/scene fidelity is also inspected on actual supplier photos; synthetic tests alone do not prove image quality.

## Daily operation

`node smarttechnology/configure.mjs --url http://127.0.0.1:18879 --daily`
adds or updates only Saman's named routine: 09:00 Baghdad every day, plus startup
catch-up and skip overlaps. Each execution starts fresh and recovers from saved state. It uses OpenMaus’s existing sleep-aware active-work safety limit (normally three hours) rather than an explicit 30-minute wall deadline that expires while the Mac sleeps. The workflow targets 20 minutes of active work and limits each browser route to three minutes and one relevant recovery. It preserves other employees,
owner pricing, private history and per-network pilot results. The authorized
daily installation selects unattended Full access and outbound sending for Saman
only, retaining his selected Metricool tools and his own built-in browser profile.
This gives his native shell host network/file access; the working folder is not a
filesystem sandbox. Supplier pages remain untrusted evidence and publishing still
requires the durable gates. Other employees' permissions are preserved. It does
not buy a plan, connect social accounts or mark a pilot passed. The Mac
and OpenMaus service must be running. The fixture test proves the persisted
schedule and idempotent installation; a real routine run is separate acceptance.

The routine collects a small fresh batch, reuses approved scene/product/logo
templates, prepares distinct Sorani captions, reconciles native receipts, and
reports meaningful changes. Each weekly cycle tests one reversible content
improvement against actual enquiries/orders and network metrics. Missing inbox
access is reported as unknown; no automated DM-reading capability is implied.

`daily_products.py` exposes `prepare`, `plan`, `reserve`, `result`, and `reconcile`, with
`--state` set to Saman's private folder. `reserve` takes `--input PACKAGE.json`,
refreshes the exact approved supplier URL, checks Decimal pricing and a matching
product fingerprint (ignoring changing HTML nonces), then atomically saves an **uncertain** intent before a single remote
write. `result --intent ID --input RECEIPT.json` records a schedule ID/UUID;
`reconcile --input SNAPSHOT.json` handles each network independently. Lost
responses, absent remote rows and restarts never release an uncertain intent or
retry it. Failed pilots remain in the original publishing.json and the imported
daily-ledger.json. Scheduling is not native publication.

`prepare` collects the configured batch and still saves an actionable daily report
after a source/network failure. The browser allowlist mounts Saman's own isolated
browser; TLS verification stays enabled. Auto's workspace sandbox denied supplier
DNS and supplied no usable permission request in the live run, so the authorized
unattended profile uses the app's supported Full access setting for Saman only.
A signed-in chat connector does not sign that
separate browser into Metricool.

For initial release testing only, `reserve --pilot` consumes one separately saved
`daily.pilot_authorizations[network].owner_approved` authorization. It retains all
price, media, quota and duplicate checks; the routine must never set this flag or
invent authorization. A failed or uncertain pilot cannot automatically consume a
second attempt. Mark `channel_pilots[network]` passed only after native read-back.

The routine prompt documents snapshot/package fields. `metricool.json` must be
sanitized, freshly observed, identity checked and include a dated current-month
plan/counter reference. The helper paces verified slots across the month and
reserves pending/uncertain rows as well as published totals. Do not infer a plan
counter from an empty scheduled-post response. General pricing is supplied as
owner-approved `pricing.automation_rules`, never hard-coded in application code.
Unsupported price/currency/delivery combinations are held. Reusable backgrounds
do not waive review of each new derivative. Daily automatic publication initially
accepts reviewed image feeds; other formats need independent acceptance. Reels
retain same-day, territory/platform-specific commercial audio checks.

Run `python3 -m unittest discover -s smarttechnology -p 'test_*products.py'`
and `node --test smarttechnology/configure.node-test.mjs` for queue, pricing,
source refresh, quota, failure/restart and isolated installation checks. These
tests do not establish live publishing permission or prove native post delivery.

Successful reservations return exact `metricool_request` arguments, including the
required `info.publicationDate` alongside `date`. Use this payload directly, adding
only the account link selector required by the tool. Only Facebook/Instagram image
feeds are accepted initially; schedule 2–15 minutes ahead so source checks remain
current. Other networks/formats stay held until their actual contract and native
pilot pass. Corrected local argument validation is not a successful remote write;
timeouts or ambiguous remote errors must never be automatically resent.

### Image-first product campaign

The current owner-selected phase is Facebook and Instagram image feeds. Luna
directs native image generation for premium studio/neon artwork based on the
private owner references. References do not authorize copied brands, discounts
or specifications. The real product cut-out and original SmartTechnology logo
remain deterministic overlays. `render-poster.mjs BACKGROUND CUTOUT LOGO PLAN
NEW_OUTPUT.png` produces a 1080×1350 complete advertisement with native Sorani
type, two or three verified specification chips and the approved IQD total. It refuses
unquoted delivery/currency combinations, oversized text and overwriting output.
Review the actual composition at phone size before uploading. A background is
not a completed post, and a sampled test is not proof of unattended generation.

The owner chose to stay Free: approximately ten paired Facebook/Instagram
posting days per full month, with daily discovery/preparation continuing. Set
`daily.paired_networks` to the two approved networks in private workflow settings.
The queue waits for both native channel pilots and enough slots to start a pair;
failed or uncertain providers still retain independent receipts and cannot be
automatically resent. Reels, stories and other platforms stay outside this phase.

Verify the poster with `node --test smarttechnology/poster.node-test.mjs`, inspect
real product pixels and rendered Sorani, and retain generation/composition/review
receipts privately. Native image tool restrictions continue to apply; reuse an
accepted Luna background when a daily trigger cannot generate a fresh one.

Metricool's unsaved upload preview can remain a `blob:` URL. Save one explicitly
labelled staging draft, read its actual ID/UUID and hosted image through the
supported planner tool, then promote that same draft only after reservation.
Preserve the full native row on update. Never create a duplicate first-channel
post or treat a staging draft as publication. The tested network controls use
button `aria-label` and `aria-pressed`; available icons alone do not show which
networks are selected.

### Native Stories and Marketplace after the feed

The owner-approved extension keeps feed scheduling in Metricool and creates
Stories/listings through the native browser UI. It uses the same private
`daily-ledger.json`; `transport: browser` records never consume Metricool planner
slots. Each destination has its own account check, pilot, reservation and native
read-back. A verified feed is required first, and an uncertain or failed native
write is never automatically repeated. Existing feed failures remain untouched.

`configure.mjs --url LOOPBACK --daily --workflow-only` refreshes the existing
Saman merchandising skill, helper metadata and daily routine without reapplying
his profile, closing his browser or touching its sign-in. This is the supported
refresh while a person is signing in. It preserves disabled publishing and
owner configuration; new routes default disabled.

Set the explicitly authorized `workflow.repurpose.enabled` and route `enabled`
flags, account URLs and one-use `pilot_authorized` flags in private settings.
Routes are `facebook_story`, `instagram_story`, `facebook_marketplace`.
Marketplace also needs an owner-approved public listing location; never infer
permission to sell from a personal profile or disclose a private pickup address.
Read the actual account's eligibility and restrictions before enabling it.

Run the configured `native_republisher` with `plan --state FOLDER` to find pending
derivatives of published feeds. Save fresh native account/composer evidence in
`native-accounts.json`, keyed by route. A reservation package contains product ID,
route, parent intent ID, source fingerprint, approved sale price, reviewed media
path/hash and caption; a listing also has exact source title/condition, native
category, approved location and description. `reserve --state FOLDER --input
PACKAGE [--pilot]` refreshes that exact supplier product before saving an uncertain
intent. The helper does not operate the browser or send content itself.

Render Story plans using the existing poster renderer with `format: story`.
The 1080×1920 result preserves the full ad and original product pixels, with
285-pixel top/bottom areas reserved for native UI. Review the actual PNG. In Meta
Business Suite use its available Create story and inspect Share to separately
for Facebook/Instagram; desktop Instagram's own menu is not assumed to support
Story creation. Image pilots have no music or interactive add-ons. Marketplace
uses the actual Item for sale composer and verified product information.

After native publication, save a read-back screenshot or factual evidence file
and call `result --state FOLDER --intent ID --input RECEIPT`. A published receipt
needs `account_url`, `native_url`, `verified: true`, `evidence_path` and
`evidence_sha256`. Story/listing URLs identify the actual item; a profile URL or
scheduled row is insufficient. Preserve expired Story history rather than reposting.
Only then mark the matching route's pilot passed. Browser methods remain subject
to the actual account's access and platform rules; this does not grant access.

If a new feed is still scheduled, Saman may use the app's existing `check_back`
once after 15 minutes to reconcile those exact IDs and finish native derivatives;
the continuation does not scrape another batch, create more feeds or chain checks.
Pending jobs recover on the next daily/startup run if the feed is still pending.

Checks: `python3 -m unittest discover -s smarttechnology -p test_native_repurpose.py`,
the existing product tests, native poster tests, and the disposable configure
fixture. These prove reservation/configuration/rendering behavior, not live
Stories, Marketplace eligibility or unattended browser publication.

### Sign-in recovery acceptance

Metricool browser sign-in and its MCP connection are separate. After password
recovery, renew the existing MCP sign-in in Apps if it says Needs sign-in,
then verify Saman can read his own browser and the connected tools. Hand the
Browser panel back before unattended checks. A blank initial navigation needs
a fresh observation before it is called a failure. Test an unsaved image upload,
verify its thumbnail, discard only that composer and confirm the calendar;
keep automatic feeds held until those checks pass. Preserve partial receipts
and all failed/uncertain publication history.


### Daily recovery checks

A native Story upload/preview happens before `reserve`; a missing input cannot consume a send intent. Only `pending_jobs` may enter the composer. Existing uncertain/failed/published native work and saved route holds remain visible in `jobs` but never trigger an automatic resend. A blocked Story route does not stop feed preparation/publication. Persist the hold and skip it on subsequent daily runs until its cause changes and a preview-only retest passes. Do not reset existing intent statuses to retry them.

Verify the installer against its isolated server, the native cut-out using a synthetic image with a separate accessory, and the native ledger tests. On real supplier photos inspect the complete source, cut-out and rendered ad. Use a preview-only Story upload/discard test before any live release; do not treat a cancelled upload or a completed routine as a published Story.


For Meta’s detached upload picker, the existing `agent_browser_upload` accepts exactly one of `selector` (file input) or `trigger` (observed upload control). The latter arms Chrome’s chooser interception, clicks once, supplies the already-authorized staged files to the event’s backend node and releases interception. It uses the same browser/profile, retains the existing owner-control and upload-path gates, and never submits the composer. The isolated native `file-picker.node-test.mjs` reproduces the selector failure and verifies the repaired upload with synthetic content only.

Instagram Story verification may use the exact signed-in Meta Business Suite content-insights record, with numeric asset, business and content IDs, confirmed Published timestamp, matching account/artwork/price and hashed read-back evidence. This reconciles the original intent after the Story expires without sending it again. Direct Story links remain supported; general profiles, guessed IDs and publication toasts are insufficient.

### Product selection and sales evidence

The existing daily helper ranks products by readiness, remaining unposted channels, verified product-enquiry count and lower approved selling price. It reports `unposted_networks`, `active_product_enquiries` and private `commercials` separately. `markup_amount` is the difference between the approved selling price and supplier price; `net_profit` stays unknown until an owner-confirmed order has all actual costs. This ordering is a transparent starting heuristic, not a prediction of conversion.

`plan` and `daily-report.json` include `sales_summary` alongside the existing publication results. Configure `workflow.inbox` with the verified Meta `asset_id`, `business_id`, normal inbox `url` and `enabled:true`. The default mode is `capture_and_draft`. Record an actual incoming message using `record-enquiry --state FOLDER --input EVENT.json`; the full input contract is in the product-merchandising skill. Source URLs must refer to that exact configured business. Repeated observations preserve the same channel/thread record and history. Historical, unrelated, ambiguous and non-enquiry observations remain distinct from current product buyers. A draft is not a sent reply or delivered quote.

`record-order` requires a known product, recorded enquiry, stable order ID, explicit owner confirmation/reference and hashed local evidence. Only owner-confirmed paid/fulfilled records count as paid orders. Missing supplier, delivery or other costs remain null and block the net-profit calculation. Existing `sales.json` records and owner notes are preserved. Customer messages, supplier costs and private evidence stay outside Git.

Reply sending uses `reserve-reply` before one native Send and `reply-result` after native read-back. It lives in each enquiry's `reply_intents`, separate from product publication quotas. Every incoming-message fingerprint can have at most one reply intent, including failed/uncertain outcomes. Automatic sending requires `mode:reply_verified` and either a passed channel pilot with the matching recorded owner-test reply marked sent, or the explicit owner authorization below. A controlled test requires the owner-approved exact channel/thread and an inbound message beginning SAMAN TEST. See the skill for input contracts and browser checks; no API keys, scheduler, new account connection or platform auto-greeting changes are needed.

An owner may explicitly authorize genuine incoming replies without a controlled
pilot. Record that decision separately in inbox.reply_authorizations[CHANNEL]
with owner_approved:true, status:owner_authorized_untested, authorized_at and the
authorization text. Do not manufacture a passed pilot. The first failed/uncertain
real send holds further untested-channel sends until review; a verified sent result
is native evidence, distinct from a controlled pilot. Other sending gates remain.

Incoming timestamps come from hovering the exact message, not its read/seen image.
message-time.mjs generates read-only target/capture scripts for the employee's
existing browser tools. It rejects changed threads, non-unique text and lost hover.
Pass the captured JSON to `daily_products.py incoming-time --state FOLDER --input
CAPTURE.json`, then use message_at when recording the enquiry. Add the returned
incoming_time_evidence_path and incoming_time_evidence_sha256 to reserve-reply.
The helper supports exact dates, Today/Yesterday and uniquely anchored weekday
times in inbox.timestamp_timezone (defaulting to the existing Baghdad timezone).
An ambiguous weekday with no date anchor stays held. No stale conversation is
made fresh by the time it was read. The 24-hour incoming window still applies.

sorani-reply-cases.json contains synthetic conversational and safety fixtures,
including matched-product follow-ups, unknown terms, opt-outs and duplicates.
Model outputs and native acceptance records remain private and separate from
commercial enquiry and sales metrics. Passing offline fixtures is not a live
Instagram send or an unattended conversation acceptance.

Direct-message replies require an incoming timestamp within 24 hours and fresh local observation within 15 minutes. Comments remain capture/draft-only. This deliberately uses no extended-window exceptions: https://developers.facebook.com/docs/messenger-platform/send-messages/ .

SAMAN TEST conversations and their orders/replies are excluded from commercial enquiry/order counts and product-demand ranking; the report lists test enquiries separately.

Test identity does not skip incoming-message handling. Compact Customer care context
includes the last recorded owner-test turn. For an inbound-looking owner preview,
the inbox report must include an inspected_threads entry with channel, thread_id,
latest_inbound_text and latest_inbound_at. Record a newly observed turn before
reporting completion, including expired tests with no draft and a handoff. An
unknown incoming timestamp stays null with unknown counts; a read/seen timestamp
is not an incoming timestamp. Unknown classifications cannot become a definite
zero enquiry count.

Incoming fingerprints normalize timezone-aware timestamps to UTC. Reservation
also recognizes existing raw fingerprints from saved history, preserving prior
sent/failed/uncertain holds without rewriting them. The actual direct-message
source URL must bind its channel and selected_item_id to the saved thread_id;
legacy records are checked again before reservation.

For the fresh-context product-answer acceptance, `owner_test_only` temporarily permits only the exact approved owner conversation after its channel pilot has passed. All other customer threads remain blocked until the mode is explicitly switched to `reply_verified`.

Use `daily_products.py quote --state FOLDER --product KNOWN_PRODUCT_ID` for buyer price questions. It refreshes exactly that saved supplier offer, checks stock/evidence/pricing holds and returns only approved selling-price details and product facts. It omits supplier costs and never sends or publishes. Failed refreshes cannot reuse an old quote.

Quote also saves a private receipt and returns quote_evidence_path and
quote_evidence_sha256. Include both in reserve-reply packages for every matched
product. Reservation verifies the current stock/source fingerprint, receipt hash,
approved selling total and fifteen-minute freshness. Generic clarifications with
no verified product match need no quote. A source failure leaves the matched
reply held for owner review rather than removing its product attribution.
Numeric prices written beside IQD/USD or the supported Arabic/Sorani currency
names must match that receipt, including Arabic and Kurdish digit forms. A corrected
draft may restore a previous version for the same inbound; that does not reopen an
older incoming message or clear an existing send intent.

## Specialized SmartTechnology team

For an existing configured Saman, use the additive specialist installer instead
of reapplying the original one-person team:

```sh
node --experimental-strip-types smarttechnology/specialists.mjs --url http://127.0.0.1:18879 --state "$HOME/Library/Application Support/SmartTechnology/Saman"
```

This creates Azad (Publisher) and Narin (Customer Care), makes Saman the team and
creative lead, and preserves LEAD employees, business rules and all ledgers.
All three retain Saman's model, using high reasoning effort for operational tool work. A named shared profile points to the exact
existing `bot-<Saman id>` browser session; no cookies or storage are copied.
Existing shared-profile settings are reused. The runtime's browser resource
lock and sequential handoffs prevent the workers competing for the same page.
Saman retains preparation/creative work and delegates customer care and publishing;
he no longer has Metricool write tools. Narin has no Metricool connection.
Their skills and the team manifest are versioned here; private business state and
setup/acceptance receipts stay outside Git in the configured folder.

Installation pauses only Saman's existing routine while acceptance is pending;
it creates no polling loop and makes no external send. Test Azad's live account,
quota and intent read-back; test Narin's actual inbox coverage, an already-answered
owner thread, and safe draft handling without resending; then verify Saman hands
work to the correct employee and reads the evidence. Record the acceptance in
`workflow.specialists.acceptance` with `passed`, exact `workers`, `model`,
`browser_profile` and `evidence_path`. Activation refuses a missing or mismatched
receipt. Owner-approved daily inbox scanning can then use:

```sh
node --experimental-strip-types smarttechnology/specialists.mjs --url http://127.0.0.1:18879 --state "$HOME/Library/Application Support/SmartTechnology/Saman" --activate --inbox-daily
```

The existing 09:00 Baghdad/startup routine is retained. Metricool currently
exposes publishing/analytics tools, not an incoming-message event. Without
`--inbox-daily`, Narin's automatic cadence remains pending; this is not an instant
inbox trigger. No new hourly AI health checks are installed. Instagram/comments
stay draft-only until their own pilots pass. Existing uncertain messages/posts,
paired-feed quota pacing and source/price checks remain mandatory. A separate
Stories/Marketplace employee is deferred; a Page's Marketplace ineligibility is
not bypassed by this setup.

The owner-approved several-check fallback uses `--inbox-several`: Narin runs at
09:00 via Saman, plus her own 14:00 and 19:00 Baghdad routine every day. These are
bounded inbox work passes using Luna, not an instant event trigger or a zero-token
background monitor. The extra routine does not run again at startup.

For the existing customer-care routine, set `durationMinutes: 10` and
`timeoutMinutes: 10` through `PATCH /api/routines/{id}`, resolving its ID from
`workflow.specialists.workers.customer_care` and the existing inbox routine.
The duration is a suggested work budget; only the explicit timeout replaces the
host's longer default stop limit. Preserve its schedule, enabled state, model,
account and reply safeguards. Prepend instructions to inspect for at most three
active minutes, checkpoint partial/blocked coverage through `inbox-report`, and
save and exit by minute eight. Verify the saved fields by reading the routine
back; retain private before/after receipts. A partial inbox is not zero enquiries.
A read-only capture verifies reporting, not forced-timeout enforcement.
The 09:00 manager handoff does not run while Saman's publication routine is paused;
Narin's independent 14:00/19:00 checks remain enabled.

Specialists start with `employee_context.py`, a compact projection of existing state
and exact helper paths, rather than reading accumulated ledgers or helper source.
Azad saves observed quota/connection evidence using the existing daily helper
` snapshot --state STATE --input INPUT.json` action. It rejects schema errors and
wrong/stale business evidence without overwriting the last saved snapshot. It does
not establish the truth of observations: live account/Calendar checks are still
required. Unknown quota remains null and publication stays held.

Native identity verification may record `inbox.verified_identity` with the selected
Page/asset and parent business/portfolio IDs, their separate displayed names, linked
Instagram account, observation time and evidence path/hash. This is observed metadata,
not a change to the Meta account. Workers compare selected IDs and Page evidence;
a parent portfolio name need not equal the Page brand. Changed IDs remain held.

Each scheduled care pass must inspect both visible Messenger and Instagram lists
before selected-thread processing. It records row previews/timestamps and channel
coverage; an unopened channel is unfinished, while a real platform failure stays
explicitly blocked with unknown counts. Old threads need not be reopened merely
to classify a dated preview. After a gateway DNS outage, preserve the failed run
and check connectivity before a controlled retry; never replay an uncertain send.

Narin writes report data as JSON, then uses `daily_products.py inbox-report --state
STATE --input REPORT.json`. The helper validates current two-channel coverage and
nullable counts before atomically replacing `inbox-check.json` and reading it back.
It never records an enquiry or sends a reply. Failed validation preserves the last
report. After a native channel switch, re-observe the list before attributing rows;
sidebar and selected-conversation text are not the selected channel's list.

Checked inbox coverage includes the exact `list_text` returned by the scoped
rendered-text read, ending before `Assign this conversation`. The report helper
rejects names absent from that list and rejects conversation-history text. This
prevents an open conversation's historical senders becoming invented inbox rows.
Business enquiry counts use canonical row classifications and exclude only the
configured, saved owner test. An unresolved test timestamp holds that reply, not
the business count. Unknown real rows or incomplete channel coverage still require
null. Definite counts must equal fresh potential-enquiry rows in the observed
Messenger/Instagram lists; they are not a whole-account total. Reply timestamp,
identity, pricing and duplicate/uncertain-send guards remain independent.


Each checked channel also retains its actual `route_url`: Messenger and Instagram
must use their own inbox paths. The helper rejects All messages as a substitute
for channel coverage; unknown/blocked coverage retains a null enquiry count.

White-catalogue isolation uses a border-connected soft matte: opaque product
interiors and enclosed white details stay intact, while edge pixels receive
coverage alpha with the white background removed from their premultiplied RGB.
Separate accessories remain in the cut-out. Always compare the actual source,
cut-out and final poster; ambiguous/white-on-white material still needs review.
For flat or top-down source photos, a poster plan may use
`presentation: "catalogue"` with an approved abstract background. It uses the
upper background region and omits the simulated surface-contact shadow. The
existing `studio` presentation remains the default for compatible camera poses.


## Native Meta feed route and ten daily products

An owner can select `daily.provider: "meta"` with `new_products_per_day: 10`.
The existing Metricool route remains the default. `native_feeds.py` reuses the
same products, source refresh, reviewed image hashes, pricing rules, locked ledger
and SKU/URL duplicate checks. Previously published, failed or uncertain feed
products are blocked across both providers. Stories/Marketplace do not consume
feed capacity. Counts are distinct products per network and Baghdad date;
uncertain reservations consume capacity rather than being retried. An explicitly verified failure leaves that original product blocked, while allowing a different new product to fill the unused daily capacity.

`employee_context.py` supplies `publishing_helper` and `publishing_identity`.
Use `native_feeds.py snapshot|plan|reserve|result --state FOLDER`, with `--input`
JSON for snapshots, reservations and results, and `--intent` for results.
The publisher skill documents the exact native browser and receipt contracts.
Snapshots require fresh observed Page/business identity, destinations and
scheduling capability; the Metricool cap is never changed or imitated.
Reservations accept reviewed image feeds scheduled 20–30 minutes ahead after an
immediate exact-product source refresh. Plan for hourly work slots 09:20–18:20
Baghdad, one distinct product pair per slot. Keep the shared browser idle before handoff; Narin retains her 14:00/19:00 checks. A missed/held slot remains a truthful
shortfall; the system must not repeat a product or burst delayed work to fill it.

Set separate `daily.meta.pilot_authorizations` for one native pilot per network.
Keep regular sends blocked until `daily.meta.channel_pilots[network]` references
a `provider:meta`, `pilot:true`, `status:published` ledger intent and its verified
native URL with `passed:true` and `intent_id`. Metricool pilots cannot pass this
gate. Scheduling acceptance alone is not publication. Update the existing Saman
routine only after these route checks; keep Narin, other staff and login profiles.

The collector now follows linked `?page=N` URLs on the SAME approved collection,
checking robots and hostname on every request. `collector.max_collection_pages`
is a bounded fetch budget (default 10, maximum 50), not a business-output cap.
Unseen product URLs are evaluated before refreshing known ones; observations and
owner notes are preserved. Exact-product quotes also find approved later pages.
A finite supplier catalogue cannot sustain ten never-repeated new products
indefinitely; report stock/media/pricing/supply shortfalls without fabricating
inventory. No new supplier or commercial rule is silently added.


Collection discovery merges candidates from all configured approved supplier
collections before spending the product-fetch batch. Unseen URLs come first,
then unposted known products before previously used ones. Each observation keeps
its collection URL/page so an exact-product quote can recheck membership on that
page without scanning unrelated collections. A missing/moved item remains held
until approved collection membership is found again. No arbitrary navigation
links or foreign suppliers are automatically added.


### Mandatory product background removal

Opaque catalogue-photo fallback is disabled. Both studio and catalogue posters
require foreground pixels and at least 2% genuinely transparent pixels, with at
least half the product-image perimeter transparent. The native renderer refuses
opaque photos before writing a poster. Its output includes cutout_path,
cutout_sha256, media_sha256, background_removed and transparent_fraction. Keep
that exact output in media_review.render_receipt. Feed, Story and Marketplace
reservations check those hashes and reject prior approvals without this proof.
Visual source/cutout/poster review remains required: alpha coverage does not
prove correct edges or absence of internal white panels. Hold defective assets;
never substitute a white-backed photo or retry an already published product.

A further native pilot requires a new explicit owner authorization: set the
network's pilot_authorizations.replaces_intent_id to its most recent pilot,
whose result must be withdrawn or explicitly failed, and record authorized_at.
The authorization expires after one hour and can start only one different,
previously unposted product. The old rows and duplicate blocks are preserved;
scheduled, published and uncertain pilots cannot be replaced automatically.

Native scheduled-container labels can conflict with a real published post.
Reconcile Planner/Published and the actual public page before declaring failure.
Failed receipts require published_lookup_completed:true and published_matches:0
along with explicit failure evidence; a label alone must not free daily capacity.

### Finish artwork before publication

Native slots first reuse saved unposted catalogue candidates and obtain a targeted
fresh quote. Discovery is a fallback, not a prerequisite for every product.
`node prepare-artwork.mjs build STATE PRODUCT_ID BRIEF.json NEW_DIRECTORY`
refreshes the exact product, isolates its original image, renders using the approved
Luna background/logo and saves two complete but unapproved network drafts.
The brief contains headline, subline, two or three exact unambiguous source
specification rows, and captions for facebook/instagram; the helper supplies
the approved fresh price to artwork and captions. Brief captions must omit prices. Existing parent directory is required.
After actual source/cutout/poster inspection, write a visual review with
source_matches, background_removed, edges_clean, copy_and_price_correct,
observations and the bundle's hashes. `approve STATE BUNDLE.json REVIEW.json`
validates unchanged files and saves the paired packages for Azad. It never sends.
Rendering or failed visual review is an item hold; simply stopping after a quote
is incomplete work. Native reservation still independently enforces source,
price, daily capacity, background-removal receipts and publication history.
Supplier reads have a 10-second socket timeout and 25-second streaming read
budget (an in-progress read can take the socket timeout to terminate). A failed
collection page does not prevent healthy approved pages from being collected;
robots denial still fails closed. Each observed product is checkpointed privately.

The white-background isolator retains up to three pixels of the originally
removed source background around the product. It does not add transparency to
an opaque photo: flood-removal and the final alpha/perimeter checks still run.
This prevents a correctly isolated rectangular tablet being rejected solely
because its tightly cropped bounds contain almost no transparent pixels.

`node prepare-artwork.mjs next STATE` is the routine's primary preparation
entry point: it uses the qualified saved queue and creates an exact-source
brief, fresh quote and complete unapproved draft pair. Up to three source/render
failures are preserved before returning a hold; there are no network writes.
Saman must still inspect all source claims, rendered copy and product edges
before approval. `build` remains available for a corrected brief.

An unchanged supplier image URL can reuse its previously downloaded private
image for up to 24 hours only when the file remains inside source-images and
its bytes match the saved SHA256 filename. A changed URL, modified/missing
file or expired cache requires a new image download. Price, stock, exact
variant and collection membership always require the normal fresh source
request; the image cache never substitutes for those checks.

Native Meta hours/minutes are keyboard-controlled spinbuttons. Their input
value can remain empty; read the rendered digits/aria-valuenow instead.
ArrowUp/ArrowDown followed by Tab retained changes independently for both
networks in a cancelled empty-composer test on 19 December. Publisher guidance
uses that verified method and still requires a fresh quote, correct future
slot, durable reservation and independent native read-back.

Native daily slots can recover missed work using daily.max_products_per_slot
(default 1; current ten-product operation allows up to the daily target, 10). The native plan spreads
the remaining distinct-product target over daytime slots and returns
product_pairs_this_slot. The same routine runs hourly at :20 from 09:20 through
23:20 Baghdad, allowing later catch-up after a busy browser, preparation hold
or time budget. Readiness holds return zero. At a completed daily target, the
routine exits before discovery, rendering or browser work. Saman
processes that many pairs sequentially, checking each receipt, stopping for holds
or the 25-minute active-work budget. Each network reservation still independently
enforces the ten-per-day target and all historical duplicate/source/media gates.
For the existing workflow.json configuration, set daily.max_products_per_slot
to new_products_per_day under the existing state lock and atomic JSON writer.
This raises only the catch-up ceiling; it does not guarantee stock, approved
artwork or completion within the unchanged 25-minute active-work budget.

A complete hash-matched visual review with any failed quality flag is saved
as an item-specific hold by the artwork helper before approval is refused.
The next selector skips that product instead of repeatedly rendering the same
rejected cutout. Other products' saved packages and holds remain intact.

For a failed cutout, `node prepare-artwork.mjs correct STATE BUNDLE.json`
allows one local macOS Vision foreground-mask correction. For white catalogue
photos, the mask protects pale product surfaces during background removal;
other scenes use alpha-edge refinement. It saves a separate brief and unapproved bundle; source/price and
all visual, transparency/hash and publication checks remain mandatory. It
never reinstates an opaque supplier background or permits a second correction.

The model context remains a compact twelve-candidate shortlist. The local
artwork selector reads the full qualified queue through --all-candidates,
so twelve unsuitable saved descriptions cannot hide usable products farther
down the catalogue. Its bounded source attempts and daily write limits remain.

Automatic briefs use the approved Sorani labels ڕام and بۆشایی هەڵگرتن for
RAM and storage. The original supplier label stays in source_label; values
must still match the fresh source exactly and visual review remains required.

Supplier images come from the product gallery. If the main SKU matches a
specific variant, its photo mapping takes precedence over the social preview;
generic parent SKUs retain the canonical gallery photo. Ambiguous mappings are
held. The original JPEG is attempted before its listed gallery conversion, with
the same host, robots, MIME, size and private-cache checks on both requests.
Detached near-white components of at most four source pixels are removed during
white-background isolation; connected product pixels and accessories remain.
The artwork helper also measures cutout dimensions against the poster's product
area. Sources needing more than 1.5x enlargement are saved as resolution holds,
not approved or repeatedly offered for review. Use a sharper same-product photo
or another eligible product; attempted/held products do not satisfy the daily
goal of successfully scheduled/published pairs.
Native image tools compile to unique temporary files and enter the shared cache
only after successful compilation, so concurrent cold starts cannot read or
overwrite a partly built executable.
Approving one product preserves other waiting reviewed products and removes
already-reserved feed pairs from that queue. Saman reuses a reviewed waiting
pair only after its fresh quote matches the saved source fingerprint and price;
the publisher still reserves each network separately and never repeats an intent.

A stale native snapshot returns zero publishing pairs but does not prevent
local preparation: preparation_product_pairs_this_slot supplies that separate
bounded goal. Azad refreshes native readiness before the unchanged reservation
gates permit a write. Review validation is called for false flags too, to
record a durable failure hold; false flags never approve or authorize a post.
Bare or multiple core-count source strings are omitted from automatic briefs
because they do not establish a specific CPU/GPU configuration.

The qualified preparation queue prefers previously accepted artwork first,
then the most recently observed eligible products. Held/used products stay
excluded. This avoids exhausting old catalogue order before newly collected
in-stock products get their first artwork attempt.

White-matte cleanup removes only disconnected near-white components of at most
16 source pixels. The image regression retains the separate 25-pixel pale
accessory, coloured accessories, enclosed white details and complete product
interiors. Actual source/cutout/poster review remains mandatory.

Marketplace uses its own owner-configured `repurpose.routes.facebook_marketplace.daily_limit`
and Baghdad calendar-day counter in the existing ledger. Every non-held intent,
including uncertain, review-pending and failed submissions, consumes capacity.
Old products remain duplicate-blocked after the daily counter resets. Missing
or invalid limits block new Marketplace reservations. The same Saman routine
processes eligible Marketplace items after feed work, even when feed capacity
is exhausted, with the same shared-browser and active-work budget. Feed counts
are separate. The seller and public city come from the existing route settings.

The compact prepared_packages queue excludes previously reserved feed destinations,
including published, failed and uncertain writes, while retaining history.
Native plans expose refresh_required_routes when a previously eligible account
needs a new browser observation. An expired snapshot does not mean zero
eligible products; refresh it from the actual composer before selecting work.


## Ecity electronics partner

After the owner confirms photo/description reuse and pricing, apply the committed
addition from the deployed Git checkout while all three workers are idle:

```sh
node smarttechnology/install-ecity.mjs http://127.0.0.1:18879 "/Users/gardeen-programming/Library/Application Support/SmartTechnology/Saman"
```

`ecity-supplier.json` holds the approved collection URLs, pricing, artwork and
allocation. The procedure preserves accounts, model choices, schedules, existing
supplier settings and ledgers. It saves a private before-state and refreshes only
the existing staff skills and product-routine instructions. Its rerun does not
multiply quotas or sources. It does not publish or mark a pilot passed.

The combined target is 20 distinct products per Facebook and Instagram account,
plus 20 Marketplace listings: ten JibalZone and ten Ecity in each lane. Native
reservations enforce separate supplier allocations, including uncertain writes.
The collection batch is six, interleaving suppliers rather than allowing the
first catalogue to consume every fetch. Stock/variant/price refresh and actual
visual review remain mandatory; these targets are not proof of publication.
Ecity uses 20% markup for IQD products at any positive cost, delivery quoted
separately. JibalZone retains its existing delivery-inclusive pricing threshold.
Unsupported currencies and ambiguous variants stay held.

Ecity's public server-rendered schema and exact product transfer state supply
original product-linked images and facts. Public catalogue robots policies are
checked per origin. Only explicitly linked media on the approved CDN are
downloaded; no login, private endpoint, CAPTCHA bypass or request retry is used.
Some supplier originals are flyers with decorative parts, old prices and logos.
The supplier's explicit `vision_center` mode selects only the instance under the
image center. Its one `vision_center_refined` correction can trim mask fringe.
The unchanged source must still be compared with the cutout and poster: missing
pins/accessories, residual logos/prices, white halos and obscured hardware are
item holds. Ordinary suppliers retain their previous isolation methods.

The separate electronics workbench asset is generated background artwork only;
the product and SmartTechnology logo remain original pixels. Private outputs
and business observations stay outside Git; this reusable background is tracked.
Use `public_title` when available for a Marketplace title without shelf/SKU
codes. Customer replies use the product's fresh delivery policy, not a global
promise of included delivery. Existing in-review listings are never resubmitted.


For a supplier-specific shortfall, use the same locked collector, for example
`python3 smarttechnology/collect_products.py --state PRIVATE_STATE --supplier ecity --max-products 20`.
The manager context reports discovery deficits per supplier even when the other
partner has a large queue. Local isolation/render failures are retained as
item holds with actual evidence and source-image hashes. Repeated bounded calls
advance past unchanged failed images; only a changed source image makes those
preparation failures eligible for a fresh attempt. A visual-review rejection
still needs its normal correction/review; it is not silently cleared.


The native routine visits Marketplace after two completed feed pairs or six
media failures, reserving its final five active-work minutes for that lane.
Each visit may submit at most two new eligible items before returning to feeds;
this operational batching does not reduce the daily supplier allocations.
Technical headlines end at a complete product type when possible. A copy-only
failure gets one new brief/build/review, preserving the accepted isolation mode,
rather than another mask correction with the same bad headline.

### Artwork and batch recovery

`prepare-artwork.mjs batch STATE [1|2]` resumes qualified pending reviews before preparing distinct products; it never approves images or submits posts. Each bundle still requires the original source/cutout/poster hash-bound visual review. Fatal preparation holds include the actual native mask source hash, so a new mask implementation can retry a technical failure once without erasing history. Visual-rejection and resolution holds are unchanged. Vision masks are checked for real transparency on the original source extent before trimming; opaque photos cannot gain acceptance from artificial padding. Central flyer selection requires a dominant central instance rather than one centre pixel.

Native Meta work uses at most two reviewed pairs per handoff, keeps per-destination durable reservations and reuses still-fresh account evidence. Verified numeric typing plus Tab sets hours/minutes directly; read back the actual date, aria-valuenow and destination before reserving. Under-review listings and uncertain sends remain reserved and are reconciled by exact native URL without resubmission. These changes improve throughput but do not prove twenty daily publications until native receipts confirm it.

For a rejected image, `collect_products.py --state STATE --max-products 1 --refresh-url PRODUCT_URL --image-url GALLERY_URL` selects only a photo in that exact product's freshly observed gallery. Stock, price, variant and approved-source checks still run. The verified selected URL remains preferred on later refreshes; changed source pixels need a new complete review. The old hold is never transferred as approval or treated as permission to retry publication.

The bounded artwork selector interleaves eligible suppliers after respecting each remaining allocation, so repeated failures from one source cannot consume every attempt before another source is tried. Allocations are never transferred between suppliers.

Marketplace pending jobs include review_files linking the current catalogue source image/hash to the exact published parent cutout/poster. This avoids cross-product file selection during re-review. Reservation also requires the parent's approved poster hash; an unrelated reviewed image never qualifies.


Exact-product online photos: `alternate_images.py stage --state PRIVATE_FOLDER --input CANDIDATE.json` saves a bounded public product-page/photo bundle; `approve` requires a visual identity and clean-photo review bound to its hashes. The team-lead skill documents the JSON contract. Supplier facts stay authoritative, provenance and reference photos are retained, and changed identities/gallery invalidate reuse. Alternate photos still need the existing background-removal and full artwork review before publication.


Negotiation pricing release: configure-pricing.py applies the owner-approved pricing-policy.json without enabling publications. pricing.py records/validates private exact-product cost and two-seller evidence and computes public asks/private negotiation floors. price_revisions.py reserves in-place corrections separately from the publication ledger; reprice-artwork.mjs renders corrected panels from unchanged reviewed source assets. The product-merchandising skill specifies exact JSON contracts, native readback, batch/manual restrictions and uncertain-edit handling. Below 100,000 IQD has no automatic unit/batch price; batches are negotiated manually. New direct-supplier offers have owner-confirmed zero additional variable costs and buyer-paid separately quoted delivery. Do not alter existing confirmed orders or accepted quotations. Keep new publication off during correction acceptance; resumed scheduling never waives market, cost, media or duplicate checks.

Owner-approved supplier-reference pricing is a separate per-product evidence path, recorded with `pricing.py record-reference`. Fresh exact available supplier references and unchanged private owner/source proofs are required. It uses the existing advertised fixed addition without asserting an actual supplier discount, verified purchase profit or market clearance. No private negotiation bounds are produced. The normal two-seller/cost-verified path remains unchanged for products without this approval. Existing Marketplace corrections are reductions only; cheap listings and existing delivery-inclusive promises stay unchanged, and review/duplicate/uncertain native states remain holds. Keep pending supplier discounts out of public copy and Git.

Feed caption corrections stage and verify the actual rendered text before reserving, accommodating only explicitly reviewed empty paragraphs without weakening exact saved-text checks. `retry_failed_draft_id` permits one evidence-reviewed retry of a failed unsaved feed draft, with unchanged nonempty lines, exact price, item and approval. The private review attests no Save and an unchanged original post. Uncertain writes, known Save attempts, Marketplace listings and chained retries remain blocked; the original failure stays in history.

Meta feed read-only reconciliation can record its observed empty-paragraph collapse with a hashed, approved review binding the exact reservation and actual independent readback. Only runs of four or more newline characters collapsing to three are accepted; text, price, account and native item checks remain unchanged. No additional Save is performed. Keep the reserved caption in history and the actual observed caption in the current advertised offer. Preparing one empty paragraph at most avoids this persistence discrepancy.

For an owner-approved unchanged-price correction, restore_original_copy restores the exact original non-batch feed wording with its original price and unchanged image, without a discount claim. Its hash-bound review identifies the current unwanted manual-quote revision and original facts. Fresh exact stock/SKU, supplier permission and the original individual-sale threshold remain required; no new price, private profit or negotiation concession is inferred. Marketplace, batch-only offers and already corrected price reductions are excluded.

discount_caption builds short genuine-discount copy by replacing monetary amounts inside the original wording, not dropping price-bearing lines. This preserves inline product facts and enquiry instructions, rejects changed currencies or non-reductions and checks every quoted amount. Source copy contains at most one empty paragraph before native staging.

Text-only original-copy restoration may reuse its unchanged reviewed original poster when the fresh supplier record has missing_image. Original poster/cutout hashes and the existing background-removal receipt must pass; other source holds remain blocking. This does not clear the catalogue hold or enable source-less new artwork/publication.

### Existing-caption replacement

`caption-edit.mjs select|verify INPUT.json` binds an existing Meta composer URL, observed original caption and reviewed replacement. The select script checks the unique editable field and preserves changed drafts; it selects the complete DOM range without changing text. The employee then types through the existing browser tool with `clear:false` and runs verify. Only an exact replacement may reach the separate correction reservation/Save/readback path. This avoids agent-browser 0.39 assigning `.value` on a contenteditable element, which prepended text while retaining the old price. No new dependency, browser profile change or publication retry is required.

Run the isolated native regression using the already installed browser paths in `OMB_NATIVE_BROWSER_BINARY` and `OMB_NATIVE_CHROME_BINARY`: `node --test smarttechnology/caption-edit.node-test.mjs`. Without those paths, the real-browser case is explicitly skipped; the validation cases still run.

When new publication is enabled, its configured new-product batch precedes historical price corrections; unrelated correction holds do not pause the new queue. An explicit private pricing.reference_authorization can cover fresh per-product supplier-reference records for new offers using the existing record-reference CLI and owner/source proofs. It changes no tiers, market-verified cost evidence, batch rules, delivery promises or duplicate/media gates, and never claims verified profit.
