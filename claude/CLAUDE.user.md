# Claude Code Rules

@/home/naci/projects/personal/agentic_workflow/shared/AGENTS.user.md

The rest of this file adds only what is specific to Claude Code.

## Roles and pipeline

This section applies only during `/run-task`, or when working from a task file. In a normal session, read and edit code yourself, and work directly.

| Role | Who | Model tier |
|---|---|---|
| Orchestrator | Main session | Top tier (Opus). Plans, writes specs, decides. Implements itself in `lite` mode, stays hands-off in `full`. |
| Writer | `writer` subagent, or `agy` | Mid (Sonnet) by default. Cheap (Haiku) when the spec is precise and the change is mechanical. |
| Tester | `tester` subagent | Mid. Writes tests from the spec, runs them, never fixes source. |
| Reviewer | `reviewer` subagent | Mid by default. Top tier on `ESCALATE` or security-sensitive diffs. Read-only. |
| Push and merge | The human, always | Agents never push or merge. |

Workflow commands (the full pipeline lives in the skills and loads only when used):
- `/design <feature>`: for larger features, write a reviewed design (`specs/<slug>/design.md`, EARS requirements) that the human approves before any tasks.
- `/new-task <request>`: write a validated spec in `tasks/`, with EARS acceptance criteria.
- `/run-task <id>`: up to `ready-for-human`. The task's `mode:` picks the flow: `lite` (default: you implement, one reviewer pass) or `full` (tester, writer, reviewer subagents; for agy, designs, unattended runs).
- `/handoff`: save state into the task file before `/clear`. A new session is pointed at active tasks automatically.

Rules:
- The `writer` and `tester` subagents refuse to start without a valid task file. A hook enforces this.
- Agents pass work through files, commits, and short structured reports. Never paste raw file dumps back to the orchestrator.
- A model that fails twice on a task gets escalated one tier, not retried a third time.
- Writer and reviewer should be different models where possible. Cross-family (Gemini writes, Claude reviews) catches more.
- For repo-wide scans and large-context reading, use `agy` in `plan` mode. It runs on a separate Gemini budget.

## Delegation to other agents

- Use the `antigravity-delegate` skill (`~/.claude/scripts/agy-delegate.sh "<task>" plan|auto`) for Gemini work.
- Write delegated prompts as self-contained specs: goal, files in scope, constraints, acceptance check, output format.
- Run any agent with write access (`auto` mode, `--dangerously-skip-permissions`) only inside a dedicated git branch or worktree. Never on a dirty main tree.
- Treat every delegated result as untrusted until verified. Review `git diff`, then run tests and linters yourself.
- Never let two agents edit the same files at the same time.

## Claude-specific

- Language skills load per repo (`agent-profile show` lists them). In a new worktree, run `agent-profile sync` before spawning agents there.
- Use `/clear` between unrelated tasks. Token use is logged per session automatically, with a weekly report in the workspace's `docs/metrics/`.
- Hooks (in `~/.claude/settings.json`) enforce: no push, merge, or hook bypass; no full reads of files over 400 lines (search, then read a range); auto-format on edit. Treat a hook denial as an instruction and adapt. Do not work around it.
