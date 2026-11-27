---
id: 0001
title: Generate agy subagent files from claude/agents
status: ready-for-human
writer: claude-sonnet
reviewer: sonnet
worktree: ../wt/agentic_workflow-0001
branch: task/0001-agy-agent-builder
base: feat/agy-orchestrator
design: specs/agy-orchestrator/design.md
requirements: R4, R5
budget: files<=4, lines<=+180
deps: none
---

## Goal
Probe the real agy tool names, then add a script that renders `writer`, `tester`, and `reviewer` agy subagent files from `claude/agents/*.md`, with a drift test.

## Scope
- In: shared/scripts/build_agy_agents.py (new); gemini/plugins/agentic-pipeline/agents/ (generated output); tests/test_build_agy_agents.py (new)
- Out: claude/agents/*.md bodies, install.sh (wired in 0007), agent_profile.py
- Reuse: frontmatter parsing style in shared/scripts/check_task.py (fields dict), unittest style in tests/test_check_task.py

## Context
- Design: specs/agy-orchestrator/design.md (Architecture, Interfaces: tool and model mapping).
- Probe first: in a scratch git repo, define a throwaway `.agents/agents/probe.md` per tool candidate and run `agy -p` through `claude/scripts/agy-delegate.sh plan` (it pins the project; plain `agy -p` uses the wrong workspace). agy docs disagree: `read_file` vs `view_file`. Record the confirmed names in the Log.
- agy frontmatter: `name`, `description`, `tools` (list), `mainAgent: false`, `subagent: true`, `model` (`inherit` | `flash` | `pro`). A wrong tool name may hang the subagent.
- Model map: `haiku` and `sonnet` to `flash`, `opus` to `pro`. Body copied verbatim.
- Also emit `-inherit` variants (`writer-inherit`, `reviewer-inherit`) with `model: inherit`, used by escalation in 0007.

## Acceptance criteria
- [ ] AC1 (R4): WHEN `build_agy_agents.py` runs THE SYSTEM SHALL write `agents/writer.md`, `agents/tester.md`, `agents/reviewer.md` under the plugin with the source body, agy tool names, and the mapped `model` tier.
- [ ] AC2 (R5): IF a generated agy agent file differs from what its `claude/agents` source would produce THEN THE SYSTEM SHALL make `build_agy_agents.py --check` exit 1 and fail the test suite.
- [ ] AC3: THE SYSTEM SHALL CONTINUE TO leave `claude/agents/*.md` unmodified.
- Check command: `python3 -m unittest discover -s tests`

## Log
- 2026-11-27 setup worktree ../wt/agentic_workflow-0001 -> ok
- 2026-11-27 tests-write tester/sonnet -> 7 tests, 6 fail as expected (script missing)
- 2026-11-27 writer start writer/sonnet
- 2026-11-27 crash recovery: worktree index rebuilt, rebased on 3e609a7 (test git-env isolation)
- 2026-11-27 probe (agy 1.5.18, scratch repo, agy-delegate.sh plan): confirmed tool names read_file, edit_file, write_file, run_command, manage_task (no grep/glob tool: use run_command). A `.agents/agents/probe.md` with exactly the generated writer list plus `model: flash` was found, started and finished with no warnings. Subagents also always get send_message and the MCP tools, so `tools` adds to a base set and is not a strict allowlist.
- 2026-11-27 open: generated agents come from base claude/agents/writer.md; rerun build_agy_agents.py after main's writer.md edit lands, or --check fails.
- 2026-11-27 writer work committed as 0fc7b36
- 2026-11-27 review reviewer/sonnet -> APPROVE (minor: manage_task unjustified, unquoted description, frontmatter split fails on multi-line fields)
- 2026-11-27 decision: keep Bash -> run_command + manage_task. agy's run_command can send a long command, such as a test suite, to the background, and manage_task is the only way to read or kill it (as Claude's Bash does with background output)
- 2026-11-27 fix orchestrator: descriptions emitted with json.dumps (quoted YAML scalar), agents regenerated, --check OK, suite OK. Not re-probed with agy: quoted scalars are standard YAML
- 2026-11-27 known limit: source frontmatter must stay one line per field (multi-line fields raise ValueError)
- 2026-11-27 decision: budget overage accepted; it comes from generated output listed in Scope (hand-written code +59, tests +108)

## Handoff

