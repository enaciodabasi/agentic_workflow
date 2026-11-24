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
2. **Implement**: set status `writing`. Spawn the writer named in the task's `writer:` field:
   - `claude-haiku` or `claude-sonnet`: spawn `writer` with the Agent tool's `model` override (`haiku` or `sonnet`).
   - `agy:<model>`: `cd <worktree> && ~/.claude/scripts/agy-delegate.sh -m <model> write -f <prompt-file>`. The prompt file says "Follow <absolute task path>". If the script refuses because of the sandbox, ask the user before using `--no-sandbox`.
3. **Run tests**: spawn `tester` with phase `run`.
4. **Review**: set status `review`. Spawn `reviewer` with the `model` override from the task's `reviewer:` field. Give it the task path, the worktree, and the base.
   - `APPROVE`: go to step 5.
   - `CHANGES_REQUESTED`: send the findings to the writer (step 2), then steps 3 and 4 again.
   - `ESCALATE`: rerun the review with model `opus`.
5. **Done**: set status `ready-for-human`.

## Escalation (count from the Log, not from memory)
- 2 failed writer attempts on the same model: move one tier up (haiku, sonnet, opus), and note it in the Log.
- 2 review rounds with `CHANGES_REQUESTED`: stop, set status `blocked`, and ask the user.
- Any subagent reports `blocked` (spec ambiguity, out-of-scope change): stop and ask the user. Do not guess.

## Final report (5 lines max)
Branch, worktree, check command result, review verdict, and the escalations used. The human pushes and merges.
