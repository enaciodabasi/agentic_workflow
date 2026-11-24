---
name: antigravity-delegate
description: Offloads codebase scanning, architecture planning, mass test generation, or mechanical multi-file coding tasks to the local Antigravity CLI (Gemini subscription, separate budget). Activate for large repo-wide queries, repetitive boilerplate, or a Gemini second opinion.
---

# Antigravity CLI Delegation (Gemini Subscription)

`agy` runs headlessly on the user's Gemini subscription. Use it to save Claude context and budget.

## Command

```bash
~/.claude/scripts/agy-delegate.sh [-m <model>] [-t 15m] [-n 40] [--no-sandbox] plan|write -f <prompt-file>
~/.claude/scripts/agy-delegate.sh plan "<short prompt>"
```

- `plan`: read-only. Uses a read-only command allowlist, with no permission bypass. Use it for scans, audits, plans, and reviews.
- `write`: edits files and runs commands. The script refuses `main`, `master`, the default branch, and a detached HEAD. It needs agy's terminal sandbox. Pass `--no-sandbox` only when the user has accepted running unsandboxed.
- `-m`: model id from `agy models`. If omitted, the script uses `$AGY_PLAN_MODEL` / `$AGY_WRITE_MODEL`, else agy's default.
- agy runs in the git root of the current directory. Run the script from the target repo or worktree.

## How to call it

1. Write the prompt to a file and pass it with `-f`. Inline prompts that mention push or merge trip the Claude push/merge guard. Prefer pointing to a task file: `Follow tasks/<id>-<slug>.md`.
2. Make the prompt a complete spec: goal, files in scope, constraints, acceptance check, report format.
3. For `write`, create the task branch or worktree first, and `cd` into it.
4. The script prints only the last `-n` lines and the full log path. Read more of the log with `rg` or `tail` only if needed.

## After it returns

- Exit `0` means agy finished. It does not mean the work is correct. Exit `2`: the script refused (reason on stderr). Exit `3`: agy produced no output, usually because a permission was denied.
- After `write`, review `git diff <base>...HEAD`, then run the tests and linters yourself. Treat the result as untrusted until you verify it.
- Summarize for the user in a few lines what agy found or changed.
