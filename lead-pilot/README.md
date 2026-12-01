# LEAD Company

Aram (manager), Roj (research) and Dara (outreach) use GPT-6 Luna through the existing
Codex login. The live connection shares the existing LEAD Employees PostgreSQL
business database, queue, personalized-copy review and email/Telegram sender.

**One backend owns daily automation.** OpenMausBot provides employee conversations,
delegation and scoped tools into that same backend. It does not run a second
research scheduler or independent sender. Existing history, recipient deduplication,
opt-outs, send intents, uncertain outcomes and manual takeovers remain authoritative.

Daily limits remain **100 research evaluations and five new contacts across email
and Telegram combined**, in Baghdad time. These are caps, not guaranteed outcomes.
RamsPharma remains under its existing uncertain-send/takeover hold and must not be
contacted again. Models cannot reset usage or clear these protections.

## Run

Requires Node 24+, dependencies installed and the signed-in Codex CLI with Luna.

```sh
node lead-pilot/start.mjs
```

Open <http://127.0.0.1:18880>. Backend 18879 and webhook 18881 listen locally.
An occupied port stops startup instead of stopping another application. Private
state remains in `~/Library/Application Support/LEAD Company Pilot`; no credentials
or business records are stored in this repository. Stopping this UI does not stop
the separately managed LEAD Employees daily worker.

## Connect the committed backend

Stop only the idle OpenMausBot app before configuring it. The helper checks the
backend is committed/clean, Luna is enabled and shared caps are exactly 100/5.
It saves a private configuration backup, then configures three stdio MCP servers.

```sh
node lead-pilot/connect-live.mjs --backend /absolute/path/to/lead-virtual-employees
node lead-pilot/start.mjs
# From another terminal after startup:
node lead-pilot/connect-live.mjs --apply
```

The live importer reuses the same three employee IDs, departments and review room.
It retains Ask approval, disables browser/computer access, unrelated connected apps,
background helpers, memory upkeep, keep-warm calls and notifications. Do not give
Full access as a substitute for the guarded backend. Native Codex tools still obey
their own sandbox/approval policy; MCP selection is not a filesystem sandbox.

| Employee | Real backend tools |
|---|---|
| Roj | Read businesses, dossiers, conversations and jobs; queue a public company URL through existing deduplication |
| Dara | Read evidence/history; prepare independently reviewed outreach; dispatch at most one eligible prepared message |
| Aram | Audit evidence/history, job outcomes, model usage and management reports; delegate sequential bounded work |

No bridge tool accepts arbitrary recipients or message bodies, exposes keys/raw
Telegram archives, changes caps, creates schedules or overrides a hold. Email and
Telegram reuse existing Keychain credentials. No Gmail, WhatsApp or LinkedIn
connection is implied. The backend continues reply processing and Aram's existing
one daily idle-opportunity audit/improvement cycle.

Public research and reply decisions run through structured, tool-disabled Luna
calls in the backend. Aram's manager/coaching calls also use Luna. Raw Telegram
vacancy screening stays on its pinned local model. Subscription outages defer
model jobs; they do not retry uncertain messages or silently use a paid provider.
The local model configuration remains available for a deliberate switch back.

## Verification and isolated fixtures

```sh
node --test lead-pilot/*.node-test.mjs
node_modules/.bin/oxlint --deny-warnings lead-pilot/*.mjs
node_modules/.bin/tsc -p tsconfig.server.json --noEmit
```

The disposable live-profile test applies and reapplies the configuration using
native team/API paths, with no real database or messaging endpoint. Backend
integration tests use an explicitly separate PostgreSQL test database to verify
shared caps, research deduplication, uncertain-send protection and provider outages.

`setup.mjs --apply` and `team.yaml` are **synthetic pilot tools only**; they refuse a
live `LEAD Company` workspace. `evaluate.mjs` starts a separate disposable app with
reserved `.example` contacts and fixture-only tools. These model tests never mutate
the owner's live app. See [Luna evaluation](luna-evaluation.md) for their results and
limits. The fixture bridge remains disabled in the live workspace.

Live backend release: `1501bab8b855dd6b87f0b6f03dcbd3a2cdf15782`.
Its 726 isolated checks, Ruff and five native no-send Luna cases passed on
2 December 2026. SMTP/IMAP and the existing Telegram account authenticated without
sending a message. This verifies connection and guard behavior; it does not promise
100 qualified businesses, five sends or delivery every day.
