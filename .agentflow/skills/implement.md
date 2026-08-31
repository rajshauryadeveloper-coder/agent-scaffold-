---
type: skill
name: implement
status: active
created: 2026-08-31T15:40:26Z
---

# Implementation Skill

Turns a prompt + plan into code changes.

## When to invoke

The orchestrator dispatches this skill when:
- A new task enters the pipeline from `prompts/`.
- The test or review skill routes changes back for revision.

## Inputs

| Source | Description |
|--------|-------------|
| `prompts/<file>.md` | The task description |
| `plans/<timestamp>-<slug>.md` | The current plan |
| `AGENT_CONTEXT.md` | Project orientation |
| `worklogs/<branch>/attempts/` | Previous attempt feedback (on retry) |

## Steps

1. Read the plan and identify files to change.
2. Run pre-check (see below).
3. Make the code changes.
4. Write a brief summary to the worklog attempt file.
5. Run post-complete (see below).

## Pre-check

Before starting:
- Verify the working branch matches the worklog's branch name.
- Confirm dependencies are installed.
- Check for uncommitted changes not part of this task.

## Post-complete

After finishing:
- Record the list of files changed in the attempt file:
  `attempts/implement-<NN>-<timestamp>.md`
- Update `SUMMARY.md` with the current stage.
- Signal the orchestrator to transition to **test**.

## On retry

- Read the failure feedback from the previous attempt.
- Create a **new** attempt file (never overwrite the previous one).
- Address the specific issues raised before making other changes.
