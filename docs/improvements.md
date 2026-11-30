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

### C. Context Token Discipline: Description Lengths
- **Files**: `gemini/skills/code-reviewer/SKILL.md`, `shared/skills/{rust-engineer, cpp-pro, code-documenter, qt-*}/SKILL.md`
- **Issue**: Nine skills had frontmatter descriptions exceeding the 300-character limit (up to 789 chars), injecting hundreds of redundant tokens into system prompts on every turn.
- **Fix**: Trimmed all descriptions to <300 characters while preserving details in markdown bodies. `shared/scripts/context_audit.py` now passes with 0 warnings. Always-loaded agy context dropped from ~363 to ~261 tokens.

### D. Model Pinning Drift in Subagent Invocations
- **Files**: `gemini/plugins/agentic-pipeline/skills/run-task/SKILL.md`, `shared/scripts/build_agy_agents.py`
- **Issue**: Omission of explicit `Model` arguments in `invoke_subagent` calls caused agy to default to `inherit`, executing cheap subagents on expensive top-tier parent models (Carbon/Hydrogen High).
- **Fix**: Updated `run-task/SKILL.md` to explicitly specify `Model` (`"flash"`, `"pro"`, `"inherit"`). Added support for `AGY_FLASH_MODEL` and `AGY_PRO_MODEL` environment variable overrides in `build_agy_agents.py`.

---

## 2. Recommended Future Enhancements

The following features reflect practices widely used by experienced software engineers and agentic system designers:

### A. Strict "Red-Green" Verification in Agentic TDD
- **Current State**: Step 1 in `run-task` runs the `tester` subagent to write tests from EARS acceptance criteria, followed by `writer` implementing code.
- **Gap**: AI agents occasionally write vacuous or over-mocked tests that pass immediately against unmodified source code.
- **Recommendation**:
  - In `run-task` Step 1, run the newly generated tests immediately against the clean base.
  - Fail the step if any test passes before the writer touches code ("Red" phase violation).
  - Proceed to `writing` only once tests are confirmed to fail for the expected reasons.

### B. Unified CLI Tool: `agent-task`
- **Current State**: Engineers and orchestrators interact through separate Python scripts (`check_task.py`, `diff_budget.py`, `metrics_report.py`) and manual frontmatter editing.
- **Recommendation**: Create a single command-line tool `agent-task` (installed to `~/.local/bin/agent-task` via `install.sh`):
  - `agent-task status`: Lists active tasks across repo worktrees with their current states.
  - `agent-task check <task>`: Validates task or design specs against schema and EARS requirements.
  - `agent-task budget <task>`: Calculates diff stats against merge-base and reports budget violations.
  - `agent-task log <task> <step> <result>`: Appends structured entries to the task's `## Log`.
  - `agent-task review <task>`: Human gatekeeper tool displaying acceptance criteria alongside `git diff`.

### C. Workspace Makefile / Taskfile
- **Current State**: Running checks requires remembering exact discovery flags and scripts.
- **Recommendation**: Add a top-level `Makefile` with standard targets:
  - `make test`: Runs `python3 -m unittest discover -s tests`.
  - `make audit`: Runs `context_audit.py` and `build_agy_agents.py --check`.
  - `make sync`: Runs `agent-profile sync`.
  - `make check`: Runs audit + full test suite.
  - `make install`: Runs `install.sh`.

### D. Semantic AST & Symbol Indexing (`tags` / `ast-grep`)
- **Current State**: Global rules enforce text searches (`rg`, `grep`) before reading files. On large codebases, text grep produces noise from comments, tests, and documentation.
- **Recommendation**:
  - Provide a lightweight symbol search skill (`find-def <symbol>`, `find-refs <symbol>`) powered by `ctags`, `tree-sitter`, or `ast-grep`.
  - Reduces exploratory prompt tokens by 50–70% during writer and reviewer passes.

### E. Pre-Compaction State Watchdog
- **Current State**: `session_start.py` notifies the agent when a session has already been compacted.
- **Recommendation**:
  - Implement a pre-compaction hook or token-budget watchdog that triggers `/handoff` right before context limits are reached.
  - Guarantees failed attempts, architecture decisions, and current worktree status are serialized to `HANDOFF.md` before transient conversation history is summarized away.

### F. Automated Evaluation Harness (`evals/`)
- **Current State**: Changes to prompt templates, rules, and model tiers are tested with manual runs.
- **Recommendation**:
  - Introduce an `evals/` test battery with 3–5 small, deterministic programming challenges (e.g., bug fix, refactoring, feature with strict spec).
  - Add an automated harness (`evals/run_eval.py`) that runs candidate configurations headlessly via `claude-delegate.sh` or `agy-delegate.sh`.
  - Track metrics: task pass rate, net cost, total input/output tokens, and turn count.

### G. Parallel Task Execution for Independent DAG Tasks
- **Current State**: Design breakdowns identify dependencies (`T2: <title> depends on: T1`), but execution is serial.
- **Recommendation**:
  - For independent tasks (`<depends on: none>`), allow orchestrators or an automation runner to spin up parallel worktrees (`../wt/<task-id>`) and dispatch writers concurrently, merging cleanly back into the task integration branch.
