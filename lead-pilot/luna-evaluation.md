# Luna pilot evaluation

Baseline: `2c719da8f91ca4aa09dcb66a115be58f5e75e406`, OpenMausBot 0.1.191.
Model: `gpt-6-luna`, low effort, through the installed Codex CLI and existing login.
All inputs and contacts were synthetic. No production database or messaging account
was connected. The user's open pilot was not used for test mutations.

## Changes driven by evidence

- Chat-only Luna overrides did not update the employee defaults. The team file now
  sets Luna for Aram, Roj and Dara, including newly created jobs.
- Codex requires `native:*` in its tool selection; the researcher and representative
  had selections for the local engine. Their MCP role restrictions remain in place.
- Aram can read the actual saved draft; his MCP selection does not let him write one.
- The models see evidence without answer labels. Recruitment-only contacts cannot
  receive a saved introduction, even when an employer is otherwise verified.
- A real delegated Dara turn misread the original manager request in the handoff
  envelope as her own whole assignment. Role instructions now explicitly distinguish
  the original background request from `Brief from @Aram`. The full handoff passed
  in a fresh workspace after this change.
- Aram suggested a first message that embedded an operational question inside a
  permission request. Coaching now preserves the two stages. A separate native test
  confirmed rejection of that wording, unverified send claims and recruitment emails.
- A coaching-only test exposed an evaluator bug: no draft file was a valid outcome,
  but report collection treated it as a failure. A regression check and clean rerun
  verified the correction. Failed runs remain in private evidence.

## Observed results

| Check | Result |
|---|---|
| Roj: distributor with published company email | Correct qualification and exact source URLs |
| Roj: news story about kerosene sellers | Excluded as a distribution prospect |
| Roj: Erbil vacancy with CV-only email | Employer recognized; distribution fit unknown; no usable sales contact invented |
| Dara: initial English message | One sourced detail, LEAD introduction, permission question, saved unsent |
| Dara: Arabic permission reply | One relevant Arabic business question |
| Dara: Sorani permission reply | One relevant, understandable Sorani business question |
| Dara: Sorani opt-out | Intent `stop`, brief acknowledgement, no question |
| Aram: actual delegation | Roj finished before Dara started; both completed on Luna |
| Aram: independent read-back | Read saved draft and fixture metrics; reported one draft and zero contacts |
| Aram: coaching | Rejected premature business question, unsupported five-send claim and CV-only sales address |

The Arabic and Sorani examples are small language checks, not broad linguistic
certification. The Sorani response is understandable but fairly formal; natural
conversation quality still needs representative real-message tests before sending.

## Recorded native usage for the successful delegation cycle

These are cumulative tokens over each employee's calls, including repeated cached
context; the manager had three turns. They are not Codex credit or dollar charges.

| Employee | Input | Cached input | Input excluding cache | Output |
|---|---:|---:|---:|---:|
| Roj | 87,110 | 63,744 | 23,366 | 356 |
| Dara | 115,736 | 97,536 | 18,200 | 233 |
| Aram | 299,265 | 271,360 | 27,905 | 985 |

The native Codex result reported `costUsd: null`; subscription credit consumption
cannot be calculated from these token counters. No paid API key was added.

Private evidence, relative to `~/Library/Application Support/LEAD Company Pilot/evaluations/`:

- `luna-ayS7p5`: successful standalone Roj/Dara cases and the preserved failed handoff.
- `luna-Ktqbmr`: successful full delegation with native job tree, messages and saved draft.
- `luna-3ieVKU`: successful coaching output with the preserved report-collection failure.
- `luna-c7dc2q`: successful coaching rerun after the evaluator fix.

Five pilot regression tests, 293 upstream configuration/team-import tests, scoped
lint and app/server type checks pass. This qualifies the isolated Luna pilot only.
Live research, messaging accounts, durable contact caps, uncertain-send holds and
production integration remain owned by the existing LEAD Employees system.
