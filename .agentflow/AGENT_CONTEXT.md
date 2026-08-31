---
type: context
status: active
created: 2026-08-31T15:40:26Z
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
