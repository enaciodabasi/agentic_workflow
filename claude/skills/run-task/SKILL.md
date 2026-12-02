---
name: run-task
description: Run one task spec through the tester, writer, and reviewer pipeline up to ready-for-human. Use when the user asks to do, run, or continue a task in tasks/.
argument-hint: <task id or path>
---

# Run task

Task: $ARGUMENTS (resolve an id like `7` to `tasks/0007-*.md`).

You are the orchestrator. Stay hands-off: do not read source code in this session. Subagents read and write; you read their short reports and `git diff --stat`.

## Before starting
- Validate: `python3 /home/naci/projects/personal/agentic_workflow/shared/scripts/check_task.py <task>`. If it fails, fix the spec first (see `/new-task`).
- Read the task file, including its **Log**. If the log shows earlier steps, resume after the last completed one.
- Create the worktree unless it exists: `git worktree add <worktree> -b <branch> <base>`. Then load its skill packs: `cd <worktree> && agent-profile sync --quiet`.

## Steps
After every step, append one line to the task's **Log**: `<date> <step> <agent>/<model> -> <result>`. The log is the handoff: if context is compacted or cleared, the next session resumes from it.

1. **Tests first** (skip for pure refactors with existing coverage): spawn `tester` with phase `write`, the task path, and the worktree. Set status `tests`.
   - **Red check**: read the tester's `red check` line. If it is not `ok`, send the listed tests back to the tester once. If it is still not `ok`, set status `blocked` and report to the user: a test that passes before the change tests nothing, or the behavior already exists and the spec needs a look.
2. **Implement**: set status `writing`. Spawn the writer named in the task's `writer:` field:
   - `claude-haiku` or `claude-sonnet`: spawn `writer` with the Agent tool's `model` override (`haiku` or `sonnet`).
   - `agy:<model>`: `cd <worktree> && ~/.claude/scripts/agy-delegate.sh -m <model> write -f <prompt-file>`. The prompt file says "Follow <absolute task path>". If the script refuses because of the sandbox, ask the user before using `--no-sandbox`.
3. **Run tests**: spawn `tester` with phase `run`.
4. **Budget check**: `python3 /home/naci/projects/personal/agentic_workflow/shared/scripts/diff_budget.py <task>`. Keep its output for the reviewer.
   - On a violation, send the report to the writer once, with "reduce, or justify in your report". Then rerun steps 3 and 4.
   - A violation that remains goes to the reviewer with the writer's justification.
5. **Simplify**: spawn `writer` (model `sonnet`) with `mode: simplify`, the task path, and the worktree. Skip this when the diff is under about 30 net lines. Then rerun step 3. If tests fail, have the simplify pass reverted.
6. **Review**: set status `review`. Spawn `reviewer` with the `model` override from the task's `reviewer:` field. Give it the task path, the worktree, the base, and the latest budget report.
   - `APPROVE`: go to step 7.
   - `CHANGES_REQUESTED`: send the findings to the writer (step 2), then steps 3, 4 and 6 again.
   - `ESCALATE`: rerun the review with model `opus`.
7. **Done**: set status `ready-for-human`. Run the budget check once more, so the final diff size is logged.

## Escalation (count from the Log, not from memory)
- 2 failed writer attempts on the same model: move one tier up (haiku, sonnet, opus), and note it in the Log.
- 2 review rounds with `CHANGES_REQUESTED`: stop, set status `blocked`, and ask the user.
- Any subagent reports `blocked` (spec ambiguity, out-of-scope change): stop and ask the user. Do not guess.

## Final report (5 lines max)
Branch, worktree, check command result, final diff size against the budget, review verdict, and the escalations used. The human pushes and merges.
