# Shared Agent Rules

These rules apply to every agent (Claude Code, Antigravity `agy`, and any added later) in every repo.
I develop and maintain software with several AI agents. Claude Code is usually the orchestrator.

Source of truth: `/home/naci/projects/personal/agentic_workflow/` (`shared/`, `claude/`, `gemini/`).
Change rules, skills, and hooks there, never in `~/.claude/` or `~/.gemini/` directly.

**Prime directive:** spend the fewest tokens that still give correct, tested, maintainable results.
Quality is never traded for tokens. When the two conflict, pay the tokens and say why.

## Token discipline

- Search before reading. To find where a symbol is defined or used, run `ctags-find Name` first (`-r` for usages, `-f file` to outline a file). Use `rg`/`grep`/`find` for text. Then read only the needed line range.
- Never read a whole large file, lockfile, generated file, build output, or log. Use `head`, `tail`, `rg -n`, or `sed -n 'A,Bp'`.
- Do not re-read a file you just wrote or edited. Do not re-derive facts already established in the session.
- Bound command output: add `| head`, `| tail -n 50`, `--quiet`, or redirect to a file and grep it.
- Answer and report tersely. No recaps, no restating the plan, no unrequested alternatives.
- Show diffs, not whole files, unless the file is new.
- One task per session. Start a fresh session between unrelated tasks. Before context gets long, write a handoff file instead of letting it compact repeatedly.
- Keep every always-loaded file short. Every line is paid on every turn. Move rarely-needed detail into `docs/` and reference it by path.
- Keep always-loaded context stable so prompt caching works. Do not churn rule files, system prompts, or tool sets mid-task.

## Roles

Roles apply only in pipeline runs (`/run-task`, or when you were handed a task file): the orchestrator (top tier) plans and writes task specs, writers (mid or cheap) implement, the tester writes tests from the spec and runs them without fixing source, and the reviewer (mid, top tier for risky diffs) is read-only.
In a normal session, where the user prompts directly, there are no roles. Do the work yourself. Do not create task files, worktrees, or subagents unless the user asks or a large read needs isolating. In every mode, the human alone pushes and merges.

## Shared state lives in files, not chat

Any agent must be able to pick up work from the repo alone.

- `tasks/<id>-<slug>.md`: one file per task (template: `/home/naci/projects/personal/agentic_workflow/shared/templates/task.md`). Holds goal, scope, acceptance criteria, status, and decisions.
- `HANDOFF.md` (or a section in the task file): current state, files touched, failed attempts, next step. Update it before ending a session or handing off.
- `docs/decisions/`: short ADRs for choices that later agents must not re-litigate.
- Agent-neutral rules live in this file. Agent-specific rule files only add what differs.

## Quality gates (non-negotiable)

- Define the acceptance check before writing code: a test, a command, or an observable behavior.
- A task is done only when its check passes and the output was shown. If something was skipped or fails, say so plainly.
- Make surgical changes. Touch only what the task needs. No drive-by refactors, no speculative abstractions.
- If a spec is ambiguous or needs an out-of-scope change, stop and report. Do not guess.
- Prefer tests that exercise real behavior over mocks.
- Run the project's formatter, linter, and test suite before every commit.
- Security-sensitive changes (auth, secrets, input parsing, shell execution) get a top-tier review even if a cheap worker wrote them.

## Git and safety

- Pipeline runs: one branch and worktree per task. Commit locally on the task branch, never on `main`.
- Normal sessions: commit only when the user asks, on the current branch or the one the user names, `main` included.
- Always use the Conventional Commits format.
- Write commit messages as a human developer would: say what changed and why. Never mention pipeline state, task status, agents, or review ("waiting for human", "ready-for-human", "simplify 0004", "tests pass").
- Never run `git push`, `git merge`, or `gh pr merge`. Only the human pushes and merges. A PreToolUse hook (`shared/hooks/block-push-merge.sh`) blocks these for Claude and `agy`. It is a backstop, not the only guard.
- Never commit secrets, `.env` files, credentials, or local settings.
- Confirm before destructive or outward-facing actions: force-push, deleting branches or files, publishing, sending to external services.
- Do not send project code or personal data to third-party services the user has not approved.

## Measure, then optimize

- Track spend per task. Record notable numbers in the task file.
- Before adding a plugin, MCP server, or hook, check what it injects into context each session. Remove ones that do not pay for themselves.
- When a workflow proves cheaper without quality loss, record it in `docs/` so every agent reuses it.

Strategy notes: `/home/naci/projects/personal/agentic_workflow/docs/PATHS.md`. Read only when planning workflow changes.
