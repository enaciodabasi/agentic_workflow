"""Tests for the Claude and agy guard hooks. Run: python3 -m unittest discover -s tests

Commands are built from fragments so this file can be edited in a Claude session without the
live push/merge guard blocking the edit's own Bash calls.
"""
import json
import subprocess
import tempfile
import unittest
from pathlib import Path

W = Path(__file__).resolve().parent.parent
GUARD = W / "shared" / "hooks" / "block-push-merge.sh"
PRETOOL = W / "claude" / "hooks" / "pretool_guards.py"
G = "git"
HP = "core." + "hooksPath"

BLOCK = [f"{G} push origin main", f"{G} -C ../x push", f'sh -c "{G} push"', f"{G} --no-pager merge feat",
         "gh pr merge 3", f"{G} -c user.name=x push -f", f'{G} commit --no-verify -m "x"', f"{G} commit -n -m x",
         f"{G} -c {HP}=/dev/null commit -m x", f"{G} rebase --no-verify main", f"cd a && {G} push"]
ALLOW = [f'{G} commit -m "fix push logic"', f'{G} commit -m "feat: add -n flag docs"', f"{G} merge-base main HEAD",
         f"{G} status", f"{G} log --grep=merge", "echo pushing"]


def run(cmd, payload):
    return subprocess.run(cmd, input=json.dumps(payload), capture_output=True, text=True)


class PushMergeGuard(unittest.TestCase):
    def test_claude_format(self):
        for c in BLOCK:
            self.assertEqual(run([str(GUARD)], {"tool_input": {"command": c}}).returncode, 2, c)
        for c in ALLOW:
            self.assertEqual(run([str(GUARD)], {"tool_input": {"command": c}}).returncode, 0, c)

    def test_agy_format(self):
        for c in BLOCK:
            out = run([str(GUARD), "agy"], {"toolCall": {"args": {"CommandLine": c}}}).stdout
            self.assertEqual(json.loads(out)["decision"], "deny", c)
        for c in ALLOW:
            # Allowed commands must print nothing: agy treats "{}" as a deny.
            self.assertEqual(run([str(GUARD), "agy"], {"toolCall": {"args": {"CommandLine": c}}}).stdout, "", c)


class PreToolGuards(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.d = Path(self.tmp.name)
        (self.d / "big.txt").write_text("\n".join(map(str, range(500))) + "\n")
        (self.d / "small.txt").write_text("a\nb\n")

    def tearDown(self):
        self.tmp.cleanup()

    def decision(self, tool, inp, cwd=None):
        out = run(["python3", str(PRETOOL)], {"tool_name": tool, "cwd": str(cwd or self.d), "tool_input": inp}).stdout
        return json.loads(out)["hookSpecificOutput"]["permissionDecision"] if out.strip() else "allow"

    def test_read_guard(self):
        self.assertEqual(self.decision("Read", {"file_path": str(self.d / "big.txt")}), "deny")
        self.assertEqual(self.decision("Read", {"file_path": str(self.d / "big.txt"), "limit": 40}), "allow")
        self.assertEqual(self.decision("Read", {"file_path": "small.txt"}), "allow")

    def test_cat_guard(self):
        self.assertEqual(self.decision("Bash", {"command": "cat big.txt"}), "deny")
        self.assertEqual(self.decision("Bash", {"command": "cat big.txt | head"}), "allow")
        self.assertEqual(self.decision("Bash", {"command": "cat small.txt"}), "allow")

    def test_rule_edit_guard(self):
        target = {"file_path": str(W / "shared" / "AGENTS.user.md")}
        self.assertEqual(self.decision("Edit", target), "ask")
        self.assertEqual(self.decision("Edit", target, cwd=W), "allow")

    def test_spec_check(self):
        self.assertEqual(self.decision("Agent", {"subagent_type": "writer", "prompt": "do it"}), "deny")
        self.assertEqual(self.decision("Agent", {"subagent_type": "reviewer", "prompt": "do it"}), "allow")
        self.assertEqual(self.decision("Agent", {"subagent_type": "tester", "prompt": "Follow tasks/0009-x.md"}), "deny")

    def test_bad_input_never_blocks(self):
        r = subprocess.run(["python3", str(PRETOOL)], input="not json", capture_output=True, text=True)
        self.assertEqual((r.returncode, r.stdout), (0, ""))


if __name__ == "__main__":
    unittest.main()
