#!/usr/bin/env python3
"""
scaffold_agentflow.py — v2

Generates and manages the .agentflow/ workflow-provider layer for AI coding
agents inside an existing repository.

Everything lives under `.agentflow/` — a single dot-prefixed directory that
avoids naming collisions with the host repo.  The framework is markdown-first
and agent-agnostic.

v2 changes from v1
    - Collapsed from 28 scaffold files to 15 (skills are single .md files,
      stub scripts removed, READMEs eliminated, config merged into
      AGENTFLOW.md).
    - YAML frontmatter on every markdown file for machine-readable filtering.
    - sources.yaml for importing external documentation via git sparse-checkout.
    - Parallel dispatch schema in WORKFLOW.md for sub-agent fan-out.
    - Standardised attempt file naming: <stage>-<attempt>-<timestamp>.md

Subcommands
    init              Create the .agentflow/ structure
    new-worklog       Create a per-branch worklog
    new-plan          Write a new timestamped implementation plan
    sync-sources      Clone/pull external docs declared in sources.yaml

Usage
    python scaffold_agentflow.py init            [target_repo_dir]
    python scaffold_agentflow.py new-worklog     <branch-name>  [target_repo_dir]
    python scaffold_agentflow.py new-plan        <short-title>  [target_repo_dir]
    python scaffold_agentflow.py sync-sources    [target_repo_dir]

    target_repo_dir defaults to "." (the current repository root).
"""

from __future__ import annotations

import argparse
import os
import re
import shutil
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT_NAME = ".agentflow"
SOURCES_CACHE = ".sources"  # cloned repos, gitignored

# ---------------------------------------------------------------------------
# Static v2 structure: { relative path under .agentflow/ : content }
#
# Every markdown file carries YAML frontmatter so agents can filter / select
# files without reading the full body.  The placeholder {{NOW}} is replaced
# with a UTC ISO-8601 timestamp at scaffold time.
# ---------------------------------------------------------------------------

FILES: dict[str, str] = {

    # ── entry point + integrated config ──────────────────────────────────

    "AGENTFLOW.md": """\
---
type: entrypoint
created: {{NOW}}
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
""",

    # ── workflow orchestrator ────────────────────────────────────────────

    "WORKFLOW.md": """\
---
type: workflow
status: active
created: {{NOW}}
---

# Workflow Orchestrator

Manages the lifecycle of a task from prompt to merge (or abandon).

## Stage sequence

```
implement → test → review → merge
               ↑        ↑
               └────────┘  (route back on failure)
```

After **merge** or **abandon**, the postmortem stage runs automatically.

## Transitions

| From      | To         | Condition                                |
|-----------|------------|------------------------------------------|
| implement | test       | Implementation reports completion         |
| test      | review     | All tests pass                            |
| test      | implement  | Tests fail → retry                        |
| review    | merge      | Review approved                           |
| review    | implement  | Review rejected → retry                   |
| merge / abandon | postmortem | Always                              |

## Retry limits

Configured in the `## Config` section of `AGENTFLOW.md`:

| Setting                | Default | Meaning                                       |
|------------------------|---------|-----------------------------------------------|
| max_retries_per_stage  | 3       | Times a stage can be re-entered before escalation |
| escalation_action      | pause   | `pause` (wait for human) or `abandon`         |
| total_attempt_limit    | 10      | Hard cap across all stages for one task        |

When a limit is hit the orchestrator writes a summary to the worklog and stops.

## Parallel dispatch

For tasks that can be split, the orchestrator fans out sub-agents using a
**dispatch plan** inside the worklog directory.

### Dispatch plan schema

Create `worklogs/<branch>/dispatch.yaml` when parallel execution is needed:

```yaml
parallel_tasks:
  - id: impl-auth              # unique task identifier
    skill: implement           # skill to invoke
    scope: "src/auth/**"       # file-scope for this sub-agent
    depends_on: []             # tasks that must finish first

  - id: impl-api
    skill: implement
    scope: "src/api/**"
    depends_on: []

  - id: test-auth
    skill: test
    scope: "tests/auth/**"
    depends_on: [impl-auth]

  - id: test-api
    skill: test
    scope: "tests/api/**"
    depends_on: [impl-api]

  - id: review-all
    skill: review
    scope: "."
    depends_on: [test-auth, test-api]
```

### Dispatch rules

1. Tasks with empty `depends_on` launch immediately in parallel.
2. A task starts only after **all** its dependencies complete successfully.
3. If a dependency fails and exhausts its retries, dependent tasks are skipped.
4. Each sub-agent writes its own attempt file:
   `attempts/<task-id>-<attempt>-<timestamp>.md`
5. The orchestrator merges results and updates `SUMMARY.md` when all tasks
   finish (or the pipeline halts).

### DAG resolution

1. Find all tasks with no unmet dependencies → launch in parallel.
2. Wait for completions.
3. Mark completed tasks, re-evaluate the DAG.
4. Repeat until done or a failure halts the pipeline.
""",

    # ── project orientation ──────────────────────────────────────────────

    "AGENT_CONTEXT.md": """\
---
type: context
status: active
created: {{NOW}}
---

# Agent Context

Persistent project orientation.  Read this before starting any task so you
know where things are and how the project is structured.

## Project overview

<!-- Replace with a 2-3 sentence description of the project. -->

This repository contains [PROJECT DESCRIPTION].

## Key files

| Path | Purpose |
|------|---------|
| `src/` | Main source code |
| `tests/` | Test suite |
| `pyproject.toml` | Project metadata and dependencies |

## Build & test commands

```bash
# install dependencies
pip install -e ".[dev]"

# run tests
pytest

# lint
ruff check .
```

## Tech stack

- Language: Python 3.12+
- Framework: [FRAMEWORK]
- Test runner: pytest

## Notes for the agent

- Always run tests before marking implementation complete.
- Prefer small, focused commits over large sweeping changes.
- If unsure about a design decision, write the question into the worklog
  and escalate to the human.
""",

    # ── external documentation sources ───────────────────────────────────

    "sources.yaml": """\
# External documentation sources.
#
# `python scaffold_agentflow.py sync-sources` clones each repo with
# git sparse-checkout (shallow, filtered) into .agentflow/.sources/<name>/
# and copies the listed paths into target_dir under .agentflow/.
#
# Edit this file to add your own repos, then run sync-sources.

sources:
  # ── example entry (replace with real repos) ──
  #
  # - name: backend-api
  #   repo: git@github.com:org/backend-api.git
  #   ref: main
  #   sparse_paths:
  #     - docs/
  #     - README.md
  #   target_dir: docs-generated/backend-api

  # - name: shared-protos
  #   repo: git@github.com:org/shared-protos.git
  #   ref: v2.4.0
  #   sparse_paths:
  #     - proto/
  #     - CHANGELOG.md
  #   target_dir: docs-generated/shared-protos
""",

    # ── gitignore ────────────────────────────────────────────────────────

    ".gitignore": """\
# Cloned external sources (re-created by sync-sources)
.sources/

# Large worklog artifacts
worklogs/*/artifacts/*.diff
worklogs/*/artifacts/*.log
worklogs/*/artifacts/*.patch
""",

    # ── plans ────────────────────────────────────────────────────────────

    "plans/_TEMPLATE.md": """\
---
type: plan
status: draft
created: {{NOW}}
tags: []
---

# Plan: <task title>

## Goal

What this plan aims to achieve in one sentence.

## Steps

1. First step
2. Second step
3. Third step

## Files touched

- `path/to/file.py` — what changes and why

## Risks

- Risk one and its mitigation
""",

    # ── prompts ──────────────────────────────────────────────────────────

    "prompts/_EXAMPLE.md": """\
---
type: prompt
status: pending
created: {{NOW}}
tags: [example]
---

# Example Prompt

## Task

One task, described plainly.  State the goal, constraints, and any files the
agent should look at first.

## Constraints

- Must not break existing tests.
- Keep the change under 200 lines.

## Starting points

- `src/module.py` — the main file to modify
- `tests/test_module.py` — the tests that must still pass

## Acceptance criteria

- [ ] The feature works as described.
- [ ] All existing tests pass.
- [ ] New tests cover the happy path and one edge case.
""",

    # ── skills ───────────────────────────────────────────────────────────

    "skills/implement.md": """\
---
type: skill
name: implement
status: active
created: {{NOW}}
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
""",

    "skills/test.md": """\
---
type: skill
name: test
status: active
created: {{NOW}}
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
""",

    "skills/review.md": """\
---
type: skill
name: review
status: active
created: {{NOW}}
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
""",

    "skills/document.md": """\
---
type: skill
name: document
status: active
created: {{NOW}}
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
""",

    "skills/postmortem.md": """\
---
type: skill
name: postmortem
status: active
created: {{NOW}}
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
""",

    # ── worklogs ─────────────────────────────────────────────────────────

    "worklogs/_TEMPLATE.md": """\
---
type: worklog
status: active
branch: <branch-name>
created: {{NOW}}
tags: []
---

# Worklog: <branch-name>

The single file that captures the essence of this task.  Sub-directories
(`attempts/`, `artifacts/`) are created on demand by the skills.

## Status

Active — not started.

## Origin prompt

<!-- Link to the prompt that started this task. -->

## What was done

<!-- Updated by each skill after completion. -->

## Current stage

<!-- implement | test | review | merging | merged | abandoned | escalated -->

## Outcome

<!-- Final result once the worklog closes. -->

## Artifacts

<!-- Links to diffs, test logs, review notes in artifacts/. -->
""",

    # ── postmortems rollup ───────────────────────────────────────────────

    "postmortems/ROLLUP.md": """\
---
type: postmortem-rollup
status: active
created: {{NOW}}
---

# Postmortem Rollup

Aggregated lessons across all completed worklogs.  Newest entries first.
Read by the workflow maintainers to decide what to change in the process.

The postmortem skill appends one entry per closed worklog in this format:

```markdown
### <branch-name> — <date>
**Outcome:** merged | abandoned | escalated
**Attempts:** <N>
**Key lesson:** One sentence.
**Details:** 2-3 sentences.
```

---

<!-- Entries appear below this line. -->
""",

    # ── generated documentation ──────────────────────────────────────────

    "docs-generated/_TEMPLATE.md": """\
---
type: documentation
status: draft
created: {{NOW}}
tags: []
---

# <Topic / Feature Name>

## Purpose

What this feature/topic does and why it exists.

## How it works

High-level explanation of the mechanism or architecture.

## Key files

| Path | Role |
|------|------|
| `src/...` | Description |

## Usage examples

```python
# example code
```

## Open questions

- Any unresolved design decisions or known limitations.
""",
}


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _slugify(text: str) -> str:
    """Turn free-form text into a safe, lowercase, hyphen-separated slug."""
    slug = re.sub(r"[^a-zA-Z0-9]+", "-", text.strip()).strip("-").lower()
    return slug or "untitled"


def _utc_stamp() -> str:
    return datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")


def _utc_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


# ---------------------------------------------------------------------------
# Subcommands
# ---------------------------------------------------------------------------

def scaffold(root: Path) -> None:
    """Write the static v2 structure under *root* (the .agentflow/ dir)."""
    now = _utc_iso()
    for relative_path, content in FILES.items():
        file_path = root / relative_path
        file_path.parent.mkdir(parents=True, exist_ok=True)
        file_path.write_text(content.replace("{{NOW}}", now), encoding="utf-8")
        print(f"  created {file_path.relative_to(root.parent)}")


def new_worklog(root: Path, branch_name: str) -> Path:
    """Create ``worklogs/<slug>/SUMMARY.md`` from the template shape."""
    slug = _slugify(branch_name)
    dest = root / "worklogs" / slug
    if dest.exists():
        print(f"worklog already exists: {dest}")
        return dest

    dest.mkdir(parents=True)
    stamp = _utc_stamp()
    now = _utc_iso()

    (dest / "SUMMARY.md").write_text(
        f"---\n"
        f"type: worklog\n"
        f"status: active\n"
        f"branch: {branch_name}\n"
        f"created: {now}\n"
        f"tags: []\n"
        f"---\n\n"
        f"# Worklog: {branch_name}\n\n"
        f"## Status\n\nActive — not started.\n\n"
        f"## Origin prompt\n\n"
        f"<!-- Link to the prompt that started this task. -->\n\n"
        f"## What was done\n\n\n"
        f"## Current stage\n\n\n"
        f"## Outcome\n\n",
        encoding="utf-8",
    )
    print(f"created worklog: {dest}")
    return dest


def new_plan(root: Path, title: str) -> Path:
    """Write a new timestamped implementation plan file under plans/."""
    stamp = _utc_stamp()
    now = _utc_iso()
    slug = _slugify(title)
    dest = root / "plans" / f"{stamp}-{slug}.md"
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_text(
        f"---\n"
        f"type: plan\n"
        f"status: draft\n"
        f"created: {now}\n"
        f"tags: []\n"
        f"---\n\n"
        f"# Plan: {title}\n\n"
        f"## Goal\n\n\n"
        f"## Steps\n\n1. \n\n"
        f"## Files touched\n\n- \n\n"
        f"## Risks\n\n- \n",
        encoding="utf-8",
    )
    print(f"created plan: {dest}")
    return dest


def sync_sources(root: Path) -> None:
    """Clone / pull external docs declared in ``sources.yaml``."""
    sources_file = root / "sources.yaml"
    if not sources_file.exists():
        sys.exit(f"No sources.yaml found at {sources_file}")

    try:
        import yaml  # type: ignore[import-untyped]
    except ImportError:
        sys.exit(
            "sync-sources requires PyYAML.  Install it with:\n"
            "  pip install pyyaml"
        )

    data = yaml.safe_load(sources_file.read_text(encoding="utf-8"))
    entries = data.get("sources") if data else None
    if not entries:
        print("sources.yaml has no entries (or all are commented out). Nothing to sync.")
        return

    cache_dir = root / SOURCES_CACHE
    cache_dir.mkdir(parents=True, exist_ok=True)

    for entry in entries:
        name = entry["name"]
        repo = entry["repo"]
        ref = entry.get("ref", "main")
        sparse_paths = entry.get("sparse_paths", [])
        target_dir = entry.get("target_dir", f"docs-generated/{name}")

        clone_dir = cache_dir / name
        print(f"\n── {name} ({repo} @ {ref})")

        if clone_dir.exists():
            # Pull latest
            print(f"  pulling latest...")
            subprocess.run(
                ["git", "-C", str(clone_dir), "fetch", "--depth=1", "origin", ref],
                check=True,
            )
            subprocess.run(
                ["git", "-C", str(clone_dir), "checkout", f"origin/{ref}"],
                check=True,
                capture_output=True,
            )
        else:
            # Fresh sparse clone
            print(f"  cloning (sparse, shallow)...")
            subprocess.run(
                [
                    "git", "clone",
                    "--depth=1",
                    "--filter=blob:none",
                    "--sparse",
                    "--branch", ref,
                    repo,
                    str(clone_dir),
                ],
                check=True,
            )
            if sparse_paths:
                subprocess.run(
                    ["git", "-C", str(clone_dir), "sparse-checkout", "set"]
                    + sparse_paths,
                    check=True,
                )

        # Copy checked-out files into target_dir
        dest = root / target_dir
        if dest.exists():
            shutil.rmtree(dest)
        dest.mkdir(parents=True, exist_ok=True)

        for sp in sparse_paths or ["."]:
            src = clone_dir / sp
            if not src.exists():
                print(f"  warning: sparse path {sp!r} not found, skipping")
                continue
            if src.is_dir():
                shutil.copytree(src, dest / sp, dirs_exist_ok=True)
            else:
                shutil.copy2(src, dest / src.name)
            print(f"  copied {sp} → {target_dir}/{sp}")

    print("\nsync complete.")


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------

def _resolve_root(target_repo_dir: str) -> Path:
    return Path(target_repo_dir).resolve() / ROOT_NAME


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Scaffold / manage the .agentflow/ workflow layer."
    )
    sub = parser.add_subparsers(dest="command", required=True)

    p_init = sub.add_parser("init", help="Create the .agentflow/ structure.")
    p_init.add_argument("target_repo_dir", nargs="?", default=".")

    p_wl = sub.add_parser("new-worklog", help="Create a per-branch worklog.")
    p_wl.add_argument("branch_name")
    p_wl.add_argument("target_repo_dir", nargs="?", default=".")

    p_plan = sub.add_parser("new-plan", help="Write a new timestamped plan.")
    p_plan.add_argument("title")
    p_plan.add_argument("target_repo_dir", nargs="?", default=".")

    p_sync = sub.add_parser(
        "sync-sources",
        help="Clone / pull external docs from sources.yaml.",
    )
    p_sync.add_argument("target_repo_dir", nargs="?", default=".")

    args = parser.parse_args()
    root = _resolve_root(args.target_repo_dir)

    if args.command == "init":
        root.mkdir(parents=True, exist_ok=True)
        scaffold(root)
        print(f"\nDone. {len(FILES)} files written under {root}")

    elif args.command == "new-worklog":
        if not root.exists():
            sys.exit(f"{root} does not exist — run `init` first.")
        new_worklog(root, args.branch_name)

    elif args.command == "new-plan":
        if not root.exists():
            sys.exit(f"{root} does not exist — run `init` first.")
        new_plan(root, args.title)

    elif args.command == "sync-sources":
        if not root.exists():
            sys.exit(f"{root} does not exist — run `init` first.")
        sync_sources(root)


if __name__ == "__main__":
    main()