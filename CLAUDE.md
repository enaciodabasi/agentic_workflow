# Agentic Workflow Workspace

This repo is the source of truth for my agent setup. The global rules already load in every session (`~/.claude/CLAUDE.md` and `~/.gemini/GEMINI.md`). Do not duplicate them here.

## Layout
- `shared/`: agent-neutral files.
  - `AGENTS.user.md`: rules every agent includes.
  - `skills/`: the per-repo pack store. These skills are not global. `profiles.toml` (workspace root) maps packs to repos, and `agent-profile sync` links them in. Always-on skills go in `claude/skills/` or `gemini/skills/`.
  - `templates/`, `shell/` (the `claude`/`agy` wrappers that run the sync before launch).
  - `hooks/`: the push/merge/hook-bypass guard and `format-file.sh`.
  - `git-hooks/`: the global `core.hooksPath` dispatcher (secret scan, format check, Conventional Commits).
  - `scripts/`: `check_task.py`, `metrics_report.py`, `context_audit.py`.
  - `systemd/`: the weekly report timer.
- `claude/`: Claude Code only. `CLAUDE.user.md` (linked as `~/.claude/CLAUDE.md`), `agents/`, `skills/`, `scripts/`, `hooks/`, `statusline-command.sh`.
- `gemini/`: Antigravity `agy` only. `GEMINI.user.md` (linked as `~/.gemini/GEMINI.md`), `skills/`.
- `install.sh`: links all of this into `~/.claude` and `~/.gemini`, registers hooks, sets the global git hooks, and enables the timer. It is idempotent. Rerun it after adding a skill, hook, or agent.
- `.claude/skills/`: skills for working on this workspace only (`writing-for-agents`). Use it when editing rules, skills, or agents.
- `docs/`: strategy (`PATHS.md`), weekly `metrics/`, and `vendor.md` (third-party skills, their origin and changes).

## Editing rules
- Before committing, run `make check` (context audit, agy agent drift check, full test suite).
- A change here takes effect in every repo at the next session. Keep always-loaded files short.
- Put a rule in `shared/AGENTS.user.md` unless it only makes sense for one agent.
- Never name a rules file `CLAUDE.md`, `GEMINI.md`, or `AGENTS.md` inside a subfolder here. Agents would load it twice as a nested rules file.
- Test hooks with sample JSON on stdin before relying on them.
- `~/.claude/skills/synced/` is managed by account sync. `~/.gemini/config/hooks.json` and `mcp_config.json` also hold entries from other tools. `install.sh` merges into those files and never replaces them.
