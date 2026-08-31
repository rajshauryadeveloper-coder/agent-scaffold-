---
type: workflow
status: active
created: 2026-08-31T15:40:26Z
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
