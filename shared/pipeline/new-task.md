# New task steps

A precise spec is what lets a cheap writer succeed on the first try. Spend effort here, not on retries.

1. Find the repo root (`git rev-parse --show-toplevel`). Create `tasks/` there if it is missing.
2. Pick the id: the highest existing `tasks/NNNN-*.md` number plus 1, zero-padded to 4 digits. Pick a short kebab-case slug.
3. Locate the relevant code without reading whole files: `rg -n`, LSP, returning `path:line`.
4. Copy `/home/naci/projects/personal/agentic_workflow/shared/templates/task.md` to `tasks/<id>-<slug>.md` and fill every field:
   - `branch: task/<id>-<slug>`, `worktree: ../wt/<repo-name>-<id>`, `base:` the current default branch.
   - `mode:` `lite` (the orchestrator implements, one reviewer pass) by default. `full` (tester and writer subagents) when the writer is agy, the task comes from a design, or the user wants to leave it running.
   - `writer:` (used only in `full`) and `reviewer:`: see the model rules in the skill that pointed you here.
   - **Scope / In**: exact files or dirs. **Out**: nearby things that must not change. **Reuse**: existing helpers or patterns to use (`path:line`), or `none` after you have searched.
   - **budget**: size it to the change, tests included, e.g. a one-function fix `files<=2, lines<=+40`. A tight budget is the main defense against bloat. **deps**: `none` unless the user approved a package.
   - **Context**: `path:line` pointers and one existing example to follow. No pasted code.
   - **Acceptance criteria**: EARS lines with ids (`- [ ] AC1: WHEN <trigger> THE SYSTEM SHALL <response>`). Add `THE SYSTEM SHALL CONTINUE TO ...` for behavior that must not break, plus one exact `Check command`.
   - **From a design**: set `design:` and `requirements:`, then copy each covered requirement as a criterion, keeping its id (`AC1 (R2): ...`). The design must be `approved`.
5. If you cannot infer the acceptance criteria or the scope, ask the user one concise question. Do not guess. If the request touches several components, adds a module, or changes a public interface, and no approved design exists, recommend `/design` first.
6. Validate: `python3 /home/naci/projects/personal/agentic_workflow/shared/scripts/check_task.py tasks/<id>-<slug>.md`. Fix until it prints `ok`.
7. Report the path and a 3-line summary: goal, scope, check command.
