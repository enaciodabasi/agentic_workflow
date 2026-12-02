# agentic_workflow

A workspace for developing and maintaining software with several AI agents: Claude Code as the orchestrator, Antigravity CLI (`agy`, on a Gemini subscription) as a second worker, and room for more agents later.

The main goal is to spend as few tokens as possible without lowering quality. The approach:

- Route each job to the cheapest model that can do it well.
- Keep always-loaded context small and stable, so prompt caching works.
- Enforce rules with hooks and scripts instead of prompt text.
- Measure spend, then optimize.

This repo is the **single source of truth** for the agent setup. `install.sh` links it into `~/.claude` and `~/.gemini`, so every repo on the machine uses it.

## Layout

| Path | What it is |
|---|---|
| `shared/AGENTS.user.md` | Rules for every agent: token discipline, quality gates, git safety, task files |
| `claude/CLAUDE.user.md` | Claude-only rules. Includes the shared rules. Linked as `~/.claude/CLAUDE.md` |
| `gemini/GEMINI.user.md` | agy-only rules. Includes the shared rules. Linked as `~/.gemini/GEMINI.md` |
| `claude/agents/` | Subagents: `writer`, `tester`, `reviewer` |
| `claude/skills/`, `gemini/skills/` | Always-on skills for each agent |
| `shared/skills/` | Per-repo pack skills (language-specific), loaded only where `profiles.toml` selects them |
| `profiles.toml` | Maps skill packs and plugins to repos (by file detection or explicit entries) |
| `.claude/skills/` | Skills for working on this workspace only |
| `shared/templates/` | `task.md` (task spec, EARS acceptance criteria) and `design.md` (feature design, EARS requirements) |
| `shared/hooks/` | Push/merge/hook-bypass guard (Claude and agy), formatter helper |
| `claude/hooks/` | Claude hooks: read guard, rule-edit guard, spec check, auto-format, session start, metrics |
| `shared/git-hooks/` | Global git hooks: secret scan, format check, Conventional Commits |
| `shared/scripts/` | `agent_profile.py`, `check_task.py`, `diff_budget.py`, `metrics_report.py`, `context_audit.py` |
| `claude/scripts/agy-delegate.sh` | Headless delegation to agy (`plan` / `write`) |
| `shared/shell/agent-wrappers.sh` | `claude` / `agy` shell wrappers that sync skill packs before launch |
| `shared/systemd/` | Weekly metrics report timer |
| `tests/` | `unittest` suite for the checker and guards. Runs in this repo's pre-commit (`python3 -m unittest discover -s tests`) |
| `docs/` | Strategy (`PATHS.md`), third-party skill notes (`vendor.md`), weekly `metrics/` |

## Install

```bash
./install.sh
```

The script is idempotent: rerun it after adding an always-on skill, hook, or agent. Anything already in the way is moved to `~/.claude/backup-<time>/` or `~/.gemini/backup-<time>/`, never deleted. It does the following:

- **Links** agents, skills, scripts, templates, hooks, the statusline and the rules files into `~/.claude` and `~/.gemini`.
- **Registers hooks** in `~/.claude/settings.json` and `~/.gemini/config/hooks.json`, by merging and never replacing.
- **Sets `git config --global core.hooksPath`** to `shared/git-hooks`, but only if it is unset.
- **Puts `agent-profile` on PATH** (`~/.local/bin`) and adds the shell wrappers to `~/.bashrc`. Open a new shell afterwards.
- **Enables the systemd user timer** for the weekly metrics report.

Requirements: `bash`, `git`, `jq`, `python3` (3.11 or newer). Optional: `gitleaks`, `clang-format`, `rustfmt`, `ruff`, `prettier`.

## Daily use

| Command | What it does |
|---|---|
| `/design <feature>` | For larger features: writes `specs/<slug>/design.md` (EARS requirements R1..., architecture, interfaces, errors, test strategy, alternatives, task breakdown) and waits for your approval before any tasks |
| `/new-task <request>` | Writes a validated task spec in `tasks/<id>-<slug>.md`: scope, `path:line` context, acceptance criteria, check command, model choice |
| `/run-task <id>` | Runs a task in a worktree up to `ready-for-human`, in the mode set by the task's `mode:` field (see below). It escalates by rules |
| `/handoff` | Saves state into the task file before `/clear`. The next session is pointed at active tasks automatically |
| `agent-profile show` / `sync` | Shows or applies the repo's skill packs. Runs automatically through the wrappers |
| `~/.claude/scripts/agy-delegate.sh plan\|write -f <prompt>` | Delegates to agy, in the right repo, with bounded output and a full log in `~/.local/state/agy-delegate/` |

You review and commit as usual. **Only you push and merge.**

Task modes (`mode:` in the task file):
- `lite` (default): the orchestrator writes failing tests, implements, runs the check command, and one `reviewer` subagent checks the diff. One subagent per round: faster and cheaper on quota.
- `full`: a `tester` writes failing tests, a `writer` implements, and a `reviewer` checks; the orchestrator never reads source. Use it when the writer is agy (separate budget), the task comes from a design, or you leave it running. A task without `mode:` runs `full`.

In both modes the orchestrator runs the check command itself (no subagent), and the simplify pass runs only on a budget violation or bloat findings from the reviewer.

Model tiers: the orchestrator runs on Opus. Writers run on Sonnet, or Haiku when the spec is precise. The tester runs on Sonnet. The reviewer runs on Sonnet, and on Opus for risky diffs.

## What is enforced

| Mechanism | Rule |
|---|---|
| PreToolUse guard (Claude and agy) | Blocks `git push`, `git merge`, `gh pr merge`, `--no-verify` / `-n`, and changes to `core.hooksPath` |
| Read guard (Claude) | Denies full reads or bare `cat` of text files over 400 lines (`AGENT_READ_MAX_LINES`). Search first, then read a range |
| Rule-edit guard (Claude) | Asks before agents in other repos edit this workspace (mid-task edits invalidate the prompt cache) |
| Spec check (Claude) | `writer` and `tester` subagents refuse to start without a valid task file. A linked design must be `approved` and cover the task's requirements |
| Diff budget (`/run-task`) | `diff_budget.py` checks each task's diff against its `budget:` (files, net lines), Scope In, and `deps:`. Violations get one reduce pass (simplify in `full`), then go to the reviewer |
| Anti-bloat pass (`/run-task`) | On a budget violation or bloat findings, a `writer` in `mode: simplify` deletes what the criteria do not need (in `lite`, the orchestrator does). The reviewer treats deletable code or tests as findings |
| Auto-format (Claude) | Formats each edited file with the repo's own formatter config, if it has one |
| Git `pre-commit` (everyone) | Runs the repo's own hook, then blocks `.env` files, likely secrets (`gitleaks` if installed), and unformatted files (only where the repo configures a formatter) |
| Git `commit-msg` (everyone) | Requires Conventional Commits (`type(scope): subject`). Merge, revert and fixup messages pass |
| Workspace `pre-commit` | `context_audit.py` (fails if the always-loaded rule files exceed their token budgets), then the test suite |

To turn the git hooks off for one repo: `git config core.hooksPath .git/hooks` inside it. Repos that set their own hooks path (husky, pre-commit) are not affected.

## Skill packs

Language skills are not global. `profiles.toml` defines packs, for example `cpp` (`cpp-pro`, `clangd-lsp` on) and `rust` (`rust-engineer`, `rust-analyzer-lsp` on). A pack is selected by marker files in the repo, or explicitly:

```toml
[repos."~/projects/work/horatio"]
add = ["docs"]      # or: packs = ["cpp"] to turn detection off; skip = ["rust"]
```

`agent-profile sync` does three things:

- It links pack skills into the repo's `.claude/skills/`.
- It copies them into `.agents/skills/`, because agy ignores symlinked skills.
- It sets plugin switches in `.claude/settings.local.json`.

It hides all of these through `.git/info/exclude`, and it only touches its own files.

To add a pack: put the skill in `shared/skills/<name>/`, then add it to a pack in `profiles.toml`. No reinstall is needed.

## Metrics

- **Per session:** Claude token use (fresh input, cache writes and reads, output, per model and task) goes to `~/.local/state/agent-metrics/sessions.jsonl`. agy runs log their duration and outcome.
- **Per task:** diff size, test:code ratio, dependency changes and budget violations go to `diffs.jsonl`.
- **Weekly:** a report goes to `docs/metrics/<year>-W<week>.md` on Mondays at 09:00. Run it by hand with `python3 shared/scripts/metrics_report.py --days 7`.
- **Live:** the statusline shows context use, session cost (API-equivalent), and the 5h and 7d usage limits.

## Known limits

- agy's terminal sandbox is unavailable here (AppArmor restricts unprivileged user namespaces). `agy-delegate.sh write` refuses to run without it unless you pass `--no-sandbox`.
- Sessions started outside the shell wrappers (IDE, desktop app, `command claude`) do not sync skill packs first.
- Without `gitleaks`, the secret scan only checks a short list of common key formats.
- All paths are absolute. If you move this repo, rerun `./install.sh` from the new location.

## Uninstall

1. Remove the symlinks in `~/.claude` and `~/.gemini` that point into this repo, and `~/.local/bin/agent-profile`.
2. Restore `~/.claude/settings.json` and `~/.gemini/config/{hooks,skills}.json` from the newest `backup-*` folder, or delete the hook entries by hand.
3. Run `git config --global --unset core.hooksPath`.
4. Delete the `# agentic_workflow` line from `~/.bashrc`.
5. Run `systemctl --user disable --now agent-metrics-report.timer`.
