---
name: handoff
description: Write the current work state into the active task file (or HANDOFF.md) so a fresh session can resume after /clear. Use before clearing, switching tasks, or when context is getting long.
---

# Handoff

1. Find the active task: `tasks/*.md` in the repo root with status `tests`, `writing`, `review`, or `blocked`. If there are several, use the one this session worked on. If there is none, use `HANDOFF.md` in the repo root.
2. Replace the `## Handoff` section (create it at the end if missing) with 15 lines or fewer:
   - **State**: what is done and what is in progress. Include the branch and the last commit (`git log -1 --oneline`).
   - **Files touched**: paths only.
   - **Failed attempts**: what was tried and why it failed, so the next session does not repeat it.
   - **Decisions**: choices made that must not be re-litigated.
   - **Next step**: one concrete action.
3. Do not paste code, diffs, or logs. Use `path:line` pointers.
4. Tell the user it is safe to `/clear`. The next session gets the active task's path automatically at startup.
