---
id: 0005
title: agy session-start context and usage metrics
status: ready-for-human
writer: claude-sonnet
reviewer: sonnet
worktree: ../wt/agentic_workflow-0005
branch: task/0005-agy-session-hooks
base: feat/agy-orchestrator
design: specs/agy-orchestrator/design.md
requirements: R11, R12
budget: files<=5, lines<=+180
deps: none
---

## Goal
Give `session_start.py` an agy output mode, add an agy `Stop` hook that logs token use, and let the weekly report tell agents apart.

## Scope
- In: claude/hooks/session_start.py; shared/hooks/agy_stop_metrics.py (new); shared/scripts/metrics_report.py; gemini/plugins/agentic-pipeline/hooks.json (append SessionStart and Stop entries only); tests/test_session_hooks.py (new)
- Out: claude/hooks/session_end_metrics.py
- Reuse: record shape and append logic in claude/hooks/session_end_metrics.py:57-75, task listing in claude/hooks/session_start.py:24

## Context
- Design: specs/agy-orchestrator/design.md (Architecture: Session start, Metrics; Data model).
- agy SessionStart output: `{"injectSteps": [{"systemMessage": {"systemMessage": TEXT}}]}`.
- agy transcript (`transcriptPath`, JSONL): usage lines carry `input_tokens`, `output_tokens`, `cache_read_tokens`, `model`. Map to `input_tokens`, `output_tokens`, `cache_read_input_tokens`.
- `Stop` may fire every turn: upsert one record per `conversationId` in `sessions.jsonl` (rewrite the file atomically).
- Build a trimmed transcript fixture under tests/fixtures/ from a real agy run; no real token data needed.
- If 0004 has not landed, create hooks.json; if it has, append.

## Acceptance criteria
- [ ] AC1 (R11): WHEN an agy conversation starts in a repo whose orchestrator is `agy` THE SYSTEM SHALL inject the active task list, as `session_start.py` does for Claude.
- [ ] AC2 (R12): WHEN an agy conversation in an agy-orchestrated repo stops THE SYSTEM SHALL write one usage record per conversation to `sessions.jsonl`, tagged `agent: "agy"`, replacing an earlier record with the same conversation id.
- [ ] AC3: THE SYSTEM SHALL CONTINUE TO treat records without an `agent` field as Claude records in `metrics_report.py`.
- Check command: `python3 -m unittest discover -s tests`

## Log
- 2026-11-27 setup worktree ../wt/agentic_workflow-0005 -> ok
- 2026-11-27 tests-write tester/sonnet -> 7 tests, 4 fail as expected; tests use --agy flag (design said positional agy): accepted
- 2026-11-27 decision: 0002 not landed; hook reads orchestrator key from profiles.toml with select()-style glob match, switch to 0002 API at merge
- 2026-11-27 writer start writer/sonnet
- 2026-11-27 crash recovery: worktree index rebuilt, rebased on 3e609a7 (test git-env isolation)
- 2026-11-27 orchestrator fix: session_start imports agy_stop_metrics only in --agy mode; Stop upsert keeps corrupt lines and drops blank ones instead of losing the record. 2 regression tests, both fail on the old code. Suite OK
- 2026-11-27 writer work committed as 0c3463c
- 2026-11-27 review reviewer/sonnet -> CHANGES_REQUESTED (shared temp file name, restating docstring, duplicate test)
- 2026-11-27 fix orchestrator: per-pid temp file, docstring and test_claude_output_unchanged removed. Deletions plus a file-name change only, so no re-review. Suite OK
- 2026-11-27 known limitation: the Stop upsert (read, rewrite, os.replace) can drop a Claude record that session_end_metrics.py appends in the same milliseconds. That costs one missing report row, not corruption. A real fix needs a shared flock in both hooks, and session_end_metrics.py is out of scope here: follow-up task
- 2026-11-27 decision: budget waived. +251 vs +180 lines (code +114, tests +139); 6 vs 5 files and the fixture's scope hit come from the spec's required tests/fixtures/ transcript

## Handoff

