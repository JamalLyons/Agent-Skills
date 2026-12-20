# Execution: slot management, dispatch, integration, and commits

Read before the first dispatch of section 3 and whenever a result, escalation, conflict, rework, or commit is handled. Attempt budgets stay in SKILL.md section 2; recovery is in [routing](routing.md).

## Concurrency & slot accounting

Count **every active agent** (Issue Workers, Deep Step writers, and Peer Reviewers) toward `max_concurrency`. Default `max_concurrency` is **2** (configurable up to the lower of the user limit, runtime capacity, and 4) so CPU- or memory-heavy test suites are not saturated by overlapping writers and reviewers.

## Queue-Manager Mode (default for `easy` & `medium` issues)

Act as a lightweight slot and thread manager across the frozen issue queue:

1. **Slot selection:** Call `run_state.py next-slots` (or check active slots manually if Python is unavailable). Dispatch only when `open_slots > 0`, selecting queued issues whose dependencies are satisfied (`done`, or `pr_ready` when stacking is approved) and whose `owned_paths` and `shared_surfaces` (lockfiles, migrations, registries, shared test ports) do not overlap with any currently active issue.
2. **Isolated issue worktree:** Every active issue gets its own dedicated worktree and issue branch based on its pinned base SHA (or verified predecessor head when stacking). Use the host's supported isolated checkout mechanism (T3 `delegate_task` with `isolation: "worktree"`, `mode: "async"` when on T3); never put shell checkout/worktree creation inside the child prompt when the host manages isolation.
3. **Dispatch & record:** Write an **Issue-Worker Brief** from [brief template](brief-template.md). Record the task/agent ID, attempt ID, role (`worker`), issue ref, family/provider/model/options, checkout, base SHA, start/deadline, and status immediately. Follow the host's `next` instruction; no polling loops, sleeping, or replacement while a task remains live.
4. **Tiered review gate on worker completion:**
   - Reconcile terminal task status first, verify the worker returned a complete structured completion packet (branch, base/head SHA, non-empty observed check evidence, `pr-body.md` path, review summary, deferred items), and record any `deferred_items` into the canonical follow-up ledger.
   - **`easy` issues (self `code-review`):** The worker ran the single-agent 3-lens `code-review` pass itself before committing and drafting `pr-body.md`. If the completion packet is clean and complete, **do not read the implementation diff or re-run tests**—proceed directly to publication (step 5) and refill the open slot.
   - **`medium` issues (fresh same-family peer `code-review`):** When the worker returns green and a slot is available (counting toward `max_concurrency`), dispatch a fresh read-only same-family Peer Reviewer running `code-review` against the worker's local `base..head` diff (role `reviewer`).
     - If the peer review returns clean (no blocking findings): proceed directly to publication (step 5) and refill the slot.
     - If the peer review returns actionable findings: dispatch bounded rework (up to 2 review/rework cycles) with the concrete file/symbol findings, then re-verify with a fresh peer review.
     - Record every non-blocking/deferred peer finding in the follow-up ledger.
5. **Publication (P2 default vs. opt-in P1):**
   - **P2 (default — mechanical lead publish):** Without reading implementation diffs, confirm branch/head/base, verify the closing keyword (`Closes #n` vs `Part of #n`) matches the worker's observed check/review evidence, run `git push -u <remote> <branch>` (no force), and run `gh pr create --body-file <pr-body-path>` (then link the PR via host tool if available). Update the issue record to `pr_ready` and immediately refill the slot.
   - **P1 (explicit opt-in — `worker_publish`):** Only when explicitly authorized at the run approval gate, the worker pushes its own assigned issue branch and opens the PR. Verify the reported PR URL, head SHA, base branch, and closing keyword match approved scope, link the PR if needed, update state to `pr_ready`, and refill the slot.
6. **Escalation-only lead inspection:** The lead inspects code, diffs, or tests in Queue-Manager mode **only** when a worker/reviewer returns `blocked`, hits a merge/path conflict, produces malformed or missing check evidence, surfaces a scope/permission question, or exhausts its retry/rework budget. On escalation, either resolve cleanly (bounded rework or promote to Deep Mode) or mark the issue `blocked` and keep refilling independent slots.

## Deep Mode (scoped steps & waves within a `hard` issue)

Sequential: exactly one writer in a shared checkout. Child leaves intended changes uncommitted; the lead verifies and commits. Parallel: only dependency-independent steps with disjoint write ownership, plus independent build/service resources, bounded by `max_concurrency` (default 2, max 4).

Parallel children use the host's supported isolated checkout mechanism based on the verified parent commit, with no required unpublished/uncommitted prerequisite omitted. Verify the reported checkout/base before integration. Only these children may create a step commit on their own branch; no push/PR/other branches. Without supported isolation, execute sequentially.

Record the task/agent ID, generation/attempt, role, actual family/provider/model/settings, checkout, base SHA, start/deadline, and status as soon as dispatch returns. Follow the host's `next` instruction; no polling loops, sleeping, or replacement while a task remains live. A question, wait timeout, refusal, tool error, and terminal failure are different states. Use [routing recovery](routing.md) before any retry.

As each Deep Mode result arrives, inspect the exact changes and independently run relevant checks per [verification](verification.md). For worktree commits compare the recorded base to the returned SHA, including committed content; a clean `git diff` proves nothing about that commit. Integrate verified child commits serially. On conflict, preserve other work; resolve trivial conflicts and reverify, or abort only this cherry-pick and re-scope within the budget. Never replay an already integrated result.

For real defects, make small corrections directly or issue bounded rework. New T3 review/re-check delegates are new `delegate_task` calls carrying the original brief and concrete findings, not messages into the old thread. Use native continuation only if supported by the actual runtime. Verify again after changes. Refusal/permission issues need scope correction or human resolution, not provider failover. Exhausted budgets mark a step blocked; continue only independent work whose checkout is clean of rejected partial changes.

Stage only intended paths and inspect the index diff before committing; pre-existing staged changes must never be swept in. Follow repo commit conventions and genuine DCO/human trailers. Do not add AI attribution or change author/committer identity. Record accepted SHA and evidence. Keep out-of-scope or rejected artifacts for diagnosis without committing them; remove only files known to belong to this attempt.
