---
name: run-task
description: Run one task spec up to ready-for-human, in lite mode (you implement, one reviewer pass) or full mode (tester, writer, and reviewer subagents). Use when the user asks to do, run, or continue a task in tasks/.
---

# Run task

Task: the id or path the user gave (resolve an id like `7` to `tasks/0007-*.md`).

## Mode
The task's `mode:` field picks the flow. A task without the field runs `full`.
- `lite`: you implement in the worktree yourself, then one reviewer subagent checks the diff. One subagent per round, so it is faster and uses less quota.
- `full`: tester and writer subagents do the work and you stay hands-off: do not read source code, only their short reports and `git diff --stat`. For tasks from a design and runs left unattended.

The user can override the mode for one run ("run 7 full").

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
- Add one worker per role, named `tester`, `writer`, `reviewer`. Add no narrator or monitor. When a role is needed again (a tester red-check retry, a writer fix round), post to the existing worker by name. Kill each worker when the task reaches `ready-for-human` or `blocked`.
- Brief: "Follow the role rules in `/home/naci/projects/personal/agentic_workflow/gemini/plugins/agentic-pipeline/agents/<role>.md`", plus the same content as a subagent prompt: absolute task path, absolute worktree path, phase or mode, and for the reviewer the base and the latest budget report. The worker posts `[done]` with that role's report and does not commit.
- Pin `model` on every `add`. A model the user named for a role wins. Otherwise: tester and `agy-flash` get `gemini-3.8-flash-medium`, the `-inherit` variants leave `model` off, and for `agy-pro` ask the user which model to use.
- Escalating a worker one tier means `swarm{action:"model"}` on it: `gemini-3.8-flash-medium`, then `gemini-3.8-flash-high`, then the orchestrator's model. Log the switch.

## Commits
Subagents must not commit. The orchestrator commits after each step, in Conventional Commits format, when `.git` is writable. Never set `ready-for-human` with uncommitted changes, unless a commit failed because `.git` is read-only; then note in the Log that the delegate commits after the run, but only if this session was launched by `agy-delegate.sh`. Otherwise, tell the user the tree is uncommitted.

## Steps
After every step, append one line to the task's **Log**: `<date> <step> <agent>/<model> -> <result>` (in lite mode the agent is `orchestrator`). The log is the handoff: if context is compacted or cleared, the next session resumes from it.

1. **Tests first** (skip for pure refactors with existing coverage). Set status `tests`.
   - `full`: run the `tester` with phase `write`.
   - `lite`: write the tests yourself, following the rules in `/home/naci/projects/personal/agentic_workflow/gemini/plugins/agentic-pipeline/agents/tester.md`.
   - **Red check**: run the new tests against the unchanged source. `SHALL` tests must fail because the behavior is missing; `SHALL CONTINUE TO` tests must pass. In `full`, read the tester's `red check` line and send failures back to the tester once. If it still fails, set status `blocked` and report to the user: a test that passes before the change tests nothing, or the behavior already exists and the spec needs a look.
2. **Implement**: set status `writing`. In `lite`, implement it yourself and touch only the files in Scope In. In `full`, run the writer named in the task's `writer:` field.
3. **Run the check**: run the task's check command yourself, never through a subagent: `cd <worktree> && set -o pipefail && <check command> 2>&1 | tail -n 30`. On failure, fix it in `lite`; in `full`, send the failing lines to the writer, which counts as a failed writer attempt.
4. **Budget check**: `python3 /home/naci/projects/personal/agentic_workflow/shared/scripts/diff_budget.py <task>`. Keep its output for the reviewer.
   - On a violation, reduce the diff once: in `lite` yourself, in `full` with a **simplify pass** (run the `writer` with `mode: simplify`, the task path, and the worktree). Then rerun steps 3 and 4. If the check fails after a simplify pass, have it reverted.
   - A violation that remains goes to the reviewer with a justification.
5. **Review**: set status `review`. Run the reviewer named in the task's `reviewer:` field.
   - `APPROVE`: go to step 6.
   - `CHANGES_REQUESTED`: fix the findings yourself in `lite`. In `full`, send bloat-only findings to a simplify pass and any other findings to the writer. Then steps 3, 4 and 5 again.
   - `ESCALATE`: rerun the review one tier up: `agy-flash` to `agy-pro`, `agy-pro` to the `-inherit` variant, `sonnet` to `opus`.
6. **Done**: set status `ready-for-human`. Run the budget check once more, so the final diff size is logged.

## Escalation (count from the Log, not from memory)
- `full`: 2 failed writer attempts on the same model: move one tier up (`agy-flash`, then `agy-pro`, then the `-inherit` variant; for Claude writers `haiku`, `sonnet`, `opus`), and note it in the Log.
- 2 review rounds with `CHANGES_REQUESTED`: stop, set status `blocked`, and ask the user.
- Spec ambiguity or a needed out-of-scope change (reported by a subagent, or found yourself in `lite`): stop and ask the user. Do not guess.

## Final report (5 lines max)
Mode, branch, worktree, check command result, final diff size against the budget, review verdict, and the escalations used. The human pushes and merges.
