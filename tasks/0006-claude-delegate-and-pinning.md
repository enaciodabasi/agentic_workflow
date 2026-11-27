---
id: 0006
title: claude-delegate script and agy project pinning
status: ready-for-human
writer: claude-sonnet
reviewer: opus
worktree: ../wt/agentic_workflow-0006
branch: task/0006-claude-delegate-and-pinning
base: feat/agy-orchestrator
design: specs/agy-orchestrator/design.md
requirements: R13, R14, R17
budget: files<=4, lines<=+170
deps: none
---

## Goal
Add `claude-delegate.sh` so agy can hand a role to Claude, and make the `agy` shell wrapper pin the project for the git root.

## Scope
- In: claude/scripts/claude-delegate.sh (new); shared/shell/agent-wrappers.sh; tests/test_delegate_scripts.py (new)
- Out: claude/scripts/agy-delegate.sh behavior
- Reuse: project lookup at claude/scripts/agy-delegate.sh:66-104, mode and branch checks in the same file, wrapper at shared/shell/agent-wrappers.sh:13

## Context
- Design: specs/agy-orchestrator/design.md (Interfaces: claude-delegate.sh).
- Usage: `claude-delegate.sh [-m model] [-t timeout] plan|write -f prompt-file`. `plan` runs `claude -p --permission-mode plan`; `write` requires a non-main branch and a clean tree. Output bounded like agy-delegate.sh.
- Wrapper: when not given `--project` or `--conversation`/`-r`/`-c`, pass the project registered for the git root, else `--new-project`. Factor the lookup into one function both scripts use, or source it; do not copy it.
- Plain `agy -p` uses the default project's folders, not the cwd (verified): this is why pinning matters.
- Shell tests: stub `claude` and `agy` binaries on PATH that print their argv. Load the shell-scripting skill.

## Acceptance criteria
- [ ] AC1 (R13): THE SYSTEM SHALL provide `claude/scripts/claude-delegate.sh` that runs `claude -p` in the git root with a model, a mode (`plan` read-only or `write`), and a prompt file, and prints a bounded report.
- [ ] AC2 (R14): WHEN the `agy` shell wrapper starts agy in a git repo THE SYSTEM SHALL pass the `--project` registered for that git root, or `--new-project` when none exists, unless the caller passed `--project` or `--conversation`.
- [ ] AC3 (R17): THE SYSTEM SHALL CONTINUE TO let Claude delegate to agy with `agy-delegate.sh` in every repo.
- Check command: `python3 -m unittest discover -s tests`

## Log
- 2026-11-27 setup worktree ../wt/agentic_workflow-0006 -> ok
- 2026-11-27 tests-write tester/sonnet -> 11 tests, 5 fail as expected; 3 negative tests pass trivially, recheck in run
- 2026-11-27 writer start writer/sonnet
- 2026-11-27 crash recovery: worktree index rebuilt, rebased on 3e609a7; writer work committed as dd3cfcd
- 2026-11-27 review reviewer/opus -> CHANGES_REQUESTED. The agy wrapper pinned subcommands (`agy models --new-project` exits 1 on agy 1.5.18). The write-mode test could not catch a permission-mode regression. The refusal tests checked only for a nonzero exit
- 2026-11-27 fix orchestrator 1c13bb5: pin only bare or flag-led calls; skip --new-project/--remote-agent; claude gets </dev/null; -n validated; tests assert acceptEdits, exit 2 and the stderr text, plus a detached-HEAD test. New wrapper tests fail on dd3cfcd
- 2026-11-27 re-review reviewer/opus -> APPROVE; follow-up test for -n added
- 2026-11-27 decision: budget overage accepted. Mostly tests; the reviewer judged the budget underestimated. The extra file and the scope hits come from the spec's "factor the lookup" instruction
- 2026-11-27 known limit: the prompt goes in as one argv, so it is capped at 128 KiB (MAX_ARG_STRLEN), the same as agy-delegate.sh

## Handoff

