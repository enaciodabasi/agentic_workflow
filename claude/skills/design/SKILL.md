---
name: design
description: Write a reviewed design (specs/<slug>/design.md, EARS requirements) before tasks, for features that touch several components, add a module, or change a public interface.
argument-hint: <feature request>
---

# Design

Request: $ARGUMENTS

A wrong design caught here costs one review. Caught after implementation, it costs a rewrite. Do this step on the top-tier model, in the main session.

Skip it for small, local changes: use `/new-task` directly.

## Steps
1. **Clarify.** If the goal, the users, or the constraints are unclear, ask the user up to 5 concise questions in one message. Do not guess.
2. **Locate.** Find the affected code without reading whole files: `rg -n`, LSP, or a cheap locator subagent (`Explore`, model `haiku`) returning `path:line`. For repo-wide reading, use `agy-delegate.sh plan`.
3. **Write** `specs/<slug>/design.md` in the repo root from `~/.claude/templates/design.md`. Keep `status: draft`.
   - **Requirements** in EARS form, one per line, with stable ids `R1`, `R2`, and so on. Add `THE SYSTEM SHALL CONTINUE TO ...` lines for behavior that must not break.
   - **Architecture, Interfaces, Data model, Error handling**: concrete names and `path:line` pointers. No pasted code beyond signatures.
   - **Test strategy**: map every requirement to a test level.
   - **Alternatives considered**: at least one. For interface-heavy designs, apply "design it twice" from `~/.claude/skills/codebase-design/DESIGN-IT-TWICE.md`.
   - **Task breakdown**: tasks in dependency order, each naming the requirements it covers. Every requirement must be covered.
4. **Validate**: `python3 /home/naci/projects/personal/agentic_workflow/shared/scripts/check_task.py specs/<slug>/design.md`. Fix until it prints `ok`.
5. **Stop for review.** Give the user the path and a summary of 5 lines or fewer: the problem, the chosen approach, the main alternative rejected, the risks, and the number of tasks. Wait for approval or comments. Revise on comments.
6. **On explicit approval only**, set `status: approved`. Then create the tasks with `/new-task`, one per breakdown item. Each task sets `design: specs/<slug>/design.md` and `requirements: R1, R3`, and copies those requirements as its acceptance criteria.

Changing an approved design: set it back to `draft`, edit it, and get approval again. Never renumber requirement ids, because tasks reference them.
