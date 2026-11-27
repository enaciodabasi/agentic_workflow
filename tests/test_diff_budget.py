"""Tests for shared/scripts/diff_budget.py against a throwaway git repo. Run: python3 -m unittest discover -s tests"""
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

# Git hooks export GIT_DIR, GIT_INDEX_FILE and friends, and `git -C` does not override them.
# Drop them so temp-repo git calls (and the script under test) never touch the real repo.
for _k in [k for k in os.environ if k.startswith("GIT_")]:
    del os.environ[_k]

W = Path(__file__).resolve().parent.parent
SCRIPT = W / "shared" / "scripts" / "diff_budget.py"

TASK = """\
---
id: 0002
title: Add parser
status: writing
writer: claude-sonnet
reviewer: sonnet
worktree: .
branch: task/0002-parser
base: main
budget: {budget}
deps: {deps}
---

## Goal
Parse config.

## Scope
- In: src/, tests/
- Out: docs/
- Reuse: none

## Acceptance criteria
- [ ] AC1: THE SYSTEM SHALL parse config
- Check command: `true`
"""


class DiffBudget(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.repo = Path(self.tmp.name) / "repo"
        self.metrics = Path(self.tmp.name) / "metrics"
        (self.repo / "src").mkdir(parents=True)
        (self.repo / "src" / "a.py").write_text("x = 1\n")
        (self.repo / "Cargo.toml").write_text('[dependencies]\nserde = "1"\n')
        self.git("init", "-q", "-b", "main")
        self.git("add", "-A")
        self.git("commit", "-q", "-m", "chore: init")
        self.git("checkout", "-q", "-b", "task/0002-parser")

    def tearDown(self):
        self.tmp.cleanup()

    def git(self, *args):
        subprocess.run(["git", "-C", str(self.repo), "-c", "user.name=t", "-c", "user.email=t@t", *args],
                       check=True, capture_output=True)

    def run_check(self, budget="files<=3, lines<=+20", deps="none"):
        task = self.repo / "tasks" / "0002-parser.md"
        task.parent.mkdir(exist_ok=True)
        task.write_text(TASK.format(budget=budget, deps=deps))
        # Keep the task file itself out of the diff, like a real task folder outside the worktree.
        (self.repo / ".git" / "info" / "exclude").write_text("tasks/\n")
        env = {**os.environ, "AGENT_METRICS_DIR": str(self.metrics)}
        r = subprocess.run(["python3", str(SCRIPT), str(task)], capture_output=True, text=True, env=env)
        return r.returncode, r.stdout

    def test_within_budget(self):
        (self.repo / "src" / "parser.py").write_text("def parse():\n    return {}\n")
        (self.repo / "tests").mkdir()
        (self.repo / "tests" / "test_parser.py").write_text("def test_ac1():\n    assert True\n")
        rc, out = self.run_check()
        self.assertEqual(rc, 0, out)
        self.assertIn("code +2, tests +2", out)
        rec = json.loads((self.metrics / "diffs.jsonl").read_text().splitlines()[-1])
        self.assertEqual((rec["task"], rec["files"], rec["violations"]), ("0002", 2, 0))

    def test_over_line_budget(self):
        (self.repo / "src" / "big.py").write_text("x = 1\n" * 50)
        rc, out = self.run_check()
        self.assertEqual(rc, 1)
        self.assertIn("net lines added: +50 > budget +20", out)

    def test_over_file_budget(self):
        for i in range(4):
            (self.repo / "src" / f"m{i}.py").write_text("x = 1\n")
        rc, out = self.run_check()
        self.assertIn("files changed: 4 > budget 3", out)

    def test_outside_scope(self):
        (self.repo / "NOTES.md").write_text("summary of my changes\n")
        rc, out = self.run_check()
        self.assertEqual(rc, 1)
        self.assertIn("outside Scope In: NOTES.md", out)

    def test_scope_entries_formats_used_in_task_files(self):
        sys.path.insert(0, str(SCRIPT.parent))
        from diff_budget import scope_entries
        self.assertEqual(scope_entries("- In: a.py; b/c.md (comment lines only); `d/` (new)"),
                         ["a.py", "b/c.md", "d/"])
        self.assertEqual(scope_entries("- In: p/ (x.json, y/); s/{a,b}/S.md (note); t.sh"),
                         ["p/", "s/a/S.md", "s/b/S.md", "t.sh"])
        self.assertEqual(scope_entries("- In: src/, tests/ and docs/"), ["src/", "tests/", "docs/"])

    def test_unlisted_dependency(self):
        with open(self.repo / "Cargo.toml", "a") as fh:
            fh.write('tokio = "1"\n')
        rc, out = self.run_check(budget="files<=3, lines<=+20")
        self.assertIn("possible new dependency in Cargo.toml", out)

    def test_listed_dependency_allowed(self):
        with open(self.repo / "Cargo.toml", "a") as fh:
            fh.write('tokio = "1"\n')
        rc, out = self.run_check(deps="tokio")
        self.assertNotIn("possible new dependency", out)

    def test_deletions_offset_additions(self):
        (self.repo / "src" / "a.py").write_text("")
        (self.repo / "src" / "b.py").write_text("y = 2\n")
        rc, out = self.run_check(budget="files<=3, lines<=+0")
        self.assertEqual(rc, 0, out)
        self.assertIn("net +0", out)

    def test_task_copy_inside_linked_worktree(self):
        # `worktree:` is relative to the main checkout, also when the task file is the worktree's copy.
        self.git("checkout", "-q", "main")
        self.git("branch", "-q", "-D", "task/0002-parser")
        wt = Path(self.tmp.name) / "wt" / "repo-0002"
        self.git("worktree", "add", "-q", str(wt), "-b", "task/0002-parser", "main")
        (wt / "src" / "parser.py").write_text("def parse():\n    return {}\n")
        task = wt / "tasks" / "0002-parser.md"
        task.parent.mkdir()
        task.write_text(TASK.format(budget="files<=3, lines<=+20", deps="none")
                        .replace("worktree: .", "worktree: ../wt/repo-0002"))
        (self.repo / ".git" / "info" / "exclude").write_text("tasks/\n")
        env = {**os.environ, "AGENT_METRICS_DIR": str(self.metrics)}
        r = subprocess.run(["python3", str(SCRIPT), str(task)], capture_output=True, text=True, env=env)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("1 files, +2 -0", r.stdout)


if __name__ == "__main__":
    unittest.main()
