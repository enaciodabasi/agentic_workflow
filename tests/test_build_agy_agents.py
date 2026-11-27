"""Tests for shared/scripts/build_agy_agents.py. Run: python3 -m unittest discover -s tests"""
import re
import subprocess
import sys
import unittest
from pathlib import Path

W = Path(__file__).resolve().parent.parent
SCRIPT = W / "shared" / "scripts" / "build_agy_agents.py"
SRC = W / "claude" / "agents"
OUT = W / "gemini" / "plugins" / "agentic-pipeline" / "agents"
ROLES = ["writer", "tester", "reviewer"]
MODEL_MAP = {"haiku": "flash", "sonnet": "flash", "opus": "pro"}
CLAUDE_TOOLS = {"Read", "Grep", "Glob", "Edit", "Write", "Bash"}


def run(*args):
    return subprocess.run([sys.executable, str(SCRIPT), *args], cwd=W, capture_output=True, text=True)


def split(path):
    """Return (frontmatter dict, body). Lists parsed from `[a, b]` or `- a` blocks."""
    m = re.match(r"---\n(.*?)\n---\n(.*)\Z", path.read_text(), re.S)
    assert m, f"no frontmatter in {path}"
    fm, key = {}, None
    for line in m.group(1).splitlines():
        if line.startswith((" ", "-")) and key:
            fm[key].append(line.strip().lstrip("-").strip().strip("'\""))
            continue
        k, _, v = line.partition(":")
        key, v = k.strip(), v.strip()
        if v == "":
            fm[key] = []
        elif v.startswith("["):
            fm[key] = [x.strip().strip("'\"") for x in v.strip("[]").split(",") if x.strip()]
        else:
            fm[key] = v.strip("'\"")
    return fm, m.group(2)


class BuildAgyAgents(unittest.TestCase):
    def setUp(self):
        self.src_before = {p.name: p.read_bytes() for p in SRC.glob("*.md")}
        self.out_before = {p: p.read_bytes() for p in OUT.glob("*.md")} if OUT.exists() else {}

    def tearDown(self):
        for p in OUT.glob("*.md") if OUT.exists() else []:
            if p not in self.out_before:
                p.unlink()
        for p, b in self.out_before.items():
            p.write_bytes(b)

    def test_ac1_writes_agents_with_body_tools_and_model(self):
        r = run()
        self.assertEqual(r.returncode, 0, r.stderr)
        for role in ROLES:
            out = OUT / f"{role}.md"
            self.assertTrue(out.exists(), f"{out} missing")
            sfm, sbody = split(SRC / f"{role}.md")
            fm, body = split(out)
            self.assertEqual(body, sbody, f"{role} body differs")
            self.assertEqual(fm["name"], role)
            self.assertEqual(fm["model"], MODEL_MAP[sfm["model"]])
            self.assertEqual(fm["mainAgent"], "false")
            self.assertEqual(fm["subagent"], "true")
            self.assertTrue(fm["tools"], f"{role} has no tools")
            self.assertFalse(CLAUDE_TOOLS & set(fm["tools"]), f"{role} kept Claude tool names")
            if "Bash" in [t.strip() for t in sfm["tools"].split(",")]:
                self.assertIn("run_command", fm["tools"])

    def test_ac1_inherit_variants(self):
        self.assertEqual(run().returncode, 0)
        for role in ("writer", "reviewer"):
            fm, body = split(OUT / f"{role}-inherit.md")
            self.assertEqual(fm["name"], f"{role}-inherit")
            self.assertEqual(fm["model"], "inherit")
            self.assertEqual(body, split(SRC / f"{role}.md")[1])

    def test_ac2_check_passes_when_in_sync(self):
        self.assertEqual(run().returncode, 0)
        r = run("--check")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)

    def test_ac2_check_fails_on_drift(self):
        self.assertEqual(run().returncode, 0)
        f = OUT / "writer.md"
        f.write_text(f.read_text() + "\ndrift\n")
        self.assertEqual(run("--check").returncode, 1)

    def test_ac2_check_fails_on_missing_file(self):
        self.assertEqual(run().returncode, 0)
        (OUT / "tester.md").unlink()
        self.assertEqual(run("--check").returncode, 1)

    def test_ac2_committed_agents_match_sources(self):
        """Suite fails if checked-in generated files drift from claude/agents."""
        r = run("--check")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)

    def test_0007_pro_variants(self):
        """Task 0007 scope: writer-pro and reviewer-pro, model pro, otherwise like the base agent."""
        self.assertEqual(run().returncode, 0)
        for role in ("writer", "reviewer"):
            fm, body = split(OUT / f"{role}-pro.md")
            base_fm, _ = split(OUT / f"{role}.md")
            self.assertEqual(fm["name"], f"{role}-pro")
            self.assertEqual(fm["model"], "pro")
            self.assertEqual(fm["tools"], base_fm["tools"])
            self.assertEqual(body, split(SRC / f"{role}.md")[1])

    def test_0007_check_covers_pro_variants(self):
        self.assertEqual(run().returncode, 0)
        (OUT / "writer-pro.md").unlink()
        self.assertEqual(run("--check").returncode, 1)
        self.assertEqual(run().returncode, 0)
        f = OUT / "reviewer-pro.md"
        f.write_text(f.read_text() + "\ndrift\n")
        self.assertEqual(run("--check").returncode, 1)

    def test_ac3_sources_unmodified(self):
        run()
        run("--check")
        after = {p.name: p.read_bytes() for p in SRC.glob("*.md")}
        self.assertEqual(after, self.src_before)


if __name__ == "__main__":
    unittest.main()
