# Review gates (Peer Review & Integration Review)

Read before dispatching a peer reviewer in Queue-Manager mode (section 3) or integration reviewers in Deep mode (section 4), and whenever dispositioning findings.

## Risk-tiered hybrid review policy

- **`easy` issues (Queue-Manager mode):** Single-agent 3-lens `code-review` executed by the Issue Worker itself before committing and drafting `pr-body.md`. Disclose self-review in the PR evidence; no separate reviewer agent is dispatched unless the worker escalates.
- **`medium` issues (Queue-Manager mode):** One fresh read-only hard-tier reviewer in the **same model family** running `code-review` against the worker's `base..head` diff (counting toward `max_concurrency`). The lead stays out of reading implementation diffs unless a finding is disputed, a rework budget is exhausted, or the reviewer escalates.
- **`hard` / Deep Mode issues:** Request a fresh read-only hard-tier reviewer in the **same model family** by default. Add a second fresh read-only reviewer from another eligible hard-tier provider *only* when cross-family providers are explicitly authorized and within budget. If delegation is unavailable, perform separate direct review passes and disclose the lack of independent reviewers. For a tiny low-risk change, lead review suffices with the reason recorded.

## Reviewer brief and disposition rules

Give reviewers the actual PR base and head SHA (or full `git diff --binary` patch if reviewing unpushed commits from a separate worktree), issue criteria, relevant decisions, observed check evidence, and repository access/paths. For large diffs give a file map and require complete assigned coverage rather than blindly truncating the diff.

Require findings with file/symbol, failure scenario, severity (`blocking` vs `deferred`), and evidence; no edits, commits, pushes, or delegation. Deduplicate by root cause. In Deep Mode or escalations, independently reproduce or inspect each finding; resolve disagreement with code/tests and record dispositions rather than deciding by vote. Fix confirmed blocking defects within the 2-cycle correction budget, repeat affected checks, and re-review material changes. Unresolved acceptance/safety failures block a ready PR; publish partial work only as an authorized draft with limitations. Record every non-blocking/deferred finding into the canonical follow-up ledger.
