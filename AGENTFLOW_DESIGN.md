# agentflow — v3 design

## What changed from v2

v2 proved the core structure (`.agentflow/` namespace, five skills, structured
worklogs, hard loop breakers). v3 focuses on **token efficiency**, **external
doc import**, and **parallelisation** — the three biggest gaps in real-world
CLI use.

Everything remains repository-local, Markdown-first, and agent-agnostic.

## Summary of changes

| Area | v2 | v3 |
|------|----|----|
| Files after `init` | 28 | 15 |
| Scaffold size | ~14 KB | ~6 KB |
| Skills format | dir + SKILL.md + 2 stub scripts each | single `.md` per skill |
| Config | separate `config/LOOP_LIMITS.md` | merged into `AGENTFLOW.md` |
| External docs | not supported | `sources.yaml` + `sync-sources` |
| Parallelism | not supported | dispatch plan schema in `WORKFLOW.md` |
| Metadata | none | YAML frontmatter on every `.md` file |
| Attempt naming | undefined | `<stage>-<NN>-<timestamp>.md` |

## File tree collapse

The single biggest change. Every file in the scaffold should carry real
signal; placeholder READMEs and 2-line stub scripts that say "TODO" are pure
token cost.

### What was removed and why

| Removed | Replacement | Rationale |
|---------|-------------|-----------|
| `config/LOOP_LIMITS.md` | `## Config` section in `AGENTFLOW.md` | 4 lines of config don't need their own file |
| `context/` wrapper dir | `AGENT_CONTEXT.md` at root | Singleton file, wrapper adds nothing |
| `workflow/` wrapper dir | `WORKFLOW.md` at root | Same |
| `prompts/inbox/` nesting | Flat `prompts/` dir | Use `status: pending` in frontmatter instead of directory moves |
| `prompts/README.md` | — | Parent doc (`AGENTFLOW.md`) describes the dir |
| `skills/*/scripts/pre_check.py` | `## Pre-check` section in skill `.md` | The stubs were documentation, not executable code |
| `skills/*/scripts/post_complete.py` | `## Post-complete` section in skill `.md` | Same — when they become real scripts, *then* create `scripts/` |
| All leaf-dir `README.md` files | — | The layout section in `AGENTFLOW.md` is the map |
| Worklog `_TEMPLATE/` dir tree | Single `_TEMPLATE.md` file | Sub-dirs (`attempts/`, `artifacts/`) are created on demand by the skills |

### Resulting structure

```
.agentflow/
├── AGENTFLOW.md              ← entry point + config + directory map
├── WORKFLOW.md               ← stage sequence, transitions, parallel dispatch
├── AGENT_CONTEXT.md          ← project orientation for a fresh session
├── sources.yaml              ← external repo docs to import
├── .gitignore                ← excludes .sources/ and large artifacts
├── plans/
│   └── _TEMPLATE.md
├── prompts/
│   └── _EXAMPLE.md
├── skills/
│   ├── implement.md
│   ├── test.md
│   ├── review.md
│   ├── document.md
│   └── postmortem.md
├── worklogs/
│   └── _TEMPLATE.md
├── postmortems/
│   └── ROLLUP.md
└── docs-generated/
    └── _TEMPLATE.md
```

An agent needs to read **3 files** to fully understand the framework:
`AGENTFLOW.md`, `WORKFLOW.md`, and the relevant skill file.

## YAML frontmatter

Every `.md` file starts with machine-readable frontmatter:

```yaml
---
type: skill | plan | worklog | prompt | context | postmortem | workflow
status: active | draft | pending | closed
created: 2026-08-31T15:15:00Z
tags: [auth, api]
---
```

This lets an agent filter or select files by type and status without reading
the body — a significant token saving when worklogs and plans accumulate.

## External documentation import — `sources.yaml`

### Problem

Real projects don't exist in isolation.  An agent working on a frontend needs
to reference the backend API docs; a service needs the shared protobuf
definitions.  Copying files manually breaks when the source updates.

### Solution

`sources.yaml` at the `.agentflow/` root declares repos to import:

```yaml
sources:
  - name: backend-api
    repo: git@github.com:org/backend-api.git
    ref: main
    sparse_paths:
      - docs/
      - README.md
    target_dir: docs-generated/backend-api
```

The new `sync-sources` subcommand:

```bash
python scaffold_agentflow.py sync-sources [target_repo_dir]
```

For each entry it:
1. Runs `git clone --depth=1 --filter=blob:none --sparse` into
   `.agentflow/.sources/<name>/` (gitignored).
2. Sets sparse-checkout to only the listed `sparse_paths`.
3. Copies the checked-out files into `target_dir` under `.agentflow/`.
4. On subsequent runs, pulls the latest and re-copies.

**Why sparse-checkout?** Full clones of large repos waste disk and pollute the
agent's file index.  Sparse-checkout + shallow clone fetches only the files
the agent actually needs.

**Why copy instead of symlink?** Symlinks break when `.sources/` is
gitignored and the clone doesn't exist yet.  Copies are self-contained and
work everywhere.

### Preserving context

Each imported doc lands under a named subdirectory
(`docs-generated/backend-api/`), so the agent always knows where the original
source lives — the `sources.yaml` entry maps names to repos.

## Parallel dispatch

### Problem

The v2 workflow is strictly serial: implement → test → review.  For larger
tasks that can be split (e.g. separate modules), this leaves performance on
the table.

### Solution

`WORKFLOW.md` now defines a **dispatch plan schema**.  When the orchestrator
determines a task can be parallelised, it writes a `dispatch.yaml` inside the
worklog:

```yaml
# worklogs/<branch>/dispatch.yaml
parallel_tasks:
  - id: impl-auth
    skill: implement
    scope: "src/auth/**"
    depends_on: []

  - id: impl-api
    skill: implement
    scope: "src/api/**"
    depends_on: []

  - id: test-all
    skill: test
    scope: "tests/**"
    depends_on: [impl-auth, impl-api]
```

### Key design decisions

- **DAG, not flat parallelism.** `depends_on` edges create a directed acyclic
  graph.  The orchestrator does a topological sort and launches waves.
- **Scope isolation.** Each sub-agent gets a `scope` glob that limits which
  files it touches.  This prevents merge conflicts between parallel agents.
- **Per-task attempt files.** Parallel sub-agents write to
  `attempts/<task-id>-<NN>-<timestamp>.md`, avoiding collisions.
- **The scaffold doesn't execute dispatch.** The script provides the schema
  and the template; the actual fan-out is the agent's responsibility.

## The script — v2

`scaffold_agentflow.py` now has four subcommands:

```
python scaffold_agentflow.py init            [target_repo_dir]
python scaffold_agentflow.py new-worklog     <branch-name>  [target_repo_dir]
python scaffold_agentflow.py new-plan        <short-title>  [target_repo_dir]
python scaffold_agentflow.py sync-sources    [target_repo_dir]
```

| Command | What it does |
|---------|-------------|
| `init` | Writes the 15-file static structure under `.agentflow/` |
| `new-worklog` | Creates `worklogs/<slug>/SUMMARY.md` with frontmatter |
| `new-plan` | Creates `plans/<timestamp>-<slug>.md` with frontmatter |
| `sync-sources` | Clones / pulls external repos per `sources.yaml` |

`new-worklog` is simplified from v2: it creates only the worklog directory
and `SUMMARY.md`.  Sub-directories (`attempts/`, `artifacts/`) are created on
demand by the skills when they first write to them.

## Attempt file naming convention

Resolved from v2's open question.  All attempt files follow:

```
<stage>-<attempt-number>-<UTC-timestamp>.md
```

Examples:
- `implement-01-20260831T150000Z.md`
- `test-02-20260831T153000Z.md`
- `review-01-20260831T160000Z.md`

For parallel dispatch, the task ID replaces the stage:
- `impl-auth-01-20260831T150000Z.md`

This sorts lexically by stage/task, then by attempt number.

## Still deferred

Unchanged — still not built, still listed in `AGENTFLOW.md` so they aren't
quietly reintroduced:

- Self-improvement / fine-tuning
- *Automatic* documentation generation (the documentation skill is on-demand)
- A CLI setup wizard
- A plugin/skill marketplace or runtime

## Open questions carried forward

- Whether `postmortems/ROLLUP.md` needs a machine-readable twin (JSON/YAML)
  once it gets long
- Optimal `scope` glob resolution strategy when parallel sub-agents'
  scopes overlap
- Whether `sync-sources` should support non-git sources (e.g. HTTP URLs,
  S3 buckets) in a future version
