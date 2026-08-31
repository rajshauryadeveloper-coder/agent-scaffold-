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

    # ──── core ────────────────────────────────────────────────────────────

    # ── AGENTFLOW.md ─────────────────────────────────────────────────
    "AGENTFLOW.md": """\
---
type: entrypoint
status: active
created: 2026-08-31T16:23:00Z
---

# AgentFlow Catalog & Entrypoint

*The central directory of all agent behaviors, context, and conventions for this repository.*

## Quick-Start

To kick off an agentic workflow:
1. **Read Context**: Review `AGENT_CONTEXT.md` to understand the project architecture.
2. **Understand Workflow**: Review `WORKFLOW.md` to see the permitted state transitions.
3. **Pick a Prompt**: Select or write a prompt in `prompts/` (e.g., `prompts/add_auth.md`).
4. **Run a Skill**: Execute the initial skill to start the chain.
   ```bash
   agy run .agentflow/skills/plan/SKILL.md --prompt=.agentflow/prompts/add_auth.md
   ```
5. **Monitor**: Watch the agent create a worklog and progress through the chained skills until the objective is met.

## Directory Layout

```text
.agentflow/
├── skills/
│   ├── plan/        # Generates _TEMPLATE.md plans
│   ├── research/    # Explores unfamiliar codebase/API
│   ├── implement/   # Writes code and updates worklogs
│   ├── test/        # Runs tests and reports coverage
│   ├── debug/       # Investigates complex test failures
│   ├── review/      # Analyzes code for quality and style
│   ├── document/    # Updates inline docs and docs-generated/
│   └── postmortem/  # Logs learnings from task execution
├── plans/           # Where the plan skill outputs
├── prompts/         # Where users put task requests
├── worklogs/        # Where execution state is tracked
├── docs-generated/  # Where the document skill outputs
└── postmortems/     # Where the review skill logs outcomes
```

## Configuration

The workflow engine enforces strict limits to prevent runaway execution.

```yaml
limits:
  max_attempts_per_stage: 3      # Fails task if a single stage loops more than this
  max_total_workflow_steps: 15   # Hard cap on total skill transitions per task
  escalation_timeout_hours: 24   # How long to wait for human input on escalation
```

- **`max_attempts_per_stage`**: If the test skill fails 3 times and kicks back to implement, the task escalates to a human on the 4th failure.
- **`max_total_workflow_steps`**: Prevents infinite ping-pong between `implement` -> `test` -> `implement` -> `review` across the entire lifecycle.
- **`escalation_timeout_hours`**: Ensures stalled tasks are eventually purged or reviewed.

## Skill Catalog

| Skill | Trigger | Next (chain_to) | Scripts Folder |
| --- | --- | --- | --- |
| `plan` | Manual (`agy run`) | `skills/implement/SKILL.md` | `skills/plan/scripts/` |
| `research` | Before implementation when unfamiliar | `skills/implement/SKILL.md` | `skills/research/scripts/` |
| `implement` | Triggered by `plan` or `research` | `skills/test/SKILL.md` | `skills/implement/scripts/` |
| `test` | Triggered by `implement` | `skills/review/SKILL.md` | `skills/test/scripts/` |
| `debug` | When tests fail and root cause unclear | `skills/implement/SKILL.md` | `skills/debug/scripts/` |
| `review` | Triggered by `test` | `None` (Merge/Escalate) | `skills/review/scripts/` |
| `document` | Optional side-chain | `None` | `skills/document/scripts/` |

## Conventions

- **File Granularity**: One file per concept. Do not merge plans, prompts, and worklogs into a single mega-file.
- **Frontmatter**: Every markdown file in `.agentflow/` must begin with YAML frontmatter containing at least `type`, `status`, and `created`.
- **Attempt Naming**: When skills create artifacts, suffix them with the attempt number (e.g., `coverage_report_v2.md`).
- **Progressive Disclosure**: High-level summaries belong in `WORKLOG.md`. Detailed trace logs belong in `worklogs/attempts/`.

## Adding New Skills

1. **Create the Folder**: `mkdir -p .agentflow/skills/<new_skill>/scripts/` (Scripts can be `.sh` OR `.py` based on preference).
2. **Define the Skill**: Create `.agentflow/skills/<new_skill>/SKILL.md`. Fill out the frontmatter, including `chain_to` if it should trigger another skill automatically.
3. **Register**: Add a row to the Skill Catalog table in this file (`AGENTFLOW.md`).
""",

    # ── README.md ────────────────────────────────────────────────────
    "README.md": """\
# Welcome to AgentFlow

**If you are a human developer, start here!**

This `.agentflow/` directory contains the workflow rules and context for your AI coding agent.

## Where to start

1. **Configure your project context:**
   Open `AGENT_CONTEXT.md` and fill in the placeholders. Tell the agent what framework you use, how to run your tests, and any architectural rules it must follow.

2. **Write a task:**
   Go to the `prompts/` folder and create a new markdown file (e.g., `my-feature.md`). Describe exactly what you want the agent to build.

3. **Deploy the agent:**
   Open your AI agent (like Antigravity, Cline, OpenHands, or Aider) and give it this initial prompt:
   > "Please read `.agentflow/AGENTFLOW.md` to understand your workflow, and then execute the task described in `.agentflow/prompts/my-feature.md`."

## How it works

The agent will read `AGENTFLOW.md` which acts as its instruction manual. It will then automatically route itself through the `skills/` (planning, implementing, testing) and document its progress inside the `worklogs/` folder.

If the agent gets stuck or fails a test, it will use the rules defined in `WORKFLOW.md` to retry or escalate the issue back to you.
""",

    # ── WORKFLOW.md ──────────────────────────────────────────────────
    "WORKFLOW.md": """\
---
type: workflow
status: active
created: 2026-08-31T16:23:00Z
---

# Agent Workflow Engine

*The state machine governing agent execution, transitions, and limits.*

## Stage Sequence

```ascii
[START] --> (Plan) --> (Implement) <--> (Test)
                                          |
                                          v
                                       (Review)
                                          |
                              +-----------+-----------+
                              |                       |
                              v                       v
                          [MERGE]                [ESCALATE]
```

## Transitions

| From Stage | To Stage | Trigger / Condition | Concrete Example |
| --- | --- | --- | --- |
| `Plan` | `Implement` | Plan approved/completed | Agent creates `plans/add_auth.md`, user approves, agent triggers `implement`. |
| `Implement` | `Test` | Code written & compiled | Agent finishes `auth.py`, runs `pytest`, triggers `test` skill for deep analysis. |
| `Test` | `Implement` | Tests fail | `test` skill finds failing `test_auth.py`, increments attempt in worklog, chains back to `implement`. |
| `Test` | `Review` | Tests pass | Coverage hits 90%, agent triggers `review` skill for style checks. |
| `Review` | `Implement` | Linter/Style fails | `flake8` fails, agent logs failure, chains back to `implement` to fix spacing. |
| `Review` | `Merge` | Final approval | Clean code, agent creates PR, marks state as `MERGING`. |
| *Any* | `Escalate` | Max retries reached | `implement` fails tests 3 times, agent sets status to `ESCALATED`. |

*Note: The `research` skill can optionally precede `implement` when the codebase or API is unfamiliar. The `debug` skill can be invoked when test failures are non-trivial and the root cause is unclear.*

## Retry Limits

| Metric | Limit | Consequence of Exceeding |
| --- | --- | --- |
| `max_attempts_per_stage` | 3 | Task moves to `ESCALATED`. Human intervention required to fix the logic flaw the agent cannot resolve. |
| `max_workflow_steps` | 15 | Task moves to `ESCALATED`. Prevents infinite loops. |
| `max_parallel_tasks` | 4 | Additional tasks queue up until a slot is free. |

## How Chaining Works

AgentFlow orchestrates execution by reading the `chain_to` field in the frontmatter of each `SKILL.md` file.
When a skill completes its objective successfully, the agent looks at `chain_to` and automatically invokes the next skill.
For instance, if `skills/test/SKILL.md` has `chain_to: skills/review/SKILL.md`, passing the tests automatically triggers the review process. If the tests fail, the agent overrides the chain and invokes `skills/implement/SKILL.md` to fix the code, incrementing the attempt counter in the worklog.

## Parallel Dispatch

Agents can dispatch multiple independent tasks concurrently using the following YAML schema in their worklog or plan:

```yaml
dispatch:
  - task_id: T1
    skill: implement
    prompt: "Update frontend components"
    depends_on: []
  - task_id: T2
    skill: implement
    prompt: "Update backend API"
    depends_on: []
  - task_id: T3
    skill: test
    prompt: "Integration test T1 and T2"
    depends_on: [T1, T2]
```
*Usage Note*: Parallel dispatch is best for isolated sub-tasks (e.g., independent microservices). Shared state (like a single database schema file) should be handled serially.

## Dispatch Rules

1. Tasks with empty `depends_on` lists run immediately.
2. Dependent tasks block until all prerequisites hit `COMPLETED`.
3. If any prerequisite hits `ESCALATED` or `FAILED`, dependent tasks are marked `ABORTED`.

**Concrete Example:**
In a 3-task DAG, Task A (Database Schema) and Task B (Frontend UI) have no dependencies and run in parallel. Task C (API Integration) depends on `[A, B]`. Task C waits. If Task A fails and escalates, Task C is aborted immediately.

## DAG Resolution Algorithm

1. Scan all tasks in the dispatch block.
2. Identify tasks where `status == PENDING` and all `depends_on` tasks have `status == COMPLETED`.
3. Launch these tasks in parallel, up to `max_parallel_tasks`.
4. Monitor task execution. Upon completion, update task status in the worklog.
5. Loop back to step 1 until all tasks are `COMPLETED` or `ABORTED`/`ESCALATED`.

## Escalation

When a task exceeds its retry limits or encounters an unrecoverable error, the agent MUST explicitly escalate. The agent will:
1. Update the `Current Stage` in `WORKLOG.md` to `escalated`.
2. Write a clear summary of the blockage in the `What Was Done` section, including specific error messages, the failed skill, and what was attempted so far.
3. Stop execution and notify the user via the chat interface.
""",

    # ── AGENT_CONTEXT.md ─────────────────────────────────────────────
    "AGENT_CONTEXT.md": """\
---
type: context
status: active
created: 2026-08-31T16:23:00Z
---

# Agent Context
> **INSTRUCTIONS FOR HUMANS:** Fill this in once per project. Agents read this file at the start of every task to understand the environment, stack, and rules of engagement.

## Project Overview
<!-- Describe the project's purpose, target audience, and core domain in 2-3 sentences. -->
This is a standard web application built to serve user requests and manage data. It uses a modern stack optimized for developer experience and performance.

## Repository Layout
<!-- NOTE: Update these paths to match your actual repository structure! -->

| Path | Role / Content |
| --- | --- |
| `src/` | Main application source code |
| `tests/` | Unit and integration test suites |
| `docs/` | User and developer documentation |
| `scripts/` | Utility scripts for CI/CD and DB migrations |
| `.agentflow/` | Agent scaffolding, worklogs, and skills |

## Build & Test Commands
<!-- Pick the relevant section for your stack and delete the rest. Adjust commands as needed. -->

**Python / FastAPI / Pytest**
- **Install**: `pip install -r requirements.txt` or `poetry install`
- **Run**: `uvicorn src.main:app --reload`
- **Test**: `pytest tests/ --cov=src`
- **Lint**: `flake8 src/ tests/ && black --check src/ tests/`

**Node.js / React / Jest**
- **Install**: `npm install`
- **Run**: `npm run dev`
- **Test**: `npm run test`
- **Lint**: `npm run lint`

## Tech Stack
- **Language**: Python 3.11+ (or TS/JS)
- **Framework**: FastAPI (or React/Next.js)
- **Test Runner**: Pytest (or Jest)
- **Linter/Formatter**: Flake8 & Black (or ESLint & Prettier)

## Agent Working Rules
1. **No Silent Failures**: If a command fails, log the exact stderr and do not pretend it succeeded.
2. **Atomic Commits**: Group logical changes together. Do not commit half-written functions.
3. **Test First**: Write or update tests before modifying core business logic.
4. **Respect existing style**: Match the indentation, naming conventions, and docstring formats of surrounding code.
5. **Update Documentation**: If you change an API or core behavior, update the relevant files in `docs/`.
6. **Limit Scope**: Only edit files necessary to complete the prompt. Do not perform drive-by refactoring.

## Escalation Contacts
- **Primary Reviewer**: @DevLead (Slack channel #engineering-help)
- **When to escalate**: If tests fail 3 times in a row, if a core dependency needs upgrading, or if the requirements are fundamentally ambiguous.

## External Dependencies
<!-- List external APIs, databases, or services the app relies on -->
- PostgreSQL (Primary Data Store)
- Redis (Caching and Session Management)
- AWS S3 (Asset Storage)
- Stripe API (Billing)
""",


    # ──── sources ─────────────────────────────────────────────────────────

    # ── sources.yaml ─────────────────────────────────────────────────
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


    # ──── gitignore ───────────────────────────────────────────────────────

    # ── .gitignore ───────────────────────────────────────────────────
    ".gitignore": """\
# Cloned external sources (re-created by sync-sources)
.sources/

# Large worklog artifacts
worklogs/*/artifacts/*.diff
worklogs/*/artifacts/*.log
worklogs/*/artifacts/*.patch
""",


    # ──── plans ───────────────────────────────────────────────────────────

    # ── plans/_TEMPLATE.md ───────────────────────────────────────────
    "plans/_TEMPLATE.md": """\
---
type: plan
status: draft
created: 2026-08-31T16:40:51Z
tags: []
---

# Plan: [Insert Title Here]

## Goal
<!-- A single sentence describing the ultimate objective of this plan. -->
Implement [Feature X] to allow [User Persona] to [Action] successfully.

## Context
<!-- 2-3 sentences explaining why this change is needed and the background. -->
Currently, the system lacks the ability to [Current Limitation]. This feature is requested by [Stakeholder/Issue #] to resolve [Specific Problem]. Adding this will improve [Metric/Experience].

## Scope
**IS IN SCOPE:**
- Modifying the core logic in `src/module.py`
- Adding unit tests for the new functionality
- Updating API documentation

**IS NOT IN SCOPE:**
- Refactoring the entire database schema
- Updating frontend UI components (handled in a separate task)
- Migrating to a new framework

## Implementation Steps
1. **Setup & Verification**
   - Verify local environment and current test baseline.
2. **Core Implementation**
   - Create new functions in `src/module.py`.
   - Wire up the new dependencies.
3. **Testing**
   - Write unit tests in `tests/test_module.py` for happy paths.
   - Write edge case tests for failures.
4. **Documentation**
   - Update `docs/api.md` to reflect new parameters.

## Files Touched

| Path | Change Type | Risk Level | Why |
| --- | --- | --- | --- |
| `src/module.py` | Modify | Medium | Adding core logic. |
| `tests/test_module.py` | Add | Low | Adding test coverage. |
| `docs/api.md` | Modify | Low | Updating user docs. |

## Risk Matrix

| Risk | Likelihood | Impact | Mitigation |
| --- | --- | --- | --- |
| Breaking existing API contracts | Low | High | Ensure all current unit tests pass before and after modifications. |
| Performance degradation | Medium | Medium | Benchmark the new logic and use efficient data structures. |

## Definition of Done
- [ ] Core feature implemented as per requirements.
- [ ] All new code has > 85% test coverage.
- [ ] Linter and formatter checks pass cleanly.
- [ ] Documentation is updated.
- [ ] Worklog status updated to `MERGING` or `MERGED`.

## Open Questions
- What should the exact error message be when [Edge Case] occurs?
- Do we need to support legacy data formats during this update?
""",


    # ──── prompts ─────────────────────────────────────────────────────────

    # ── prompts/_EXAMPLE.md ──────────────────────────────────────────
    "prompts/_EXAMPLE.md": """\
---
type: prompt
status: pending
created: 2026-08-31T16:23:00Z
tags: [example, auth]
---

# Add JWT Authentication Middleware

## Task
Implement a custom JWT authentication middleware for our FastAPI application. This middleware should intercept incoming requests, validate the JWT token in the `Authorization` header, and inject the authenticated user's context into the request state for downstream handlers to use.

## Constraints
1. **No breaking changes**: Must not break existing open (unauthenticated) routes.
2. **Tech Stack**: Must strictly use `PyJWT` for token validation, matching the `AGENT_CONTEXT.md` stack.
3. **Test Coverage**: Must add comprehensive unit tests for both valid and invalid token scenarios.
4. **Performance**: Token decoding should be fast; avoid unnecessary database lookups within the middleware if possible.
5. **Style**: Follow existing `flake8` and `black` formatting rules.

## Starting Points
- `src/middleware/auth.py`: This file doesn't exist yet, create it here.
- `src/main.py`: You will need to attach the new middleware to the FastAPI app instance here.
- `tests/test_middleware.py`: Add your test cases here.
- `requirements.txt`: Ensure `PyJWT` is listed.

## Acceptance Criteria
- [ ] Middleware extracts the token from the `Authorization: Bearer <token>` header.
- [ ] Requests missing the header on protected routes return a `401 Unauthorized`.
- [ ] Requests with expired or invalid tokens return a `401 Unauthorized` with a specific error message.
- [ ] Requests with valid tokens have `request.state.user` populated with the decoded token payload.
- [ ] Unauthenticated routes (like `/health` or `/docs`) still function normally.
- [ ] At least 4 unit tests are added covering happy path, missing token, expired token, and invalid signature.
- [ ] `docs/auth.md` is updated to describe how to generate and use the token in local development.

## Out of Scope
- Implementing the login endpoint that *generates* the JWT (assume another service or endpoint handles this).
- Adding role-based access control (RBAC) or granular permissions (just authentication, not authorization).
- Database schema changes.
""",


    # ──── worklogs ────────────────────────────────────────────────────────

    # ── worklogs/_TEMPLATE.md ────────────────────────────────────────
    "worklogs/_TEMPLATE.md": """\
---
type: worklog
status: active
branch: <branch-name>
created: 2026-08-31T16:40:51Z
tags: []
---

# Worklog: [Insert Task Title]

> **NOTE:** Sub-directories `attempts/` and `artifacts/` are created on demand by skill scripts to store detailed execution traces, test outputs, and diffs. Do not put massive logs directly in this file.

## Status
**active** - Not started. (Valid states: active, paused, completed, abandoned, escalated)

## Origin Prompt
[Link to Prompt File](../prompts/your_prompt.md)

## Plan
[Link to Plan File](../plans/your_plan.md)

## Current Stage
**implement**
*(Valid stages: plan | implement | test | review | merging | merged | abandoned | escalated)*

## What Was Done
*(Updated by each skill's `post_complete.sh` or by the agent directly before chaining)*

- **[YYYY-MM-DD HH:MM]** Initiated plan skill. Created initial scaffold and scope.
- **[YYYY-MM-DD HH:MM]** Transitioned to implement. Writing core modules.
- *(Agent: append chronological updates here...)*

## Metrics

| Stage | Attempts | Outcome | Notes |
| --- | --- | --- | --- |
| `plan` | 1 | Success | Plan approved automatically. |
| `implement` | 2 | Ongoing | First attempt failed linting, retrying. |
| `test` | 0 | Pending | - |
| `review` | 0 | Pending | - |

## Outcome
*(To be filled when task is completed or escalated)*
**[Pending / Merged / Escalated]**
Brief summary of the final state, root cause of escalation, or success metrics.

## Artifacts
*(Link to files generated during execution)*
- [Initial Diff](artifacts/initial_implementation.patch)
- [Test Coverage Report](artifacts/coverage_run_1.txt)
- [Review Notes](artifacts/review_feedback.md)
""",


    # ──── postmortems ─────────────────────────────────────────────────────

    # ── postmortems/ROLLUP.md ────────────────────────────────────────
    "postmortems/ROLLUP.md": """\
---
type: rollup
status: active
created: 2026-08-31T16:23:00Z
---

# Postmortem & Learnings Rollup

*A continuous log of completed tasks, failures, and agent learnings to improve future iterations.*

## Format for Entries

```markdown
### [YYYY-MM-DD] Task Title
- **Branch/Worklog:** `branch-name` / [Worklog Link](../worklogs/task_worklog.md)
- **Outcome:** [Merged | Escalated | Abandoned]
- **Attempts:** [Number of implement/test cycles]
- **Key Lesson:** [1-2 sentences on what the agent learned, what failed, or what could be optimized next time]
```

---

### [2026-08-25] Add JWT Authentication Middleware
- **Branch/Worklog:** `feature/add-auth` / [Worklog Link](../worklogs/add_auth_middleware.md)
- **Outcome:** Merged
- **Attempts:** 3
- **Key Lesson:** The agent initially failed because it mocked the `PyJWT` decode function incorrectly in `test_middleware.py`. It learned that it must ensure test mocks align strictly with the external library's actual exception hierarchy (e.g., catching `jwt.ExpiredSignatureError` specifically rather than a generic Exception). Future authentication tasks should reference these mock structures.

<!--
Agents: Append new entries ABOVE this comment block, keeping the most recent entries at the top. Use the format specified above.
-->
""",


    # ──── docs-generated ──────────────────────────────────────────────────

    # ── docs-generated/_TEMPLATE.md ──────────────────────────────────
    "docs-generated/_TEMPLATE.md": """\
---
type: documentation
status: draft
created: 2026-08-31T16:40:51Z
tags: []
---

> **NOTE:** This documentation is generated and maintained by the Document skill — see `.agentflow/skills/document/SKILL.md`. Manual edits may be overwritten during the next documentation pass.

# System Documentation: [System / Module Name]

## Purpose
<!-- High-level description of what this module does and why it exists. -->
This module is responsible for [Primary Functionality]. It abstracts the complexity of [Underlying System] and provides a clean interface for [Consumers].

## How It Works
<!-- High-level mechanism or architecture diagram/description. -->
The system utilizes a pub-sub architecture. Incoming requests are placed on a message queue, processed asynchronously by worker nodes, and results are cached for subsequent rapid retrieval. State is persisted to the primary datastore eventually.

## Key Files

| Path | Role |
| --- | --- |
| `src/core/dispatcher.py` | Routes incoming messages to appropriate handlers. |
| `src/workers/base.py` | Abstract base class defining the worker interface. |
| `src/config/settings.py` | Environment variable parsing and defaults. |

## Usage Examples

```python
# Initialize the client
client = SystemClient(api_key="your_key")

# Submit a job
job_id = client.submit_task(
    payload={"data": "example"},
    priority="high"
)

# Wait for completion
result = client.wait_for_result(job_id, timeout=30)
print(result)
```

## Configuration

| Option | Type | Default | Description |
| --- | --- | --- | --- |
| `WORKER_COUNT` | int | `4` | Number of concurrent processing threads. |
| `CACHE_TTL` | int | `3600` | Time in seconds to keep results in Redis. |
| `ENABLE_TRACING` | bool | `false` | If true, emits OpenTelemetry traces. |

## Architecture Decision Records (ADR)
For historical context on why we chose this specific message queue, please refer to:
[ADR-005: Selecting Message Broker](../docs/adrs/005-message-broker.md)

## Open Questions
- How does the system handle network partitions between the workers and the cache?
- Do we need to implement exponential backoff for database retries?
""",


    # ─────────────────────────────────────────── skills ────

    # ── skill: research ──────────────────────────────────────────────

    # ── skills/research/SKILL.md ─────────────────────────────────────
    "skills/research/SKILL.md": """\
---
type: skill
name: research
version: 1.0.0
status: active
created: 2026-08-31T16:23:00Z
chain_to: implement
chain_on_failure: null
tags: [research, investigation, planning]
---

# Research Skill

The research skill is invoked BEFORE implementation when the agent needs to investigate an unfamiliar codebase area, external API, third-party library, or architectural pattern. It produces a structured research brief that feeds directly into the implementation plan.

## Routing & Reference Table

Load these references only when needed based on the research context:
- **Investigating unfamiliar codebase**: Read `references/codebase_mapping.md`

## When to Invoke

- Orchestrator or human explicitly requests a research pass before implementation
- Implement skill is blocked because the agent lacks critical knowledge (unknown API, unfamiliar library, ambiguous architecture)
- A new external dependency is being introduced for the first time

## Inputs

| Source | Description |
|--------|-------------|
| `prompts/<file>.md` | The task description defining what needs researching |
| `AGENT_CONTEXT.md` | Project tech stack and constraints |
| `plans/<timestamp>-<slug>.md` | Current plan (if exists) with open questions |
| External Sources | External documentation / source code / API docs (fetched by scripts) |

## Hook Scripts

| Script | Language | Run command | Purpose |
|--------|----------|-------------|---------|
| `gather_context.sh` | bash | `bash scripts/gather_context.sh` | Scans codebase for relevant patterns (grep, find, git log) |
| `fetch_docs.py` | python | `python3 scripts/fetch_docs.py --topic <topic>` | Fetches external docs or reads local files into a research buffer |
| `write_brief.py` | python | `python3 scripts/write_brief.py --output <path>` | Structures findings into a research brief markdown file |

> *Note: Scripts can be .sh or .py — swap the implementation to match your project preference.*

## Steps

1. Run pre-check: define the research question clearly (what specific gap does this research address?)
2. Run `bash scripts/gather_context.sh` to scan local codebase for existing patterns, prior art, related tests
3. Run `python3 scripts/fetch_docs.py` to retrieve external docs (API specs, library README, changelog)
4. Analyze findings against the task requirements
5. Identify: constraints, risks, recommended approach, and 2-3 implementation options
6. Run `python3 scripts/write_brief.py` to produce a structured research brief
7. Update the plan file with findings and resolved questions
8. Signal chain to **implement**

## Pre-Check

- [ ] A clear research question is defined (what are we investigating?)
- [ ] The relevant prompt or plan file is readable
- [ ] At least one of: codebase access or external doc URL is available

## Post-Complete

- `worklogs/<branch>/artifacts/research-<timestamp>.md` — the research brief is created and populated
- Plan file updated with resolved open questions and recommended approach
- `SUMMARY.md` current stage updated to `implement`

## On Failure

(When research is inconclusive)
- Document what was investigated and what remains unknown
- Escalate to human with specific questions via worklog
- DO NOT proceed to implement with unresolved blockers

## Chain

- **On success** → implement
- **On inconclusive** → escalate (write to worklog, set status: escalated)

## Outputs

- `worklogs/<branch>/artifacts/research-<timestamp>.md`
- Updated plan file
- Updated `SUMMARY.md`
""",

    # ── skills/research/scripts/fetch_docs.py ────────────────────────
    "skills/research/scripts/fetch_docs.py": """\
#!/usr/bin/env python3
from __future__ import annotations

import argparse
import os
import re
import sys
import time
import urllib.request
import urllib.error
from datetime import datetime

def strip_html_tags(text: str) -> str:
    \"\"\"Removes HTML tags from a string using regex.\"\"\"
    clean = re.compile('<.*?>')
    return re.sub(clean, '', text)

def fetch_url(url: str) -> str | None:
    \"\"\"Fetches a URL and returns the text content, stripping HTML tags.\"\"\"
    try:
        req = urllib.request.Request(
            url,
            headers={'User-Agent': 'AgentFlow-Research/1.0'}
        )
        with urllib.request.urlopen(req, timeout=10) as response:
            content = response.read().decode('utf-8')
            text = strip_html_tags(content)
            # Take only the first 200 lines to prevent context bloat
            lines = text.splitlines()[:200]
            return '\n'.join(lines)
    except urllib.error.URLError as e:
        print(f"Warning: Failed to fetch {url} - {e}")
        return None
    except Exception as e:
        print(f"Warning: Unexpected error fetching {url} - {e}")
        return None

def fetch_file(filepath: str) -> str | None:
    \"\"\"Reads content from a local file.\"\"\"
    if not os.path.exists(filepath):
        print(f"Warning: Local file not found - {filepath}")
        return None
    try:
        with open(filepath, 'r', encoding='utf-8') as f:
            return f.read()
    except Exception as e:
        print(f"Warning: Failed to read file {filepath} - {e}")
        return None

def main() -> None:
    parser = argparse.ArgumentParser(description="Fetch documentation for research")
    parser.add_argument('--topic', required=True, help="The research topic")
    parser.add_argument('--url', help="URL to fetch documentation from")
    parser.add_argument('--file', help="Local file to read documentation from")
    parser.add_argument('--output', required=True, help="Output path for fetched docs")
    args = parser.parse_args()

    content = None
    source = "Unknown"

    if args.url:
        print(f"Fetching from URL: {args.url}")
        content = fetch_url(args.url)
        source = args.url
    elif args.file:
        print(f"Fetching from File: {args.file}")
        content = fetch_file(args.file)
        source = args.file
    else:
        print("Warning: Neither --url nor --file provided. Exiting.")
        sys.exit(0)

    if not content:
        # Exit 0 so we don't break the agent chain on network/missing file issues
        sys.exit(0)

    # Ensure output directory exists
    os.makedirs(os.path.dirname(args.output), exist_ok=True)

    timestamp = datetime.utcnow().isoformat() + "Z"

    with open(args.output, 'w', encoding='utf-8') as f:
        f.write(f"---\n")
        f.write(f"source: {source}\n")
        f.write(f"topic: {args.topic}\n")
        f.write(f"fetched_at: {timestamp}\n")
        f.write(f"---\n\n")
        f.write(content)

    print(f"Successfully wrote fetched docs to: {args.output}")

if __name__ == '__main__':
    main()
""",

    # ── skills/research/scripts/gather_context.sh ────────────────────
    "skills/research/scripts/gather_context.sh": """\
#!/usr/bin/env bash
set -euo pipefail

# gather_context.sh
# Scans the local codebase for existing patterns, prior art, and related tests
# matching the given research topic.

# Default environment variables
AGENTFLOW_ROOT="${AGENTFLOW_ROOT:-.}"
BRANCH="${BRANCH:-main}"
OUTPUT_DIR="${OUTPUT_DIR:-worklogs/$BRANCH/scratch}"
MAX_RESULTS="${MAX_RESULTS:-20}"

if [ -z "${TOPIC:-}" ]; then
    echo "Error: TOPIC environment variable must be set."
    exit 1
fi

# Ensure output directory exists
mkdir -p "$OUTPUT_DIR"

TIMESTAMP=$(date +%s)
OUTPUT_FILE="$OUTPUT_DIR/context-${TIMESTAMP}.txt"

echo "Gathering context for topic: $TOPIC" > "$OUTPUT_FILE"
echo "=========================================" >> "$OUTPUT_FILE"

# Step 1: Recent git commits related to the topic
echo "-> Checking git log for relevant commits..."
echo "[Recent Commits]" >> "$OUTPUT_FILE"
if git rev-parse --git-dir > /dev/null 2>&1; then
    git log --oneline -20 --grep="$TOPIC" -i >> "$OUTPUT_FILE" || echo "No commits found." >> "$OUTPUT_FILE"
else
    echo "Not a git repository, skipping git log." >> "$OUTPUT_FILE"
fi
echo "" >> "$OUTPUT_FILE"

# Step 2: Codebase files mentioning the topic
echo "-> Searching codebase for topic mentions..."
echo "[Code Matches]" >> "$OUTPUT_FILE"
# grep through common source file types, limit to MAX_RESULTS
grep -r --include="*.py" --include="*.ts" --include="*.go" -l -i "$TOPIC" "$AGENTFLOW_ROOT" 2>/dev/null | head -n "$MAX_RESULTS" >> "$OUTPUT_FILE" || echo "No code matches found." >> "$OUTPUT_FILE"
echo "" >> "$OUTPUT_FILE"

# Step 3: Identify potential test files
echo "-> Identifying related test files..."
echo "[Test Files]" >> "$OUTPUT_FILE"
grep -r --include="*test*.py" --include="*test*.ts" --include="*test*.go" --include="*spec*.ts" -l -i "$TOPIC" "$AGENTFLOW_ROOT" 2>/dev/null | head -n "$MAX_RESULTS" >> "$OUTPUT_FILE" || echo "No test matches found." >> "$OUTPUT_FILE"
echo "" >> "$OUTPUT_FILE"

echo "Context gathering complete."
echo "Output saved to: $OUTPUT_FILE"
""",

    # ── skills/research/scripts/write_brief.py ───────────────────────
    "skills/research/scripts/write_brief.py": """\
#!/usr/bin/env python3
from __future__ import annotations

import argparse
import os
import time
from datetime import datetime
from glob import glob

def get_default_output_path(branch: str) -> str:
    \"\"\"Generates the default path for the research brief.\"\"\"
    timestamp = int(time.time())
    directory = os.path.join("worklogs", branch, "artifacts")
    os.makedirs(directory, exist_ok=True)
    return os.path.join(directory, f"research-{timestamp}.md")

def gather_sources(output_dir: str) -> list[str]:
    \"\"\"Finds all context and fetched doc files in the output directory.\"\"\"
    if not os.path.exists(output_dir):
        return []

    sources = []
    # Collect gather_context outputs
    for f in glob(os.path.join(output_dir, "context-*.txt")):
        sources.append(f)

    # Collect fetch_docs outputs (assuming they are saved nearby)
    for f in glob(os.path.join(output_dir, "fetched-*.md")):
        sources.append(f)

    return sources

def main() -> None:
    parser = argparse.ArgumentParser(description="Generate structure for a research brief")
    parser.add_argument('--branch', default="main", help="Current branch name")
    parser.add_argument('--topic', required=True, help="The research topic")
    parser.add_argument('--output', help="Custom output path (optional)")
    args = parser.parse_args()

    output_path = args.output
    if not output_path:
        output_path = get_default_output_path(args.branch)
    else:
        os.makedirs(os.path.dirname(output_path), exist_ok=True)

    timestamp = datetime.utcnow().isoformat() + "Z"

    # Optional: could read sources to inject them, for now we just create the skeleton
    scratch_dir = os.path.join("worklogs", args.branch, "scratch")
    sources = gather_sources(scratch_dir)
    sources_text = "\n".join([f"- {s}" for s in sources]) if sources else "- No local source files provided."

    brief_content = f\"\"\"---
type: artifact
kind: research-brief
topic: {args.topic}
created: {timestamp}
---

# Research Brief: {args.topic}

## Research Question
*What specific gap does this research address?*
[To be filled by agent]

## Findings
*Summary of facts, constraints, and observations discovered during research.*
[To be filled by agent]

## Implementation Options
*Potential paths forward based on findings.*
1. [Option 1]
2. [Option 2]
3. [Option 3]

## Recommended Approach
*The selected option and why it is the best fit.*
[To be filled by agent]

## Risks & Unknowns
*What could go wrong? What do we still not know?*
[To be filled by agent]

## Sources
*Files and URLs investigated during this research phase.*
{sources_text}
\"\"\"

    with open(output_path, 'w', encoding='utf-8') as f:
        f.write(brief_content)

    print(output_path)

if __name__ == '__main__':
    main()
""",

    # ── skills/research/references/codebase_mapping.md ───────────────
    "skills/research/references/codebase_mapping.md": """\
---
type: reference
skill: research
status: active
---

# Codebase Mapping Guide

Use this guide when stepping into an unfamiliar codebase or a module you haven't touched before. Effective codebase mapping reduces regressions and prevents "blind spot" architectural mistakes.

## Orientation Checklist

Before proposing changes, ensure you have completed the following:
- [ ] Find the entry points (e.g., `main.py`, `index.ts`, `app.go`, or route definitions).
- [ ] Trace the core data flow for the relevant feature (from input to persistence).
- [ ] Identify where the test coverage lives and what testing framework is used.
- [ ] Read the recent git log for the files you plan to modify.
- [ ] Find the related configuration files or environment variable definitions.

## Codebase Smell Detector

Note these in your research brief if encountered:

| Smell | Implication | What to Note in Brief |
|-------|-------------|-----------------------|
| Massive God Classes | High risk of unintended side effects. | Flag for careful regression testing; suggest isolating changes. |
| Scattered Config | Hard to trace where settings originate. | List all files that control the feature's configuration. |
| Missing Tests | Changes are unsafe to make blindly. | Recommend writing a minimal test harness before implementation. |
| Dead Code | You might be studying unused logic. | Verify the code path is actually reachable before relying on it. |

## Dependency Graph Approach

To quickly map how files relate:
1. Start at the target file or function.
2. Search globally (`grep`) for all imports or invocations of that target.
3. Search the target itself to see what external services or internal modules it relies on.
4. Document this in the brief as "Upstream Dependents" (things that call this) and "Downstream Dependencies" (things this calls).

## High-Impact vs Low-Risk Change Zones

- **High-Impact Zones**: Core models, shared utilities, database migration scripts, authentication middleware. *Requires deep research and human review.*
- **Low-Risk Zones**: Isolated UI components, localized helper functions, leaf nodes in the dependency graph. *Standard research is sufficient.*

## Questions to Answer Before Implementing
- What are the existing patterns for error handling and logging in this module?
- Is state managed locally, or is there a global state management system in play?
- Are there any undocumented conventions (e.g., specific naming schemas or folder structures) that must be followed?
- Which existing tests can serve as a template for the new functionality?
""",


    # ── skill: implement ─────────────────────────────────────────────

    # ── skills/implement/SKILL.md ────────────────────────────────────
    "skills/implement/SKILL.md": """\
---
type: skill
name: implement
version: 1.0.0
status: active
created: 2026-08-31T16:23:00Z
chain_to: test
chain_on_failure: null
tags: [implement, code]
---

# Implement Skill

## Routing & Reference Table

| Condition | Reference File | Action |
|---|---|---|
| Plan is missing or ambiguous | `references/planning.md` | Read reference to write or refine the plan before starting |
| Modifying core architecture | `references/code_patterns.md` | Read reference to ensure patterns adhere to standards |

## When to Invoke
- **New Task**: Triggered from `prompts/` directory to begin implementation.
- **Retry**: Triggered when a downstream stage (`test`, `review`) fails and returns execution context to implementation.

## Inputs

| Input Type | Path/Pattern | Purpose |
|---|---|---|
| Prompt | `prompts/<file>.md` | Raw requirements and task definition |
| Plan | `plans/<timestamp>-<slug>.md` | Implementation strategy and architecture decisions |
| Context | `AGENT_CONTEXT.md` | High-level system state and active invariants |
| Worklog | `worklogs/<branch>/attempts/` | Historical attempts and retry feedback |

## Hook Scripts

| Script | Command | Purpose | Language |
|---|---|---|---|
| Pre-Check | `bash scripts/pre_check.sh` | Validate branch, check uncommitted changes, verify worklog and plan exist | bash (swap for .py version if preferred) |
| Capture Diff | `python scripts/capture_diff.py` | Record file changes into an artifact markdown file | python (swap for .sh version if preferred) |
| Post-Complete | `bash scripts/post_complete.sh` | Write attempt file and update summary metadata | bash (swap for .py version if preferred) |

## Steps

1. **Run pre-check**: Execute `bash scripts/pre_check.sh` to validate the environment. Address any failures before proceeding.
2. **Read plan**: Review the active plan in `plans/` and identify target files for modification.
3. **Review feedback**: If this is a retry, check `worklogs/<branch>/attempts/` for previous feedback and avoid repeating errors.
4. **Implement**: Make minimal, targeted changes. Apply one concern per commit. Adhere to code patterns.
5. **Capture changes**: Run `python scripts/capture_diff.py` to record the exact changes made during this step.
6. **Finalize**: Run `bash scripts/post_complete.sh` to update tracking files and finalize the implementation stage.

## Pre-Check
The `pre_check.sh` script verifies that execution is not on the main/master branch, detects uncommitted changes not authored by this session, ensures the worklog `SUMMARY.md` exists, and confirms a plan file is available.

## Post-Complete
The `post_complete.sh` script determines the current attempt number, generates a timestamped attempt file containing a summary and the git diff file list, and updates the `SUMMARY.md` stage tracker.

## On Retry
When invoked as a retry:
- Read the most recent attempt file in `attempts/`.
- Address specific issues raised in the feedback before expanding the scope.
- **NEVER** overwrite old attempt files; always append new attempts.

## Chain
- **Success**: Chains to `test` skill.
- **Failure**: Chains to `implement` (retry), up to `max_retries_per_stage`.

## Outputs
- **Attempt File**: Path to the generated attempt record in `worklogs/<branch>/attempts/`.
- **Stage Update**: Modified `SUMMARY.md` reflecting the new stage status.
""",

    # ── skills/implement/scripts/capture_diff.py ─────────────────────
    "skills/implement/scripts/capture_diff.py": """\
#!/usr/bin/env python3
# Language: python (swap for .sh version if preferred)
from __future__ import annotations

import argparse
import subprocess
import sys
import os
from datetime import datetime, timezone

def run_git_command(args: list[str]) -> str:
    try:
        result = subprocess.run(
            args,
            check=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True
        )
        return result.stdout.strip()
    except subprocess.CalledProcessError as e:
        print(f"ERROR: Git command failed: {' '.join(args)}", file=sys.stderr)
        print(f"Git stderr: {e.stderr}", file=sys.stderr)
        sys.exit(1)

def main() -> None:
    parser = argparse.ArgumentParser(description="Capture git diff as a markdown artifact")
    parser.add_argument("--output", help="Output file path")
    args = parser.parse_args()

    try:
        branch = run_git_command(["git", "rev-parse", "--abbrev-ref", "HEAD"])
    except Exception:
        branch = "unknown"

    timestamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")

    if args.output:
        output_path = args.output
    else:
        output_path = f".agentflow/worklogs/{branch}/artifacts/diff-{timestamp}.md"

    os.makedirs(os.path.dirname(os.path.abspath(output_path)), exist_ok=True)

    diff_stat = run_git_command(["git", "diff", "--stat", "HEAD"])
    full_diff = run_git_command(["git", "diff", "HEAD"])

    if not full_diff:
        print("Note: No differences found. Exiting cleanly.")
        sys.exit(0)

    content = f\"\"\"---
type: artifact
kind: diff
timestamp: {timestamp}
---

# Diff Capture

## Statistics
```text
{diff_stat}
```

## Changes
```diff
{full_diff}
```
\"\"\"

    with open(output_path, "w", encoding="utf-8") as f:
        f.write(content)

    print(f"Diff captured to {output_path}")

if __name__ == "__main__":
    main()
""",

    # ── skills/implement/scripts/post_complete.sh ────────────────────
    "skills/implement/scripts/post_complete.sh": """\
#!/usr/bin/env bash
# Language: bash (swap for .py version if preferred)
set -euo pipefail

# Define environment variables with defaults
AGENTFLOW_ROOT="${AGENTFLOW_ROOT:-.agentflow}"
BRANCH="$(git rev-parse --abbrev-ref HEAD)"
WORKLOG_DIR="${WORKLOG_DIR:-$AGENTFLOW_ROOT/worklogs/$BRANCH}"
STAGE="${STAGE:-implement}"

# Determine Attempt Number
ATTEMPT_DIR="$WORKLOG_DIR/attempts"
mkdir -p "$ATTEMPT_DIR"

# Count existing files starting with the stage name to auto-detect attempt number
COUNT=$(find "$ATTEMPT_DIR" -maxdepth 1 -name "${STAGE}_attempt_*.md" 2>/dev/null | wc -l | tr -d ' ')
ATTEMPT_NUM=$((COUNT + 1))

# Generate UTC timestamp
TIMESTAMP=$(date -u +"%Y%m%dT%H%M%SZ")

ATTEMPT_FILE="$ATTEMPT_DIR/${STAGE}_attempt_${ATTEMPT_NUM}_${TIMESTAMP}.md"

# Generate File Content
FILES_CHANGED=$(git diff HEAD --name-only || echo "No tracked files changed")

cat <<EOF > "$ATTEMPT_FILE"
---
type: attempt
stage: $STAGE
attempt: $ATTEMPT_NUM
status: complete
timestamp: $TIMESTAMP
---

## Summary
Completed implementation stage attempt $ATTEMPT_NUM.

## Files Changed
\`\`\`
$FILES_CHANGED
\`\`\`

## Next Stage
test
EOF

# Update SUMMARY.md's ## Current stage line
SUMMARY_FILE="$WORKLOG_DIR/SUMMARY.md"
if [[ -f "$SUMMARY_FILE" ]]; then
    # Create a temporary file to hold the updated content
    TMP_SUMMARY=$(mktemp)
    awk -v stage="$STAGE" '/^## Current stage/{print "## Current stage: " stage; next} {print}' "$SUMMARY_FILE" > "$TMP_SUMMARY"
    mv "$TMP_SUMMARY" "$SUMMARY_FILE"
fi

# Output success
echo "Attempt recorded successfully: $ATTEMPT_FILE"
""",

    # ── skills/implement/scripts/pre_check.sh ────────────────────────
    "skills/implement/scripts/pre_check.sh": """\
#!/usr/bin/env bash
# Language: bash (swap for .py version if preferred)
set -euo pipefail

# Define environment variables with defaults
AGENTFLOW_ROOT="${AGENTFLOW_ROOT:-.agentflow}"
BRANCH="$(git rev-parse --abbrev-ref HEAD)"
WORKLOG_DIR="${WORKLOG_DIR:-$AGENTFLOW_ROOT/worklogs/$BRANCH}"

echo "Running Pre-Check for implement skill..."

# Check 1: Refuse to run on main/master branches
if [[ "$BRANCH" == "main" || "$BRANCH" == "master" ]]; then
    echo "ERROR: Refusing to run on $BRANCH branch. Please create a feature branch."
    exit 1
fi

# Check 2: Detect uncommitted changes NOT created by this agent
if git status --porcelain | grep -q "^??"; then
    echo "WARNING: Uncommitted files detected. Proceed with caution to avoid losing manual work."
elif git status --porcelain | grep -q "^ M"; then
    echo "WARNING: Unstaged changes detected. Ensure these are intended."
fi

# Check 3: Verify the worklog SUMMARY.md exists
if [[ ! -f "$WORKLOG_DIR/SUMMARY.md" ]]; then
    echo "ERROR: Worklog SUMMARY.md missing at $WORKLOG_DIR/SUMMARY.md"
    echo "Hint: Run new-worklog to initialize the tracking structure for this branch."
    exit 1
fi

# Check 4: Verify plan file exists
PLAN_DIR="$AGENTFLOW_ROOT/plans"
if [[ -d "$PLAN_DIR" ]]; then
    if [[ -z "$(ls -A "$PLAN_DIR"/*.md 2>/dev/null || true)" ]]; then
        echo "WARNING: No plan files found in $PLAN_DIR."
    fi
else
    echo "WARNING: Plan directory $PLAN_DIR does not exist."
fi

# Check 5: Print confirmation
echo "Pre-check passed."
echo "Current Branch: $BRANCH"
echo "Worklog Path: $WORKLOG_DIR"
""",

    # ── skills/implement/references/code_patterns.md ─────────────────
    "skills/implement/references/code_patterns.md": """\
---
type: reference
skill: implement
status: active
---

# Code Patterns Reference

## Core Principles
- **Single Responsibility**: Classes/functions should have exactly one reason to change.
- **Open/Closed**: Software entities should be open for extension but closed for modification.
- **Dependency Inversion**: Depend on abstractions, not concretions.
- **Immutability First**: Default to immutable state unless mutability is explicitly required.
- **Fail Fast**: Validate inputs early and loudly throw specific exceptions.

## Change Discipline
Agents operate best with strict discipline:
- **Small PRs**: Limit changes to < 200 lines where possible.
- **One Concern Per Commit**: Separate refactors from feature additions.
- **Why this matters**: Small, focused changes are easier for downstream tests to validate and for humans to review.

## Error Handling Patterns
- **Never Swallow Exceptions**: Avoid generic `except Exception: pass`.
- **Structured Errors**: Use custom error types with rich context.
- **Boundary Handling**: Catch errors at architectural boundaries, not deep within logic.

## Naming Rules

| Context | Pattern | Example |
|---|---|---|
| Constants | UPPER_SNAKE_CASE | `MAX_RETRIES_PER_STAGE` |
| Classes | PascalCase | `RequestHandler` |
| Functions | snake_case (verb) | `fetch_user_data()` |
| Interfaces | PascalCase (adjective) | `Serializable` |

## Negative Constraints
**DO NOT:**
- Write large god-classes or massive functions.
- Introduce arbitrary delays or `sleep()` calls.
- Hardcode environment-specific paths or secrets.
- Leave commented-out dead code.
- Ignore existing formatting standards in the file.
""",

    # ── skills/implement/references/planning.md ──────────────────────
    "skills/implement/references/planning.md": """\
---
type: reference
skill: implement
status: active
---

# Implementation Planning Reference

## What Makes a Good Plan
- **One Goal Per Plan**: Focus on a single outcome or feature to prevent scope creep.
- **Explicit File Listing**: List every file intended for modification before executing changes.
- **Risk Assessment**: Estimate the risk level for each touched file or architectural seam.

## Plan Anti-Patterns

| Anti-pattern | Consequence | Fix |
|---|---|---|
| "Rewrite module" | High regression risk, massive diffs | Target specific functions, leave rest intact |
| Vague dependencies | Unexpected breaks during execution | Map out call graphs in the plan explicitly |
| No rollback strategy | Stuck agents, corrupted state | Define checkpoints and specific git revert commands |

## Risk Matrix Template

| File/Component | Change Type | Risk Level | Mitigation |
|---|---|---|---|
| `auth/login.py` | Add OAuth scope | High | Write unit tests first, mock provider |
| `ui/button.tsx` | Styling update | Low | Visual verification only |

## Definition of Done

- [ ] All target files modified according to plan
- [ ] No unrelated files or formatting touched
- [ ] Commit history is logical and cleanly separated
- [ ] Tests pass (if applicable in this stage)
- [ ] Next steps clearly identified for the `test` or `review` stage

## Plan Review Questions
- Is the scope strictly limited to the required feature?
- Are negative constraints explicitly handled?
- Are the target file paths absolutely correct?
- Do we have enough context to implement without guessing?
""",


    # ── skill: debug ─────────────────────────────────────────────────

    # ── skills/debug/SKILL.md ────────────────────────────────────────
    "skills/debug/SKILL.md": """\
---
type: skill
name: debug
version: 1.0.0
status: active
created: 2026-08-31T16:23:00Z
chain_to: implement
chain_on_failure: null
tags: [debug, diagnosis, failure-analysis]
---

# Debug Skill

The `debug` skill is invoked when test failures have non-obvious root causes. It produces a structured diagnosis that feeds back into implement with a specific fix plan.

## Routing & Reference Table

| Topic | Read |
| --- | --- |
| Diagnosing test failures | `references/failure_patterns.md` |
| Debugging environment/tooling issues | `references/environment_debug.md` |

## When to Invoke

- Test skill reports failures that are not self-evident from the output
- Implement skill is looping (2+ failed retries) without making progress
- Human escalates a confusing failure
- A flaky test pattern is suspected

## Inputs

| Source | Description |
| --- | --- |
| `worklogs/<branch>/artifacts/test-*.log` | raw test output from the latest test run |
| `worklogs/<branch>/attempts/` | full attempt history showing what was already tried |
| Source Files | The source files changed in the latest implement attempt |
| `AGENT_CONTEXT.md` | build and test commands, tech stack |

## Hook Scripts

| Script | Language | Run command | Purpose |
| --- | --- | --- | --- |
| `extract_failures.sh` | bash | `bash scripts/extract_failures.sh --log <path>` | Extracts and deduplicates failure snippets from test logs |
| `trace_callstack.py` | python | `python3 scripts/trace_callstack.py --log <path>` | Parses stack traces and maps to source files |
| `write_diagnosis.py` | python | `python3 scripts/write_diagnosis.py --output <path>` | Produces structured diagnosis markdown |
> Note: Scripts can be .sh or .py — replace with your preferred language

## Steps

1. Run `bash scripts/extract_failures.sh --log <latest-test-log>` to isolate failure signatures
2. Run `python3 scripts/trace_callstack.py` to map stack traces to source files
3. Read the failing source files and the tests that target them
4. Check attempt history — what was already tried? What made it worse?
5. Form a hypothesis: one specific root cause (not a list — commit to one)
6. Run `python3 scripts/write_diagnosis.py` to produce structured diagnosis
7. Update the plan with a targeted fix strategy (narrow scope: touch only files implicated by the hypothesis)
8. Chain to **implement** with the diagnosis as input

## Pre-Check

- At least one test log file exists in `worklogs/<branch>/artifacts/`
- The failing test names are identifiable from the log
- DO NOT run debug if the test log is empty or missing

## Post-Complete

- `worklogs/<branch>/artifacts/diagnosis-<timestamp>.md` — structured diagnosis
- Plan updated with targeted fix strategy
- `SUMMARY.md` stage set back to `implement` with a note referencing the diagnosis file

## On Retry

- Broaden the hypothesis — consider environment issues, dependency conflicts
- Read `references/environment_debug.md`
- If still unresolved after second debug pass: escalate to human with full diagnosis trail

## Chain

- On diagnosis found → implement (with diagnosis file as additional input)
- On inconclusive → escalate

## Outputs

- `worklogs/<branch>/artifacts/diagnosis-<timestamp>.md`
- Updated plan
- Updated `SUMMARY.md`
""",

    # ── skills/debug/scripts/extract_failures.sh ─────────────────────
    "skills/debug/scripts/extract_failures.sh": """\
#!/usr/bin/env bash
set -euo pipefail

# Language: bash — swap for a .py version if preferred

# extract_failures.sh
# Purpose: Extract and deduplicate failure snippets from test logs

LOG_FILE=""
OUTPUT_FILE=""

# Parse arguments
while [[ $# -gt 0 ]]; do
  case $1 in
    --log)
      LOG_FILE="$2"
      shift 2
      ;;
    --output)
      OUTPUT_FILE="$2"
      shift 2
      ;;
    *)
      echo "Unknown argument: $1"
      exit 1
      ;;
  esac
done

if [[ -z "$LOG_FILE" ]]; then
  echo "Error: --log <path> is required."
  exit 1
fi

if [[ ! -f "$LOG_FILE" ]]; then
  echo "Warning: Log file '$LOG_FILE' not found or is not a file."
  exit 1
fi

# We extract lines containing key error signatures
# grep -E is used for extended regex
# We then take the last 50 lines to maintain a decent context window
# and deduplicate identical lines.

TMP_FILE=$(mktemp)

grep -E "FAILED|ERROR|AssertionError|Exception|Traceback" "$LOG_FILE" > "$TMP_FILE" || true

if [[ ! -s "$TMP_FILE" ]]; then
  echo "No failures found in log."
  rm "$TMP_FILE"
  exit 0
fi

if [[ -n "$OUTPUT_FILE" ]]; then
  tail -n 50 "$TMP_FILE" | sort | uniq > "$OUTPUT_FILE"
  echo "Wrote extracted failures to $OUTPUT_FILE"
else
  tail -n 50 "$TMP_FILE" | sort | uniq
fi

rm "$TMP_FILE"
exit 0
""",

    # ── skills/debug/scripts/trace_callstack.py ──────────────────────
    "skills/debug/scripts/trace_callstack.py": """\
#!/usr/bin/env python3
from __future__ import annotations

# Language: python — swap for a .sh version if preferred

import argparse
import os
import re
from collections import defaultdict
from typing import Dict, List, Tuple

def parse_tracebacks(log_path: str) -> Dict[str, Dict[int, Dict[str, int]]]:
    \"\"\"Parses Python traceback blocks and extracts file, line, exception type and counts.\"\"\"
    # Pattern to match: File "path/to/file.py", line 42, in function
    file_pattern = re.compile(r'^\s*File\s+"([^"]+)",\s+line\s+(\d+),')
    # Exception type usually starts at the beginning of the line with no spaces after a traceback block
    exc_pattern = re.compile(r'^([a-zA-Z0-9_]+Error|[a-zA-Z0-9_]+Exception):\s*(.*)')

    tracebacks = defaultdict(lambda: defaultdict(lambda: defaultdict(int)))

    in_traceback = False
    current_files = []

    with open(log_path, 'r', encoding='utf-8', errors='ignore') as f:
        for line in f:
            if "Traceback (most recent call last):" in line:
                in_traceback = True
                current_files = []
                continue

            if in_traceback:
                file_match = file_pattern.search(line)
                if file_match:
                    path = file_match.group(1)
                    line_num = int(file_match.group(2))
                    current_files.append((path, line_num))
                    continue

                exc_match = exc_pattern.search(line)
                if exc_match and current_files:
                    exc_type = exc_match.group(1)
                    # The root file is typically the last file referenced before the exception line
                    root_path, root_line = current_files[-1]
                    tracebacks[root_path][root_line][exc_type] += 1
                    in_traceback = False
                    current_files = []

    return tracebacks

def write_report(tracebacks: Dict[str, Dict[int, Dict[str, int]]], output_path: str | None) -> None:
    lines = ["# Callstack Traceback Report\n"]

    if not tracebacks:
        lines.append("No tracebacks found in the provided log.\n")
    else:
        lines.append("| File | Line | Exception Type | Count |")
        lines.append("| --- | --- | --- | --- |")

        flat_data = []
        for file_path, lines_dict in tracebacks.items():
            for line_num, exc_dict in lines_dict.items():
                for exc_type, count in exc_dict.items():
                    flat_data.append((count, file_path, line_num, exc_type))

        # Sort by frequency descending
        flat_data.sort(key=lambda x: x[0], reverse=True)

        for count, file_path, line_num, exc_type in flat_data:
            lines.append(f"| {file_path} | {line_num} | {exc_type} | {count} |")

    report_content = "\n".join(lines)

    if output_path:
        with open(output_path, 'w', encoding='utf-8') as f:
            f.write(report_content)
        print(f"Report written to {output_path}")
    else:
        print(report_content)

def main() -> int:
    parser = argparse.ArgumentParser(description="Parse test logs for tracebacks.")
    parser.add_argument("--log", required=True, help="Path to the test log file")
    parser.add_argument("--output", help="Optional output markdown path")
    args = parser.parse_args()

    if not os.path.exists(args.log):
        print(f"Error: Log file {args.log} does not exist.")
        # Ensure we write an empty report even on error for safe defaults
        write_report({}, args.output)
        return 0

    tracebacks = parse_tracebacks(args.log)
    write_report(tracebacks, args.output)
    return 0

if __name__ == "__main__":
    exit(main())
""",

    # ── skills/debug/scripts/write_diagnosis.py ──────────────────────
    "skills/debug/scripts/write_diagnosis.py": """\
#!/usr/bin/env python3
from __future__ import annotations

# Language: python — swap for a .sh version if preferred

import argparse
import datetime
import os
import sys

def generate_timestamp() -> str:
    \"\"\"Generates a UTC timestamp suitable for filenames.\"\"\"
    return datetime.datetime.now(datetime.timezone.utc).strftime("%Y%m%d%H%M%S")

def create_diagnosis(branch: str | None, hypothesis: str, affected_files: str, output: str | None) -> str:
    \"\"\"Creates the markdown content for a diagnosis file.\"\"\"
    timestamp = generate_timestamp()

    if not output:
        # Default filename based on current timestamp
        if branch:
            output = f"worklogs/{branch}/artifacts/diagnosis-{timestamp}.md"
        else:
            output = f"diagnosis-{timestamp}.md"

    files_list = "\n".join([f"- {f.strip()}" for f in affected_files.split(",") if f.strip()])
    if not files_list:
        files_list = "- (No specific files provided)"

    md_content = f\"\"\"---
type: artifact
kind: diagnosis
status: active
created: {timestamp}
---

## Root Cause Hypothesis
{hypothesis}

## Affected Files
{files_list}

## Evidence
<!-- Agent: Fill this section with specific tracebacks, logs, or code snippets -->


## Fix Strategy
<!-- Agent: Detail exactly how this will be fixed, constrained to the affected files above -->


## What Was Already Tried
<!-- Agent: Summarize from attempt history what has been attempted and why it failed -->


## Escalate If
After 2 debug passes without resolution
\"\"\"
    return md_content, output

def main() -> int:
    parser = argparse.ArgumentParser(description="Write a structured diagnosis file.")
    parser.add_argument("--branch", help="Current branch name (used for default pathing)")
    parser.add_argument("--hypothesis", required=True, help="One-sentence root cause hypothesis")
    parser.add_argument("--affected-files", required=True, help="Comma-separated list of affected files")
    parser.add_argument("--output", help="Optional output path")
    args = parser.parse_args()

    content, out_path = create_diagnosis(args.branch, args.hypothesis, args.affected_files, args.output)

    # Ensure directory exists if path has directories
    out_dir = os.path.dirname(out_path)
    if out_dir:
        os.makedirs(out_dir, exist_ok=True)

    with open(out_path, 'w', encoding='utf-8') as f:
        f.write(content)

    print(f"Diagnosis written to {out_path}")
    return 0

if __name__ == "__main__":
    sys.exit(main())
""",

    # ── skills/debug/references/environment_debug.md ─────────────────
    "skills/debug/references/environment_debug.md": """\
---
type: reference
skill: debug
status: active
---

# Environment Debugging Reference

Use this reference when test failures seem unrelated to the code logic, or when failures happen in CI but not locally (or vice versa).

## Environment Checklist

When debugging an environment issue, verify:
- [ ] Python/Node version matches the `AGENT_CONTEXT.md` specification
- [ ] Virtual environment is active and isolated
- [ ] All dependencies are installed and up-to-date
- [ ] Environment variables (.env files, CI secrets) are correctly set
- [ ] Required background services (databases, redis) are running
- [ ] Ports required by tests are available and not blocked

## Common Environment Failures

| Symptom | Cause | Fix |
| --- | --- | --- |
| `ModuleNotFoundError` | Virtual environment inactive or package missing | Activate venv, run `pip install -r requirements.txt` or equivalent |
| SyntaxError on valid code | Wrong Python/Node version (e.g. using new features on old runtime) | Check `python --version` and align with project specs |
| Missing `.env` / Config | Setup script wasn't run or file is gitignored | Copy `.env.example` to `.env` or set mock vars in tests |
| "Address already in use" | Port is bound by a zombie process or another app | Find the PID using `lsof -i:<port>` and kill it, or use dynamic ports |
| SSL Certificate Error | Outdated system certificates or proxy interference | Update certificates (`certifi`), bypass proxies for localhost |
| Wrong Working Directory | Test runner is executing from the wrong root | Ensure commands are run from the project root |

## Isolation Test

To confirm an environment issue, run an isolation test:
1. Create a minimal script outside the test suite that just imports the failing module.
2. Run it in a completely clean environment (e.g., a fresh docker container or a new virtual environment).
3. If it fails there too, the problem is likely missing dependencies or global state assumptions.

## Dependency Conflict Detection

Run these commands to verify dependency health:
- Python: `pip check` (detects broken requirements)
- Python: `pip freeze` (compare with known good state)
- Node: `npm ls` or `yarn why` (finds conflicting peer dependencies)

## When to Escalate Environment Issues

Escalate to the user (via `SUMMARY.md` or directly) if:
- A required port is consistently blocked by a system service you cannot kill.
- A required database/service image fails to pull or start due to Docker permission issues.
- The project requires an explicit CI secret or token that is not documented or available.
- After running `pip check` or `npm ls`, there is an unresolvable version conflict that requires architectural decisions.
""",

    # ── skills/debug/references/failure_patterns.md ──────────────────
    "skills/debug/references/failure_patterns.md": """\
---
type: reference
skill: debug
status: active
---

# Failure Patterns Reference

This reference catalogs common test failure patterns to help accelerate the debugging process. Always consult this before forming a root cause hypothesis.

## Failure Pattern Catalog

| Pattern | Likely Cause | First Thing to Check | Fix Strategy |
| --- | --- | --- | --- |
| Assertion Mismatch | Code logic error or outdated test data | Expected vs actual diff in the test output | Update logic if wrong, or update test expectations if requirements changed |
| Import Error / ModuleNotFound | Broken dependencies, bad pathing, or circular imports | Ensure `__init__.py` exists, check virtual environment | Fix import path or reinstall dependencies |
| Fixture Not Found | Typo in fixture name or missing import | conftest.py or test setup block | Add the fixture or correct the name |
| Timeout | Infinite loops, missing mocks, network calls | The line where the timeout occurred via stack trace | Mock the external call or fix the loop condition |
| Flaky Test | Concurrency issues, race conditions, order dependency | Run the test multiple times or check for global state | Isolate state, mock timers, remove order dependencies |
| Type Error | Incorrect types passed to functions (e.g. None instead of dict) | Variable initialization or upstream return values | Add type checking, handle None cases |
| Missing Env Variable | Code expects an env var that isn't set in the test environment | `.env.test` or test runner environment setup | Mock `os.environ` or provide default values |
| Database State Pollution | Tests are not cleaning up after themselves | What runs immediately before the failing test | Use transactional tests or robust teardown methods |
| Mock Not Called | Code path containing the mocked function wasn't reached | Conditional statements wrapping the call | Fix the conditional logic or adjust test input |
| Off-by-one | Loop conditions, array indexing bounds | Edge cases (0, len-1, len) | Adjust the boundary condition |

## Debugging Decision Tree

When diagnosing a failure, consider where the bug might live:
1. **Code Bug:** The implementation logic is fundamentally incorrect.
2. **Test Bug:** The implementation is correct, but the test expectations, mock setup, or test data are flawed.
3. **Environment Bug:** Both code and test are correct, but the execution environment (Python version, OS, env vars) is wrong.
4. **Dependency Bug:** An upstream package updated and broke a contract.

Start by assuming a Code Bug, then Test Bug. Only look to Environment/Dependency if local behavior contradicts CI behavior.

## Flaky Test Identification

Flaky tests fail intermittently without code changes. To distinguish them from deterministic failures:
- Does the test fail locally but pass in CI (or vice-versa)?
- Does it fail only when run in the full suite, but pass in isolation?
- Does it involve timers, threading, random numbers, or external network calls?

If yes, the issue is likely a flaky test rather than a pure logic error.

## Negative Constraints

- **DO NOT** assume the test is wrong before verifying the implementation code.
- **DO NOT** fix symptoms without identifying the root cause (e.g. adding `if x is None: return` just to avoid a TypeError without knowing why `x` is None).
- **DO NOT** suppress errors, bypass assertions, or use `pytest.skip` to make tests pass.
""",


    # ── skill: test ──────────────────────────────────────────────────

    # ── skills/test/SKILL.md ─────────────────────────────────────────
    "skills/test/SKILL.md": """\
---
type: skill
name: test
version: 1.0.0
status: active
created: 2026-08-31T16:23:00Z
chain_to: review
chain_on_failure: implement
tags: [test, verification]
---

# Test Skill

Verify the implementation meets the requirements and passes all automated checks.

## Routing & Reference Table

| Condition | Reference to Load |
| :--- | :--- |
| No tests exist for a new feature | `references/testing_patterns.md` |
| Unsure how to run tests in this project | `references/test_runners.md` |

## When to Invoke
- After `implement` reports completion.
- After `review` rejects and routes back through `implement`.

## Inputs
| Input | Description |
| :--- | :--- |
| `AGENT_CONTEXT.md` | Contains the test command |
| `worklogs/<branch>/attempts/` | Latest implement attempt |
| Source Files | The source files changed in the implementation |

## Hook Scripts
| Script | Language | Description |
| :--- | :--- | :--- |
| `pre_check.sh` | Bash (Customizable) | Verify implement completed successfully |
| `run_tests.sh` | Bash (Customizable) | Discover and run the test suite |
| `capture_results.py` | Python (Customizable) | Parse output to structured log |

## Steps
1. Run `pre_check.sh` to ensure prerequisites are met.
2. Run `run_tests.sh` — capture full output.
3. Run `capture_results.py` to write a structured log.
4. If pass → run post_complete.sh then chain to review.
5. If fail → write failure details to attempt file, chain back to implement.

## Pre-Check
Before testing, ensure that:
- The implementation stage is complete.
- We are not on the main/master branch.
- A test command is available.

## Post-Complete
On test completion (pass or fail):
- Write the captured logs to the artifacts directory.
- Update the attempt log with test outcome metrics.

## On Retry
If tests fail and we re-enter `test` after another `implement` pass:
- Ensure the previous failing tests are prioritized if the runner supports it.
- Verify changes are committed before testing.

## Chain
- **Success:** Chain to `review` for human or automated code review.
- **Failure:** Chain back to `implement` with structured feedback highlighting the failed tests.

## Outputs
- Structured test result log in `worklogs/<branch>/artifacts/`.
- Updated state in the current attempt file.
""",

    # ── skills/test/scripts/capture_results.py ───────────────────────
    "skills/test/scripts/capture_results.py": """\
#!/usr/bin/env python3
# Note: The language choice for this script is customizable (can be swapped for .sh)
import argparse
import sys
import os
import re
from typing import List, Tuple

def parse_pytest_output(log_lines: List[str]) -> Tuple[int, int, int]:
    \"\"\"Parse pytest summary lines for passes, fails, and errors.\"\"\"
    passed = failed = errors = 0
    # E.g., "=== 2 failed, 1 passed, 1 error in 0.12s ==="
    for line in reversed(log_lines[-20:]):
        if "===" in line or "===" in line:
            if "failed" in line:
                m = re.search(r'(\d+)\s+failed', line)
                if m: failed = int(m.group(1))
            if "passed" in line:
                m = re.search(r'(\d+)\s+passed', line)
                if m: passed = int(m.group(1))
            if "error" in line:
                m = re.search(r'(\d+)\s+error', line)
                if m: errors = int(m.group(1))
            break
    return passed, failed, errors

def extract_failures(log_lines: List[str], max_lines: int = 30) -> str:
    \"\"\"Extract key failure snippets.\"\"\"
    failure_snippet = []
    in_failure = False
    for line in log_lines:
        if re.match(r'^_{3,}\s+FAILURES\s+_{3,}$', line):
            in_failure = True
        if in_failure:
            failure_snippet.append(line)
            if len(failure_snippet) >= max_lines:
                break

    if not failure_snippet:
        # Fallback to last few lines if no explicit failure block
        failure_snippet = log_lines[-max_lines:]

    return "".join(failure_snippet)

def main() -> int:
    parser = argparse.ArgumentParser(description="Capture and structure test results")
    parser.add_argument("--log-file", required=True, help="Path to the raw test log file")
    parser.add_argument("--output", required=True, help="Path to write the structured markdown result")
    args = parser.parse_args()

    if not os.path.exists(args.log_file):
        print(f"Error: Log file not found at {args.log_file}", file=sys.stderr)
        return 2

    with open(args.log_file, 'r', encoding='utf-8') as f:
        log_lines = f.readlines()

    passed, failed, errors = parse_pytest_output(log_lines)
    total = passed + failed + errors

    # Simple heuristic: if we couldn't parse metrics, assume failed if any "FAILED" string is near the end
    status = "failed"
    if total > 0:
        if failed == 0 and errors == 0:
            status = "passed"
    else:
        # generic exit code detection or text fallback
        last_chunk = "".join(log_lines[-30:]).lower()
        if "failed" not in last_chunk and "error" not in last_chunk and "ok" in last_chunk:
            status = "passed"

    failure_details = ""
    if status == "failed":
        failure_details = "### Failure Snippet\n```text\n" + extract_failures(log_lines) + "\n```\n"

    markdown_content = f\"\"\"---
type: artifact
kind: test-result
status: {status}
---

# Test Results

## Summary
| Metric | Count |
| :--- | :--- |
| Total | {total if total > 0 else 'Unknown'} |
| Passed | {passed} |
| Failed | {failed} |
| Errors | {errors} |

{failure_details}
\"\"\"

    os.makedirs(os.path.dirname(args.output), exist_ok=True)
    with open(args.output, 'w', encoding='utf-8') as f:
        f.write(markdown_content)

    print(f"Structured results written to {args.output}")
    return 0 if status == "passed" else 1

if __name__ == "__main__":
    sys.exit(main())
""",

    # ── skills/test/scripts/pre_check.sh ─────────────────────────────
    "skills/test/scripts/pre_check.sh": """\
#!/usr/bin/env bash
set -euo pipefail

# Note: The language choice for this script is customizable (can be swapped for .py)
# pre_check.sh - Verify preconditions before running tests

# Environment Setup
BRANCH=$(git rev-parse --abbrev-ref HEAD 2>/dev/null || echo "unknown")
AGENTFLOW_ROOT=${AGENTFLOW_ROOT:-$(pwd)}
ATTEMPTS_DIR="${AGENTFLOW_ROOT}/worklogs/${BRANCH}/attempts"
AGENT_CONTEXT="${AGENTFLOW_ROOT}/AGENT_CONTEXT.md"

echo "Running pre-checks for test skill..."

# Check: not on main/master branch
if [[ "$BRANCH" == "main" || "$BRANCH" == "master" ]]; then
    echo "ERROR: Cannot run tests directly on main/master branch in this workflow."
    exit 1
fi

# Check: TEST_CMD is defined
TEST_CMD="pytest"
if [[ -f "$AGENT_CONTEXT" ]]; then
    CONTEXT_CMD=$(grep -i "test command" "$AGENT_CONTEXT" | cut -d':' -f2 | xargs || true)
    if [[ -n "$CONTEXT_CMD" ]]; then
        TEST_CMD="$CONTEXT_CMD"
    fi
fi
if [[ -n "${ENV_TEST_CMD:-}" ]]; then
    TEST_CMD="$ENV_TEST_CMD"
fi

# Check: latest attempt is complete in implement stage
LATEST_ATTEMPT=$(ls -t "${ATTEMPTS_DIR}"/*.md 2>/dev/null | head -n 1 || true)
if [[ -n "$LATEST_ATTEMPT" ]]; then
    if ! grep -q "stage: implement" "$LATEST_ATTEMPT" || ! grep -q "status: complete" "$LATEST_ATTEMPT"; then
        echo "WARNING: Latest attempt does not indicate implement is complete. Proceeding with caution."
    fi
else
    echo "WARNING: No attempts found in $ATTEMPTS_DIR"
fi

echo "Pre-checks passed."
echo "Test command to be used: $TEST_CMD"
exit 0
""",

    # ── skills/test/scripts/run_tests.sh ─────────────────────────────
    "skills/test/scripts/run_tests.sh": """\
#!/usr/bin/env bash
set -uo pipefail

# Note: The language choice for this script is customizable (can be swapped for .py)
# run_tests.sh - Discover and run test suite, logging output

AGENTFLOW_ROOT=${AGENTFLOW_ROOT:-$(pwd)}
BRANCH=${BRANCH:-$(git rev-parse --abbrev-ref HEAD 2>/dev/null || echo "unknown")}
TEST_CMD=${TEST_CMD:-pytest}
LOG_DIR="${AGENTFLOW_ROOT}/worklogs/${BRANCH}/artifacts"

echo "Preparing to run tests..."

# Create LOG_DIR if missing
if [[ ! -d "$LOG_DIR" ]]; then
    echo "Creating log directory: $LOG_DIR"
    mkdir -p "$LOG_DIR"
fi

# Generate timestamped log filename
TIMESTAMP=$(date +"%Y%m%d_%H%M%S")
LOG_FILE="${LOG_DIR}/test_run_${TIMESTAMP}.log"

echo "Executing test command: $TEST_CMD"
echo "Logging output to: $LOG_FILE"

# Run TEST_CMD, tee output to log file
# We disable errexit (set -e) because tests failing is normal and we want to capture the exit code
eval "$TEST_CMD" 2>&1 | tee "$LOG_FILE"
EXIT_CODE=${PIPESTATUS[0]}

echo "Test run completed."
echo "Log file path: $LOG_FILE"
echo "Exit code: $EXIT_CODE"

# Pass through the test suite exit code
exit $EXIT_CODE
""",

    # ── skills/test/references/testing_patterns.md ───────────────────
    "skills/test/references/testing_patterns.md": """\
---
type: reference
skill: test
status: active
---

# Testing Patterns & Guidelines

## Testing Hierarchy
Follow the testing pyramid to ensure a reliable and fast test suite:
- **Unit Tests:** (Priority 1) Fast, isolated tests for individual functions and classes. High volume.
- **Integration Tests:** (Priority 2) Verify that modules work together. Moderate volume.
- **E2E Tests:** (Priority 3) Slow, comprehensive tests simulating user flows. Low volume.

## Test Anatomy
Use the Arrange-Act-Assert (AAA) pattern for clarity.
```python
def test_user_authentication():
    # Arrange
    user = User(username="alice", password="secure123")
    db_session.add(user)

    # Act
    result = authenticate_user("alice", "secure123")

    # Assert
    assert result.is_success == True
    assert result.token is not None
```

## Coverage Targets

| What to Test | What NOT to Test |
| :--- | :--- |
| Business logic & edge cases | Third-party library internals |
| Boundary conditions | Standard library functions |
| Error handling & recovery | Trivial getters/setters |

## Test Failure Diagnosis
When a test fails, systematically isolate the issue:
1. **Reproduce Locally:** Run the specific failing test in isolation.
2. **Check Logs/Traces:** Inspect the exact error message and stack trace.
3. **Verify State:** Ensure the database, environment, or mocked state is what you expect.
4. **Bisect Changes:** If a previously passing test fails, identify which recent change introduced the failure.

## Negative Constraints
- DO NOT hardcode absolute paths or environment-specific data in tests.
- DO NOT write tests that depend on the execution order of other tests.
- DO NOT ignore flaky tests; fix them or disable them if they cannot be fixed immediately.
- DO NOT test private methods directly; test the public interface.
""",


    # ── skill: review ────────────────────────────────────────────────

    # ── skills/review/SKILL.md ───────────────────────────────────────
    "skills/review/SKILL.md": """\
---
type: skill
name: review
version: 1.0.0
status: active
created: 2026-08-31T16:23:00Z
chain_to: merge
chain_on_failure: implement
tags: [review, quality]
---

# Review Skill

## Goal
Perform a thorough, objective review of a proposed change to ensure it meets all acceptance criteria, quality standards, and security requirements before merging.

## Routing & Reference Table
| Condition | Action |
|-----------|--------|
| Always | Load `references/review_criteria.md` for standard acceptance patterns. |
| Changes touch auth, input handling, or external APIs | Load `references/security_checklist.md`. |

## When to Invoke
Invoke this skill after the `test` skill reports all tests passing successfully on the current branch.

## Inputs
| Input | Description |
|-------|-------------|
| Branch Git Diff | The proposed code changes relative to the base branch. |
| Original Prompt | The stated acceptance criteria and functional requirements. |
| Worklogs | The full history of attempts (`worklogs/<branch>/attempts/`). |
| AGENT_CONTEXT.md | High-level architectural rules and constraints. |

## Hook Scripts
| Script | Language | Purpose |
|--------|----------|---------|
| `scripts/pre_check.sh` | Bash/Python | Verify latest test attempt passed and diff is non-empty. |
| `scripts/diff_summary.sh` | Bash/Python | Generate a readable diff summary and commit log. |
| `scripts/quality_checks.sh` | Bash/Python | Run automated linting and type-checking. |

## Steps
1. Run `scripts/pre_check.sh` to ensure the branch is ready for review.
2. Run `scripts/diff_summary.sh` to generate a readable summary of the changes.
3. Read the original prompt to understand the acceptance criteria.
4. Check each criterion systematically.
   - *Use a checklist or table format to track progress.*
5. Run `scripts/quality_checks.sh` to identify any lingering style or typing issues.
6. If the changes are security-relevant (auth, input, APIs), read `references/security_checklist.md` and verify constraints.
7. Determine the Verdict:
   - **Approve:** If all criteria are met and quality is acceptable.
   - **Reject:** If there are correctness issues, missing requirements, or security risks.

## Pre-Check
The pre-check ensures that the review skill is only invoked on a branch that has actually been tested and has changes. Do not proceed if the pre-check fails.

## Post-Complete
Depending on your verdict, write a post-completion report in the worklogs:
- **Approve Path:** Write a brief approval summary, noting any minor feedback or praise. Trigger the `merge` skill.
- **Reject Path:** Write a highly specific, actionable list of feedback. Include exact file paths and line numbers where possible. Trigger the `implement` skill to address the feedback.

## On Retry
If you are re-reviewing a branch after the `implement` skill has addressed previous feedback:
1. Review the previous rejection feedback.
2. Verify that the newly pushed changes explicitly address all points raised.
3. Perform a delta review of the new changes.

## Chain
- On Success (Approve): Chain to the `merge` skill.
- On Failure (Reject): Chain to the `implement` skill.

## Outputs
- Review verdict (approve/reject).
- Actionable feedback list (if rejected).
- Completed review artifact in the branch's worklog.
""",

    # ── skills/review/scripts/diff_summary.sh ────────────────────────
    "skills/review/scripts/diff_summary.sh": """\
#!/bin/bash
# Generate diff summary
# Note: The language for this script is swappable (.sh or .py)

set -e

AGENTFLOW_ROOT="${AGENTFLOW_ROOT:-.}"
BRANCH=$(git rev-parse --abbrev-ref HEAD)
BASE_BRANCH="${BASE_BRANCH:-main}"
ARTIFACTS_DIR="${AGENTFLOW_ROOT}/worklogs/${BRANCH}/artifacts"
TIMESTAMP=$(date +"%Y%m%d%H%M%S")
OUTPUT_FILE="${ARTIFACTS_DIR}/diff-summary-${TIMESTAMP}.md"

mkdir -p "$ARTIFACTS_DIR"

echo "Generating diff summary against origin/${BASE_BRANCH}..."

cat << 'EOF' > "$OUTPUT_FILE"
---
type: diff-summary
status: generated
---

# Diff Summary

## Commit Log
```
EOF

git log --oneline "origin/${BASE_BRANCH}..HEAD" >> "$OUTPUT_FILE" || true

cat << 'EOF' >> "$OUTPUT_FILE"
```

## Diff Stat
```
EOF

git diff --stat "origin/${BASE_BRANCH}..HEAD" >> "$OUTPUT_FILE" || true

cat << 'EOF' >> "$OUTPUT_FILE"
```
EOF

echo "Diff summary generated at: $OUTPUT_FILE"
exit 0
""",

    # ── skills/review/scripts/pre_check.sh ───────────────────────────
    "skills/review/scripts/pre_check.sh": """\
#!/bin/bash
# Pre-Check for Review Skill
# Note: The language for this script is swappable (.sh or .py)

set -e

# Default variables
AGENTFLOW_ROOT="${AGENTFLOW_ROOT:-.}"
BRANCH=$(git rev-parse --abbrev-ref HEAD)
WORKLOG_DIR="${AGENTFLOW_ROOT}/worklogs/${BRANCH}"
LATEST_ATTEMPT_FILE=$(ls -1t "${WORKLOG_DIR}/attempts/"*.md 2>/dev/null | head -n 1 || true)

echo "Running Pre-Check for branch: ${BRANCH}"

if [ -z "$LATEST_ATTEMPT_FILE" ] || [ ! -f "$LATEST_ATTEMPT_FILE" ]; then
    echo "ERROR: No attempt logs found in ${WORKLOG_DIR}/attempts/"
    exit 1
fi

if ! grep -q "stage: test" "$LATEST_ATTEMPT_FILE"; then
    echo "ERROR: Latest attempt is not a test stage."
    exit 1
fi

if ! grep -q "status: passed" "$LATEST_ATTEMPT_FILE"; then
    echo "ERROR: Latest test attempt did not pass."
    exit 1
fi

# Check if diff is not empty
# Assume base branch is origin/main if not specified
BASE_BRANCH="${BASE_BRANCH:-origin/main}"
FILES_CHANGED=$(git diff --name-only "$BASE_BRANCH"..."$BRANCH" | wc -l | awk '{print $1}')

if [ "$FILES_CHANGED" -eq 0 ]; then
    echo "ERROR: No files changed relative to ${BASE_BRANCH}."
    exit 1
fi

echo "Pre-check passed."
echo "Branch: ${BRANCH}"
echo "Files changed: ${FILES_CHANGED}"
exit 0
""",

    # ── skills/review/scripts/quality_checks.sh ──────────────────────
    "skills/review/scripts/quality_checks.sh": """\
#!/bin/bash
# Quality Checks
# Note: The language for this script is swappable (.sh or .py)

set -e

LINT_CMD="${LINT_CMD:-ruff check .}"
TYPE_CMD="${TYPE_CMD:-mypy .}"
AGENTFLOW_ROOT="${AGENTFLOW_ROOT:-.}"
BRANCH=$(git rev-parse --abbrev-ref HEAD)
ARTIFACTS_DIR="${AGENTFLOW_ROOT}/worklogs/${BRANCH}/artifacts"
TIMESTAMP=$(date +"%Y%m%d%H%M%S")
OUTPUT_FILE="${ARTIFACTS_DIR}/quality-${TIMESTAMP}.md"

mkdir -p "$ARTIFACTS_DIR"

echo "Running Quality Checks..."
ERRORS=0

echo "Running lint check: $LINT_CMD"
if ! $LINT_CMD > /tmp/lint_out 2>&1; then
    echo "Lint check failed."
    ERRORS=1
    echo -e "## Lint Errors\n\n\`\`\`\n$(cat /tmp/lint_out)\n\`\`\`\n" >> "$OUTPUT_FILE"
fi

if [ -n "$TYPE_CMD" ]; then
    echo "Running type check: $TYPE_CMD"
    if command -v $(echo "$TYPE_CMD" | awk '{print $1}') >/dev/null 2>&1; then
        if ! $TYPE_CMD > /tmp/type_out 2>&1; then
            echo "Type check failed."
            ERRORS=1
            echo -e "## Type Check Errors\n\n\`\`\`\n$(cat /tmp/type_out)\n\`\`\`\n" >> "$OUTPUT_FILE"
        fi
    else
        echo "WARNING: Type checker command not found. Skipping type check."
    fi
fi

if [ "$ERRORS" -ne 0 ]; then
    echo "Quality checks failed! Results saved to: $OUTPUT_FILE"
    # Prepend frontmatter
    sed -i.bak '1i\
---\
type: quality-report\
status: failed\
---\
' "$OUTPUT_FILE"
    rm -f "${OUTPUT_FILE}.bak"
    exit 1
fi

echo "Quality checks passed successfully."
exit 0
""",

    # ── skills/review/references/review_criteria.md ──────────────────
    "skills/review/references/review_criteria.md": """\
---
type: reference
skill: review
status: active
---

# Review Acceptance Criteria

## Standard Acceptance Criteria Checklist
- [ ] **Correctness:** Does the code correctly implement the requested feature or bug fix?
- [ ] **Tests:** Are there sufficient tests for the new code? Do the tests actually exercise the core logic?
- [ ] **Performance:** Are there any obvious performance bottlenecks? O(n^2) operations on large lists? N+1 query problems?
- [ ] **Readability:** Is the code clean, well-named, and adequately commented? Is complex logic explained?
- [ ] **Security:** Does the code handle inputs safely? (See security checklist if applicable).

## Common Review Failure Reasons
| Failure Reason | Impact | What to Ask Implement to Fix |
|----------------|--------|------------------------------|
| Unhandled edge cases | Bugs in production | Explicitly request handling of the missing scenario (e.g., null input, empty lists). |
| Missing tests | Regressions | Request specific test cases for the new logic or edge cases. |
| Hardcoded values | Poor maintainability | Request extracting hardcoded strings/magic numbers to constants or configuration. |
| Poor error handling | Silent failures | Request proper exception catching, logging, and user-facing error messages. |

## Verdict Writing Guide
When rejecting a PR/branch, your feedback must be actionable:
- **BAD:** "The code is messy and doesn't work well."
- **GOOD:** "File `src/parser.py`, line 45: The `parse_input()` function does not handle the case where the input string is empty, which causes a ValueError on line 47. Please add an early return."
Always reference specific files, line numbers (if known), and describe *why* something needs to change.

## Approval Conditions
When to approve despite imperfections (accepting technical debt):
- The flaw is minor and does not affect correctness, security, or core performance.
- Fixing it would significantly delay a critical feature, and the team agrees to address it later.
- Provide approval but leave a note to address the minor issue in a follow-up or add a `# TODO` comment.
""",

    # ── skills/review/references/security_checklist.md ───────────────
    "skills/review/references/security_checklist.md": """\
---
type: reference
skill: review
status: active
---

# Security Review Checklist

## Input Validation
- [ ] Sanitize all external input (user data, headers, query params).
- [ ] Validate data types, lengths, and formats strictly (allow-list approach).
- [ ] Never trust client data; assume all input is malicious until validated.

## Authentication & Authorization
- [ ] Check authentication on every protected route or handler.
- [ ] Verify Role-Based Access Control (RBAC) constraints (does the user have permission to do this specific action?).
- [ ] Never expose internal IDs or sensitive tokens to unauthorized users. Ensure proper scoping of resources (e.g., user can only edit their own profile).

## Data Exposure
- [ ] Never return raw database errors or stack traces to the client in production.
- [ ] Scrub Personally Identifiable Information (PII) and credentials from all logs.
- [ ] Ensure sensitive data in storage or transit is properly encrypted.

## Dependency Risk
When introducing new dependencies, verify:
- Are there known vulnerabilities for this specific version?
- Is the dependency actively maintained?
- Are we importing only what we need to minimize attack surface?

## Negative Constraints
- **NEVER** use `eval()`, `exec()`, or equivalent unsafe reflection on untrusted input.
- **NEVER** construct SQL queries using string concatenation (always use parameterized queries or an ORM).
- **NEVER** hardcode secrets, passwords, or API keys in the source code.
""",


    # ── skill: document ──────────────────────────────────────────────

    # ── skills/document/SKILL.md ─────────────────────────────────────
    "skills/document/SKILL.md": """\
---
type: skill
name: document
version: 1.0.0
status: active
created: 2026-08-31T16:23:00Z
chain_to: null
chain_on_failure: null
tags: [document, docs]
---

# Document Skill

This skill handles the creation and updating of documentation for features, architecture decisions, and external resources.

## Routing & Reference Table

| Reference | When to Use |
| :--- | :--- |
| `references/doc_patterns.md` | When structuring new docs. |
| `references/architecture_templates.md` | When documenting system-level decisions. |

## When to Invoke

This is an **ON-DEMAND** skill. Invoke it when:
- A feature is complete and needs user-facing docs.
- An architectural decision needs recording.
- External docs need summarizing for the team.

## Inputs

| Input | Description |
| :--- | :--- |
| Feature worklog | What was built and why. |
| Source code | The code changes made. |
| `docs-generated/_TEMPLATE.md` | The template for new documentation. |
| `sources.yaml` | For external doc references. |

## Hook Scripts

| Script | Purpose | Language |
| :--- | :--- | :--- |
| `scaffold_doc.sh` | Creates a doc stub from the template. | Bash (swappable) |
| `link_doc.py` | Updates the worklog with doc links. | Python (swappable) |

## Steps

1. **Scaffold Doc**: Run `scaffold_doc.sh` with `TOPIC_SLUG` to create a stub at `docs-generated/<topic-slug>/README.md`.
2. **Review Material**: Read the feature worklog and source code to understand the changes.
3. **Write Documentation**: Write the documentation in the newly created stub, following the structure in `docs-generated/_TEMPLATE.md`. Use `references/doc_patterns.md` for guidance.
4. **Architecture Decisions**: For architecture decisions, add an ADR section (see `references/architecture_templates.md`).
5. **Link Doc**: Run `link_doc.py` to update the worklog `SUMMARY.md` with the new doc link.

## Pre-Check

- Target feature/topic exists and has source material.
- `docs-generated/_TEMPLATE.md` is readable.

## Post-Complete

- Documentation is filed under `docs-generated/`.
- A link to the new documentation is added to the worklog.

## Chain

This skill is **standalone**. There is no automatic next skill.

## Outputs

- A new documentation file under `docs-generated/<topic-slug>/README.md`.
- Updated worklog `SUMMARY.md` with a link to the documentation.
""",

    # ── skills/document/scripts/link_doc.py ──────────────────────────
    "skills/document/scripts/link_doc.py": """\
# Note: The language for this script is swappable (can be .sh or .py).
import argparse
import os

def main() -> None:
    parser = argparse.ArgumentParser(description="Link documentation to worklog.")
    parser.add_argument("--worklog", required=True, help="Path to SUMMARY.md")
    parser.add_argument("--doc-path", required=True, help="Path to generated doc")
    args = parser.parse_args()

    worklog_path = args.worklog
    doc_path = args.doc_path

    if not os.path.exists(worklog_path):
        print(f"Error: Worklog {worklog_path} not found.")
        return

    with open(worklog_path, 'r') as f:
        content = f.read()

    artifacts_section = "## Artifacts"
    link_entry = f"- [{os.path.basename(doc_path)}]({doc_path}) — generated documentation"

    if artifacts_section in content:
        # Append to existing Artifacts section
        parts = content.split(artifacts_section)
        # Find next section or end of file
        next_section_idx = parts[1].find("\n## ")

        if next_section_idx != -1:
            updated_content = (
                parts[0] + artifacts_section +
                parts[1][:next_section_idx] +
                f"\n{link_entry}\n" +
                parts[1][next_section_idx:]
            )
        else:
            updated_content = content + f"\n{link_entry}\n"
    else:
        # Create Artifacts section at the end
        updated_content = content + f"\n\n{artifacts_section}\n{link_entry}\n"

    with open(worklog_path, 'w') as f:
        f.write(updated_content)

    print(f"Successfully linked {doc_path} in {worklog_path}")

if __name__ == "__main__":
    main()
""",

    # ── skills/document/scripts/scaffold_doc.sh ──────────────────────
    "skills/document/scripts/scaffold_doc.sh": """\
#!/bin/bash
# Note: The language for this script is swappable (can be .sh or .py).
# script to scaffold documentation

set -e

# Require TOPIC_SLUG
if [ -z "$TOPIC_SLUG" ]; then
  echo "Error: TOPIC_SLUG environment variable is required."
  exit 1
fi

AGENTFLOW_ROOT="${AGENTFLOW_ROOT:-.}"
TEMPLATE_PATH="${TEMPLATE_PATH:-$AGENTFLOW_ROOT/docs-generated/_TEMPLATE.md}"
DOC_DIR="$AGENTFLOW_ROOT/docs-generated/$TOPIC_SLUG"
DOC_PATH="$DOC_DIR/README.md"

# Create directory
mkdir -p "$DOC_DIR"

# Copy template if it exists, otherwise create empty file
if [ -f "$TEMPLATE_PATH" ]; then
  cp "$TEMPLATE_PATH" "$DOC_PATH"
else
  echo "# $TOPIC_SLUG" > "$DOC_PATH"
fi

# Inject timestamp into frontmatter (assuming it exists or creating one)
TIMESTAMP=$(date -u +"%Y-%m-%dT%H:%M:%SZ")
if grep -q "^---" "$DOC_PATH"; then
  # Insert after first ---
  sed -i.bak "1,/^---/s/^---$/---\ncreated: $TIMESTAMP/" "$DOC_PATH"
  rm -f "${DOC_PATH}.bak"
else
  # Prepend frontmatter
  TEMP_FILE=$(mktemp)
  echo "---" > "$TEMP_FILE"
  echo "created: $TIMESTAMP" >> "$TEMP_FILE"
  echo "---" >> "$TEMP_FILE"
  echo "" >> "$TEMP_FILE"
  cat "$DOC_PATH" >> "$TEMP_FILE"
  mv "$TEMP_FILE" "$DOC_PATH"
fi

echo "Created document stub at: $DOC_PATH"
""",

    # ── skills/document/references/architecture_templates.md ─────────
    "skills/document/references/architecture_templates.md": """\
---
type: reference
skill: document
status: active
---

# Architecture Templates

This document provides templates and guidance for documenting architecture decisions and system designs.

## ADR Template

Use this template for Architecture Decision Records (ADRs).

```markdown
# ADR-[Number]: [Title]

**Status**: [Draft | Proposed | Accepted | Rejected | Superseded by ADR-XXX]
**Date**: [YYYY-MM-DD]
**Author(s)**: [Names]

## Context

[What is the problem we are solving? What are the constraints? Why do we need to make a decision now?]

## Decision

[What is the change that we are making? Be specific.]

## Consequences

[What becomes easier or more difficult to do because of this change? Consider both positive and negative consequences.]
```

## System Architecture Doc Template

Based on the C4 model. Use these headers for system docs:

- **Context**: The big picture. Who uses the system and what external systems does it interact with?
- **Containers**: The high-level technical building blocks (e.g., web app, database, mobile app).
- **Components**: The major structural building blocks within a container (e.g., controllers, services, repositories).
- **Deployment**: How the system is mapped to infrastructure.

## When to Write an ADR

Write an ADR when making a decision that is hard to reverse or has significant impact, such as:
- Introducing a new external dependency (database, third-party API).
- Making a major schema change.
- Making a significant performance tradeoff.
- Establishing a new security boundary.

## ADR Anti-Patterns

- **Writing ADRs after the fact**: ADRs should be written *before* or *during* the decision process, not as an afterthought.
- **Lack of alternatives**: A good ADR discusses the options that were considered and rejected.
- **Vague consequences**: Be specific about the tradeoffs. Don't just say "better performance", say "reduces latency by X but increases memory usage by Y".
""",

    # ── skills/document/references/doc_patterns.md ───────────────────
    "skills/document/references/doc_patterns.md": """\
---
type: reference
skill: document
status: active
---

# Documentation Patterns

This document provides guidance on writing high-quality documentation for technical teams.

## The Diataxis Framework

We follow the Diataxis framework, which categorizes documentation into four distinct types:

- **Tutorials**: Learning-oriented. Use when teaching a beginner how to get started.
- **How-Tos**: Task-oriented. Use when helping a user complete a specific task.
- **Explanations**: Understanding-oriented. Use when explaining concepts, architecture, or background.
- **References**: Information-oriented. Use when providing accurate, complete reference material (like API docs).

## Feature Doc Structure

Every feature document should include:
- **Title**: Clear and descriptive.
- **Overview**: What the feature is and why it exists.
- **Key Concepts**: Explanations of new terms or mental models.
- **Usage**: How to use the feature (How-Tos).
- **Configuration**: Options and settings.
- **Troubleshooting**: Common issues and their resolutions.

## Common Doc Anti-Patterns

| Anti-pattern | Consequence | Fix |
| :--- | :--- | :--- |
| **Assuming context** | Readers get lost immediately. | State prerequisites clearly; define acronyms. |
| **Mixing doc types** | Hard to find specific information. | Separate tutorials from reference material. |
| **Stale examples** | Frustrates users when code doesn't work. | Link to tested examples instead of inline blocks. |
| **Wall of text** | Readers skim and miss key points. | Use headers, lists, and bold text for scanning. |

## Code Examples

- **Inline vs Linked**: Use inline examples for very short snippets (1-5 lines). For anything longer, link to a tested file in the `examples/` directory.
- **Keeping Examples Current**: By linking to real files, we ensure examples are tested along with the rest of the codebase.

## Negative Constraints

- Do NOT write documentation that simply repeats the code. Explain *why*, not just *what*.
- Do NOT use passive voice. Use active voice and direct instructions.
- Do NOT skip the overview. Context is critical.
""",


    # ── skill: postmortem ────────────────────────────────────────────

    # ── skills/postmortem/SKILL.md ───────────────────────────────────
    "skills/postmortem/SKILL.md": """\
---
type: skill
name: postmortem
version: 1.0.0
status: active
created: 2026-08-31T16:23:00Z
chain_to: null
chain_on_failure: null
tags: [postmortem, retrospective]
---

# Postmortem Skill

This skill analyzes completed workflows to extract lessons and improve future execution.

## Routing & Reference Table

| Reference | When to Use |
| :--- | :--- |
| `references/lessons_taxonomy.md` | To categorize lessons. |

## When to Invoke

This skill is invoked automatically by the orchestrator after:
- A workflow is merged to main.
- A workflow is abandoned.
- A workflow is escalated past the retry limit.

## Inputs

| Input | Description |
| :--- | :--- |
| `worklogs/<branch>/SUMMARY.md` | The final worklog. |
| `worklogs/<branch>/attempts/` | Full history of attempts. |
| `postmortems/ROLLUP.md` | Prior patterns and historical lessons. |

## Hook Scripts

| Script | Purpose | Language |
| :--- | :--- | :--- |
| `collect_history.sh` | Aggregates all attempt files into a digest. | Bash (swappable) |
| `append_rollup.py` | Writes a new entry to `ROLLUP.md`. | Python (swappable) |

## Steps

1. **Verify Terminal State**: Verify the worklog reached a terminal state (merged/abandoned/escalated).
2. **Collect History**: Run `collect_history.sh` to produce a history digest of all attempts.
3. **Identify Lessons**: Analyze the digest and worklog to identify what worked, what failed, and what needs to change.
4. **Write Postmortem**: Write the detailed postmortem to `worklogs/<branch>/postmortem.md`.
5. **Update Rollup**: Run `append_rollup.py` to add the key lesson to `postmortems/ROLLUP.md`.

## Pre-Check

- The worklog is in a terminal state.

## Post-Complete

- `postmortem.md` is written to the branch's worklog directory.
- `ROLLUP.md` is appended with a new entry.
- The worklog status is set to closed.

## Rollup Format

Entries in `postmortems/ROLLUP.md` follow this format:

```markdown
### <branch> — <date>
**Outcome:** [merged|abandoned|escalated]
**Attempts:** [number]
**Key lesson:** [category: brief description]
**Details:** [short explanation of the lesson]
```

## Chain

This skill is **terminal**. There is no automatic next skill.

## Outputs

- `worklogs/<branch>/artifacts/history-digest-<timestamp>.md`
- `worklogs/<branch>/postmortem.md`
- Updated `postmortems/ROLLUP.md`
""",

    # ── skills/postmortem/scripts/append_rollup.py ───────────────────
    "skills/postmortem/scripts/append_rollup.py": """\
# Note: The language for this script is swappable (can be .sh or .py).
import argparse
import datetime
import os

def main() -> None:
    parser = argparse.ArgumentParser(description="Append entry to postmortems rollup.")
    parser.add_argument("--branch", required=True, help="Branch name")
    parser.add_argument("--outcome", required=True, choices=["merged", "abandoned", "escalated"], help="Outcome of the workflow")
    parser.add_argument("--attempts", type=int, required=True, help="Number of attempts")
    parser.add_argument("--lesson", required=True, help="Key lesson learned")
    parser.add_argument("--details", required=True, help="Details of the lesson")

    args = parser.parse_args()

    rollup_path = os.path.join(os.environ.get("AGENTFLOW_ROOT", "."), "postmortems", "ROLLUP.md")

    if not os.path.exists(rollup_path):
        # Create it if it doesn't exist
        os.makedirs(os.path.dirname(rollup_path), exist_ok=True)
        with open(rollup_path, 'w') as f:
            f.write("# Postmortems Rollup\n\n<!-- Entries appear below this line. -->\n")

    with open(rollup_path, 'r') as f:
        content = f.read()

    marker = "<!-- Entries appear below this line. -->"
    date_str = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%d")

    new_entry = (
        f"### {args.branch} — {date_str}\n"
        f"**Outcome:** {args.outcome}\n"
        f"**Attempts:** {args.attempts}\n"
        f"**Key lesson:** {args.lesson}\n"
        f"**Details:** {args.details}\n"
    )

    if marker in content:
        parts = content.split(marker)
        updated_content = parts[0] + marker + "\n\n" + new_entry + parts[1].lstrip()
    else:
        # Fallback if marker is missing
        updated_content = content + "\n\n" + new_entry

    with open(rollup_path, 'w') as f:
        f.write(updated_content)

    print(f"Successfully appended entry for {args.branch} to {rollup_path}")

if __name__ == "__main__":
    main()
""",

    # ── skills/postmortem/scripts/collect_history.sh ─────────────────
    "skills/postmortem/scripts/collect_history.sh": """\
#!/bin/bash
# Note: The language for this script is swappable (can be .sh or .py).
# script to collect history of attempts for postmortem

set -e

AGENTFLOW_ROOT="${AGENTFLOW_ROOT:-.}"
if [ -z "$BRANCH" ]; then
  echo "Error: BRANCH environment variable is required."
  exit 1
fi

TIMESTAMP=$(date -u +"%Y%m%dT%H%M%SZ")
ATTEMPTS_DIR="$AGENTFLOW_ROOT/worklogs/$BRANCH/attempts"
ARTIFACTS_DIR="$AGENTFLOW_ROOT/worklogs/$BRANCH/artifacts"
OUTPUT_FILE="${OUTPUT_FILE:-$ARTIFACTS_DIR/history-digest-$TIMESTAMP.md}"

# Create artifacts dir if it doesn't exist
mkdir -p "$ARTIFACTS_DIR"

if [ ! -d "$ATTEMPTS_DIR" ]; then
  echo "No attempts directory found at $ATTEMPTS_DIR"
  echo "# History Digest for $BRANCH" > "$OUTPUT_FILE"
  echo "Total attempts: 0" >> "$OUTPUT_FILE"
  echo "Created output: $OUTPUT_FILE"
  exit 0
fi

# Count attempts
ATTEMPT_COUNT=$(ls -1 "$ATTEMPTS_DIR" | wc -l)
DATE_RANGE=$(date +"%Y-%m-%d")

# Create header
echo "# History Digest for $BRANCH" > "$OUTPUT_FILE"
echo "Total attempts: $ATTEMPT_COUNT" >> "$OUTPUT_FILE"
echo "Date range: $DATE_RANGE" >> "$OUTPUT_FILE"
echo "" >> "$OUTPUT_FILE"
echo "---" >> "$OUTPUT_FILE"
echo "" >> "$OUTPUT_FILE"

# Concatenate files sorted by name
for file in $(ls -1 "$ATTEMPTS_DIR" | sort); do
  echo "## File: $file" >> "$OUTPUT_FILE"
  cat "$ATTEMPTS_DIR/$file" >> "$OUTPUT_FILE"
  echo "" >> "$OUTPUT_FILE"
  echo "---" >> "$OUTPUT_FILE"
  echo "" >> "$OUTPUT_FILE"
done

echo "Created output: $OUTPUT_FILE"
""",

    # ── skills/postmortem/references/lessons_taxonomy.md ─────────────
    "skills/postmortem/references/lessons_taxonomy.md": """\
---
type: reference
skill: postmortem
status: active
---

# Lessons Taxonomy

This reference helps categorize postmortem lessons to identify systemic patterns.

## Lesson Categories

| Category | Description | Example |
| :--- | :--- | :--- |
| **scope-creep** | The task expanded beyond its original intent. | "Added refactoring unrelated to feature." |
| **missing-tests** | Failure caused by insufficient test coverage. | "Edge case in parser not tested." |
| **environment-mismatch** | Worked locally but failed in CI/prod. | "Hardcoded absolute path." |
| **unclear-requirements** | Ambiguity in the spec led to wrong implementation. | "Spec didn't define behavior for empty lists." |
| **tool-failure** | Underlying tool/dependency caused failure. | "Upstream API change broke integration." |
| **design-mismatch** | Implementation conflicted with existing architecture. | "Bypassed service layer." |

## Pattern Detection

When writing a postmortem, review `ROLLUP.md` to spot recurring issues:
- Are we seeing the same category (e.g., `environment-mismatch`) frequently?
- Is a specific module consistently problematic?
- Mention recurring patterns in the postmortem details (e.g., "This is the 3rd time we hit tool-failure on this API.").

## Actionable vs Vague Lessons

| Vague (Bad) | Actionable (Good) |
| :--- | :--- |
| "Be more careful with strings." | "Always sanitize user input before passing to the shell." |
| "Tests failed." | "Integration tests need independent mocked databases to avoid race conditions." |
| "The requirements were bad." | "Add a pre-check step to ensure all edge cases are defined in the spec." |

## When to Update the Workflow

Recurring patterns should drive changes to the `AGENTFLOW.md` workflow or specific skills. Consider updating the workflow if:
- A pattern occurs 3 or more times.
- The failure could be prevented by a mechanical check (e.g., a linter).
- A skill is consistently misinterpreting its inputs.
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