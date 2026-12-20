# Agent skills

A shared collection of [Agent Skills](https://agentskills.io) for Claude Code, Codex, Cursor, Gemini CLI, and Antigravity. Keep the skills here, edit them once, and use them across agents.

The instructions are provider-neutral and can be used by any agent that supports the Agent Skills format. Use the tools and models available in the current host; optional UI metadata under `agents/` and conditional host examples are not runtime requirements. Delegation is optional where the host lacks it. Repository and user instructions take precedence over a saved profile or sample model roster.

## Install

```bash
git clone https://github.com/JamalLyons/Agent-Skills
cd Agent-Skills
./install.sh
```

The installer links each skill into `~/.claude/skills`, `~/.agents/skills`, and `~/.gemini/config/skills` (Antigravity's global skills directory). Start a new agent session to load them.

Keep the clone in place: installed skills point to it. After pulling new skills or moving the clone, run `./install.sh` again. Existing directories are preserved.

Preview changes with `./install.sh --dry-run`. Same-name links owned by another collection are preserved and reported; use `--replace-links` only when you deliberately want to replace those links. Real files and directories are always preserved.

To install somewhere else, use `./install.sh --target /path/to/skills` (repeatable).

## Skills

### Start here

- [ship](skills/ship/SKILL.md) — Work out where a feature is in the pipeline and route to the right skill.
- [repo-onboard](skills/repo-onboard/SKILL.md) — Create or refresh AGENTS.md/CLAUDE.md with verified commands and a repo map.

### Plan and explore

- [grill-me](skills/grill-me/SKILL.md) — Challenge a plan and resolve assumptions.
- [research](skills/research/SKILL.md) — Investigate primary sources and save cited findings.
- [prompt-craft](skills/prompt-craft/SKILL.md) — Turn a rough review, audit, research, or implementation ask into a prompt for another model.
- [to-spec](skills/to-spec/SKILL.md) — Turn a conversation into an implementation spec.
- [domain-modeling](skills/domain-modeling/SKILL.md) — Define domain terms and record architectural decisions.
- [codebase-design](skills/codebase-design/SKILL.md) — Design modules with small interfaces and useful behavior.
- [improve-codebase-architecture](skills/improve-codebase-architecture/SKILL.md) — Find and explain worthwhile architectural changes.

### Build and deliver

- [tdd](skills/tdd/SKILL.md) — Build behavior through failing tests and small implementation steps.
- [frontend-design](skills/frontend-design/SKILL.md) — Create distinctive, intentional visual design for web interfaces.
- [code-review](skills/code-review/SKILL.md) — Review correctness, regressions, project standards, and spec fidelity.
- [docs-drift](skills/docs-drift/SKILL.md) — Sweep repository docs against code, tests, CI, and issue state, and fix stale claims in place.
- [bug-investigation](skills/bug-investigation/SKILL.md) — Reproduce a failure, test competing explanations, and verify a bounded fix.
- [perf-investigation](skills/perf-investigation/SKILL.md) — Measure, profile, and fix performance problems against a baseline.
- [dependency-upgrade](skills/dependency-upgrade/SKILL.md) — Upgrade dependencies or runtimes using cited changelogs and a test baseline.
- [release](skills/release/SKILL.md) — Prepare a versioned release and changelog; publishing needs explicit approval.
- [pr-follow-through](skills/pr-follow-through/SKILL.md) — Address review and CI blockers on an existing pull or merge request.
- [wizard](skills/wizard/SKILL.md) — Generate an interactive script for manual setup steps.
- [handoff](skills/handoff/SKILL.md) — Prepare a fresh agent to continue the work.
- [create-workforce-epic](skills/create-workforce-epic/SKILL.md) — Break a GitHub epic into scoped, dependent issues.
- [plan-next-epic-tasks](skills/plan-next-epic-tasks/SKILL.md) — Pick the next tasks of an epic in implementation order.
- [start-issue-workforce](skills/start-issue-workforce/SKILL.md) — Take GitHub issues through implementation, verification, and pull requests.
- [caffeine-time](skills/caffeine-time/SKILL.md) — Keep the computer awake for a coding session.

### Improve the skills

- [skill-eval](skills/skill-eval/SKILL.md) — Measure whether a skill beats a no-skill baseline on its eval cases.
- [skill-retro](skills/skill-retro/SKILL.md) — Turn a real session's failure into a minimal skill fix and a new eval case.

## Use

Ask your agent to use a skill by name, or select it through the agent's skill menu. For example:

> Use grill-me to stress-test this plan.
>
> Use code-review to review this branch against main.

Each folder in `skills/` contains its instructions in `SKILL.md`, plus any supporting files. Available tools and permissions depend on the agent running it.

## Validation

Install the development dependencies in a virtual environment, then run the shared check command:

```bash
python3 -m pip install -r requirements-dev.txt
python3 -B scripts/check.py
```

The checks cover package metadata, installer/helper behavior, shell scripts, and portable evaluation fixtures. Agent output quality is evaluated separately through a user-supplied adapter for any supported host; see [evaluation guidance](docs/evaluation.md). A successful command is not a semantic evaluation pass.

## Credits

Ten skills are adapted from [Matt Pocock's skills](https://github.com/mattpocock/skills). Source revisions, changes, and MIT license details are in [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).
