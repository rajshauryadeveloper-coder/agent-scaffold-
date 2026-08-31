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
