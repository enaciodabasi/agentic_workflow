# Paths to the Goal

Goal: develop and maintain software with Claude, Antigravity (Gemini), and future agents, at the lowest token cost that keeps quality and performance.

The four paths below build on each other. Each one is usable on its own. Path A is the floor; Path D is the ceiling.

---

## Starting point (observed 2026-11-24)

- `agy` (Antigravity CLI) is installed at `~/.local/bin/agy`. It supports headless print mode (`-p`), `--mode plan|auto|accept-edits`, `--model`, `--effort`, `--output-format json|stream-json`, `--json-schema`, `--sandbox`, `--print-timeout`, and an ACP server (`agy acp`).
- Gemini models available: `gemini-4-{neon,carbon,argon,hydrogen}-{low..xhigh}`.
- Skill `antigravity-delegate` and script `~/.claude/scripts/agy-delegate.sh` exist.
- Claude Code plugins active: caveman, claude-mem, context7, mattpocock-skills, karpathy-guidelines, and others.

Delegate script issues found on 2026-11-24, all fixed the same day in `claude/scripts/agy-delegate.sh`:

1. `--dangerously-skip-permissions` was passed in both modes. Now `plan` uses a read-only allowlist, and only `write` bypasses permissions, on a task branch.
2. No `--model` choice. Now there is `-m`, or `AGY_PLAN_MODEL` / `AGY_WRITE_MODEL`.
3. No timeout. Now `--print-timeout` defaults to 15m.
4. Full output went back into Claude's context. Now the script returns the last N lines and keeps the full log in `~/.local/state/agy-delegate/`.
5. Headless agy ran in the default project's folders (another repo), not the current directory. Now each folder gets its own agy project, through `--project` or `--new-project`.
6. `--mode auto` silently fell back to default mode because the terminal sandbox is unavailable. AppArmor blocks unprivileged user namespaces. Now `write` refuses without the sandbox unless `--no-sandbox` is given.

---

## Path A: Lean orchestrator (low setup, start here)

Claude Code is the single orchestrator. `agy` is a bulk worker. No new infrastructure.

### Steps

1. **Harden the delegate script.**
   - Add `--model` and `--effort` arguments with cheap defaults (for example `gemini-4-carbon-low` for scans).
   - Drop `--dangerously-skip-permissions` in `plan` mode. In `auto` mode, refuse to run unless the current directory is a git worktree on a non-default branch.
   - Add `--print-timeout 10m`.
   - Write full output to `.agents/runs/<timestamp>.md`. Return only the last N lines, or a summary section the prompt asks `agy` to emit. Claude reads more only if needed.
   - Use `--output-format json` with `--json-schema` for structured results (findings lists, file maps). Structured output is smaller and easier to verify.
2. **Define cheap subagents** in `.claude/agents/` with a `model:` frontmatter field:
   - `locator` (Haiku-class): read-only, returns `path:line` tables.
   - `builder` (Sonnet-class): 1–2 file mechanical edits.
   - `reviewer` (Sonnet-class): diff review, one line per finding.
   The main session stays on the top-tier model for planning and final review.
3. **Audit always-loaded context.** Run `/context` at session start. List what each plugin, MCP server, and hook injects. Disable what this repo does not use. Claude-mem, caveman, and many skills each add tokens to every session.
4. **Adopt context-hygiene habits** from CLAUDE.md section 1: `/clear` between tasks, handoff files, bounded output.
5. **Add a permission allowlist** (`.claude/settings.json`) for read-only commands (`rg`, `git diff`, test runners). Fewer prompts means fewer wasted turns.

### Third-party tools worth adding

- `ripgrep`, `fd`, `ast-grep`: precise search, small outputs.
- `ccusage`: reads Claude Code transcripts and reports token use per session and day.
- Serena (MCP): symbol-level navigation (find symbol, references, edit symbol body) instead of reading files. Large savings on big codebases. Measure its own context overhead first.
- `repomix`: packs selected parts of a repo into one file. Hand that file to Gemini (large context window) instead of letting Claude read many files.

### Trade-offs

- Cost: lowest setup time. Savings come mostly from routing and hygiene.
- Limit: Claude is always in the loop, so Claude tokens are still spent on orchestration.
- Exit criterion: per-task spend is measured, and the cheap-worker share of work is known.

---

## Path B: Agent-neutral shared protocol

Make the repo itself the coordination layer, so any agent can take any task. This is what makes "add another agent later" cheap.

### Steps

1. **Split rules into layers.**
   - `AGENTS.md`: all agent-neutral rules (token discipline, quality gates, git, task protocol). Many agents read this file natively (OpenAI Codex CLI, Aider via config, and others).
   - `CLAUDE.md`: `@AGENTS.md` import plus Claude-only notes (skills, subagents).
   - `GEMINI.md`: points to `AGENTS.md` plus Antigravity-only notes. Check whether `agy` reads `AGENTS.md` directly; if so, `GEMINI.md` can be minimal.
   One source of truth means no drift and no duplicate tokens.
2. **Task protocol.** Create `tasks/` with a template:
   ```
   id, title, owner-agent, status (todo|doing|review|done)
   goal, scope (files/dirs), out-of-scope
   acceptance check (exact command)
   budget (token or time cap), notes, decisions, handoff
   ```
   An agent claims a task by setting `owner-agent` and `status: doing` in a commit.
3. **Worktree per agent.** `git worktree add ../wt-<task> -b task/<id>`. Each agent works in its own worktree. Merges go through review.
4. **Role assignment by strength.**
   - Gemini (`agy`): repo-wide reading, test generation across many files, migrations with many similar edits, second-opinion reviews.
   - Claude: planning, tricky logic, final review, anything security-sensitive.
   - Future agents: plug into the same task files. No new prompts needed.
5. **Cross-review.** The agent that did not write the change reviews it. Different model families catch different mistakes, which improves quality at low cost.
6. **Decision log.** `docs/decisions/NNNN-title.md` (short ADRs). Agents read the index, not every ADR.

### Trade-offs

- Cost: a few hours to set up templates and scripts.
- Gain: agents are interchangeable, sessions are resumable, and Claude no longer has to hold coordination state in context.
- Risk: agents ignore the protocol. Mitigate with a check script (`scripts/check-task.sh`) that validates task-file fields before commit.

---

## Path C: Routed and measured (model gateway)

Put a router between agents and providers. Route by task class, enforce budgets, and see real spend.

### Steps

1. **Measurement first.** Use `ccusage` for Claude Code, and the caveman stats or Caveman Cloud gateway if you want per-workflow breakdowns. Record baseline cost per task class for one or two weeks.
2. **Gateway (optional).** LiteLLM proxy or OpenRouter gives one endpoint for many models, with per-key budgets, logging, and fallbacks. Useful when you add API-billed agents (Aider, custom Agent SDK scripts). Subscription CLIs (Claude Code on a plan, `agy` on Gemini) may not route through a gateway; keep them direct.
3. **Router script.** `scripts/route.sh <task-file>` reads the task class and budget and launches the right agent and model:
   - `scan` → `agy --mode plan --model gemini-4-carbon-low`
   - `mechanical` → `agy --mode auto` in a worktree, or `claude -p --model <sonnet-class>`
   - `design|debug|review` → interactive Claude on the top-tier model
4. **Headless Claude for batch work.** `claude -p "<spec>" --model <id> --max-turns N --output-format json` runs bounded, scriptable tasks. Pair it with `--allowedTools` to limit scope.
5. **Prompt caching.** For API-billed custom agents (Agent SDK), keep a stable system prompt and tool set so cache reads stay high. Cached input costs a fraction of fresh input.
6. **Escalation rule.** Cheap model fails the acceptance check twice → router reruns on the next tier and records it. Over time this data tells you which task classes are safe to downgrade.

### Trade-offs

- Cost: medium setup. A gateway adds a service to run.
- Gain: spend becomes visible and controllable per task class. Routing decisions become data-driven.
- Risk: over-routing to cheap models lowers quality. The acceptance check and escalation rule are the guard.

---

## Path D: Automated pipeline (issue to PR)

Agents run without you in the loop for routine work. You review PRs.

### Steps

1. **GitHub as the queue.** Issues with labels (`agent:gemini`, `agent:claude`, `class:mechanical`) map to task files.
2. **CI agents.** `anthropics/claude-code-action` in GitHub Actions handles `@claude` mentions and labeled issues. Add a similar job for `agy` if it can run headless in CI with your credentials. Check subscription terms first.
3. **Scheduled maintenance.** Scheduled cloud agents (Claude Code routines) or cron jobs for dependency bumps, flaky-test triage, and doc drift checks. Each gets a strict budget and opens a PR; it never pushes to main.
4. **Review gates.** Branch protection, required CI, and cross-model review comments before merge. A human approves every merge.
5. **Feedback loop.** A weekly job summarizes spend, escalations, and rejected PRs into `docs/metrics/`. Use it to tune the router from Path C.

### Trade-offs

- Cost: highest setup. Needs repos on GitHub, CI secrets, and careful permission scoping.
- Gain: routine maintenance runs unattended. Your time goes to review only.
- Risk: unattended agents with write access. Keep them on branches, with least-privilege tokens, and never with merge rights.

---

## Recommended rollout

1. **Week 1: Path A.** Fix the delegate script, add three cheap subagents, audit plugin overhead, start measuring with `ccusage`.
2. **Week 2–3: Path B.** Create `AGENTS.md`, the task template, and the worktree script. Run real tasks through it with both Claude and `agy`.
3. **Week 4+: Path C**, only if measurements show routing would save meaningful spend. Start with the router script; add a gateway only when an API-billed agent joins.
4. **Path D** once one real project lives on GitHub and Paths A–B are stable.

Success metrics to track from day one:

- Tokens (or cost) per completed task, by task class.
- Share of work done by cheap workers.
- Escalation rate (cheap worker failed, top tier redid it).
- Defect rate: PRs reverted or reopened.
