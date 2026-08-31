---
type: skill
name: test
status: active
created: 2026-08-31T15:40:26Z
---

# Testing Skill

Runs the test suite against the implementation output.

## When to invoke

After the implementation skill reports completion.

## Inputs

| Source | Description |
|--------|-------------|
| `AGENT_CONTEXT.md` | Build & test commands |
| `worklogs/<branch>/attempts/` | What was changed in the latest implementation |

## Steps

1. Run pre-check (see below).
2. Execute the project's test suite.
3. Capture output in `worklogs/<branch>/artifacts/test-<timestamp>.log`.
4. If all tests pass → signal transition to **review**.
5. If tests fail → write failure details to a new attempt file and signal
   transition back to **implement**.

## Pre-check

- Confirm that the implementation skill reported completion.
- Confirm the test command is defined in `AGENT_CONTEXT.md`.

## Post-complete

- Record pass/fail results in the attempt file:
  `attempts/test-<NN>-<timestamp>.md`
- Update `SUMMARY.md`.
