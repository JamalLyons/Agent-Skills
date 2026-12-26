# Claude targets

Read when the receiving model is Claude. Checked 2026-12-26 against Anthropic's prompting and migration guides for Opus 5.6, Sonnet 5.6, and Fable 5.2. Recheck after a new release: these are per-model habits, not permanent rules.

## All current Claude models

- **Write at normal volume.** They follow instructions closely and literally. `CRITICAL`, `MUST`, and stacked warnings cause over-application; "try to" and "if possible" read as permission to skip. State the rule once, with its reason.
- **Leave out reasoning scaffolds.** Thinking is built in. Skip "think step by step", scratchpad tags, and "show your reasoning", which can also trigger a refusal. Ask for findings with evidence instead.
- **Control depth with effort, not prose.** Put the suggested level outside the fence.
- **Skip generic boosters**: "be thorough", "double-check your work". Name the specific check and the failure it would catch.
- **Prefer a described outcome to a script.** Numbered steps are for work where order matters.
- **For frontend work, name the defaults to avoid** (cream background, one italic accent word in a headline, 01/02/03 labels, monospace labels, pill buttons). "Avoid a generic AI look" mostly swaps one default for another.
- **For estimates of people's work, say that people will do it.** Otherwise time estimates usually assume the model does it.

## By model

| Model | Start effort at | Worth adding to the prompt |
|---|---|---|
| Opus 5.6 | `medium`; raise for hard or long work | For research, say when there is enough evidence, because it can read more than the task needs. Leave out blanket "be concise" or "drop grammar" rules; it is already concise and follows them literally. |
| Sonnet 5.6 | `medium` | Whether to choose sensible defaults or ask, and that unrequested changes should be suggested, not made. Ask the report to name every change, failure, and assumption. |
| Fable 5.2 | `high`; `xhigh` only where a gain was measured | Who owns the code, and whether restructuring is welcome. Told nothing, it tends to add beside existing code; told the code is its own, it restructures. |

Ask for delegation only where the work splits into sizeable independent pieces, and name them. A blanket "use subagents" multiplies cost, often for the same result.
