---
id: 0005
title: agy session-start context and usage metrics
status: todo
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

## Handoff

