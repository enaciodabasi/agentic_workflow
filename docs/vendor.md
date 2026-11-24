# Vendored skills

Copied from the `mattpocock-skills` plugin v1.3.1 (MIT, Copyright (c) 2026 Matt Pocock) on 2026-11-24, after the plugin was disabled.
Each copied skill folder contains the plugin's `LICENSE`. The `agents/openai.yaml` files were dropped.

| Skill | Location | Invocation | Changes |
|---|---|---|---|
| writing-for-agents | `.claude/skills/` (this workspace only) | model | none |
| grilling | `claude/skills/` | user (`/grilling`) | added `disable-model-invocation: true` |
| codebase-design | `claude/skills/` | user | added `disable-model-invocation: true` |
| domain-modeling | `claude/skills/` | user | added `disable-model-invocation: true` |
| prototype | `claude/skills/` | user | added `disable-model-invocation: true` |
| research | `claude/skills/` | user | added `disable-model-invocation: true` |
| wizard | `claude/skills/` | user | added `disable-model-invocation: true` |
| improve-codebase-architecture | `claude/skills/` | user (upstream) | reads `codebase-design` by path, because user-invoked skills cannot be called through the Skill tool |
| retro | `claude/skills/` | user (upstream) | none |

Not kept, because the workspace already covers them: `tdd` (tester agent), `code-review` (reviewer agent), `diagnosing-bugs` (`caveman:investigate-first`), `handoff` (own `/handoff`), `implement`, `implement-spec`, `to-spec` (`/new-task`, `/run-task`), `git-guardrails-claude-code`, `setup-pre-commit` (guard hook, global git hooks).
Not kept, because they need the plugin's issue-tracker setup (`setup-matt-pocock-skills`): `triage`, `to-tickets`, `wayfinder`.
Not kept, because they don't fit this work: TypeScript tooling, exercise scaffolding, the writing-* and teaching skills, and in-progress skills.

To update: diff against a newer plugin release and re-apply the changes in the table.
