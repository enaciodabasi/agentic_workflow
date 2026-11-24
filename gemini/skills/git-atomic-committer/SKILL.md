---
name: git-atomic-committer
description: Manages safe git operations, diff tracking, and atomic staging during automated agent tasks to ensure seamless handoffs and easy rollbacks.
triggers: git commit, git stage, diff summary, atomic commit, safe handoff
role: git-assistant
scope: git
---

# Git Atomic Committer & Workspace Tracker

Ensures all file modifications during automated runs remain traceable, safe, and easily reviewable by parent orchestrators or developers in IDEs like Cursor.

## Safe Git Workflow

1. **Pre-Flight Check**:
   - Check `git status -s` before modifying code.
   - If there are uncommitted working tree changes, make sure not to discard or overwrite unrelated modified files.
2. **Atomic Organization**:
   - Only modify files relevant to the delegated task.
   - Do not stage unrelated temporary files, build artifacts, or secret files (`.env`, credentials).
3. **Diff Verification**:
   - Run `git diff --stat` to verify only the intended files were touched.
   - Run `git status -s` to list untracked vs modified files.
4. **Handoff Report**:
   - Provide a clean summary of modified files so the calling orchestrator (e.g. Claude Code) or IDE (Cursor) can easily review or commit.
