# LEAD Company pilot

Isolated OpenMausBot setup for Aram (manager), Roj (research) and Dara (outreach).
Uses the upstream team importer, departments, room, models and MCP support without
changing the core application. This is a test workspace, not a replacement for the
running LEAD Employees system.

## Start

Requires Node 24+ and the installed, signed-in Codex CLI with GPT-6 Luna access.
From this checkout:

```sh
OMB_SKIP_HOOKS=1 ELECTRON_SKIP_BINARY_DOWNLOAD=1 npx --yes pnpm@10.33.0 install --frozen-lockfile --filter openmausbot...
node --test lead-pilot/pilot.node-test.mjs
node lead-pilot/start.mjs
```

Open <http://127.0.0.1:18880>. The server uses 18879, its webhook receiver 18881.
All listen locally. An occupied port stops startup rather than stopping its owner.
The private state folder is `~/Library/Application Support/LEAD Company Pilot`.
The setup keeps an existing configuration instead of overwriting it. To apply the
team from another terminal:

```sh
node lead-pilot/setup.mjs --apply
node server/openmausbot.ts team apply lead-pilot/team.yaml --check --url http://127.0.0.1:18879
node server/openmausbot.ts status --url http://127.0.0.1:18879
```

Aram, Roj and Dara default to GPT-6 Luna at low effort through the existing Codex
login. A chat-only model override does not change an employee's default; team apply
sets the default for future jobs too. The Ollama connection on port 11439 remains
available for a deliberate switch back, but these profiles do not load local models.
Before switching back, restore engine-compatible tool selection and memory guards;
one thread per bot is not a global memory scheduler. This pilot does not inherit
Hermes' production queue or memory safeguards.

## Pilot boundaries

`lead_pilot` is a stdio MCP server with five tools: list synthetic businesses, read
one business, read fixture metrics, save a draft locally and read it back for review. Its reserved `.example`
contacts cannot be used as real prospects. There are no network clients, real
contacts, SMTP/Telegram credentials, sending functions or live database connections
in this bridge. Draft updates replace the same fixture's draft atomically.
The model sees evidence without the expected classification. The cases include a
distributor, a news report and an employer whose only contact is a recruitment inbox.
Roj can read; Dara can read business evidence and save; Aram can audit the saved text
and coordinate, with no MCP draft-write permission.

All profiles start at Ask approval, browser and computer access off. The role tool
allowlists exclude scheduling, account connection and real outreach. Codex's native
tools still follow its own approval/sandbox rules; an MCP allowlist is not a file
system security boundary. Do not give Full access as a substitute for a guarded bridge.
The apply step also disconnects Composio for these profiles and disables background
helpers, memory upkeep, keep-warm calls and notifications. It checks the pilot's
server name before changing a profile.

There is no login service, cloud subscription, Composio connection, launch agent or
automatic routine installed. Keep the pilot manual until its model and integration
checks pass. The existing employees continue independently with their existing caps
of 100 research evaluations and five combined new contacts daily. RamsPharma remains
protected in that system; this pilot cannot read or change its sending history.

## Next acceptance gate

Before replacing any current worker, prove sequential delegation with actual model
outputs, role-specific tool use and single-language draft quality. Then connect a
scoped bridge to the existing backend with its durable caps, send intents, uncertain
outcome holds and opt-outs. That production integration is a separate release; this
fixture bridge does not establish production readiness or social-account access.

## Bounded model evaluations

```sh
node lead-pilot/evaluate.mjs
node lead-pilot/evaluate.mjs delegation-audit
node lead-pilot/evaluate.mjs coaching
```

Each invocation starts a separate disposable workspace on free loopback ports, using
synthetic evidence and the existing Codex login. It does not send work into the
user's open pilot or the production employees. Every scenario has a four-minute
limit. Only exact calls to the five fixture tools are allowed once by the evaluator;
any other approval/question stops the test. The normal profiles remain on Ask.
The evaluator stops only its own processes and keeps transcripts, native receipts,
per-employee token usage and reports under the private pilot's `evaluations/` folder.
Successful execution is not automatic copy/language approval: inspect the output.
See [Luna evaluation](luna-evaluation.md) for the observed results and limitations.

## Verified on 1 December 2026

- Upstream baseline: `9d085ed63d3af3e51db55dd83bd40d507c726b2b`, OpenMausBot 0.1.191.
- Two pilot tests pass, including MCP discovery, fixture lookup, draft persistence,
  refusal of sending, invalid business IDs and ineligible news publishers.
- 293 upstream configuration/team-import tests pass. App, server and phone-protocol
  type checks pass. Vite production build passes with existing dependency/CSS/chunk warnings.
- Native team apply creates the three profiles and room; repeating with `--check`
  reports no changes. Server doctor reports nine checks with no problems.
- Aram's GPT-6.1 Sol smoke job used both pilot read tools and correctly classified
  the wholesale/news fixtures, reporting zero contacts and no live connection.
  Its two read-only tool calls were allowed once; the default Ask policy was kept.
- Roj and Dara's installed models were discovered as available. Their actual local
  tool/reply quality and sequential delegation have not yet been tested in this
  platform. No scheduled work, external contacts or production integration ran.
