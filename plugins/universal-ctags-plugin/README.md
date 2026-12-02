# universal-ctags-plugin

Definition lookup for any coding agent that can run a shell command. It uses a Universal Ctags
index that keeps itself fresh, so no agent-specific hooks are needed.

- `scripts/ctags-index`: builds or refreshes the index at `$(git rev-parse --absolute-git-dir)/ctags/tags`.
  This is per worktree and invisible to git. The `ctags/` subfolder keeps it apart from `.git/tags`,
  which editor plugins write with other options. Each run re-tags only the files that changed since the
  last run: edits, untracked files, staged deletes, reverts, commits, and checkouts. Each update
  merges new tags into the sorted index, which is linear in its size. Writes are atomic and locked.
- `scripts/ctags-find`: looks names up with `readtags` (binary search) and prints
  `path:line  kind  name  scope  signature`. It refreshes the index first. If a rebuild is
  running, it answers from the current index and warns instead of waiting. `-r` lists usages
  through `git grep -w`.
- Skill: `shared/skills/ctags/SKILL.md`, the `ctags` pack in `profiles.toml`.
- Install: `install.sh` links both scripts into `~/.local/bin`. The global git dispatcher refreshes
  existing indexes in the background after checkout, merge, and rewrite.
- Tests: `tests/test_ctags_tools.py`.

Requires `universal-ctags` (which provides `ctags` and `readtags`), plus git and flock.
