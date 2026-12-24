---
title: agy as orchestrator, chosen per repo
status: approved       # draft | approved | superseded. Only the human sets approved.
slug: agy-orchestrator
---

## Problem
The pipeline (`/design`, `/new-task`, `/run-task`, writer/tester/reviewer, guards, metrics) runs only with Claude Code as orchestrator. agy is wired as a headless subcontractor only (`gemini/GEMINI.user.md:9`).
For some repos the user wants agy to orchestrate: it plans, writes specs, and runs the same pipeline with its own subagents, on the separate Gemini budget.
Every other repo must keep the current Claude setup unchanged. Both setups must share one task format so a task can move between them.

Verified facts (probe on 2026-11-27, agy CLI as installed):
- Custom subagents: `agents/<name>.md` in a plugin or `.agents/agents/`, frontmatter `name`, `description`, `tools`, `mainAgent`, `subagent`, `model` (`inherit` | `flash` | `pro`). Invoked with the `invoke_subagent` tool, args `Subagents: [{Prompt, Role, TypeName, Workspace}]`.
- `model: flash` works: the probe subagent ran on a different model (`gemini-4-hydrogen-tiered-high`) than its parent (`gemini-4-neon-medium`). Tiers are coarse; exact model ids cannot be set per subagent.
- Hooks fire inside subagents. A subagent gets its own `conversationId` and its own `SessionStart`. Its `lastUserInput` is empty. No payload field names the agent type.
- A `PreToolUse` hook that prints `{}` denies the call. Allow means empty stdout, exit 0.
- Headless `agy -p` uses the default project's folders, not the cwd. The probe subagent ran `ls` in an unrelated repo. `claude/scripts/agy-delegate.sh:25` already pins a project per git root.
- agy transcripts (`transcriptPath`) carry per-step `input_tokens`, `output_tokens`, `cache_read_tokens`, `model`.

## Requirements
- R1: THE SYSTEM SHALL read an optional `orchestrator = "claude" | "agy"` key from each `[repos."<glob>"]` entry in `profiles.toml`, default `"claude"`.
- R2: WHEN `agent-profile sync` runs in a repo whose orchestrator is `agy` THE SYSTEM SHALL install the `agentic-pipeline` agy plugin into `<repo>/.agents/plugins/agentic-pipeline/` as a marked copy, and list that path in `.git/info/exclude`.
- R3: WHEN `agent-profile sync` runs in a repo whose orchestrator is `claude` THE SYSTEM SHALL remove a marked `agentic-pipeline` copy and leave an unmarked one in place with a warning.
- R4: THE SYSTEM SHALL generate the plugin's `agents/writer.md`, `agents/tester.md`, and `agents/reviewer.md` from `claude/agents/*.md`, keeping the body and mapping `tools` to agy tool names and `model` to an agy tier.
- R5: IF a generated agy agent file differs from what its `claude/agents` source would produce THEN THE SYSTEM SHALL fail the test suite.
- R6: THE SYSTEM SHALL provide plugin skills `design`, `new-task`, `run-task`, and `handoff` for agy that produce and consume the same `specs/` and `tasks/` files as the Claude skills.
- R7: WHILE agy orchestrates `/run-task` THE SYSTEM SHALL run the tester, writer, and reviewer as agy subagents through `invoke_subagent` with the worktree named in the task, and SHALL run a writer or reviewer through Claude (`claude-delegate.sh`) only when the task's `writer:` or `reviewer:` field names a Claude model.
- R8: THE SYSTEM SHALL accept task `writer:` values `agy-flash`, `agy-pro`, `claude-haiku`, `claude-sonnet`, and `agy:<model>`, and `reviewer:` values `sonnet`, `opus`, `agy-flash`, `agy-pro`.
- R18: WHEN the agy `new-task` skill creates a task THE SYSTEM SHALL default `writer:` to `agy-flash` and `reviewer:` to `agy-flash`, and SHALL use Claude values only when the user asks for Claude.
- R9: IF agy calls `invoke_subagent` with `TypeName` `writer` or `tester` and that entry's `Prompt` names no task file passing `check_task.py` THEN THE SYSTEM SHALL deny the call with a reason.
- R10: IF an agy agent reads a text file over 400 lines in full, or edits a global rule file, THEN THE SYSTEM SHALL apply the same decision `claude/hooks/pretool_guards.py` applies for Claude.
- R11: WHEN an agy conversation starts in a repo whose orchestrator is `agy` THE SYSTEM SHALL inject the active task list, as `claude/hooks/session_start.py` does for Claude.
- R12: WHEN an agy conversation in an agy-orchestrated repo stops THE SYSTEM SHALL write one usage record per conversation to `sessions.jsonl`, tagged `agent: "agy"`, replacing an earlier record with the same conversation id.
- R13: THE SYSTEM SHALL provide `claude/scripts/claude-delegate.sh` (path in Interfaces) that runs `claude -p` in the git root with a model, a mode (`plan` read-only or `write`), and a prompt file, and prints a bounded report.
- R14: WHEN the `agy` shell wrapper starts agy in a git repo THE SYSTEM SHALL pass the `--project` registered for that git root, or `--new-project` when none exists, unless the caller passed `--project` or `--conversation`.
- R15: THE SYSTEM SHALL CONTINUE TO run the Claude pipeline, agents, hooks, and skills unchanged in repos whose orchestrator is `claude`.
- R16: THE SYSTEM SHALL CONTINUE TO block push, merge, and hook bypass for agy and every agy subagent through `shared/hooks/block-push-merge.sh`.
- R17: THE SYSTEM SHALL CONTINUE TO let Claude delegate to agy with `agy-delegate.sh` in every repo.

## Architecture
Source of truth stays in this workspace. The agy pipeline is one plugin, `gemini/plugins/agentic-pipeline/`, copied into each agy-orchestrated repo by `agent-profile sync`. A per-repo copy is needed because agy plugin on/off state is global (`~/.gemini/config/config.json`), and agy rejected out-of-repo paths before (`shared/scripts/agent_profile.py:215`).

```
gemini/plugins/agentic-pipeline/
  plugin.json
  rules/AGENTS.md          # "In this repo you are the orchestrator" + run-task role rules
  hooks.json               # R9-R12, absolute paths into this workspace
  skills/{design,new-task,run-task,handoff}/SKILL.md
  agents/{writer,tester,reviewer}.md   # generated (R4)
```

- `shared/scripts/agent_profile.py:63` `select()` also returns the `orchestrator` value. A new `sync_plugin()` beside `sync_agy()` (`:183`) does the copy, marker, and removal, using the same marker scheme. `sync_exclude()` (`:237`) gets the new path.
- `shared/scripts/build_agy_agents.py` renders R4. `install.sh` runs it before linking; the test (R5) reruns it in check mode.
- Skills: the role-neutral bodies of `design`, `new-task`, and `handoff` move to `shared/pipeline/<name>.md`. `claude/skills/<name>/SKILL.md` and the plugin's `skills/<name>/SKILL.md` each hold frontmatter plus agent-specific lines and point to the shared body. `run-task` has two full versions, because its steps name agent-specific tools.
- agy `run-task`: tester and writer run as `invoke_subagent` with `TypeName` `tester` or `writer`, `Workspace: "inherit"`, and the prompt names the task file and absolute worktree. The reviewer runs the same way with `TypeName` `reviewer`. A Claude value in `writer:` or `reviewer:` (`claude-*`, `sonnet`, `opus`) routes that role through `claude-delegate.sh` in the worktree instead. Escalation: `agy-flash` to `agy-pro` to orchestrator-run (`model: inherit` via a `-inherit` variant of the role); reviewer `ESCALATE` reruns on the next tier up (`agy-pro` to inherit, `sonnet` to `opus`).
- Guards: `claude/hooks/pretool_guards.py` becomes format-aware like `block-push-merge.sh` (`claude` | `agy`). The agy adapter maps `toolCall.name` and `toolCall.args` onto the existing `guard_read`, `guard_cat`, `guard_rule_edit`, `guard_spec`, and prints `{"decision": ...}` only to deny or ask.
- Session start: `claude/hooks/session_start.py` gets an agy output mode (`injectSteps` with a `systemMessage`). It emits nothing in subagent conversations (empty `lastUserInput` is not a reliable signal, so it checks the transcript for an `invoke_subagent` origin; see Risks).
- Metrics: a new `shared/hooks/agy_stop_metrics.py` on `Stop` parses `transcriptPath`, sums usage per model, and upserts by `conversationId`. `shared/scripts/metrics_report.py` groups by the new `agent` field (missing means `claude`).
- `gemini/GEMINI.user.md:7` changes from "your usual role is subcontractor" to "subcontractor unless a rule in this repo says you orchestrate".

## Interfaces
- `profiles.toml`: `[repos."<glob>"] orchestrator = "agy"`. Unknown values: warning, treated as `claude`.
- `agent-profile show`: prints `orchestrator: <value>`.
- `shared/scripts/build_agy_agents.py [--check]`: writes `gemini/plugins/agentic-pipeline/agents/*.md`; `--check` exits 1 on drift.
- `claude/scripts/claude-delegate.sh [-m <model>] [-t <timeout>] plan|write -f <prompt-file>`. `plan` uses `--permission-mode plan`; `write` requires a non-main branch with a clean tree, like `agy-delegate.sh`.
- `claude/hooks/pretool_guards.py [claude|agy]`, `claude/hooks/session_start.py [claude|agy]`, default `claude`.
- Tool and model mapping in `build_agy_agents.py`: `Read`, `Grep`, `Glob` to the agy read and search tools; `Edit` to the edit tool; `Write` to the write tool; `Bash` to `run_command`, `manage_task`. `sonnet` to `flash`, `opus` to `pro`, `haiku` to `flash`. Exact agy file-tool names are fixed in T1.

## Data model
- `sessions.jsonl` record: new optional `agent` field (`"claude"` | `"agy"`); agy records use `session` = `conversationId` and the agy usage field names, mapped to `input_tokens`, `output_tokens`, `cache_read_input_tokens`.
- Plugin copy marker: same marker file name as `sync_agy()` skill copies.
- Task file: wider `writer:` and `reviewer:` value sets (R8). No new fields.

## Error handling
- Plugin copy blocked by an unmarked directory: sync warns and leaves it (R3). agy then runs without the pipeline; `agent-profile show` reports it.
- Guard script crash: allow (empty output), and log to stderr. A guard crash must never be the reason a tool is denied, because a stray `{}` on stdout denies.
- `claude-delegate.sh` with `claude` missing, or on a dirty tree in `write` mode: exit 2 with a message. `run-task` stops and reports `blocked`.
- Generated agent drift: `install.sh` rebuilds; the test fails in CI and pre-commit.
- Wrong agy tool name in a generated agent: the docs say the subagent may hang. T1 verifies names with a probe; `run-task` sets a print timeout.

## Test strategy
Follow `tests/test_guards.py` and `tests/test_check_task.py` (pytest, sample JSON on stdin).
- R1, R2, R3, R15: unit tests on `agent_profile.py` `select()` and `sync_plugin()` against a temp git repo.
- R4, R5: unit test runs `build_agy_agents.py --check`; a fixture agent checks tool and model mapping.
- R8: `test_check_task.py` cases for each value, and a rejected one.
- R18: covered by the manual end-to-end run (the created task's fields).
- R9, R10, R16: `test_guards.py` cases with agy payloads (`toolCall.name`, `toolCall.args`), including the allow path printing nothing.
- R11, R12: unit tests feeding a recorded agy transcript fixture (trimmed from the probe) to both hooks.
- R13, R14, R17: shell tests with stub `claude` and `agy` binaries on `PATH`, asserting the flags passed.
- R6, R7: two manual end-to-end runs of a trivial task in a scratch repo with `orchestrator = "agy"`: one all-Gemini, one with `reviewer: sonnet`. Record the result and the token numbers in the task file.

## Alternatives considered
- `run_workflow` Python script as the pipeline engine: deterministic loop and per-agent `model`, but workflow agents are main agents (not `invoke_subagent` subagents), escalation and `blocked` judgement need the orchestrator, and it would fork the pipeline logic from the Claude skill. Rejected for v1; revisit for the fan-out steps.
- One global plugin, toggled per repo: agy plugin state is global, so a toggle would leak across repos. Rejected.
- Hand-written agy agent files: two copies of each role prompt drift. Rejected for generated files with a drift test.
- Claude as the default reviewer (cross-family): catches more, but the user wants agy repos all-Gemini by default. Kept as the opt-in `reviewer: sonnet | opus`.
- agy desktop app as the entry point: the CLI is the chosen entry point. The app reads the same `.agents/` roots but skips the shell wrapper, so sync and project pinning would need extra hooks. Out of scope.

## Risks and open questions
- agy file-tool names are inconsistent in agy's own docs (`read_file` vs `view_file`). T1 settles them with a probe before anything is generated.
- Subagent detection in hooks: no payload field names the agent. R11 needs a heuristic (first transcript step or `lastUserInput` empty). If neither is reliable, the injection also reaches subagents: about 50 tokens each, acceptable.
- Model tiers are coarse (`flash`, `pro`, `inherit`). Per-task model ids are possible only through `agy-delegate.sh -m`, which stays available as `agy:<model>`.
- `Stop` may fire once per turn, not once per conversation. R12 upserts to avoid double counting.
- The guard and metrics hooks run synchronously on every agy tool call; keep them under about 50 ms.
- Security: the plugin copies hook commands with absolute paths into repos. They point only into this workspace and the copies are git-excluded, so nothing leaks into commits. The guards are security-relevant, so they get a top-tier review.

## Task breakdown
- T1: Probe agy tool names and build `build_agy_agents.py` with the drift test (R4, R5) (depends on: none)
- T2: `orchestrator` key, `sync_plugin()`, exclude, and `show` output in `agent_profile.py` (R1, R2, R3, R15) (depends on: none)
- T3: Wider `writer:`/`reviewer:` values in the template and `check_task.py` (R8) (depends on: none)
- T4: agy adapter for `pretool_guards.py`, and plugin `hooks.json` entries for it (R9, R10, R16) (depends on: T1)
- T5: agy mode for `session_start.py` and new `agy_stop_metrics.py`, with `agent` field in `metrics_report.py` (R11, R12) (depends on: none)
- T6: `claude-delegate.sh` and project pinning in the `agy` wrapper (R13, R14, R17) (depends on: none)
- T7: Plugin skills, shared skill bodies, `rules/AGENTS.md`, `GEMINI.user.md` wording, `install.sh` wiring, end-to-end runs (R6, R7, R18) (depends on: T1, T2, T3, T4, T5, T6)
