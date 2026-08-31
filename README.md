# agentflow-scaffold

Markdown-first workflow scaffold for AI coding agents. Drop a `.agentflow/` layer into any repository to give agents a structured path from implementation through testing, review, and merge.

## What it does

AgentFlow is **repository-local**, **markdown-first**, and **agent-agnostic**. It does not run your code or call an LLM — it defines conventions, skills, and worklogs so coding agents follow a repeatable lifecycle:

```
implement → test → review → merge
               ↑        ↑
               └────────┘  (retry on failure)
```

The scaffold includes:

- **Skills** — `implement`, `test`, `review`, `document`, `postmortem`
- **Worklogs** — per-branch task history with attempt files and artifacts
- **Plans & prompts** — timestamped plans and human-authored task prompts
- **External docs** — import docs from other repos via `sources.yaml` and sparse git checkout
- **Parallel dispatch** — DAG-based sub-agent fan-out for splittable tasks

## Quick start

Scaffold `.agentflow/` in the current repository:

```bash
python scaffold_agentflow.py init
```

Or target another repo:

```bash
python scaffold_agentflow.py init /path/to/your-repo
```

Other commands:

```bash
python scaffold_agentflow.py new-worklog  feature/my-branch
python scaffold_agentflow.py new-plan      add-auth-module
python scaffold_agentflow.py sync-sources  # requires PyYAML
```

After `init`, point your agent at `.agentflow/AGENTFLOW.md` — that is the entry point.

## Repository layout

| Path | Purpose |
|------|---------|
| `scaffold_agentflow.py` | CLI that generates and manages the `.agentflow/` structure |
| `.agentflow/` | Example scaffold (15 markdown files + `sources.yaml`) |
| `AGENTFLOW_DESIGN.md` | v3 design notes — rationale, file-tree collapse, dispatch schema |

## `.agentflow/` structure

```
.agentflow/
├── AGENTFLOW.md          ← start here
├── WORKFLOW.md            ← stage sequence, retries, parallel dispatch
├── AGENT_CONTEXT.md       ← project orientation for a fresh agent session
├── sources.yaml           ← external repo docs to import
├── plans/                 ← timestamped implementation plans
├── prompts/               ← human-authored task prompts
├── skills/                ← one .md per skill
├── worklogs/              ← one folder per feature branch / task
├── postmortems/           ← workflow-wide lessons learned
└── docs-generated/        ← output of the documentation skill
```

## Requirements

- Python 3.12+
- Standard library only for `init`, `new-worklog`, and `new-plan`
- [PyYAML](https://pyyaml.org/) for `sync-sources`

## Design

See [AGENTFLOW_DESIGN.md](AGENTFLOW_DESIGN.md) for the full v3 design: token-efficient file layout, YAML frontmatter on every markdown file, external documentation import, and parallel sub-agent dispatch.

## License

Add a license file if you plan to open-source or distribute this scaffold.
