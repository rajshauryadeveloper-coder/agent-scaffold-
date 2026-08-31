# Project Context: AgentFlow Scaffold (`agent-scaffold`)

> **Single Source of Truth & Orientation Guide for AI Agents**  
> *Repository: `rajshauryadeveloper-coder/agent-scaffold-`*

---

## 1. Project Purpose and Scope

**AgentFlow Scaffold** is a lightweight, repository-local, markdown-first, and agent-agnostic workflow framework. It provides structured guidance, lifecycle protocols, and operational guardrails for AI coding agents operating inside any host codebase.

### Key Philosophy & Principles
- **Markdown-First & Agent-Agnostic:** AgentFlow does not execute code or make direct LLM API calls itself. Instead, it defines standardized protocols, state tracking files, skill specifications, and human prompts so that any autonomous agent can navigate a predictable lifecycle.
- **Repository-Local:** Lives entirely inside a single dot-prefixed directory (`.agentflow/`) to avoid namespace pollution in the host repository.
- **Token-Efficient & Signal-Dense:** Designed to minimize agent token consumption by eliminating placeholder stub scripts and boilerplate READMEs. A fresh agent only needs to read `AGENTFLOW.md`, `WORKFLOW.md`, and the current stage skill file to operate.
- **Structured Lifecycle:**
  ```
  implement ──► test ──► review ──► merge ──► postmortem
                  ▲         ▲
                  └─────────┴── (retry on failure / rework)
  ```
- **Loop Breakers & Safety Caps:** Hard limits on stage re-entries and cumulative task attempts prevent infinite agent loops.
- **Multi-Agent / Parallel Dispatch:** Schema and DAG conventions (`dispatch.yaml`) enabling orchestrator agents to fan out isolated sub-agents with defined file scopes.
- **External Documentation Sync:** Git sparse-checkout integration (`sources.yaml`) to pull relevant external docs and API contracts without bloating repo context.

---

## 2. Repository Layout and Key Components

```
.
├── project_context.md         # This document (root-level agent orientation)
├── README.md                  # Public overview and quick-start guide
├── AGENTFLOW_DESIGN.md        # Architecture rationale (v3 design notes & evolution)
├── scaffold_agentflow.py      # Core CLI tool for scaffolding & managing .agentflow/
└── .agentflow/                # Reference scaffold structure (15 files + sources.yaml)
    ├── .gitignore             # Ignores .sources/ cache and large test/diff artifacts
    ├── AGENTFLOW.md           # Entry point, directory map, global config & conventions
    ├── WORKFLOW.md            # Stage sequence, state transitions, retry limits, DAG dispatch
    ├── AGENT_CONTEXT.md       # Host repository orientation template for fresh agent sessions
    ├── sources.yaml           # Declaration of external documentation sources to import
    ├── plans/
    │   └── _TEMPLATE.md       # Template for timestamped task implementation plans
    ├── prompts/
    │   └── _EXAMPLE.md        # Reference human-authored task prompt format
    ├── skills/                # Standardized agent operational skills (single .md per skill)
    │   ├── implement.md       # Implementation skill (prompt + plan -> code changes)
    │   ├── test.md            # Test execution and pass/fail artifact logging
    │   ├── review.md          # Acceptance criteria verification and code review
    │   ├── document.md        # On-demand structured documentation generation
    │   └── postmortem.md      # Automated rollup of lessons learned upon merge/abandon
    ├── worklogs/
    │   └── _TEMPLATE.md       # Per-branch worklog template (SUMMARY.md)
    ├── postmortems/
    │   └── ROLLUP.md          # Central repository of aggregated postmortem lessons
    └── docs-generated/
        └── _TEMPLATE.md       # Template for generated architectural/feature documentation
```

### Key Components

1. **`scaffold_agentflow.py` (CLI Tool)**
   - Single-file Python utility implementing the CLI management commands.
   - Contains the dictionary `FILES: dict[str, str]` which embeds the canonical templates for all `.agentflow/` files.
   - Replaces `{{NOW}}` placeholders with UTC ISO-8601 timestamps during instantiation.
   - Provides four subcommands:
     - `init [target_repo_dir]`: Scaffolds the 15-file `.agentflow/` directory in the target repository.
     - `new-worklog <branch-name> [target_repo_dir]`: Generates a branch worklog at `.agentflow/worklogs/<slug>/SUMMARY.md`.
     - `new-plan <title> [target_repo_dir]`: Generates a timestamped plan at `.agentflow/plans/<timestamp>-<slug>.md`.
     - `sync-sources [target_repo_dir]`: Clones/fetches shallow, sparse-checkout repositories listed in `sources.yaml` into `.agentflow/.sources/<name>/` and copies target paths into `docs-generated/`.

2. **`.agentflow/AGENTFLOW.md` (Entry Point & Config)**
   - The primary entry point for AI agents navigating the scaffold.
   - Contains the core directory map, quick-start workflow, global loop limits, and file naming rules.

3. **`.agentflow/WORKFLOW.md` (Workflow Engine & Parallel Dispatch)**
   - Defines the finite state machine for tasks: `implement` $\rightarrow$ `test` $\rightarrow$ `review` $\rightarrow$ `merge` (with failure routing back to `implement`).
   - Outlines retry thresholds (default: 3 per stage, 10 total task attempts) and escalation actions (`pause` or `abandon`).
   - Specifies the **Parallel Dispatch Plan Schema** (`dispatch.yaml`) using a Directed Acyclic Graph (`depends_on` dependencies and file `scope` isolation).

4. **`.agentflow/skills/*.md` (Standardized Skills)**
   - Each file defines triggers, inputs, step-by-step procedures, pre-checks, post-completion actions, and retry behaviors for a specific stage.
   - Pre-checks and post-complete steps are defined directly in markdown rather than separate stub scripts.

5. **`AGENTFLOW_DESIGN.md` (Design Specification)**
   - Detailed design document capturing architectural decisions (v2 $\rightarrow$ v3 collapse from 28 to 15 files, removal of stub scripts, inclusion of frontmatter metadata, and sparse checkout strategy).

---

## 3. Setup and Environment Requirements

### Prerequisites
- **Python:** Version **3.12+**
- **Git:** Version **2.25+** (required for `sparse-checkout` support in `sync-sources`)
- **PyYAML:** Required only when running `sync-sources` (`pip install pyyaml`)

### CLI Usage & Commands

| Command | Arguments | Description | Dependencies |
| :--- | :--- | :--- | :--- |
| `python scaffold_agentflow.py init` | `[target_repo_dir]` | Scaffolds `.agentflow/` structure (defaults to current dir) | Python Standard Library |
| `python scaffold_agentflow.py new-worklog` | `<branch-name> [target_repo_dir]` | Creates `.agentflow/worklogs/<branch-slug>/SUMMARY.md` | Python Standard Library |
| `python scaffold_agentflow.py new-plan` | `<title> [target_repo_dir]` | Creates `.agentflow/plans/<timestamp>-<slug>.md` | Python Standard Library |
| `python scaffold_agentflow.py sync-sources` | `[target_repo_dir]` | Pulls external repos defined in `sources.yaml` | `pyyaml`, `git` |

---

## 4. Conventions, Coding Standards, and Contribution Guidelines

### 1. Markdown Frontmatter Convention
Every markdown file generated or consumed within `.agentflow/` **must** begin with machine-readable YAML frontmatter to allow agent filtering without reading full file contents:

```yaml
---
type: entrypoint | workflow | context | skill | plan | prompt | worklog | postmortem | postmortem-rollup | documentation
status: active | draft | pending | closed
created: YYYY-MM-DDTHH:MM:SSZ
tags: [optional, tags]
---
```

### 2. Attempt File Naming Convention
All stage attempt logs inside `worklogs/<branch>/attempts/` must strictly follow:
- **Serial execution:** `<stage>-<attempt_number_2digits>-<UTC_timestamp>.md`  
  *Example:* `implement-01-20260831T150000Z.md`, `test-02-20260831T153000Z.md`
- **Parallel execution:** `<task_id>-<attempt_number_2digits>-<UTC_timestamp>.md`  
  *Example:* `impl-auth-01-20260831T150000Z.md`

### 3. Timestamp Formats
- **ISO-8601 UTC (Frontmatter):** `YYYY-MM-DDTHH:MM:SSZ` (e.g., `2026-08-31T15:40:26Z`)
- **Compact UTC Stamp (File names):** `YYYYMMDDTHHMMSSZ` (e.g., `20260831T154026Z`)

### 4. Code Modification Rule: Synchronization Invariant
> [!IMPORTANT]
> **Scaffold Dual-Maintenance Invariant:**  
> The file `.agentflow/` in this repository serves as the reference instance, but **`scaffold_agentflow.py` contains the authoritative templates** in its `FILES` dictionary.  
> Whenever you modify or add any template under `.agentflow/`, you **MUST** simultaneously update the corresponding entry in the `FILES` dictionary inside `scaffold_agentflow.py`, and vice-versa.

### 5. Code Style & Standards
- Python code in `scaffold_agentflow.py` must use modern typing (`from __future__ import annotations`, `dict[str, str]`, `Path`).
- Keep files lean and concise (<200 lines per file where possible). Avoid unnecessary wrapper directories or placeholder files.

---

## 5. Known Issues, Design Decisions, and Caveats

- **Template Redundancy:** As noted in the invariant above, templates exist both as live files in `.agentflow/` and embedded strings in `scaffold_agentflow.py`. Ensure both remain in sync.
- **Orchestration Execution:** `scaffold_agentflow.py` provides CLI helper utilities and static file generation; it does **not** execute the DAG or orchestrate sub-agents. The agent runtime itself is responsible for reading `WORKFLOW.md` / `dispatch.yaml` and launching sub-agents.
- **`sources.yaml` Git Protocol:** `sync-sources` currently expects standard git remote URLs (HTTPS or SSH) and relies on the local system having appropriate credentials configured.
- **Rollup Scalability:** `postmortems/ROLLUP.md` is currently a plain Markdown file. If it grows exceptionally long, maintainers should summarize or convert older entries to archive files.
- **Explicitly Deferred Features (Do Not Implement Without Prompting):**
  - Automated continuous fine-tuning / self-improvement loops.
  - Background daemon for automatic documentation generation.
  - Interactive CLI setup wizard.
  - Plugin/marketplace runtime.

---

## 6. Actionable Next Steps for a New Agent

When assigned a task in this repository, follow this step-by-step sequence:

1. **Orientation:** Read `project_context.md` (this file) and `.agentflow/AGENTFLOW.md`.
2. **Determine Task Scope:**
   - If modifying the CLI (`scaffold_agentflow.py`): verify argument parsing and template rendering.
   - If modifying scaffold templates: update both the file under `.agentflow/` and the template in `scaffold_agentflow.py:FILES`.
   - If working on a feature task within a host repo:
     1. Create a worklog: `python scaffold_agentflow.py new-worklog <branch-name>`
     2. Create a plan: `python scaffold_agentflow.py new-plan <feature-title>`
     3. Follow the `implement` $\rightarrow$ `test` $\rightarrow$ `review` lifecycle outlined in `skills/`.
3. **Validation & Testing:**
   - Test CLI commands:
     ```bash
     python scaffold_agentflow.py --help
     python scaffold_agentflow.py init /tmp/test-scaffold
     python scaffold_agentflow.py new-worklog test-branch /tmp/test-scaffold
     python scaffold_agentflow.py new-plan test-plan /tmp/test-scaffold
     ```
   - Clean up any test directories in `/tmp` when finished.
4. **Documentation & Review:** Ensure all updated markdown files retain valid YAML frontmatter and update `AGENTFLOW_DESIGN.md` or `README.md` if user-facing behavior changes.
