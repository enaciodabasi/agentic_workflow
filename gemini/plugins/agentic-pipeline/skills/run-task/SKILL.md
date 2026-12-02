---
name: run-task
description: Run one task spec through the tester, writer, and reviewer pipeline up to ready-for-human. Use when the user asks to do, run, or continue a task in tasks/.
---

# Run task

Task: the id or path the user gave (resolve an id like `7` to `tasks/0007-*.md`).

You are the orchestrator. Stay hands-off: do not read source code in this session. Subagents read and write; you read their short reports and `git diff --stat`.

## Before starting
- Validate: `python3 /home/naci/projects/personal/agentic_workflow/shared/scripts/check_task.py <task>`. If it fails, fix the spec first (see `new-task`).
- Read the task file, including its **Log**. If the log shows earlier steps, resume after the last completed one.
- Create the worktree unless it exists: `git worktree add <worktree> -b <branch> <base>`. Then load its skill packs: `cd <worktree> && agent-profile sync --quiet`.

## Running a role
Run each role with `invoke_subagent`, args `Subagents: [{Prompt, Role, TypeName, Model, Workspace: "inherit"}]` (or flat arguments `{Prompt, Role, TypeName, Model, Workspace: "inherit"}`). `Workspace: "inherit"` is required. Always pass `Model` explicitly: `"flash"` for `tester`, `writer`, and `reviewer`; `"pro"` for `writer-pro` and `reviewer-pro`; `"inherit"` for the `-inherit` variants (`writer-inherit`, `reviewer-inherit`). Omitting `Model` defaults to `inherit` and runs costly top-tier models. The prompt names the absolute task path and the absolute worktree path, and for the reviewer also the base and the latest budget report.

Model values in the task's `writer:` and `reviewer:` fields:
- `agy-flash`: TypeName `writer` or `reviewer`.
- `agy-pro`: TypeName `writer-pro` or `reviewer-pro`.
- A Claude value (`claude-haiku`, `claude-sonnet`, `sonnet`, `opus`): use Claude only for that role, and only when the field names a Claude model. Pass the prompt on stdin, not as a file in the worktree (write mode refuses a dirty tree): `cd <worktree> && /home/naci/projects/personal/agentic_workflow/claude/scripts/claude-delegate.sh -m <haiku|sonnet|opus> write -f -` for a writer, or `plan` for a reviewer. The prompt says "Follow <absolute task path>" and names the worktree.
- The tester is always an agy subagent.

## Swarm mode
Use this only when the user started the session with `/swarm`. Each agy role then runs as a swarm worker in place of `invoke_subagent`. Claude roles still go through `claude-delegate.sh`. Every other section of this skill still applies.

- Run workers sequentially, exactly like subagents: at most one worker is `working` at any time. Hand out a step only after the previous worker posted its `[done]` report and you logged it. Then `swarm_wait` until the next report.
- Add one worker per role, named `tester`, `writer`, `reviewer`. Add no narrator or monitor. When a role is needed again (tester phase `run`, a writer fix round), post to the existing worker by name. Kill each worker when the task reaches `ready-for-human` or `blocked`.
- Brief: "Follow the role rules in `/home/naci/projects/personal/agentic_workflow/gemini/plugins/agentic-pipeline/agents/<role>.md`", plus the same content as a subagent prompt: absolute task path, absolute worktree path, phase or mode, and for the reviewer the base and the latest budget report. The worker posts `[done]` with that role's report and does not commit.
- Pin `model` on every `add`. A model the user named for a role wins. Otherwise: tester and `agy-flash` get `gemini-3.8-flash-medium`, the `-inherit` variants leave `model` off, and for `agy-pro` ask the user which model to use.
- Escalating a worker one tier means `swarm{action:"model"}` on it: `gemini-3.8-flash-medium`, then `gemini-3.8-flash-high`, then the orchestrator's model. Log the switch.

## Commits
Subagents must not commit. The orchestrator commits after each step when `.git` is writable. Never set `ready-for-human` with uncommitted changes, unless a commit failed because `.git` is read-only; then note in the Log that the delegate commits after the run, but only if this session was launched by `agy-delegate.sh`. Otherwise, tell the user the tree is uncommitted.

## Steps
After every step, append one line to the task's **Log**: `<date> <step> <agent>/<model> -> <result>`. The log is the handoff: if context is compacted or cleared, the next session resumes from it.

1. **Tests first** (skip for pure refactors with existing coverage): run the `tester` with phase `write`. Set status `tests`.
   - **Red check**: read the tester's `red check` line. If it is not `ok`, send the listed tests back to the tester once. If it is still not `ok`, set status `blocked` and report to the user: a test that passes before the change tests nothing, or the behavior already exists and the spec needs a look.
2. **Implement**: set status `writing`. Run the writer named in the task's `writer:` field.
3. **Run tests**: run the `tester` with phase `run`.
4. **Budget check**: `python3 /home/naci/projects/personal/agentic_workflow/shared/scripts/diff_budget.py <task>`. Keep its output for the reviewer.
   - On a violation, send the report to the writer once, with "reduce, or justify in your report". Then rerun steps 3 and 4.
   - A violation that remains goes to the reviewer with the writer's justification.
5. **Simplify**: run the `writer` with `mode: simplify`, the task path, and the worktree. Skip this when the diff is under about 30 net lines. Then rerun step 3. If tests fail, have the simplify pass reverted.
6. **Review**: set status `review`. Run the reviewer named in the task's `reviewer:` field.
   - `APPROVE`: go to step 7.
   - `CHANGES_REQUESTED`: send the findings to the writer (step 2), then steps 3, 4 and 6 again.
   - `ESCALATE`: rerun the review one tier up: `agy-flash` to `agy-pro`, `agy-pro` to the `-inherit` variant, `sonnet` to `opus`.
7. **Done**: set status `ready-for-human`. Run the budget check once more, so the final diff size is logged.

## Escalation (count from the Log, not from memory)
- 2 failed writer attempts on the same model: move one tier up (`agy-flash`, then `agy-pro`, then the `-inherit` variant; for Claude writers `haiku`, `sonnet`, `opus`), and note it in the Log.
- 2 review rounds with `CHANGES_REQUESTED`: stop, set status `blocked`, and ask the user.
- Any subagent reports `blocked` (spec ambiguity, out-of-scope change): stop and ask the user. Do not guess.

## Final report (5 lines max)
Branch, worktree, check command result, final diff size against the budget, review verdict, and the escalations used. The human pushes and merges.
