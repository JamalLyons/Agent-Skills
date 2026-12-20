# Validated run state

Use `scripts/run_state.py` when Python 3.10+ is available. It is a local, standard-library ledger helper, independent of agent provider and delegation API. It records lead observations; it does not dispatch, cancel, query Git, prove tests passed, or grant authorization.

## Canonical state and ownership

Resolve the repository's common Git directory, then keep one canonical `<common-git-dir>/workforce/<run-id>/state.json`. The run ID, repository, frozen deduplicated issue references, concurrency/routing configuration, issue records, steps, artifact identities, and follow-ups live there. Store bounded evidence or links, not credentials or full logs. Use a different run ID for an independent run.

Every mutation uses an exclusive local `.lock` file plus atomic replacement of the JSON file. A persistent owner ID prevents accidental use by a different lead; it is not a credential or security boundary. The lock has no automatic expiry, lease, distributed-filesystem guarantee, or stale-process detection; on conflict, the error reports the lock file's recorded PID and timestamp so you can inspect the actual machine/task state before removing only that lock. Never infer that a writer or child is dead because time elapsed. On uncertain ownership, preserve the state and stop conflicting work.

Use a unique lead-session owner ID. Claim an unowned run before edits. For transfer, reconcile the old lead and all tasks, then have the recorded owner release the run before the new lead claims it. Changing a CLI owner string does not supply permission or demonstrate that the old process stopped. A deliberately released run may still contain running children; the new lead must reconcile those observations before another writer starts.

## CLI

Commands require an explicit state path. The examples use `state.json` as shorthand for the canonical path; use the actual absolute path in a real run. JSON events may come from a file or stdin. All operations are local.

```sh
python3 <skill-dir>/scripts/run_state.py init state.json --run-id run-123 --repository owner/repo --issue owner/repo#42 --max-concurrency 2 --family claude --routing-policy same-family-default
python3 <skill-dir>/scripts/run_state.py apply state.json --owner lead-session-123 --event - <<'JSON'
{"type":"claim"}
JSON
python3 <skill-dir>/scripts/run_state.py next-slots state.json
python3 <skill-dir>/scripts/run_state.py status state.json
python3 <skill-dir>/scripts/run_state.py resume state.json --markdown
python3 <skill-dir>/scripts/run_state.py validate state.json
```

`resume` is a read-only status view, not automatic recovery or dispatch. `next-slots` computes `active_agents`, `open_slots` (against `max_concurrency`, default `2`), and conflict-free next `step_candidates` and `issue_candidates` (checking dependencies, normalized checkout ownership, `owned_paths`, and `shared_surfaces`). A Markdown summary is generated from canonical JSON; do not maintain it independently. `apply --expected-revision N` rejects a stale update before changing the file. A rejected event, invalid state, owner conflict, or lock conflict exits 2. Failed writes preserve the old state when replacement has not completed; the helper cleans its own temporary file.

Supported events:

- `configure`: sets optional run-level `max_concurrency` (positive integer counting **all** active agents—writers plus reviewers), `orchestrator_family`, `routing_policy` (`same-family-default` or `cross-family-explicit`), and `worker_publish` (boolean preference/authorization record).
- `context`: `values` is an object for run scope, source snapshots, branch/PR identities, approval references, budgets, baseline evidence, and next safe action. Merge updates into existing context. Record the source and scope of authorization rather than treating this field as authorization itself.
- `upsert-issue`: registers or updates an issue entry in `issue_records` for Queue-Manager slot tracking (`issue`, `values`: `status` in `queued|implementing|reviewing|reworking|pr_ready|blocked|done|cancelled`, `mode` in `direct|queue|deep`, `tier` in `easy|medium|hard`, `branch`, `worktree`, `base`, `head`, `pr_url`, `pr_body_path`, `dependencies`, `stacked_on`, `owned_paths`, `shared_surfaces`, `review_mode`, `review_status`, `worker_publish`, `reason`). Dependencies are DAG-validated across `issue_records`.
- `add-step`: unique `step`, full hexadecimal `base` commit ID, canonical absolute `checkout`, optional `dependencies` naming existing step IDs, and optional `issue`, `role` (`worker|reviewer|lead`, default `worker`), `mode`, `tier`, `owned_paths`, `shared_surfaces`, and `max_attempts`. Dependency cycles and unknown IDs are rejected. Active writers (`role != 'reviewer'`) cannot share the same normalized checkout path; read-only reviewers do not contend on writer checkouts, though they still count toward `max_concurrency`. Active steps cannot share a runtime task ID.
- `transition`: `step` and `to`. Starting a pending/rework step requires a new `attempt_id` (bounded by `max_attempts` if set); include the actual `task_id` for a delegated attempt, or omit it (and optionally set `direct: true`) for direct lead work. Optional attempt telemetry fields: `family`, `provider`, `model`, `tier`, `options`, `started_at`, `deadline_at`. A waiting step resumes the same attempt. Dependencies must be accepted or integrated, and the lead must separately establish that their code is in the chosen base/checkout.
- `followup`: stable `id` and `values`, merged without dropping prior fields. New items default to `awaiting-answer` and require `problem`, discovery `evidence`, and `pending_question`. Also retain location/symbol, discovery source, base presence/evidence or unknown, deferral reason, tracker classification/evidence, recommendation, source PR, decision, and outcome as they become known. These extra facts can be fields in `values`.
- `release`: clears the recorded owner; it does not cancel anything.

States: pending → running ↔ waiting → verifying → accepted → integrated. `rework`, `blocked`, and `cancelled` are explicit dispositions; the helper rejects invalid jumps. Rework requires a fresh attempt ID, blocked work clears prior acceptance metadata and can return to pending after reconciliation, and integrated/cancelled states are terminal. Reasons are required for rework/block/cancel.

When a delegated running/waiting attempt leaves those states, supply `terminal_status` (`completed`, `failed`, `cancelled`, or `interrupted`) and `terminal_evidence` from an actual host observation. A child claiming completion, a wait timeout, or merely requesting cancellation is not such evidence. The helper checks that an observation is recorded, not whether it is true; the lead must inspect the host. Do not record a timeout or pending question as terminal. Direct lead attempts have no child task to terminate.

Acceptance requires `head` and a non-empty `evidence` list from verification on that artifact. Include commands/observations, result, relevant environment, acceptance IDs, and limitations. Integration requires the exact accepted `source_head` and the resulting integrated `head` (which can differ after cherry-pick). Reintegrating the same source, reusing an integration head, or replaying an integrated step is rejected. Git ancestry, current HEAD, worktree contents, and remote publication must still be independently checked.

Example acceptance event, after a genuine observed check:

```json
{
  "type": "transition",
  "step": "S1",
  "to": "accepted",
  "head": "bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb",
  "evidence": ["C1: fixture comparison at this head passed; command, cwd and exit recorded in checks/S1.txt; native UI not exercised"]
}
```

Follow-up outcomes are `awaiting-answer`, `fixed`, `tracked`, `added`, `opened`, or `dropped`. `tracked` requires actual tracking evidence. `added`/`opened` require both a recorded authorization reference and a verified tracker destination; `dropped` requires the user's decision. A proposed destination or unanswered question is not permission or coverage. Status retains unanswered follow-ups across process restarts. Recheck coverage and raise retained pending decisions on resume.

## Environments without Python

Keep the same canonical facts, explicit ownership, slot limits, artifact checks, transitions, and retained follow-ups using the host's available local storage mechanism. Disclose that executable validation is unavailable. Do not invent a tool, claim that an unrun validator passed, or introduce a provider requirement. Preserve the existing run ledger if migrating; reconcile its actual tasks, Git state and evidence before creating canonical JSON, and keep older artifacts as referenced evidence rather than conflicting writable state.
