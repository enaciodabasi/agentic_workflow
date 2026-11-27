---
id: 0007
title: agy pipeline plugin: skills, rules, wiring
status: ready-for-human
writer: claude-sonnet
reviewer: opus
worktree: ../wt/agentic_workflow-0007
branch: task/0007-agy-pipeline-plugin
base: feat/agy-orchestrator
design: specs/agy-orchestrator/design.md
requirements: R6, R7, R18
budget: files<=25, lines<=+720
deps: none
---

## Goal
Assemble the `agentic-pipeline` plugin with the agy versions of `design`, `new-task`, `run-task`, and `handoff`, the orchestrator rules, and install wiring, then run it end to end.

## Scope
- In: gemini/plugins/agentic-pipeline/ (plugin.json, rules/orchestrator.md, skills/, agents/ regenerated); shared/scripts/build_agy_agents.py (add `-pro` variants of writer and reviewer, `model: pro`); shared/pipeline/ (new: role-neutral bodies of design, new-task, handoff); claude/skills/{design,new-task,handoff}/SKILL.md (point to shared bodies); gemini/GEMINI.user.md (role line only); install.sh (run build_agy_agents.py; register `pretool_guards.py agy` on `run_command` in the global ~/.gemini/config/hooks.json entry, next to the push guard); claude/hooks/pretool_guards.py (agy `BypassSandbox` guard only); claude/scripts/agy-delegate.sh (sandbox fallback check, auto-mode warning, commit after write runs); tests/test_guards.py, tests for agy-delegate.sh
- Out: claude/skills/run-task/SKILL.md, claude/agents/, other hook changes (0004, 0005), dropping `--dangerously-skip-permissions` from agy-delegate.sh
- Reuse: claude/skills/run-task/SKILL.md (step structure to mirror), gemini/skills/subcontractor-protocol/SKILL.md (agy skill format), json_update in install.sh:36

## Context
- Design: specs/agy-orchestrator/design.md (Architecture: Skills, agy run-task).
- agy run-task: tester, writer, reviewer via `invoke_subagent` with `TypeName`, `Workspace: "inherit"`, prompt naming the absolute task path and worktree. Claude values in `writer:`/`reviewer:` route through `claude/scripts/claude-delegate.sh` in the worktree.
- Escalation: `agy-flash` (flash agents) to `agy-pro` (`writer-pro`, `reviewer-pro`, `model: pro`) to the `-inherit` variants from 0001; reviewer ESCALATE one tier up (`agy-pro` to inherit, `sonnet` to `opus`).
- agy new-task defaults: `writer: agy-flash`, `reviewer: agy-pro`; Claude values only when the user asks.
- Skill bodies must not reference `~/.claude/` paths; use absolute workspace paths (shared/templates).
- End to end: scratch repo with `orchestrator = "agy"`, a trivial task, run twice (all-Gemini, and `reviewer: sonnet`). Log results and token numbers here.

## Acceptance criteria
- [ ] AC1 (R6): THE SYSTEM SHALL provide plugin skills `design`, `new-task`, `run-task`, and `handoff` for agy that produce and consume the same `specs/` and `tasks/` files as the Claude skills.
- [ ] AC2 (R7): WHILE agy orchestrates `/run-task` THE SYSTEM SHALL run the tester, writer, and reviewer as agy subagents through `invoke_subagent` with the worktree named in the task, and SHALL run a writer or reviewer through Claude (`claude-delegate.sh`) only when the task's `writer:` or `reviewer:` field names a Claude model.
- [ ] AC3 (R18): WHEN the agy `new-task` skill creates a task THE SYSTEM SHALL default `writer:` to `agy-flash` and `reviewer:` to `agy-pro`, and SHALL use Claude values only when the user asks for Claude.
- [ ] AC4: THE SYSTEM SHALL CONTINUE TO let the Claude `/design`, `/new-task`, and `/handoff` skills produce the same files as before.
- [ ] AC5: IF an agy `run_command` call sets `BypassSandbox: true` THEN THE SYSTEM SHALL deny it with a reason telling the agent to make the command work inside the sandbox, in agy-orchestrated repos (plugin hooks) and in delegated agy runs (global hooks).
- [ ] AC6: IF agy reports "terminal sandbox is not available" during an `agy-delegate.sh` write-mode run THEN THE SYSTEM SHALL fail the run with a non-zero exit and an error naming the cause, unless `--no-sandbox` was given.
- [ ] AC7: WHEN an `agy-delegate.sh` write-mode run ends with uncommitted changes THE SYSTEM SHALL commit them on the current task branch, outside the sandbox, with a Conventional Commits message, and SHALL never commit on the default branch.
- [ ] AC8: WHILE agy orchestrates `/run-task` THE SYSTEM SHALL tell subagents not to commit, SHALL commit after each step when `.git` is writable, and SHALL NOT set `ready-for-human` with uncommitted changes, unless a commit failed because `.git` is read-only. In that case it logs that the delegate commits.
- [ ] AC9: IF agy prints "--mode auto is not available" during an `agy-delegate.sh` run THEN THE SYSTEM SHALL print a warning and SHALL NOT fail the run for it.
- Check command: `python3 -m unittest discover -s tests`

## Log
- 2026-11-27 setup worktree ../wt/agentic_workflow-0007 -> ok
- 2026-11-27 decision (user): rules/AGENTS.md conflicts with the workspace rule against nested AGENTS.md. Writer probes whether agy requires that name for plugin rules; keep it only if required (log the exception), else use rules/orchestrator.md
- 2026-11-27 tests-write tester/sonnet -> 12 tests in tests/test_agy_pipeline_plugin.py, 10 fail as expected (AC1-AC3); AC4 regression green
- 2026-11-27 writer writer/sonnet -> 6407f06, suite 108/108 OK; rules file is rules/orchestrator.md (agy loads rules/*.md); open: no `pro` agent variant exists, so run-task maps agy-pro to the -inherit agents
- 2026-11-27 decision (user): widen scope. build_agy_agents.py generates `writer-pro` and `reviewer-pro` (`model: pro`); ladder is flash, pro, inherit as in the design. Budget raised to files<=22, lines<=+520
- 2026-11-27 tests-write tester/sonnet -> +3 pro-variant and ladder tests, 3 fail as expected
- 2026-11-27 writer writer/sonnet -> bbd6c20 (pro variants), suite OK
- 2026-11-27 budget (manual, diff_budget.py fails on the worktree path) -> 20 files, +430 -47 (net +383), within files<=22, lines<=+520
- 2026-11-27 simplify writer/sonnet -> no changes
- 2026-11-27 review reviewer/opus -> APPROVE (minor: run-task prompt file location, "LSP" dropped from Locate, plugin skill frontmatter minimal)
- 2026-11-27 writer writer/sonnet -> e1783fd (minor fixes: prompt on stdin, LSP restored), suite 111 OK
- 2026-11-27 decision (user): run e2e with the sandbox first; stop and ask before any --no-sandbox run
- 2026-11-27 rules-file probe writer/sonnet -> agy docs: rules/ loads *.md, AGENTS.md only recommended; used rules/orchestrator.md, no probe needed, ~/.gemini untouched
- 2026-11-27 e2e run1/run2 NOT RUN: agy-delegate.sh write refused: "agy-delegate: terminal sandbox unavailable (AppArmor blocks user namespaces). Fix the sandbox, or pass --no-sandbox to accept running unsandboxed." (bwrap: setting up uid map: Permission denied). Scratch repo /tmp/scratch0007 ready (plugin installed via agent_profile.py sync with temp AGENT_PROFILES, tasks 0001-sub reviewer agy-pro, 0002-mul reviewer sonnet); no subagents ran, no tokens
- 2026-11-27 decision (user): run both e2e runs with --no-sandbox in /tmp/scratch0007 only
- 2026-11-27 decision (user): --no-sandbox dropped. User added an AppArmor profile /etc/apparmor.d/bwrap (userns for /usr/bin/bwrap only); `bwrap --unshare-user` now works, so e2e runs use the sandbox
- 2026-11-27 e2e run1 (all Gemini, sandboxed delegate; used worktree copy of agy-delegate.sh so sync installs the worktree plugin) -> PASS: tester, writer, reviewer-pro ran; task reached ready-for-human, 2/2 tests; 293s; no token numbers printed by agy; real workspace and worktree git status unchanged
- 2026-11-27 e2e run2 (reviewer: sonnet) -> PASS: tester, writer, review via claude-delegate.sh plan (2 rounds: CHANGES_REQUESTED on tracked __pycache__, then APPROVE after writer fix); ready-for-human, 3/3 tests; 328s; claude-delegate tokens in agent-metrics sessions.jsonl (sonnet round1 out 2289, round2 out 1786); agy printed none; real workspace and worktree status unchanged

- 2026-11-27 done -> ready-for-human; final budget (manual): 20 files changed, 441 insertions(+), 47 deletions(-); open: agy's own sandbox unavailable, so --mode auto fell back to default mode
- 2026-11-27 finding: e2e runs were not really sandboxed. agy reads kernel.apparmor_restrict_unprivileged_userns and skipped its sandbox; agy-delegate.sh only probed bwrap. The user added /etc/apparmor.d/agy, and the sandbox now runs, but agy retried a blocked write with `BypassSandbox: true` and escaped (auto mode, no skip-permissions flag)
- 2026-11-27 decision (user): reopen 0007. Add the BypassSandbox deny guard (plugin and global hooks) and make agy-delegate.sh fail when agy falls back from the sandbox. Keep --dangerously-skip-permissions. Budget files<=25, lines<=+620. Rerun e2e after
- 2026-11-27 tests-write tester/sonnet -> +7 AC5/AC6 tests, 3 fail as expected
- 2026-11-27 writer writer/sonnet -> 1db824b (+11 -3 in 3 files), suite 118 OK
- 2026-11-27 budget (manual) -> 24 files, +524 -51, within files<=25, lines<=+620; simplify skipped (change under 30 lines)
- 2026-11-27 review reviewer/opus (security) -> APPROVE; minors: guard crash or a lowercase key allows a bypass (hardening), metrics line logged before the sandbox check, the check depends on one exact agy message
- 2026-11-27 note: AC6 detects a sandbox fallback after the run, so it does not prevent unsandboxed writes. Prevention rests on the bwrap pre-probe and the /etc/apparmor.d/agy profile
- 2026-11-27 writer writer/sonnet -> 680b5c9 (hardening: fail closed on bypass parse errors and case variants; fallback logged as exit 4)
- 2026-11-27 tests-run tester/sonnet -> 123/123 pass; the orchestrator confirmed the 3 new tests fail on 1db824b
- 2026-11-27 e2e run1 (sandboxed rerun, worktree delegate script, scratch hooks.json repointed to worktree guard) -> PASS: tester, writer, reviewer-pro; ready-for-human, 2/2; 344s; delegate exit 0, no BypassSandbox denial; agy warned "--mode auto is not available for this account; continuing in the default mode"; agent could not commit (.git read-only in sandbox), changes left uncommitted; no tokens printed; real workspace/worktree status unchanged
- 2026-11-27 e2e run2 (reviewer: sonnet, sandboxed rerun) -> PASS: tester, writer, review via claude-delegate.sh (1 round APPROVE; sonnet out tokens 1220 in sessions.jsonl); ready-for-human, 2/2; 240s; exit 0, no BypassSandbox denial; same auto-mode warning and uncommitted changes (.git read-only); real workspace/worktree status unchanged
- 2026-11-27 finding: in the sandbox agy cannot commit (`.git/index.lock: read-only file system`), so subagent commits fail and work stays uncommitted, yet run-task still reaches ready-for-human. agy also warns "--mode auto is not available for this account", so it runs in default mode with skip-permissions; the sandbox itself is active. The installed plugin hooks.json points at the main workspace, which is fixed by merging
- 2026-11-27 decision (user): agy-delegate.sh commits leftover changes after write runs (AC7). run-task tells subagents not to commit and blocks ready-for-human on a dirty tree, except a read-only .git, logged (AC8). The auto-mode message only warns (AC9). Budget lines<=+720
- 2026-11-27 tests-write tester/sonnet -> +5 AC7-AC9 tests, 3 fail as expected
- 2026-11-27 writer writer/sonnet -> 39c9706, suite 128 OK; budget (manual) 24 files, +659 -52 within lines<=+720
- 2026-11-27 review reviewer/opus (security, AC7-AC9) -> CHANGES_REQUESTED (round 1 for AC7-AC9): write mode does not refuse a dirty tree before the run, so `git add -A` sweeps unrelated files in. Minors: branch name as the commit scope; run-task wording assumes the delegate started the session
- 2026-11-27 decision: refuse write mode on a dirty tree before agy runs (same as claude-delegate.sh); commit subject `chore(agy): ...` with the branch in the body; reword run-task
- 2026-11-27 tests-write tester/sonnet -> review-fix tests, 3 fail as expected
- 2026-11-27 writer writer/sonnet -> 15edaa5, suite 131 OK; budget (manual) 24 files, +705 -52 within lines<=+720
- 2026-11-27 review reviewer/opus round 2 (AC7-AC9) -> CHANGES_REQUESTED: run-task SKILL.md:27 says "only if `agy-delegate.sh` was started this session", which reads the wrong way round; reviewer proposes "...only if this session was launched by `agy-delegate.sh`". 2 rounds reached, so blocked; asking the user
- 2026-11-27 decision (user): apply the reviewer's wording fix and finish; no third review, and no suite or budget rerun
- 2026-11-27 writer writer/sonnet -> 2325641 (wording fix only; commit hook checks passed) 
- 2026-11-27 done -> ready-for-human; last measured budget 24 files, +705 -52 (not rerun, by user decision)

## Handoff

