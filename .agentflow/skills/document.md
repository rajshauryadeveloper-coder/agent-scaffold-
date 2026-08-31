---
type: skill
name: document
status: active
created: 2026-08-31T15:40:26Z
---

# Documentation Skill

Produces detailed documentation on a feature or topic in the universal format
defined by `docs-generated/_TEMPLATE.md`.

## When to invoke

On demand — this is **not** an automatic trigger.  Invoke when:
- A feature is complete and needs user-facing docs.
- An architectural decision needs to be recorded.
- External documentation needs to be summarised for the team.

## Inputs

| Source | Description |
|--------|-------------|
| The feature's worklog | What was built and why |
| Source code | The implementation to document |
| `docs-generated/_TEMPLATE.md` | The output format |

## Steps

1. Read the worklog and relevant source code.
2. Write the documentation following the template structure.
3. Save to `docs-generated/<topic-slug>/README.md`.
4. Link the generated doc from the worklog's `SUMMARY.md`.

## Pre-check

- Confirm the target feature/topic exists and has source material.

## Post-complete

- File the generated doc under `docs-generated/`.
- Add a link to it in the worklog.
