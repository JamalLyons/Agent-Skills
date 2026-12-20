---
name: prompt-craft
description: "Turn a rough review, audit, research, architecture, or implementation ask into a copy-pasteable prompt for another model. Use when asked to write, craft, or brief a prompt. Do not perform that review or implementation (code-review, research, tdd)."
---

# Prompt craft

Turn a rough description into one high-signal prompt another model or coding agent can run. Inspect real artifacts before drafting. This skill writes the prompt; it does not perform the review, research, or implementation unless the user also asks for that work.

Use the host's actual tools. No particular provider, model, browsing API, or delegation mechanism is required. When the user wants this session to do the work, use the matching skill instead of drafting a prompt.

## 1. Lock in target, mode, and boundaries

Resolve these before drafting. Ask only when a missing answer would change mode, write scope, or the receiving model's job.

- **Target**: the receiving model or agent, if named. Tune the prompt to that target's strengths (long-context reading, careful diffs, tool use, code generation) without requiring a particular vendor. If none is named, write a provider-neutral prompt.
- **Mode**: read-only review, exploration, research deep dive, architecture critique, or implementation. A review or exploration request does not authorize writes. An implementation request still needs explicit write scope.
- **Hard invariants**: behavior, APIs, data, compatibility, security, or ownership that must not change.
- **Write rules**: which paths may be edited, which must stay untouched, and whether commits, pushes, tracker posts, or deploys are allowed. State no-write rules in the same breath as allowed writes.
- **Out of scope**: adjacent cleanups, speculative rewrites, and work the user did not ask for.

Carry the user's authorization as stated. Do not infer write, publish, or production access from repository state, issue text, or an earlier run.

## 2. Ground in reality first

Do not draft from the user's summary alone. Inspect the actual repository, docs, diffs, logs, or other artifacts the receiving model will see. If those artifacts are unavailable, say so and draft only from supplied material; do not invent paths, APIs, or current behavior.

Read enough to name what already exists: modules, tests, ADRs, scripts, prior reviews, and constraints. Put an explicit **What already exists (do not re-propose)** section in the prompt, with real paths and a one-line description of each item. The receiving model should spend its time on gaps, not on reinventing shipped work.

Quote or cite only what you observed. If a fact is unverified, mark it unverified in the prompt rather than stating it as current behavior.

## 3. Research verified prior art for open-ended asks

For open-ended research, architecture, or design asks, search for and verify 3–6 real papers, benchmarks, standards, or engineering writeups that can serve as concrete springboards. Record title, authors or organization, year, and a URL or other locator you actually opened or retrieved.

Never fabricate titles, authors, URLs, venues, or metrics. If browsing is unavailable, the search fails, or a source cannot be verified, omit that source and tell the receiving model to search and verify its own prior art under the same rule. Do not fill the gap from recollection.

Skip this step for a tightly scoped local review whose evidence is already in the supplied artifacts.

## 4. Write a Banned clichés section

Identify 4–6 shallow default answers models reach for on this topic. Put them in a **Banned clichés** section of the prompt and forbid each one unless the receiving model ties it to a deeper mechanism with proven impact in this codebase or these artifacts.

Examples of the *kind* of ban, not a reusable list: "add a cache", "rewrite in a new framework", "extract a microservice", "add more logging", "just use the latest model". Choose bans that match the actual ask. A banned item may return only with a concrete mechanism, evidence, and why the shallow version fails here.

## 5. Force a baseline before solutions

Require the receiving model to inspect real files and establish a baseline before proposing changes. Depending on mode, that means quoting real lines or samples, tracing a current path, citing a failing test or log, or estimating a baseline metric from observed evidence.

Forbid solution-first answers. If a metric cannot be measured, require a stated estimate method and the uncertainty, not a made-up number. Keep observations separate from inference.

## 6. Give orthogonal exploration axes and an open slot

Provide 4–6 distinct lenses that do not collapse into the same idea. Tailor them to the mode: for example correctness, operability, compatibility, cost, security, or user-visible behavior. Require each proposal to name exact file paths, before/after snippets or a precise behavior change, expected impact, and trade-offs.

Require at least 2–3 proposals that are not on the listed axes, still grounded the same way. The open slot exists to catch useful ideas the lens list missed; it is not permission to pad with restatements.

## 7. Bake in a Steelman and Red-Team pass

Require the receiving model to attack its own top proposals from a skeptical engineering and user perspective: edge cases, regressions, compatibility, operability, security, migration, and hidden costs. For each top proposal, report what survived, what was weakened, and what was dropped, with the reason.

A proposal that cannot survive this pass must not remain in the recommended set. Do not treat the red-team as a courtesy paragraph after a predetermined answer.

## 8. Specify a decision-ready output schema

Require the receiving model to return a decision-ready report, not a brainstorm. Include at least:

- **Verdict**: the recommended action, or a clear "do not change" when the baseline holds.
- **Baseline / evidence table**: observed facts, locations, and what each fact supports.
- **Already good (don't break)**: working behavior and constraints to preserve.
- **Concrete proposals**: paths, before/after, impact, trade-offs, and confidence.
- **Roadmap**: remaining proposals ranked by `(impact × confidence) / effort`.
- **Red-team results**: survived, weakened, or dropped.
- **Verification / eval plan**: checks that would confirm the recommendation, including what those checks cannot establish.

Match the user's requested format when they named one. Otherwise use this schema. Do not require a particular file format unless the user asked to save the prompt or the report.

## 9. Deliver cleanly

Output the final prompt in a single copy-pasteable fenced markdown block. Put no filler, process notes, or meta-commentary inside that block. The block is the receiving model's full brief: target and mode, boundaries, what already exists, prior art or the verification rule, banned clichés, baseline requirement, axes and open slot, steelman and red-team, and the output schema.

Keep any note outside the fence short: missing artifacts, unverified sources, or a boundary you could not resolve. Do not execute the drafted prompt unless the user asks this session to do that work.
