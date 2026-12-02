# Codebase Improvements & Feature Roadmap

This document summarizes the audit findings, completed fixes, and recommended future enhancements for the `agentic_workflow` repository.

---

## 1. Resolved Issues & Fixes

The following high-priority issues were identified and resolved:

### A. Subagent Guard Bypass & Model Suffix Normalization
- **File**: `claude/hooks/pretool_guards.py`
- **Issue**: Single-agent invocations of `invoke_subagent` pass flat dictionaries (`{"TypeName": "writer", ...}`) rather than batch lists under `"Subagents"`. The guard iterated only over `args.get("Subagents", [])`, bypassing spec verification. Additionally, `writer-pro` or `-flash` suffixes were not normalized, bypassing `SPEC_AGENTS = {"writer", "tester"}`.
- **Fix**: Supported both flat arguments and `"Subagents"` arrays, and added regex normalization `re.sub(r"-(inherit|pro|flash)$", "", raw_type)`. Added unit tests in `tests/test_guards.py`.

### B. Concurrency Race on `sessions.jsonl`
- **Files**: `shared/hooks/agy_stop_metrics.py`, `claude/hooks/session_end_metrics.py`
- **Issue**: `session_end_metrics.py` appended to `sessions.jsonl`, while `agy_stop_metrics.py` performed an atomic file replacement (`os.replace(tmp, path)`). Concurrent session completions could overwrite and lose Claude/agy metric entries.
- **Fix**: Implemented `fcntl.flock(fh, fcntl.LOCK_EX)` across both hooks and switched `agy_stop_metrics.py` to in-place rewrite with `seek(0)` and `truncate(0)` on the existing inode. Added regression tests in `tests/test_session_hooks.py`.
- **Follow-up**: `metrics_report.py` read `sessions.jsonl` without the lock, so it could read a half-rewritten file. `load()` now takes `LOCK_SH`. Test: `Report.test_waits_for_writer_lock`.

### C. Context Token Discipline: Description Lengths
- **Files**: `gemini/skills/code-reviewer/SKILL.md`, `shared/skills/{rust-engineer, cpp-pro, code-documenter, qt-*}/SKILL.md`
- **Issue**: Nine skills had frontmatter descriptions exceeding the 300-character limit (up to 789 chars), injecting hundreds of redundant tokens into system prompts on every turn.
- **Fix**: Trimmed all descriptions to <300 characters while preserving details in markdown bodies. `shared/scripts/context_audit.py` now passes with 0 warnings. Always-loaded agy context dropped from ~363 to ~261 tokens.

### D. Model Pinning Drift in Subagent Invocations
- **Files**: `gemini/plugins/agentic-pipeline/skills/run-task/SKILL.md`, `shared/scripts/build_agy_agents.py`
- **Issue**: Omission of explicit `Model` arguments in `invoke_subagent` calls caused agy to default to `inherit`, executing cheap subagents on expensive top-tier parent models (Carbon/Hydrogen High).
- **Fix**: Updated `run-task/SKILL.md` to explicitly specify `Model` (`"flash"`, `"pro"`, `"inherit"`). Added support for `AGY_FLASH_MODEL` and `AGY_PRO_MODEL` environment variable overrides in `build_agy_agents.py`.

### E. Red-Green Check in Tests-First
- **Files**: `claude/agents/tester.md` (agy copy regenerated), `claude/skills/run-task/SKILL.md`, `gemini/plugins/agentic-pipeline/skills/run-task/SKILL.md`
- **Issue**: Tests written before the writer could pass against unchanged source (vacuous or over-mocked), or fail for the wrong reason (import or syntax error).
- **Fix**: In `write` phase the tester runs the new tests against the unchanged source. `SHALL` tests must fail because the behavior is missing. `SHALL CONTINUE TO` tests must pass, which covers refactors without a separate flag. The tester reports a `red check` line. `run-task` step 1 sends failures back once, then sets `blocked`.

### F. Workspace Makefile
- **File**: `Makefile`
- **Fix**: `make check` (audit + tests), `make test`, `make audit` (`context_audit.py --quiet`, `build_agy_agents.py --check`), `make install`, `make report`. This repo's `CLAUDE.md` points agents to `make check`.

### G. Lite Task Mode and Fewer Subagent Starts
- **Files**: `claude/skills/run-task/SKILL.md`, `gemini/plugins/agentic-pipeline/skills/run-task/SKILL.md`, `shared/templates/task.md`, `shared/pipeline/new-task.md`, `shared/scripts/check_task.py`
- **Issue**: A full run started up to 5 cold subagents per round (tester write, writer, tester run, simplify, reviewer). Each re-read the spec, code, and rules: slow, and heavy on quota. For tasks that fit one session, working directly on Opus was cheaper.
- **Fix**:
  - New task field `mode:`. `lite` (template default): the orchestrator writes tests (with the red check), implements, and one `reviewer` subagent checks the diff. `full`: the old subagent pipeline, for agy writers, design-derived tasks, and unattended runs. A task without the field runs `full`. `check_task.py` accepts only `lite` or `full`.
  - The orchestrator runs the check command itself, with bounded output, in both modes. The tester no longer has a run-only step in the pipeline.
  - The simplify pass runs only on a budget violation or bloat-only review findings, not on every diff over 30 lines.
- **Measure**: compare tokens per task (`sessions.jsonl`) and wall time (task Log timestamps) across the next few lite and full runs.

---

## 2. Recommended Future Enhancements

In priority order.

### A. Automated Evaluation Harness (`evals/`)
- **Gap**: Rule, prompt, and model-tier changes are judged by manual runs. There is no way to tell whether a change (such as the `ctags-find` rule) helped.
- **Recommendation**:
  - Start with 3 small, deterministic tasks (bug fix, refactor, feature with a strict spec).
  - Run candidates headlessly through `claude-delegate.sh` or `agy-delegate.sh`.
  - Take tokens and turns from `sessions.jsonl`, which already exists. Add pass rate.
  - Run on demand only, not on a timer: every run costs real tokens.

### B. Context-Use Watchdog
- **Gap**: State is lost when a session compacts before `/handoff`.
- **Recommendation**: A `PreCompact` hook cannot make the model run `/handoff`, and it fires too late. Use a `UserPromptSubmit` hook that reads context use from the transcript and, past about 70%, injects "run /handoff now".

### C. Symbol and Structural Search
- **Done**: `ctags-find` (pack `ctags`) plus a rule line in `shared/AGENTS.user.md`. Adoption shows in the weekly report's "Symbol lookup" table.
- **Backlog**: `ast-grep` as an opt-in pack for refactor-heavy repos: multi-file rewrites and structural usage queries only, preview without `-U` first. Track it like ctags (call count, Edit calls per session). Not installed: `/usr/bin/sg` is shadow-utils, not ast-grep.

### D. Task Status Across Worktrees
- **Recommendation**: The useful part of the proposed `agent-task` CLI is `status`: list active tasks across worktrees with their state. Build it as one small script or a `make status` target. A full CLI over scripts that already work is not worth the upkeep.

### Dropped
- **Parallel task execution**: conflicts with the hard limit of one subagent at a time (parallel runs crash the machine). Independent tasks still get their own worktrees, run serially.
