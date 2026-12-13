# LEAD Company

Aram (manager), Roj (research) and Dara (outreach) use GPT-6 Luna through the existing
Codex login. The live connection shares the existing LEAD Employees PostgreSQL
business database, queue, personalized-copy review and email/Telegram sender.

**One backend owns daily automation.** OpenMausBot provides employee conversations,
delegation and scoped tools into that same backend. It does not run a second
research scheduler or independent sender. Existing history, recipient deduplication,
opt-outs, send intents, uncertain outcomes and manual takeovers remain authoritative.

Roj continuously records **verified businesses across categories**, in Baghdad time, without internal daily research/discovery quotas. The former 100-contactable-business benchmark does not stop directory work. LEAD sales eligibility is evaluated separately.
Dara uses evidence-gated growth from five toward 100 distinct new businesses/day,
with separate email/Telegram message budgets and a 24-hour channel gap. These are
targets and operating caps, not guaranteed outcomes or platform-safe quotas.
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

## Keep the local interface available

The foreground launcher ends when its owning session ends and does not restart
itself. On macOS, run this from a clean committed checkout to install a login
LaunchAgent using that same launcher. It starts at login and restarts after an
unexpected exit, with a 30-second restart throttle. It creates no research or
outreach scheduler; the existing LEAD Employees worker remains the only sender.

```sh
python3 - <<'PYTHON'
import os, plistlib, shutil, subprocess
from pathlib import Path
root = Path.cwd()
assert (root / 'lead-pilot/start.mjs').is_file(), 'Run from the OpenMausBot checkout'
assert not subprocess.check_output(['git', 'status', '--porcelain']), 'Commit changes first'
node = shutil.which('node')
assert node, 'Node 24+ is required'
logs = Path.home() / 'Library/Logs/LEAD OpenMaus'
logs.mkdir(parents=True, exist_ok=True, mode=0o700)
for name in ['stdout.log', 'stderr.log']:
    (logs / name).touch(mode=0o600, exist_ok=True)
agent = Path.home() / 'Library/LaunchAgents/pro.lead.openmaus.plist'
assert not agent.exists(), 'Preserve and inspect the existing service before replacing it'
agent.parent.mkdir(parents=True, exist_ok=True)
definition = {
    'Label': 'pro.lead.openmaus',
    'ProgramArguments': [node, str(root / 'lead-pilot/start.mjs')],
    'WorkingDirectory': str(root),
    'EnvironmentVariables': {key: os.environ[key] for key in
        ['PATH', 'HOME', 'USER', 'LOGNAME', 'SHELL', 'TMPDIR', 'LANG'] if key in os.environ},
    'RunAtLoad': True, 'KeepAlive': True, 'ThrottleInterval': 30,
    'StandardOutPath': str(logs / 'stdout.log'),
    'StandardErrorPath': str(logs / 'stderr.log'),
}
agent.write_bytes(plistlib.dumps(definition))
agent.chmod(0o600)
subprocess.run(['launchctl', 'bootstrap', f'gui/{os.getuid()}', str(agent)], check=True)
PYTHON
```

Inspect with `launchctl print gui/$(id -u)/pro.lead.openmaus`. Stop this interface
only with `launchctl bootout gui/$(id -u)/pro.lead.openmaus`; remove its plist to
remove login startup. Logs are in `~/Library/Logs/LEAD OpenMaus`. Port conflicts
still stop startup without killing another service. A sleeping or powered-off Mac
cannot serve the interface. This service uses the existing private data directory.

## Connect the committed backend

Stop only the idle OpenMausBot app before configuring it. The helper checks the
backend is committed/clean, Luna is enabled and the backend exposes explicit owner goals and effective outreach limits.
It saves a private configuration backup, then configures the three scoped worker connections and a shared read-only knowledge connection.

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

## Shared LEAD sales mission

The live profile importer reads `get_business_brief` from the configured scoped
backend and adds the same versioned product/strategy context to Aram, Roj and Dara.
Medical distributors are the priority; other verified distributors remain eligible.
The team aims for prospect-evidenced demo-interest opportunities accepted by Shko,
not message volume or code activity. Internal owner-reported customer history is
not an approved public testimonial. The review room defaults to Aram; direct
mentions and bounded delegations still reach teammates.

After committing the backend and this importer, run the existing `--apply` command
against the idle LEAD Company app. It preserves employee/room IDs and conversation
history. No model call or business message is triggered by profile application.
The importer fails without the expected shared brief, rather than installing
profiles with missing business context. The disposable fixture can inject its own
explicit brief and never opens the production business database.

## Shared business knowledge

`lead_knowledge` exposes only `get_business_brief` and `get_business_knowledge`.
Aram, Roj and Dara retrieve the same dated product reference, bounded catalogue
results and discovery/demo playbooks. Internal requests may read anonymous usage
counts and initial price references; public requests omit both. Only existing
verified capabilities authorize automated claims. Catalogue marketing, source
module presence and record counts do not establish acceptance, payment or benefit.
Shko confirms quotes until the owner supplies an approved current price book.

The existing `--apply` path adds, probes and enables this connection through
supported MCP/config APIs after checking that work is idle. The probe must expose
exactly the two read-only reference tools. It preserves prior new-employee defaults and adds
only the shared read tools. Future employees inherit this source through native
`newBotDefaults`; no extra employee is created and no scheduler/send tool is
granted. They still need their actual role implementation and explicit authority.

The disposable native fixture verifies reapplication, retained owner defaults and
inheritance by a fixture-only future employee. Never create a live employee for
verification. See the backend `docs/shared-knowledge.md` for read-only refresh and
source/privacy boundaries.
