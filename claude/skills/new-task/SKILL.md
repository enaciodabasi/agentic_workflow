---
name: new-task
description: Create a task spec file (tasks/<id>-<slug>.md) from the shared template. Use when the user describes a code change to plan or delegate.
argument-hint: <what to change>
---

# New task spec

Request: $ARGUMENTS

A precise spec is what lets a cheap writer succeed on the first try. Spend effort here, not on retries.

1. Find the repo root (`git rev-parse --show-toplevel`). Create `tasks/` there if it is missing.
2. Pick the id: the highest existing `tasks/NNNN-*.md` number plus 1, zero-padded to 4 digits. Pick a short kebab-case slug.
3. Locate the relevant code without reading whole files. Use `rg -n`, LSP, or a cheap locator subagent (`Explore`, model `haiku`) that returns `path:line` only.
4. Copy `~/.claude/templates/task.md` to `tasks/<id>-<slug>.md` and fill every field:
   - `branch: task/<id>-<slug>`, `worktree: ../wt/<repo-name>-<id>`, `base:` the current default branch.
   - `writer:` the cheapest model that fits. Use `claude-haiku` only for a mechanical change with an example to copy. Otherwise use `claude-sonnet`, or `agy:<model>` for wide mechanical edits.
   - `reviewer: opus` if the change touches auth, secrets, input parsing, shell execution, concurrency, data migration, or a public API. Otherwise `sonnet`.
   - **Scope / In**: exact files or dirs. **Out**: nearby things that must not change. **Reuse**: existing helpers or patterns to use (`path:line`), or `none` after you have searched.
   - **budget**: size it to the change, tests included, e.g. a one-function fix `files<=2, lines<=+40`. A tight budget is the main defense against bloat. **deps**: `none` unless the user approved a package.
   - **Context**: `path:line` pointers and one existing example to follow. No pasted code.
   - **Acceptance criteria**: EARS lines with ids (`- [ ] AC1: WHEN <trigger> THE SYSTEM SHALL <response>`). Add `THE SYSTEM SHALL CONTINUE TO ...` for behavior that must not break, plus one exact `Check command`.
   - **From a design**: set `design:` and `requirements:`, then copy each covered requirement as a criterion, keeping its id (`AC1 (R2): ...`). The design must be `approved`.
5. If you cannot infer the acceptance criteria or the scope, ask the user one concise question. Do not guess. If the request touches several components, adds a module, or changes a public interface, and no approved design exists, recommend `/design` first.
6. Validate: `python3 /home/naci/projects/personal/agentic_workflow/shared/scripts/check_task.py tasks/<id>-<slug>.md`. Fix until it prints `ok`.
7. Report the path and a 3-line summary: goal, scope, check command.
