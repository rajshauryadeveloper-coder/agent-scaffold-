---
type: skill
name: postmortem
status: active
created: 2026-08-31T15:40:26Z
---

# Postmortem Skill

Invoked after a worklog reaches a terminal state: merged, abandoned, or
escalated past the retry limit.

## When to invoke

The orchestrator dispatches this skill automatically after merge or abandon.

## Inputs

| Source | Description |
|--------|-------------|
| `worklogs/<branch>/SUMMARY.md` | Overall outcome |
| `worklogs/<branch>/attempts/` | Full attempt history |
| `postmortems/ROLLUP.md` | Prior lessons (for pattern detection) |

## Steps

1. Read the worklog's full history (summary + all attempts).
2. Identify what worked, what didn't, and what should change.
3. Write the postmortem entry to `worklogs/<branch>/postmortem.md`.
4. Append a one-paragraph rollup entry to `postmortems/ROLLUP.md`.

## Pre-check

- Confirm the worklog reached a terminal state.

## Post-complete

- Write `worklogs/<branch>/postmortem.md`.
- Append to `postmortems/ROLLUP.md` (newest entry first).
- Mark the worklog status as `closed`.

## Rollup format

Each entry in `ROLLUP.md` follows this format:

```markdown
### <branch-name> — <date>
**Outcome:** merged | abandoned | escalated
**Attempts:** <N>
**Key lesson:** One sentence.
**Details:** 2-3 sentences on what to do differently.
```
