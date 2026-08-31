---
type: skill
name: review
status: active
created: 2026-08-31T15:40:26Z
---

# Review Skill

Reviews changes for correctness, maintainability, and requirements compliance.

## When to invoke

After the testing skill reports all tests passing.

## Inputs

| Source | Description |
|--------|-------------|
| `worklogs/<branch>/attempts/` | Implementation and test history |
| The original prompt | Requirements to verify against |
| The git diff | Actual code changes |

## Steps

1. Run pre-check (see below).
2. Read the diff of all changes on this branch.
3. Check each change against the prompt's acceptance criteria.
4. Check for code quality issues (naming, complexity, duplication).
5. If approved → signal transition to **merge**.
6. If rejected → write specific feedback and signal transition back to
   **implement**.

## Pre-check

- Confirm that the testing skill reported a pass.

## Post-complete

- Record the verdict in the attempt file:
  `attempts/review-<NN>-<timestamp>.md`
- If approved: update `SUMMARY.md` status to `merging`.
- If rejected: list the specific issues that must be addressed.
