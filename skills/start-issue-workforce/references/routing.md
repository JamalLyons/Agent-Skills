# Routing and recovery

`config.json` is an illustrative family-keyed roster and advisory estimate configuration, not a required provider set. Use any model/provider supported and authorized by the current host, or perform scoped steps directly when delegation is unavailable. Optional [local profiles](profiles.md) keep personal routing, concurrency, and fallback preferences separate from shared defaults. Explicit user choices take precedence over the roster. A prohibition excludes a provider; "spare" makes it last resort. Routing cannot authorize cross-provider disclosure.

## Same-family-by-default policy

By default, the orchestrator dispatches workers and peer reviewers from **its own model family** (a Claude orchestrator dispatches Haiku/Sonnet/Opus). Same-family routing preserves prompt/tool coherence, enables native subagent fast-paths, and avoids implicit cross-provider code disclosure.

- **Bundled roster: Claude first, Grok for small easy steps.** Claude covers every tier. Grok is listed only under `easy`, so the router blocks a `medium` or `hard` step rather than give it to Grok. Give Grok a step only when it is `easy` **and** low risk (docs, fixtures, mechanical edits with a clear check), never reviews, security, concurrency, migrations or public interfaces. Run Grok at `reasoning_effort: high` even for easy steps; the tier limits what it gets, not how hard it thinks. Lower it only when the user asks. A Claude orchestrator uses it only when the user asks or authorizes it as a fallback.
- **Intra-family tiering (`easy` / `medium` / `hard`):**
  - `easy`: well-specified local pattern-following work, docs, fixtures, mechanical edits, simple bug fixes. Route to the family's fast/light sibling or low reasoning-effort knob.
  - `medium`: standard PR-sized feature/fix issues (typical Queue-Manager worker), multi-file local changes with tests. Route to the family's balanced mid-tier sibling or medium reasoning-effort knob.
  - `hard`: foundation interfaces, security, concurrency, native APIs, migrations, uncertain debugging, Deep Mode steps, and peer/integration reviewers. Route to the family's flagship sibling or high/medium flagship effort knob. If unsure between `medium` and `hard`, choose `hard`.
- **Single-model or narrow families:** When host capabilities expose only one model in the active family (a custom roster with a single model), tier deterministically by varying the reasoning-effort / thought-level knob (`low` → `medium` → `high`) rather than switching families.
- **Cross-family spillover & overrides:**
  - **Explicit user override:** If the user names another provider or model (e.g., `--allow-model provider/model` or "use Opus for review"), honor it directly.
  - **Ordered fallback families (`fallback_families`):** A [local profile](profiles.md) or `--fallback-family` CLI flag may declare an ordered list of authorized fallback families (e.g., `["grok"]`). The router spills over to them strictly in declared order *only* when the orchestrator's own family is unavailable or drops below its weekly/session reserve floor.
  - **Opt-in general spillover (`--allow-cross-family`):** Explicitly permits last-resort spillover to any non-excluded authorized family when the active family hits its reserve floor.
  - **Strict stop when no fallback is declared:** If the active family hits its reserve floor and neither `fallback_families` nor `--allow-cross-family` is set, `route.py` returns `model: None` and the lead stops and asks the user rather than silently sending repository code to another provider.

## Running `scripts/route.py`

Pass your orchestrator identity (`--family <family>` or `--orchestrator-model <provider/model>`) and capability-validated `--allow-model provider/model` entries on every invocation:

```sh
python3 <skill-dir>/scripts/route.py --family claude --steps easy,medium,hard --json
python3 <skill-dir>/scripts/route.py --orchestrator-model claudeAgent/claude-opus-5-6 --fallback-family grok --steps easy,medium,hard --profile /absolute/profile.json --json
python3 <skill-dir>/scripts/route.py --family claude --steps easy --allow-model cursor/grok-4.7 --json
python3 <skill-dir>/scripts/route.py --steps hard,easy --set claude=45 --set grok=70 --avoid claude --json
```

When `--allow-model provider/model` names a real capability-validated model from a known configured family that is not statically listed in `config.json`, `route.py` matches it against that family's `tier_rules` rather than failing on placeholder roster names. Unknown providers still fail cleanly.

Supply per-invocation percentages with `--set claude=45 --set grok=70`; these mean weekly percent LEFT and are not saved. Use `--config /absolute/roster.json` for a different roster or `--profile /absolute/profile.json` for saved preferences. `--read-local-usage` explicitly opts in to recognized local cache reads; without it usage is unknown unless supplied. A weekly override changes only the weekly observation, retaining known session limits and clearing stale cached weekly reset timestamps. `--avoid <provider>` is soft; `--exclude <provider>` is absolute. Apply explicit model/settings overrides in the plan and dispatch; do not permit fallback to violate them.

Reads of local usage are opt-in operational data for this workflow. Do not print or send the source files to children. Sources are caches, not live APIs. Old/expired/malformed observations become unknown, never a fabricated fresh 100%. Unknown usage uses the configured assumption and remains labelled unknown; when one window is known (e.g. a `--set` weekly override) and the other is unknown, ranking uses the known window while still enforcing both floor checks. Step costs are estimates; each invocation refreshes observations but does not measure consumption attributable to this run. Account for active work and explicit reserves in the ledger, not just independently repeated script outputs. Do not downgrade `hard` work to an `easy` model when the hard roster is exhausted; mark it blocked.

## Dispatch

Validate roster IDs and option values against capabilities. A short capability list is not exhaustive; search omitted models. Dispatch syntax depends on the host: do not assume another agent's tool names, model IDs, option fields, or checkout semantics exist. **Prefer native same-family subagent dispatch** when the host supports the chosen model/options and required checkout isolation. Without delegation, execute the planned work directly and sequentially, preserving verification and recording the reduced independence of review. Without isolation, do not parallelize writers.

### Conditional T3 adapter

Only when running in T3 Code, follow its host-specific orchestration instructions: inspect `orchestrator_capabilities` once before the first `delegate_task`, validate exact provider/model/options (search omitted models), and prefer native dispatch when the child uses your own provider/model without extra settings or a separate worktree. Otherwise `delegate_task` takes `target.providerInstanceId`, `target.model`, `target.options`, a complete `task`, and the appropriate role.

- Queue-Manager Issue Worker / Parallel Deep Step: `isolation: "worktree"`, `mode: "async"`, separate owned files/surfaces; no checkout commands in the prompt. Verify parent/base identity.
- Peer Reviewer (read-only): fresh `delegate_task` (or native read-only subagent when same-provider/no extra settings) given the exact `base..head` diff or commit; never reuse the implementer thread for independent review.
- Sequential Deep Step: `isolation: "shared"`, `mode: "wait"` if the current turn needs the result, with a finite wait deadline. A wait timeout leaves the child running.
- Do not override runtime permission mode unless the user explicitly requests it and the host permits it. A narrow mode does not ensure read-only behavior; provide scope instructions and inspect resulting Git state.
- Follow `next` and end the turn when told. Do not poll, sleep, or launch a replacement. If a question/approval blocks a child, answer only facts and permissions already authorized; otherwise surface the pending request. Never self-approve a child action outside scope.

### Other hosts

Use their actual available tools, models and options; no provider or model family is required by this workflow. If an explicitly requested provider/model/setting is unavailable, report the limitation instead of silently substituting. A single-agent host can still use the workflow through direct sequential work and clearly disclosed self-review.

## Recovery and retry classification

1. **Wait timeout, interruption, lost result, uncertain tool response:** task may still be running. Retain its ID and follow host continuation. To abandon, use the host's supported cancellation mechanism (`task_cancel` in T3) and establish terminal status before reuse. If cancellation cannot be confirmed, quarantine that checkout; do not create another writer or integrate late output.
2. **Known terminal provider/rate-limit error before usable work:** record partial files and the failure. Retry within the active family or declared `fallback_families` (within the item's attempt budget) only if user model/provider constraints allow; otherwise stop and ask. Re-check capabilities after an availability error.
3. **Invalid request/options:** correct the request using the real schema; do not classify this as depleted quota or fan out retries.
4. **Verification failure, review findings, or low-confidence result:** issue bounded rework with concrete file/symbol findings (or escalate to the next intra-family tier, `easy -> medium` or `medium -> hard`, within the attempt budget). Keep accepted work, identify partial changes, and do not inherit an unknown dirty state into the next attempt.
5. **Refusal, privacy restriction, denied permission:** stop that action. Do not evade by provider switching. Continue independent authorized work if possible.

Default attempt budget is defined once in SKILL.md, including escalation and re-scoping; no nested retry budgets. Every dispatch (including a failed launch) counts toward its original item's budget. Small lead fixes in Deep Mode do not justify another delegate. A new T3 review/re-check is a fresh delegate with original scope and current findings; do not use thread messaging for it. Native continuation is permitted only through the host's supported API after the earlier writer has stopped.

Track each active attempt and estimated allocation centrally. Shared provider quota (e.g. Composer and Grok on Cursor, or Haiku/Sonnet/Opus on Claude) is counted once per provider; estimated allocation reservations are not observed usage. Concurrency is capped by `max_concurrency` (default **2 total active agents**, counting writers and reviewers together), host capacity, file/surface ownership, and external build/test resources.
