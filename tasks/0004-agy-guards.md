---
id: 0004
title: agy adapter for the pretool guards
status: ready-for-human
writer: claude-sonnet
reviewer: opus
worktree: ../wt/agentic_workflow-0004
branch: task/0004-agy-guards
base: feat/agy-orchestrator
design: specs/agy-orchestrator/design.md
requirements: R9, R10, R16
budget: files<=3, lines<=+170
deps: none
---

## Goal
Make `pretool_guards.py` handle agy hook payloads, and add the plugin `hooks.json` that registers it.

## Scope
- In: claude/hooks/pretool_guards.py; gemini/plugins/agentic-pipeline/hooks.json (new); tests/test_guards.py
- Out: shared/hooks/block-push-merge.sh, Claude hook registration in install.sh
- Reuse: format argument in shared/hooks/block-push-merge.sh:6 (claude vs agy input and output), guards at claude/hooks/pretool_guards.py:65, :74, :93, :106

## Context
- Design: specs/agy-orchestrator/design.md (Architecture: Guards, Error handling).
- agy input: `toolCall.name`, `toolCall.args` (for `run_command`: `CommandLine`; for `invoke_subagent`: `Subagents` list of `Prompt`, `Role`, `TypeName`). File tool names come from 0001's Log.
- agy output: print `{"decision": "deny"|"ask", "reason": ...}` only to deny or ask. To allow, print nothing and exit 0: a `{}` on stdout denies the call (verified).
- A crash in the agy path must allow (print nothing), and log to stderr.
- `hooks.json` uses absolute paths into this workspace; follow the entry shape in ~/.gemini/config/hooks.json.

## Acceptance criteria
- [ ] AC1 (R9): IF agy calls `invoke_subagent` with a `TypeName` of `writer` or `tester`, or a variant of either such as `writer-inherit`, and that entry's `Prompt` names no task file passing `check_task.py` THEN THE SYSTEM SHALL deny the call with a reason.
- [ ] AC2 (R10): IF an agy agent reads a text file over 400 lines in full, or edits a global rule file, THEN THE SYSTEM SHALL apply the same decision `pretool_guards.py` applies for Claude.
- [ ] AC3 (R16): THE SYSTEM SHALL CONTINUE TO block push, merge, and hook bypass for agy and every agy subagent through `shared/hooks/block-push-merge.sh`.
- [ ] AC4: WHEN an agy tool call passes every guard THE SYSTEM SHALL print nothing and exit 0.
- [ ] AC5: THE SYSTEM SHALL CONTINUE TO give Claude payloads the same decisions as before.
- Check command: `python3 -m unittest discover -s tests`

## Log
- 2026-11-27 setup worktree ../wt/agentic_workflow-0004 -> ok
- 2026-11-27 tests-write tester/sonnet -> 8 agy tests, 5 fail as expected (AC1, AC2); open: agy file-tool arg key assumed `AbsolutePath`, unconfirmed
- 2026-11-27 decision (user): probe agy for real file-tool arg keys before implementing
- 2026-11-27 writer writer/sonnet -> 28fa60d, suite OK; probe: agy arg keys `Path`, `StartLine`, `EndLine` (read_file), `Path`, `Target`, `Replacement` (edit_file); write_file not probed; tests still use `AbsolutePath`
- 2026-11-27 tests-run tester/sonnet -> 94/94 pass (tests switched to `Path`, ranged-read test added)
- 2026-11-27 budget -> +152 -19, 4 files; only violation is the task file (pipeline Log). Note: diff_budget.py resolves `worktree:` wrongly when given the worktree copy of the task file; run it on the main-tree path
- 2026-11-27 simplify writer/sonnet -> no changes (diff already minimal)
- 2026-11-27 review reviewer/opus round 1 -> CHANGES_REQUESTED: writer-inherit skips the AC1 gate; matcher regex unverified; push guard registered twice; agy cwd unknown; no hooks.json registration test
- 2026-11-27 decision: AC1 widened to cover `-inherit` variants (R9 intent). Duplicate block-push-merge kept: unknown whether global hooks reach agy subagents, and running it twice is harmless
- 2026-11-27 writer writer/sonnet fix round 1 -> 7e9446e, suite OK; payload has `cwd` (equals workspace), hook process cwd is ~/.gemini/config
- 2026-11-27 tests-run tester/sonnet -> 96/96 pass (2fcadd4: inherit-variant and hooks.json registration tests, payload cwd)
- 2026-11-27 review reviewer/opus round 2 -> APPROVE (minor: AgyRegistration after main guard)
- 2026-11-27 tests-run tester/sonnet -> class moved; discover 96/96, direct 19/19
- 2026-11-27 done -> ready-for-human; final budget: 4 files, +189 -20 (net +169); code +70, tests +119 (test:code 1.7); budget files<=3, lines<=+170
- 2026-11-27 probe (agy-delegate plan, throwaway PreToolUse hook, hooks.json restored): read_file args `Path` (+ `StartLine`, `EndLine` for a range), edit_file args `Path`, `Target`, `Replacement`; key is `Path`, not `AbsolutePath`. write_file not probed; guard accepts `Path` or `AbsolutePath`. Plan mode did not block edit_file.
- 2026-11-27 probe 2 (hooks.json restored, cmp ok): agy payload top-level keys artifactDirectoryPath, conversationId, cwd, hookEventName, lastUserInput, modelName, stepIdx, toolCall, transcriptPath, workspacePaths. `cwd` is present (the workspace); the hook process cwd is ~/.gemini/config, so the payload `cwd` is required and already used.

## Handoff

