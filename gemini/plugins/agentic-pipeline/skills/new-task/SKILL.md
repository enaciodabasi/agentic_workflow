---
name: new-task
description: Create a task spec file (tasks/<id>-<slug>.md) from the shared template. Use when the user describes a code change to plan or delegate.
---

# New task spec

Request: the user's message that invoked this skill.

Follow the steps in `/home/naci/projects/personal/agentic_workflow/shared/pipeline/new-task.md`. Copy `/home/naci/projects/personal/agentic_workflow/shared/templates/task.md` to `tasks/<id>-<slug>.md` and validate it with `check_task.py`.

agy model rules:
- Default `writer: agy-flash` and `reviewer: agy-flash`.
- Use a Claude value (`claude-haiku`, `claude-sonnet`, `sonnet`, `opus`) only when the user asks for Claude.
