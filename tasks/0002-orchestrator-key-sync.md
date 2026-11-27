---
id: 0002
title: Per-repo orchestrator key and plugin sync
status: ready-for-human
writer: claude-sonnet
reviewer: sonnet
worktree: ../wt/agentic_workflow-0002
branch: task/0002-orchestrator-key-sync
base: feat/agy-orchestrator
design: specs/agy-orchestrator/design.md
requirements: R1, R2, R3, R15
budget: files<=3, lines<=+170
deps: none
---

## Goal
Add an `orchestrator` key to `[repos]` entries in `profiles.toml` and make `agent-profile sync` copy or remove the `agentic-pipeline` plugin in the repo.

## Scope
- In: shared/scripts/agent_profile.py; profiles.toml (commented example only); tests/test_agent_profile.py (new)
- Out: sync_claude_skills, sync_plugins, sync_agy skill behavior
- Reuse: `sync_agy()` marker copy and removal at shared/scripts/agent_profile.py:183, `MARKER` at :162, `tree_sig()` at :165, `sync_exclude()` at :237, `select()` at :63

## Context
- Design: specs/agy-orchestrator/design.md (Architecture, Error handling).
- Plugin source: `gemini/plugins/agentic-pipeline/` in this workspace (may not exist yet; treat a missing source as nothing to copy, with a warning).
- Destination: `.agents/plugins/agentic-pipeline/` in the repo root, marked like skill copies, and listed in `.git/info/exclude`.
- `agent-profile show` prints `orchestrator: claude` or `orchestrator: agy`. Unknown values warn and act as `claude`.
- Tests use a temp git repo and a temp `profiles.toml`; follow the subprocess style in tests/test_guards.py.

## Acceptance criteria
- [ ] AC1 (R1): THE SYSTEM SHALL read an optional `orchestrator` key with value `claude` or `agy` from each `[repos]` entry in `profiles.toml`, default `claude`.
- [ ] AC2 (R2): WHEN `agent-profile sync` runs in a repo whose orchestrator is `agy` THE SYSTEM SHALL install the plugin into `.agents/plugins/agentic-pipeline/` as a marked copy and list that path in `.git/info/exclude`.
- [ ] AC3 (R3): WHEN `agent-profile sync` runs in a repo whose orchestrator is `claude` THE SYSTEM SHALL remove a marked `agentic-pipeline` copy and leave an unmarked one in place with a warning.
- [ ] AC4 (R15): THE SYSTEM SHALL CONTINUE TO run the Claude pipeline, agents, hooks, and skills unchanged in repos whose orchestrator is `claude`.
- [ ] AC5: THE SYSTEM SHALL CONTINUE TO sync skill packs and plugins exactly as before for every repo.
- Check command: `python3 -m unittest discover -s tests`

## Log
- 2026-11-27 setup worktree ../wt/agentic_workflow-0002 -> ok
- 2026-11-27 tests-write tester/sonnet -> 10 tests, 8 fail as expected
- 2026-11-27 writer start writer/sonnet
- 2026-11-27 crash recovery: worktree index rebuilt, rebased on 3e609a7; writer work committed as 8fef530
- 2026-11-27 review reviewer/sonnet -> CHANGES_REQUESTED (duplicate test, repo_entry read twice, stale copy lost its exclude line)
- 2026-11-27 fix orchestrator 66ebe44: all three fixed. Kept test_ac2_sync_is_idempotent (sync runs every launch; covers the new sig check). Kept local `import shutil` (matches sync_agy)
- 2026-11-27 re-review reviewer/sonnet -> APPROVE
- 2026-11-27 decision: budget overage accepted, +221 vs +170 (code +62, tests +161); every remaining test traces to an AC

## Handoff

