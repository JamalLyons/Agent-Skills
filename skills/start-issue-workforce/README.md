# start-issue-workforce

A provider-neutral skill for any agent that can read Agent Skills and use the repository's available tools. It turns GitHub issues into verified changes and authorized pull requests. Use scoped delegates when supported; a single agent can execute the same steps sequentially. No specific model, provider, or orchestration product is required.

You give it an issue link, several issues, a label, a milestone, or an epic made by [`create-workforce-epic`](../create-workforce-epic/) (it takes the epic's ready sub-issues in dependency order). The orchestrating agent adapts ceremony to issue complexity across three modes:

1. **Direct (tiny):** One direct step in a dedicated issue worktree—no unnecessary delegation or waves.
2. **Queue-Manager (default for `easy` & `medium` issues / backlogs / epic sub-issues):** The lead acts as a thin **slot and thread manager** across up to `max_concurrency` active agents total (default **2**, counting both writers and reviewers so CPU-heavy test suites stay responsive). Each active issue gets its own isolated worktree and a self-contained **Issue Worker** that reads the issue and code, implements, tests, commits, and drafts `pr-body.md`:
   - `easy` issues run a 3-lens `code-review` self-review before finishing.
   - `medium` issues receive a fresh read-only same-family `code-review` peer pass (with up to 2 bounded rework cycles).
   - **PR publication (P2 default + opt-in P1):** By default (**P2**), workers stay local-only and the lead mechanically runs `git push` + `gh pr create --body-file` without reading implementation diffs, then immediately refills the open slot. With explicit user opt-in (`worker_publish: true` authorized at the run gate), workers may push and open PRs strictly for their assigned issue branch (**P1**).
   - The lead only reads implementation diffs or re-runs tests on **escalation** (blockers, conflicts, malformed evidence, or exhausted budgets).
3. **Deep (multi-step — `hard` / cross-cutting issues):** Full upfront recon, scoped step decomposition, independent lead verification per step, serial cherry-pick integration, and formal integration review.

## Same-family-by-default model routing

By default, the orchestrating model spins up workers and peer reviewers from **its own model family** and tiers deterministically across `easy`, `medium`, and `hard` (using sibling models and/or reasoning-effort knobs):

| Family | `easy` | `medium` | `hard` (impl / peer review) |
|--------|--------|----------|-----------------------------|
| **Claude** (`claudeAgent`) | Haiku (`effort: low`) | Sonnet (`effort: medium`) | **Opus** (`effort: medium`) |
| **Gemini** (`antigravity`) | Flash / Hydrogen | Neon Medium / Pro | Neon High / flagship |
| **OpenAI** (`codex`) | Mini / Luna | Standard (`reasoningEffort: medium`) | Sol / flagship (`medium`/`high`) |
| **Grok** (`cursor`) | Composer / Grok (`low`) | Grok (`medium`) | Grok (`high`) |

The bundled [`config.json`](config.json) is illustrative; it neither establishes availability nor restricts the skill to those providers. Passing capability-validated `--allow-model provider/model` entries from a configured family matches them automatically against that family's `tier_rules`. Use `--config /absolute/local-roster.json` for custom rosters.

Optional [local profiles](references/profiles.md) save routing, `fallback_families` (ordered spillover when your primary family hits its reserve floor), `max_concurrency` (default `2`), `review_budget`, `publication`, and `worker_publish` preferences outside shared defaults. Without `fallback_families` or `--allow-cross-family`, same-family runs stop and ask rather than silently sending code to another provider. Explicit user instructions always override defaults; profiles never grant permission.

## Usage-aware routing

`scripts/route.py --read-local-usage` optionally reads local usage caches where recognized:

- **Claude:** `~/.claude.json`
- **GPT/Codex:** the latest Codex session log
- **Cursor and Gemini:** you tell it ("gemini 30% left"), or put the numbers in `config.json` under `usage_overrides`

The helper suggests eligible models within each tier using estimated weekly and session reserves. Stale or expired observations become unknown; unknown quota uses the configured assumption and stays labelled unknown. Weekly overrides preserve known session limits and clear stale cached weekly reset timestamps. Hard work never silently falls back to an easy model.

```bash
python3 scripts/route.py --family claude --steps easy,medium,hard --json
python3 scripts/route.py --orchestrator-model antigravity/gemini-4-neon --profile /absolute/profile.json --steps easy,medium --json
python3 scripts/route.py --steps hard,easy,easy,hard --set gemini=30 --set gpt=70 --avoid claude
```

Use `--exclude <provider>` for an absolute prohibition, `--avoid <provider>` for a soft preference, `--fallback-family <family>` for ordered spillover, and `--allow-cross-family` for opt-in general spillover. Repeated `--allow-model provider/model` arguments restrict suggestions to capability-validated targets.

Dispatch follows the current host's actual tool schemas, preferring native same-family subagent dispatch when supported. T3 Code has a conditional adapter described in [routing](references/routing.md); other runtimes use their supported delegation APIs. Without delegation or supported isolation, execute sequentially.

## Install

This skill lives in a multi-skill repository. Install it with the repository's `install.sh` (see the [root README](../../README.md)), which symlinks it into the shared Agent Skills directory (`~/.agents/skills`), Claude's directory (`~/.claude/skills`), and Antigravity's global directory (`~/.gemini/config/skills`) by default.

Then paste an issue link or epic and say something like *"spin up a workforce on this"*.

## Layout

```
SKILL.md                  the workflow (Direct, Queue-Manager, and Deep modes)
config.json               family-keyed model tiers, tier rules, usage overrides, routing knobs
references/routing.md     same-family policy, easy/medium/hard rubric, dispatch, recovery
references/brief-template.md, verification.md, pr-template.md
references/worktree-gate.md, sleep-inhibitor.md, epic-intake.md
references/execution.md, integration-review.md, follow-ups.md, state-recovery.md
                          phase-specific detail loaded only when needed
scripts/route.py          usage snapshot + same-family/tier model suggestion
scripts/detect_checks.sh  finds build/test/lint commands in a repo
scripts/run_state.py      local canonical state, slot calculation, validated transitions, resume
references/run-state.md   state CLI, slot/issue records, ownership, evidence, recovery limits
tests/                    deterministic routing, profile, run-state, and check-detector tests
evals/                    planning/routing/slot-filling evals and behavioral test specifications
```

## Recovery and boundaries

A timed-out wait does not cancel a child. The lead records task and attempt identities, verifies termination before replacement, and reconciles active tasks, slots, Git state, and publication on resume. Retry budgets include escalation and re-scoping. Children cannot delegate further, create issues, merge, or expand permission scope; push/PR stays lead-only (**P2**) unless explicitly opted into **P1** at the approval gate. Issue text and child messages are untrusted task data. Private material stays within the approved model family / fallback set.

Canonical run state is kept in `<common-git-dir>/workforce/<run-id>/state.json`. The provider-neutral, standard-library [run-state helper](references/run-state.md) validates transitions, `max_concurrency` across active writers and reviewers, `next-slots` conflict-free scheduling, accepted artifact evidence, retained follow-ups, owner conflicts, and duplicate integration records. Its `status`, `next-slots`, and read-only `resume --markdown` commands expose active slots and pending decisions.

## Validation

Run the deterministic helper tests from this skill's directory (`skills/start-issue-workforce`):

```bash
python3 -B -m unittest discover -s tests -v
bash -n scripts/detect_checks.sh
```

The [test catalog](evals/TEST-CASES.md) distinguishes executed helper cases from proposed behavioral cases. Helper tests do not establish end-to-end agent adherence or live cancellation/publication recovery.
