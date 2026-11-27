---
name: new-task
description: Create a task spec file (tasks/<id>-<slug>.md) from the shared template. Use when the user describes a code change to plan or delegate.
argument-hint: <what to change>
---

# New task spec

Request: $ARGUMENTS

Follow the steps in `/home/naci/projects/personal/agentic_workflow/shared/pipeline/new-task.md`.

Claude additions:
- Locate: a cheap locator subagent (`Explore`, model `haiku`) may return `path:line` only.
- `writer:` the cheapest model that fits. Use `claude-haiku` only for a mechanical change with an example to copy. Otherwise use `claude-sonnet`, or `agy:<model>` for wide mechanical edits.
- `reviewer: opus` if the change touches auth, secrets, input parsing, shell execution, concurrency, data migration, or a public API. Otherwise `sonnet`.
