"""Tests for claude-delegate.sh, agy-delegate.sh and the agy shell wrapper (task 0006).
Run: python3 -m unittest discover -s tests

`claude` and `agy` are stubs on PATH that print their argv, cwd and stdin. The real binaries never run.
"""
import json
import os
import subprocess
import tempfile
import unittest
from pathlib import Path

# Git hooks export GIT_DIR, GIT_INDEX_FILE and friends, and `git -C` does not override them.
# Drop them so temp-repo git calls (and the scripts under test) never touch the real repo.
for _k in [k for k in os.environ if k.startswith("GIT_")]:
    del os.environ[_k]

W = Path(__file__).resolve().parent.parent
CLAUDE_DELEGATE = W / "claude" / "scripts" / "claude-delegate.sh"
AGY_DELEGATE = W / "claude" / "scripts" / "agy-delegate.sh"
WRAPPERS = W / "shared" / "shell" / "agent-wrappers.sh"

STUB = """#!/usr/bin/env bash
echo "STUB-ARGV: $*"
echo "STUB-CWD: $(pwd -P)"
for i in $(seq 1 ${STUB_LINES:-0}); do echo "filler line $i"; done
"""


def sh(cmd, cwd, env, **kw):
    return subprocess.run(cmd, cwd=cwd, env=env, capture_output=True, text=True, timeout=60, **kw)


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        t = Path(self.tmp.name).resolve()
        self.t = t
        bindir = t / "bin"
        bindir.mkdir()
        for name in ("claude", "agy"):
            p = bindir / name
            p.write_text(STUB)
            p.chmod(0o755)
        self.gemini = t / "gemini"
        (self.gemini / "config" / "projects").mkdir(parents=True)
        self.repo = t / "repo"
        self.repo.mkdir()
        self.git("init", "-q", "-b", "main")
        self.git("-c", "user.name=t", "-c", "user.email=t@t", "commit", "-q", "--allow-empty", "-m", "chore: init")
        (self.repo / "sub").mkdir()
        self.env = {
            **os.environ,
            "PATH": f"{bindir}:{os.environ['PATH']}",
            "HOME": str(t / "home"),
            "GEMINI_HOME": str(self.gemini),
            "XDG_STATE_HOME": str(t / "state"),
            "AGENT_METRICS_DIR": str(t / "metrics"),
        }
        (t / "home").mkdir()
        self.prompt = t / "prompt.txt"
        self.prompt.write_text("PROMPT-BODY-XYZ\n")

    def git(self, *a):
        subprocess.run(["git", *a], cwd=self.repo, check=True, capture_output=True)

    def register_project(self, pid):
        (self.gemini / "config" / "projects" / f"{pid}.json").write_text(json.dumps(
            {"id": pid, "projectResources": {"resources": [{"folderUri": f"file://{self.repo}"}]}}))


class ClaudeDelegate(Base):
    def run_cd(self, *args, cwd=None, extra_env=None):
        env = {**self.env, **(extra_env or {})}
        return sh(["bash", str(CLAUDE_DELEGATE), *args], cwd or self.repo, env)

    def test_ac1_plan_runs_claude_p_readonly_in_git_root_with_model(self):
        r = self.run_cd("-m", "sonnet", "plan", "-f", str(self.prompt), cwd=self.repo / "sub")
        out = r.stdout
        self.assertEqual(r.returncode, 0, r.stderr + out)
        self.assertIn("-p", out.split("STUB-ARGV:")[1].splitlines()[0].split())
        self.assertIn("--permission-mode plan", out)
        self.assertIn("sonnet", out)
        self.assertIn(f"STUB-CWD: {self.repo}", out)
        self.assertIn("PROMPT-BODY-XYZ", out)

    def test_ac1_report_is_bounded(self):
        r = self.run_cd("plan", "-f", str(self.prompt), extra_env={"STUB_LINES": "500"})
        self.assertLess(len(r.stdout.splitlines()), 100, r.stdout[-300:])

    def test_ac1_write_refuses_main_branch(self):
        r = self.run_cd("write", "-f", str(self.prompt))
        self.assertEqual(r.returncode, 2)
        self.assertIn("refuses branch 'main'", r.stderr)
        self.assertNotIn("STUB-ARGV", r.stdout)

    def test_ac1_write_refuses_detached_head(self):
        self.git("checkout", "-q", "--detach")
        r = self.run_cd("write", "-f", str(self.prompt))
        self.assertEqual(r.returncode, 2)
        self.assertIn("detached HEAD", r.stderr)

    def test_ac1_write_refuses_dirty_tree(self):
        self.git("checkout", "-q", "-b", "task/0001-x")
        (self.repo / "dirty.txt").write_text("x")
        r = self.run_cd("write", "-f", str(self.prompt))
        self.assertEqual(r.returncode, 2)
        self.assertIn("clean working tree", r.stderr)
        self.assertNotIn("STUB-ARGV", r.stdout)

    def test_ac1_write_runs_on_clean_task_branch(self):
        self.git("checkout", "-q", "-b", "task/0001-x")
        r = self.run_cd("-m", "sonnet", "write", "-f", str(self.prompt))
        self.assertEqual(r.returncode, 0, r.stderr + r.stdout)
        self.assertIn("STUB-ARGV", r.stdout)
        self.assertIn("--permission-mode acceptEdits", r.stdout)

    def test_ac1_rejects_bad_mode(self):
        r = self.run_cd("bogus", "-f", str(self.prompt))
        self.assertEqual(r.returncode, 2)
        self.assertIn("mode must be", r.stderr)

    def test_ac1_rejects_non_numeric_lines(self):
        r = self.run_cd("-n", "abc", "plan", "-f", str(self.prompt))
        self.assertEqual(r.returncode, 2)
        self.assertIn("-n needs a number", r.stderr)
        self.assertNotIn("STUB-ARGV", r.stdout)


class AgyWrapper(Base):
    def run_agy(self, *args):
        cmd = f'source "{WRAPPERS}"; cd "{self.repo}/sub"; agy "$@"'
        return sh(["bash", "-c", cmd, "bash", *args], self.repo, self.env)

    def test_ac2_registered_project_is_passed(self):
        self.register_project("proj-abc")
        r = self.run_agy("-p", "hi")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("--project proj-abc", r.stdout)
        self.assertNotIn("--new-project", r.stdout)

    def test_ac2_new_project_when_unregistered(self):
        r = self.run_agy("-p", "hi")
        self.assertIn("--new-project", r.stdout)
        self.assertNotIn("--project ", r.stdout)

    def test_ac2_caller_project_or_conversation_wins(self):
        self.register_project("proj-abc")
        for args in (["--project", "mine"], ["--conversation", "c1"], ["-r", "c1"], ["-c"], ["--remote-agent"]):
            with self.subTest(args=args):
                out = self.run_agy(*args, "-p", "hi").stdout
                self.assertNotIn("proj-abc", out)
                self.assertNotIn("--new-project", out)
                self.assertIn(" ".join(args), out)

    def test_ac2_subcommands_and_caller_new_project_not_pinned(self):
        self.register_project("proj-abc")
        for args in (["models"], ["mcp", "list"], ["--new-project", "-p", "hi"]):
            with self.subTest(args=args):
                out = self.run_agy(*args).stdout
                self.assertIn("STUB-ARGV: " + " ".join(args) + "\n", out)


class AgyDelegateRegression(Base):
    def test_ac3_agy_delegate_plan_still_runs_agy_with_project(self):
        self.register_project("proj-abc")
        r = sh(["bash", str(AGY_DELEGATE), "plan", "-f", str(self.prompt)], self.repo / "sub", self.env)
        self.assertEqual(r.returncode, 0, r.stderr + r.stdout)
        self.assertIn("--mode plan", r.stdout)
        self.assertIn("--project proj-abc", r.stdout)
        self.assertIn(f"workspace: {self.repo}", r.stdout)


class AgyDelegateSandboxFailure(Base):
    """AC6 of task 0007: a sandbox-unavailable report from agy fails write-mode runs."""
    MSG = "terminal sandbox is not available"

    def setUp(self):
        super().setUp()
        self.git("checkout", "-q", "-b", "task/0007-x")
        self.bindir = self.t / "bin"
        bw = self.bindir / "bwrap"
        bw.write_text("#!/usr/bin/env bash\nexit 0\n")
        bw.chmod(0o755)

    def fake_agy(self, text):
        a = self.bindir / "agy"
        a.write_text(f"#!/usr/bin/env bash\necho '{text}'\n")
        a.chmod(0o755)

    def write(self, *flags):
        return sh(["bash", str(AGY_DELEGATE), *flags, "write", "-f", str(self.prompt)], self.repo, self.env)

    def test_0007_ac6_sandbox_unavailable_fails_with_cause(self):
        self.fake_agy(self.MSG)
        r = self.write()
        self.assertNotEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("sandbox", (r.stderr + r.stdout).lower())

    def test_0007_ac6_no_sandbox_flag_does_not_fail_for_it(self):
        self.fake_agy(self.MSG)
        (self.bindir / "bwrap").write_text("#!/usr/bin/env bash\nexit 1\n")
        r = self.write("--no-sandbox")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)

    def test_0007_sandbox_fallback_recorded_in_metrics(self):
        self.fake_agy(self.MSG)
        self.write()
        rec = [json.loads(l) for l in (self.t / "metrics" / "agy-runs.jsonl").read_text().splitlines()]
        self.assertEqual(rec[-1]["exit"], 4)
        self.assertEqual(rec[-1]["mode"], "write")

    def test_0007_ac6_normal_output_succeeds(self):
        self.fake_agy("all done")
        r = self.write()
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)


class AgyDelegateCommitAndAuto(Base):
    """AC7 and AC9 of task 0007: leftover changes are committed; the auto-mode notice only warns."""
    CC = r"^(feat|fix|chore|docs|test|refactor)(\(.+\))?: \S"
    AUTO = "--mode auto is not available for this account; continuing in the default mode"

    def setUp(self):
        super().setUp()
        self.git("checkout", "-q", "-b", "task/x")
        self.bindir = self.t / "bin"
        bw = self.bindir / "bwrap"
        bw.write_text("#!/usr/bin/env bash\nexit 0\n")
        bw.chmod(0o755)
        self.env.update(GIT_AUTHOR_NAME="t", GIT_AUTHOR_EMAIL="t@t", GIT_COMMITTER_NAME="t", GIT_COMMITTER_EMAIL="t@t")

    def fake_agy(self, text="done", leave_file=False):
        a = self.bindir / "agy"
        touch = "echo content > leftover.txt\n" if leave_file else ""
        a.write_text(f"#!/usr/bin/env bash\n{touch}echo '{text}'\n")
        a.chmod(0o755)

    def run_mode(self, mode):
        args = ["-f", str(self.prompt)]
        return sh(["bash", str(AGY_DELEGATE), mode, *args], self.repo, self.env)

    def out(self, *a):
        return subprocess.run(["git", *a], cwd=self.repo, capture_output=True, text=True).stdout.strip()

    def test_0007_ac7_write_commits_leftovers_on_task_branch(self):
        self.fake_agy(leave_file=True)
        before = int(self.out("rev-list", "--count", "HEAD"))
        r = self.run_mode("write")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual(int(self.out("rev-list", "--count", "HEAD")), before + 1)
        self.assertRegex(self.out("log", "-1", "--format=%s"), self.CC)
        self.assertTrue(self.out("log", "-1", "--format=%s").startswith("chore(agy): "))
        self.assertIn("task/x", self.out("log", "-1", "--format=%b"))
        self.assertEqual(self.out("status", "--porcelain"), "")
        self.assertEqual(self.out("rev-parse", "--abbrev-ref", "HEAD"), "task/x")
        self.assertIn("leftover.txt", self.out("show", "--name-only", "--format=", "HEAD"))

    def test_0007_ac7_no_commit_when_clean_or_plan(self):
        self.fake_agy()
        head = self.out("rev-parse", "HEAD")
        self.assertEqual(self.run_mode("write").returncode, 0)
        self.assertEqual(self.out("rev-parse", "HEAD"), head)
        self.fake_agy(leave_file=True)
        self.assertEqual(self.run_mode("plan").returncode, 0)
        self.assertEqual(self.out("rev-parse", "HEAD"), head)

    def test_0007_ac7_never_commits_on_default_branch(self):
        self.git("checkout", "-q", "main")
        self.fake_agy(leave_file=True)
        head = self.out("rev-parse", "HEAD")
        r = self.run_mode("write")
        self.assertNotEqual(r.returncode, 0)
        self.assertEqual(self.out("rev-parse", "HEAD"), head)

    def fake_agy_marker(self):
        a = self.bindir / "agy"
        a.write_text("#!/usr/bin/env bash\ntouch \"$(dirname \"$0\")/agy-ran\"\necho done\n")
        a.chmod(0o755)
        return self.bindir / "agy-ran"

    def test_0007_review_write_refuses_dirty_tree(self):
        for dirty in ("untracked", "modified"):
            with self.subTest(dirty):
                self.git("reset", "-q", "--hard")
                self.git("clean", "-fdq")
                if dirty == "modified":
                    (self.repo / "tracked.txt").write_text("a\n")
                    self.git("add", "tracked.txt")
                    self.git("commit", "-q", "-m", "chore: add tracked")
                    (self.repo / "tracked.txt").write_text("b\n")
                else:
                    (self.repo / "dirty.txt").write_text("x\n")
                marker = self.fake_agy_marker()
                marker.unlink(missing_ok=True)
                r = self.run_mode("write")
                self.assertNotEqual(r.returncode, 0, r.stdout + r.stderr)
                self.assertRegex((r.stdout + r.stderr).lower(), r"clean|dirty|uncommitted")
                self.assertFalse(marker.exists(), "agy ran on a dirty tree")

    def test_0007_review_plan_runs_on_dirty_tree(self):
        (self.repo / "dirty.txt").write_text("x\n")
        marker = self.fake_agy_marker()
        r = self.run_mode("plan")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertTrue(marker.exists())

    def test_0007_ac9_auto_mode_notice_warns_without_failing(self):
        self.fake_agy(text=self.AUTO)
        r = self.run_mode("write")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("warning", (r.stdout + r.stderr).lower())


if __name__ == "__main__":
    unittest.main()
