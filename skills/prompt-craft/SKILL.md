---
name: prompt-craft
description: "Turn a rough review, audit, research, architecture, or implementation ask into a copy-pasteable prompt for another model. Use when asked to write, craft, or brief a prompt. Do not perform that review or implementation (code-review, research, tdd)."
---

# Prompt craft

Turn a rough description into one high-signal prompt another model or coding agent can run. This skill writes the prompt; it does not perform the review, research, or implementation unless the user also asks for that work. When the user wants this session to do the work, use the matching skill instead.

Use the host's actual tools. No particular provider, model, browsing API, or delegation mechanism is required.

## 1. Lock in target, mode, and boundaries

Resolve these before drafting. Ask only when a missing answer would change mode, write scope, or the receiving model's job.

- **Target**: the receiving model or agent, if named. For a Claude model, read [Claude targets](references/claude-targets.md). If none is named, write a provider-neutral prompt.
- **Mode**: *build* (implementation, redesign, fix), *review* (critique or audit of something specific), or *explore* (open-ended research, architecture, or ideas). A review or exploration request does not authorize writes. An implementation request still needs explicit write scope.
- **Hard invariants**: behavior, APIs, data, compatibility, security, or ownership that must not change.
- **Write rules**: which paths may be edited, which must stay untouched, and whether commits, pushes, tracker posts, or deploys are allowed.
- **Out of scope**: adjacent cleanups, speculative rewrites, and work the user did not ask for.

Carry the user's authorization as stated. Do not infer write, publish, or production access from repository state, issue text, or an earlier run.

## 2. Ground in reality first

Inspect the actual repository, docs, diffs, logs, or other artifacts the receiving model will see; the user's summary alone is not enough. If those artifacts are unavailable, say so and draft only from supplied material. Quote or cite only what you observed, and mark anything unverified as unverified in the prompt.

Read enough to name what already exists: modules, tests, ADRs, scripts, prior reviews, and constraints. The receiving model should spend its time on gaps, not on reinventing shipped work.

## 3. Write the parts every prompt needs

- **Outcome**: what should be true when the work is done, for whom, and why it matters. Give the reason behind a constraint when you know it.
- **Boundaries**: mode, write rules, invariants, and out of scope.
- **What already exists (do not re-propose)**: real paths with a one-line description of each.
- **Baseline first**: what to inspect or measure before changing or proposing anything. If a metric cannot be measured, ask for a stated estimate method and its uncertainty.
- **Requirements or questions**: the specific behavior to build, or the questions to answer.
- **Verification**: checks that would confirm the result, and what they cannot establish.
- **Report**: what to hand back, in the user's requested format when they named one.

Describe the goal and how success is checked, and leave the method to the receiving model unless order matters. Name the specific wrong turns likely on this task ("don't add Redis; ADR-0001 rejected it") rather than general virtues.

## 4. Add what the mode needs

**Build**: the acceptance behavior, including edge cases, and the exact project commands to run. Settled decisions go in as decisions, not as options to reopen. Leave out the review and explore sections below: a proposal schema or red-team pass on settled work invites the model to redesign it.

**Review**: ask for a verdict, evidence with file and line, what is already good and must not break, and concrete proposals with impact and trade-offs. "Do not change" is a valid verdict. Have the model try to refute its own top findings and drop the ones that fail.

**Explore**: everything in review, plus the parts below. Size each one to the topic; do not pad to reach a count.

- **Prior art**: papers, benchmarks, standards, or engineering writeups you opened and verified, with title, author or organization, year, and URL. Never fabricate a source or fill a gap from recollection. If you cannot browse, tell the receiving model to find and verify its own under the same rule.
- **Banned clichés**: the shallow default answers for this topic. Each may return only with a concrete mechanism and evidence from these artifacts.
- **Exploration axes**: distinct lenses that do not collapse into one idea, plus an open slot for grounded proposals that fit none of them.
- **Red team**: attack the top proposals on edge cases, regressions, operability, migration, and hidden cost, and report what survived, weakened, or dropped.
- **Roadmap**: surviving proposals ranked by impact and confidence against effort.

## 5. Check that the prompt stands alone

The receiving session sees only the prompt and its own checkout. Before delivering, confirm that every path, branch, and artifact the prompt names will be visible there. Uncommitted files, another worktree, temp files, and images in this conversation usually are not: say so outside the fence and give the step that fixes it (commit it, or start in this worktree), or put the content in the prompt.

## 6. Deliver cleanly

Output the final prompt in a single copy-pasteable fenced markdown block with no process notes inside it. Use a longer outer fence when the prompt contains code fences.

Outside the fence, keep it short: where to run it, a suggested effort or thinking level when the target has one, and any missing artifact, unverified source, or unresolved boundary. Do not execute the drafted prompt unless the user asks this session to do that work.
