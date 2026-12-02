"""Tests for ctags-index and ctags-find. Run: python3 -m unittest discover -s tests

Each test works in a throwaway git repo. GIT_CONFIG_GLOBAL points at an empty file so the
workspace's global git hooks stay out of the way.
"""
import os
import shutil
import subprocess
import tempfile
import time
import unittest
from pathlib import Path

W = Path(__file__).resolve().parent.parent
BIN = W / "plugins" / "universal-ctags-plugin" / "scripts"
FIND = str(BIN / "ctags-find")
INDEX = str(BIN / "ctags-index")

CPP = """namespace ns {
class Foo {
 public:
  int bar(int x);
};
int Foo::bar(int x) { return x; }
}
"""
PY = "def helper():\n    return 1\n"


@unittest.skipUnless(shutil.which("ctags") and shutil.which("readtags"), "universal-ctags not installed")
class CtagsTools(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.repo = Path(self.tmp.name) / "repo"
        (self.repo / "src").mkdir(parents=True)
        empty = Path(self.tmp.name) / "gitconfig"
        empty.write_text("")
        # Git hooks export GIT_DIR and friends; drop them so git calls never reach the real repo.
        self.env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
        self.env["GIT_CONFIG_GLOBAL"] = str(empty)
        self.git("init", "-q")
        self.git("config", "user.email", "t@example.com")
        self.git("config", "user.name", "t")
        self.write("src/c.cpp", CPP)
        self.write("src/m.py", PY)
        self.git("add", "-A")
        self.git("commit", "-qm", "feat: init")

    def tearDown(self):
        self.tmp.cleanup()

    def git(self, *args, cwd=None):
        subprocess.run(["git", *args], cwd=cwd or self.repo, env=self.env, check=True, capture_output=True)

    def write(self, rel, text):
        p = self.repo / rel
        p.write_text(text)
        # Make the edit newer than the index even on coarse-mtime filesystems.
        t = p.stat().st_mtime + 2
        os.utime(p, (t, t))

    def find(self, *args, cwd=None):
        r = subprocess.run([FIND, *args], cwd=cwd or self.repo, env=self.env, capture_output=True, text=True)
        return r.returncode, r.stdout

    def test_exact_lookup_gives_repo_relative_path_and_line(self):
        rc, out = self.find("bar")
        self.assertEqual(rc, 0)
        self.assertIn("src/c.cpp:4  prototype  bar  class:ns::Foo", out)
        self.assertIn("src/c.cpp:6  function  bar  class:ns::Foo", out)

    def test_qualified_prefix_and_kind(self):
        self.assertIn("src/c.cpp:6  function  ns::Foo::bar", self.find("ns::Foo::bar")[1])
        rc, out = self.find("-p", "-k", "function", "hel")
        self.assertEqual((rc, out.strip()), (0, "src/m.py:1  function  helper  ()"))

    def test_outline_from_subdir_in_line_order(self):
        rc, out = self.find("-f", "c.cpp", cwd=self.repo / "src")
        self.assertEqual(rc, 0)
        self.assertEqual([l.split()[0] for l in out.splitlines()],
                         ["src/c.cpp:1", "src/c.cpp:2", "src/c.cpp:4", "src/c.cpp:6"])

    def test_no_match_exits_1(self):
        self.assertEqual(self.find("nope"), (1, "no tags match: nope\n"))

    def test_limit_reports_the_rest(self):
        rc, out = self.find("-n", "1", "bar")
        self.assertEqual(out.splitlines()[-1], "... 1 more, raise -n or narrow with -k")

    def test_index_lives_in_git_dir_and_leaves_tree_clean(self):
        self.find("bar")
        self.assertTrue((self.repo / ".git" / "ctags" / "tags").is_file())
        r = subprocess.run(["git", "status", "--porcelain"], cwd=self.repo, env=self.env, capture_output=True, text=True)
        self.assertEqual(r.stdout, "")

    def test_uncommitted_edit_then_revert(self):
        self.find("helper")
        self.write("src/m.py", PY + "\ndef added():\n    pass\n")
        self.assertEqual(self.find("added")[1], "src/m.py:4  function  added  ()\n")
        self.git("checkout", "--", "src/m.py")
        self.assertEqual(self.find("added")[0], 1)

    def test_untracked_and_staged_delete(self):
        self.find("helper")
        self.write("src/new.c", "int fresh(void) { return 0; }\n")
        self.assertEqual(self.find("fresh")[0], 0)
        self.git("rm", "-q", "src/m.py")
        self.assertEqual(self.find("helper")[0], 1)

    def test_branch_switch(self):
        self.find("helper")
        self.git("checkout", "-qb", "b2")
        self.write("src/o.c", "int other(void) { return 0; }\n")
        self.git("add", "src/o.c")
        self.git("commit", "-qm", "feat: o")
        self.git("checkout", "-q", "-")
        self.assertEqual(self.find("other")[0], 1)
        self.git("checkout", "-q", "b2")
        self.assertEqual(self.find("other")[0], 0)

    def test_worktree_gets_its_own_index(self):
        wt = Path(self.tmp.name) / "wt"
        self.git("worktree", "add", "-q", str(wt), "HEAD")
        rc, out = self.find("helper", cwd=wt)
        self.assertEqual((rc, out), (0, "src/m.py:1  function  helper  ()\n"))
        path = subprocess.run([INDEX, "--path"], cwd=wt, env=self.env, capture_output=True, text=True).stdout
        self.assertIn("/.git/worktrees/wt/ctags/tags", path)
        self.assertFalse((wt / ".tags").exists())

    def test_if_exists_skips_repo_without_index(self):
        subprocess.run([INDEX, "--if-exists"], cwd=self.repo, env=self.env, check=True)
        self.assertFalse((self.repo / ".git" / "ctags" / "tags").exists())

    def test_non_ascii_file_name(self):
        self.write("src/\u00e4.c", "int umlaut_fn(void) { return 0; }\n")
        self.git("add", "-A")
        self.git("commit", "-qm", "feat: umlaut")
        self.assertEqual(self.find("umlaut_fn"), (0, "src/\u00e4.c:1  function  umlaut_fn  (void)\n"))

    def test_kind_aliases_cross_languages(self):
        self.write("src/k.py", "class K:\n    def meth(self):\n        pass\n")
        self.assertEqual(self.find("-k", "method", "meth")[1], "src/k.py:2  member  meth  class:K  (self)\n")
        rc, out = self.find("-k", "prototype|function", "bar")
        self.assertEqual(len(out.splitlines()), 2)
        self.assertEqual(self.find("-k", "x;y", "bar")[0], 2)

    def test_references(self):
        self.write("src/use.py", "from m import helper\nprint(helper())\nhelpers = 1\n")
        rc, out = self.find("-r", "helper")
        self.assertEqual(rc, 0)
        self.assertEqual(sorted(out.splitlines()), [
            "src/m.py:1: def helper():", "src/use.py:1: from m import helper", "src/use.py:2: print(helper())"])
        self.assertEqual(self.find("-r", "-n", "1", "helper")[1].splitlines()[-1], "... 2 more, raise -n")
        self.assertEqual(self.find("-r", "absent_name"), (1, "no references: absent_name\n"))

    def test_busy_lock_answers_from_current_index(self):
        self.find("helper")
        self.write("src/m.py", PY + "def later():\n    pass\n")
        lock = self.repo / ".git" / "ctags" / "lock"
        holder = subprocess.Popen(["flock", "-o", str(lock), "sleep", "5"])
        try:
            time.sleep(0.3)
            r = subprocess.run([FIND, "later"], cwd=self.repo, env=self.env, capture_output=True, text=True, timeout=3)
            self.assertEqual(r.returncode, 1)
            self.assertIn("results may be stale", r.stderr)
            self.assertEqual(subprocess.run([INDEX, "--try"], cwd=self.repo, env=self.env).returncode, 3)
        finally:
            holder.kill()
            holder.wait()
        self.assertEqual(self.find("later")[0], 0)

    def test_old_index_location_is_removed(self):
        for name in ("tags", "tags.head", "tags.dirty", "tags.lock"):
            (self.repo / ".git" / name).write_text("old\n")
        self.find("helper")
        self.assertFalse(any((self.repo / ".git" / n).exists() for n in ("tags", "tags.head", "tags.dirty", "tags.lock")))

    def test_bad_limit_is_usage_error(self):
        self.assertEqual(self.find("-n", "0", "bar")[0], 2)


if __name__ == "__main__":
    unittest.main()
