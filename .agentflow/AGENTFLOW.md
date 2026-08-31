---
type: entrypoint
created: 2026-08-31T15:40:26Z
---

# .agentflow

Entry point for the workflow layer that lives alongside your repository code.
Everything under this directory is for the AI coding agent — start here.

## Quick-start

1. Read `AGENT_CONTEXT.md` for project orientation.
2. Read `WORKFLOW.md` for the stage sequence and dispatch rules.
3. Pick a prompt from `prompts/` (or write a new one).
4. Run the matching skill from `skills/`.

## Directory layout

```
.agentflow/
├── AGENTFLOW.md          ← you are here
├── WORKFLOW.md            ← stage sequence, retry limits, parallel dispatch
├── AGENT_CONTEXT.md       ← project orientation for a fresh agent session
├── sources.yaml           ← external repo docs to import (git sparse-checkout)
├── plans/                 ← one timestamped plan file per planning pass
├── prompts/               ← human-authored task prompts (markdown)
├── skills/                ← one .md per skill (implement, test, review, …)
├── worklogs/              ← one folder per feature-branch / task
├── postmortems/           ← workflow-wide rollup of lessons learned
└── docs-generated/        ← output of the documentation skill
```

## Config

Settings consumed by `WORKFLOW.md` and the skills.

```yaml
loop_limits:
  max_retries_per_stage: 3        # re-entries before escalation
  total_attempt_limit: 10         # hard cap across all stages for one task
  escalation_action: pause        # pause | abandon
```

## Conventions

- **File naming for attempts:** `<stage>-<attempt-number>-<UTC-timestamp>.md`
  Example: `implement-01-20260831T150000Z.md`
- **YAML frontmatter** on every `.md` file — `type`, `status`, `created`, and
  optional `tags`.
- **One file per concept.** If a file is growing past ~200 lines, split it.
