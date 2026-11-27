"""Tests for agent-profile orchestrator key and plugin sync. Run: python3 -m unittest discover -s tests

Each test builds a throwaway workspace (a copy of the script plus a fake plugin source and skill
store), a temp git repo and a temp profiles.toml. The real ~/.claude, ~/.gemini and repos are
never touched: the script derives its workspace from its own path and honours AGENT_PROFILES
and CLAUDE_HOME.
"""
import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

# Git hooks export GIT_DIR, GIT_INDEX_FILE and friends, and `git -C` does not override them.
# Drop them so temp-repo git calls (and the scripts under test) never touch the real repo.
for _k in [k for k in os.environ if k.startswith("GIT_")]:
    del os.environ[_k]

SCRIPT = Path(__file__).resolve().parent.parent / "shared" / "scripts" / "agent_profile.py"
PLUGIN = ".agents/plugins/agentic-pipeline"
EXCLUDE_LINE = "/" + PLUGIN


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        root = Path(os.path.realpath(self.tmp.name))
        self.ws, self.repo = root / "ws", root / "repo"
        (self.ws / "shared" / "scripts").mkdir(parents=True)
        shutil.copy(SCRIPT, self.ws / "shared" / "scripts" / "agent_profile.py")
        self.script = self.ws / "shared" / "scripts" / "agent_profile.py"
        skill = self.ws / "shared" / "skills" / "demo"
        skill.mkdir(parents=True)
        (skill / "SKILL.md").write_text("---\nname: demo\ndescription: demo skill\n---\n")
        self.src = self.ws / "gemini" / "plugins" / "agentic-pipeline"
        self.src.mkdir(parents=True)
        (self.src / "plugin.json").write_text('{"name": "agentic-pipeline"}\n')
        self.repo.mkdir()
        subprocess.run(["git", "-C", str(self.repo), "init", "-q"], check=True)
        self.claude_home = root / "claude_home"
        self.claude_home.mkdir()

    def tearDown(self):
        self.tmp.cleanup()

    def config(self, orchestrator=None, packs=("demo",)):
        lines = ['[packs.demo]', 'claude = ["demo"]', 'agy = ["demo"]', "",
                 f'[repos."{self.repo}"]', f"packs = {list(packs)!r}".replace("'", '"')]
        if orchestrator is not None:
            lines.append(f'orchestrator = "{orchestrator}"')
        (self.ws / "profiles.toml").write_text("\n".join(lines) + "\n")

    def run_cmd(self, cmd):
        env = {**os.environ, "AGENT_PROFILES": str(self.ws / "profiles.toml"),
               "CLAUDE_HOME": str(self.claude_home)}
        return subprocess.run(["python3", str(self.script), cmd], cwd=self.repo, env=env,
                              capture_output=True, text=True)

    def exclude(self):
        return (self.repo / ".git" / "info" / "exclude").read_text().splitlines()


class OrchestratorKey(Base):
    def test_ac1_default_is_claude(self):
        self.config()
        self.assertIn("orchestrator: claude", self.run_cmd("show").stdout)

    def test_ac1_explicit_values(self):
        for value in ("claude", "agy"):
            with self.subTest(value=value):
                self.config(value)
                self.assertIn(f"orchestrator: {value}", self.run_cmd("show").stdout)

    def test_ac1_unknown_value_warns_and_acts_as_claude(self):
        self.config("gemini")
        r = self.run_cmd("show")
        out = r.stdout + r.stderr
        self.assertIn("orchestrator: claude", r.stdout)
        self.assertIn("warn", out.lower())
        self.assertIn("gemini", out)
        self.run_cmd("sync")
        self.assertFalse((self.repo / PLUGIN).exists())


class AgyOrchestrator(Base):
    def test_ac2_sync_installs_marked_copy_and_excludes_it(self):
        self.config("agy")
        r = self.run_cmd("sync")
        self.assertEqual(r.returncode, 0, r.stderr)
        dst = self.repo / PLUGIN
        self.assertEqual((dst / "plugin.json").read_text(), (self.src / "plugin.json").read_text())
        self.assertTrue((dst / ".agent-profile").is_file())
        self.assertIn(EXCLUDE_LINE, self.exclude())

    def test_ac2_sync_is_idempotent(self):
        self.config("agy")
        self.run_cmd("sync")
        r = self.run_cmd("sync")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertTrue((self.repo / PLUGIN / "plugin.json").is_file())
        self.assertEqual(self.exclude().count(EXCLUDE_LINE), 1)

    def test_ac2_missing_source_warns_and_copies_nothing(self):
        self.config("agy")
        shutil.rmtree(self.src.parent)
        r = self.run_cmd("sync")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("warning", r.stderr)
        self.assertFalse((self.repo / PLUGIN).exists())


class ClaudeOrchestrator(Base):
    def test_ac3_removes_marked_copy_and_exclude_line(self):
        self.config("agy")
        self.run_cmd("sync")
        self.assertTrue((self.repo / PLUGIN).is_dir())
        self.config("claude")
        r = self.run_cmd("sync")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertFalse((self.repo / PLUGIN).exists())
        self.assertNotIn(EXCLUDE_LINE, self.exclude())

    def test_ac3_keeps_unmarked_copy_with_warning(self):
        self.config("claude")
        dst = self.repo / PLUGIN
        dst.mkdir(parents=True)
        (dst / "mine.txt").write_text("user file\n")
        r = self.run_cmd("sync")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual((dst / "mine.txt").read_text(), "user file\n")
        self.assertIn("agentic-pipeline", r.stderr)
        self.assertIn("warning", r.stderr)

    def test_ac4_ac5_skills_sync_unchanged_and_no_plugin(self):
        self.config("claude")
        r = self.run_cmd("sync")
        self.assertEqual(r.returncode, 0, r.stderr)
        link = self.repo / ".claude" / "skills" / "demo"
        self.assertTrue(link.is_symlink())
        self.assertEqual(os.path.realpath(link), str(self.ws / "shared" / "skills" / "demo"))
        copy = self.repo / ".agents" / "skills" / "demo"
        self.assertTrue((copy / "SKILL.md").is_file())
        self.assertTrue((copy / ".agent-profile").is_file())
        self.assertFalse((self.repo / PLUGIN).exists())
        ex = self.exclude()
        self.assertIn("/.claude/skills/demo", ex)
        self.assertIn("/.agents/skills/demo", ex)
        self.assertNotIn(EXCLUDE_LINE, ex)

    def test_ac5_skills_still_synced_for_agy_repo(self):
        self.config("agy")
        self.run_cmd("sync")
        self.assertTrue((self.repo / ".claude" / "skills" / "demo").is_symlink())
        self.assertTrue((self.repo / ".agents" / "skills" / "demo" / ".agent-profile").is_file())
        self.assertIn("/.agents/skills/demo", self.exclude())


if __name__ == "__main__":
    unittest.main()
