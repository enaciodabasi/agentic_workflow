---
id: 0003
title: Validate task writer and reviewer values
status: ready-for-human
writer: claude-haiku
reviewer: sonnet
worktree: ../wt/agentic_workflow-0003
branch: task/0003-task-model-values
base: feat/agy-orchestrator
design: specs/agy-orchestrator/design.md
requirements: R8
budget: files<=3, lines<=+60
deps: none
---

## Goal
Make `check_task.py` accept the agy and Claude values for `writer:` and `reviewer:` and reject others, and update the template comments.

## Scope
- In: shared/scripts/check_task.py; shared/templates/task.md (comment lines only); tests/test_check_task.py
- Out: other frontmatter checks, design validation
- Reuse: budget and deps checks at shared/scripts/check_task.py:166 and :168 (same pattern: regex on the field, one `out.append` message)

## Context
- Design: specs/agy-orchestrator/design.md (R8).
- `writer:` allowed: `claude-haiku`, `claude-sonnet`, `agy-flash`, `agy-pro`, and `agy:` followed by a model id.
- `reviewer:` allowed: `sonnet`, `opus`, `agy-flash`, `agy-pro`.
- Template comments list the new values.

## Acceptance criteria
- [ ] AC1 (R8): THE SYSTEM SHALL accept task `writer:` values `agy-flash`, `agy-pro`, `claude-haiku`, `claude-sonnet`, and `agy:` plus a model id, and `reviewer:` values `sonnet`, `opus`, `agy-flash`, `agy-pro`, and SHALL report any other value as a problem.
- [ ] AC2: THE SYSTEM SHALL CONTINUE TO accept every existing valid task and design file in tests/.
- Check command: `python3 -m unittest discover -s tests`

## Log
- 2026-11-27 setup worktree ../wt/agentic_workflow-0003 -> ok
- 2026-11-27 tests-write tester/sonnet -> 4 tests, invalid_* fail as expected (21/31 pass)
- 2026-11-27 writer start writer/haiku
- 2026-11-27 crash recovery: worktree index rebuilt, rebased on 3e609a7; writer work committed as ffc9e3e
- 2026-11-27 review reviewer/sonnet -> APPROVE (no blocking findings; budget +44 -6 within files<=3, lines<=+60)

## Handoff

