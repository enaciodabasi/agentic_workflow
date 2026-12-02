---
name: run-task
description: Run one task spec up to ready-for-human, in lite mode (you implement, one reviewer pass) or full mode (tester, writer, and reviewer subagents). Use when the user asks to do, run, or continue a task in tasks/.
argument-hint: <task id or path>
---

# Run task

Task: $ARGUMENTS (resolve an id like `7` to `tasks/0007-*.md`).

## Mode
The task's `mode:` field picks the flow. A task without the field runs `full`.
- `lite`: you implement in the worktree yourself, then one `reviewer` subagent checks the diff. One subagent per round, so it is faster and uses less quota.
- `full`: `tester` and `writer` subagents do the work and you stay hands-off: do not read source code, only their short reports and `git diff --stat`. For work delegated to agy, tasks from a design, and runs left unattended.

The user can override the mode for one run ("run 7 full").

## Before starting
- Validate: `python3 /home/naci/projects/personal/agentic_workflow/shared/scripts/check_task.py <task>`. If it fails, fix the spec first (see `/new-task`).
- Read the task file, including its **Log**. If the log shows earlier steps, resume after the last completed one.
- Create the worktree unless it exists: `git worktree add <worktree> -b <branch> <base>`. Then load its skill packs: `cd <worktree> && agent-profile sync --quiet`.

## Steps
After every step, append one line to the task's **Log**: `<date> <step> <agent>/<model> -> <result>` (in lite mode the agent is `orchestrator`). The log is the handoff: if context is compacted or cleared, the next session resumes from it.

1. **Tests first** (skip for pure refactors with existing coverage). Set status `tests`.
   - `full`: spawn `tester` with phase `write`, the task path, and the worktree.
   - `lite`: write the tests yourself, following the rules in `/home/naci/projects/personal/agentic_workflow/claude/agents/tester.md`.
   - **Red check**: run the new tests against the unchanged source. `SHALL` tests must fail because the behavior is missing; `SHALL CONTINUE TO` tests must pass. In `full`, read the tester's `red check` line and send failures back to the tester once. If it still fails, set status `blocked` and report to the user: a test that passes before the change tests nothing, or the behavior already exists and the spec needs a look.
2. **Implement**: set status `writing`.
   - `lite`: implement it yourself. Touch only the files in Scope In. Commit in Conventional Commits format.
   - `full`: spawn the writer named in the task's `writer:` field:
     - `claude-haiku` or `claude-sonnet`: spawn `writer` with the Agent tool's `model` override (`haiku` or `sonnet`).
     - `agy:<model>`: `cd <worktree> && ~/.claude/scripts/agy-delegate.sh -m <model> write -f <prompt-file>`. The prompt file says "Follow <absolute task path>". If the script refuses because of the sandbox, ask the user before using `--no-sandbox`.
3. **Run the check**: run the task's check command yourself, never through a subagent: `cd <worktree> && set -o pipefail && <check command> 2>&1 | tail -n 30`. On failure, fix it in `lite`; in `full`, send the failing lines to the writer, which counts as a failed writer attempt.
4. **Budget check**: `python3 /home/naci/projects/personal/agentic_workflow/shared/scripts/diff_budget.py <task>`. Keep its output for the reviewer.
   - On a violation, reduce the diff once: in `lite` yourself, in `full` with a **simplify pass** (spawn `writer`, model `sonnet`, with `mode: simplify`, the task path, and the worktree). Then rerun steps 3 and 4. If the check fails after a simplify pass, have it reverted.
   - A violation that remains goes to the reviewer with a justification.
5. **Review**: set status `review`. Spawn `reviewer` with the `model` override from the task's `reviewer:` field. Give it the task path, the worktree, the base, and the latest budget report.
   - `APPROVE`: go to step 6.
   - `CHANGES_REQUESTED`: fix the findings yourself in `lite`. In `full`, send bloat-only findings to a simplify pass and any other findings to the writer. Then steps 3, 4 and 5 again.
   - `ESCALATE`: rerun the review with model `opus`.
6. **Done**: set status `ready-for-human`. Run the budget check once more, so the final diff size is logged.

## Escalation (count from the Log, not from memory)
- `full`: 2 failed writer attempts on the same model: move one tier up (haiku, sonnet, opus), and note it in the Log.
- 2 review rounds with `CHANGES_REQUESTED`: stop, set status `blocked`, and ask the user.
- Spec ambiguity or a needed out-of-scope change (reported by a subagent, or found yourself in `lite`): stop and ask the user. Do not guess.

## Final report (5 lines max)
Mode, branch, worktree, check command result, final diff size against the budget, review verdict, and the escalations used. The human pushes and merges.
