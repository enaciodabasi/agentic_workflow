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

## Qt skills

Copied from `TheQtCompanyRnD/agent-skills` v1.8.2 (commit `dce0295`, BSD-3-Clause, Copyright (c) 2026 The Qt Company Ltd.) on 2026-11-28.
They live in `shared/skills/` and load through the `qt` pack in `profiles.toml`.
Each skill folder keeps its upstream `LICENSE.txt`. The `platforms/` folders (Windsurf, Copilot) were dropped.

| Skill | Changes |
|---|---|
| qt-cpp-review | Deep analysis runs inline in the main session, never in subagents. Large scopes are reviewed shard by shard, one after another. Agent-prompt instructions removed. Description shortened to <300 chars. |
| qt-qml-review | Same as qt-cpp-review. Description shortened to <300 chars. |
| qt-canvas2d, qt-qml, qt-qml-profiler | Description shortened to <300 chars to meet context budget. |
| qt-cmake-project, qt-qml-test, qt-qml-test-run, qt-ui-design | none |

Not kept: `cpp-review-agent` and `qml-review-agent`, because reviews run inline (parallel subagents crash this machine).
Also not kept: `qt-cpp-docs` and `qt-qml-docs` (the `docs` pack covers them), and `qt-figma-token-extraction` and `qt-figma-component-generation` (they need the Figma MCP).
Also not kept: the hosted Qt docs MCP server (`https://qt-docs-mcp.qt.io/mcp`), because it is a third-party service that is not approved. `qt-cmake-project` falls back to fetching doc.qt.io pages.

To update: clone the repo again, copy the kept skills, and re-apply the two review-skill changes.

## Flutter & Dart skills

Vendored on 2026-12-14 into `shared/skills/` and loaded through the `dart` and `flutter` packs in `profiles.toml`. Each copied skill folder includes its upstream `LICENSE` file.

- `Jeffallan/claude-skills` (commit `06f89ec`, MIT, Copyright (c) 2025): `flutter-expert` (no changes).
- `flutter/agent-plugins` (commit `ff6d472`, BSD-3-Clause, Copyright 2026 The Flutter Authors): all 10 `flutter-*` skills under `skills/` (no changes). Personal maintainer skills under `.agents/agents/` were not copied.
- `dart-lang/skills` (commit `f8b0bb9`, BSD-3-Clause, Copyright 2012, the Dart project authors): all 15 `dart-*` skills under `skills/`.

| Skill | Changes |
|---|---|
| dart-build-cli-app, dart-setup-ffi-assets, dart-use-path-package, dart-use-pattern-matching | Description shortened to <300 chars to meet context budget. |
| All other `dart-*`, `flutter-*`, `flutter-expert` | none |

To update: clone the repos again, copy the skills, and re-apply the four description shortenings if upstream still exceeds 300 chars.
