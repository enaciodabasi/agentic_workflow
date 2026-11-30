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


class AgyGuards(unittest.TestCase):
    """agy payloads: `toolCall.name` + `toolCall.args`, output only on deny/ask, empty stdout to allow.

    Probed arg keys: read_file takes `Path` (+ `StartLine`/`EndLine`); edit_file takes `Path`, `Target`, `Replacement`.
    write_file is unprobed and assumed to take `Path`.
    """

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.d = Path(self.tmp.name)
        (self.d / "big.txt").write_text("\n".join(map(str, range(500))) + "\n")
        (self.d / "small.txt").write_text("a\nb\n")
        (self.d / "bad.md").write_text("not a spec\n")

    def tearDown(self):
        self.tmp.cleanup()

    def call(self, name, args, cwd=None):
        # Real agy sends the workspace as payload `cwd`; the hook process itself runs elsewhere.
        payload = {"cwd": str(cwd or self.d), "toolCall": {"name": name, "args": args}}
        return subprocess.run(["python3", str(PRETOOL), "agy"], input=json.dumps(payload),
                              capture_output=True, text=True, cwd="/")

    def decision(self, name, args, cwd=None):
        r = self.call(name, args, cwd)
        self.assertEqual(r.returncode, 0)
        return json.loads(r.stdout)["decision"] if r.stdout.strip() else "allow"

    def sub(self, *entries):
        return {"Subagents": [{"Prompt": p, "Role": "x", "TypeName": t} for t, p in entries]}

    def test_ac1_spec_check(self):
        good = f"Follow {W / 'tasks' / '0004-agy-guards.md'}"
        for t in ("writer", "tester"):
            for prompt in ("do it", "Follow tasks/0009-missing.md", f"Follow {self.d / 'bad.md'}"):
                r = self.call("invoke_subagent", self.sub((t, prompt)))
                out = json.loads(r.stdout)
                self.assertEqual(out["decision"], "deny", (t, prompt))
                self.assertTrue(out["reason"])
            self.assertEqual(self.decision("invoke_subagent", self.sub((t, good))), "allow")
        self.assertEqual(self.decision("invoke_subagent", self.sub(("reviewer", "do it"))), "allow")

    def test_ac1_inherit_variants(self):
        good = f"Follow {W / 'tasks' / '0004-agy-guards.md'}"
        for t in ("writer-inherit", "tester-inherit", "writer-pro", "writer-flash"):
            for prompt in ("do it", f"Follow {self.d / 'bad.md'}"):
                out = json.loads(self.call("invoke_subagent", self.sub((t, prompt))).stdout)
                self.assertEqual(out["decision"], "deny", (t, prompt))
                self.assertTrue(out["reason"])
        self.assertEqual(self.decision("invoke_subagent", self.sub(("writer-inherit", good))), "allow")
        self.assertEqual(self.decision("invoke_subagent", self.sub(("writer-pro", good))), "allow")

    def test_ac1_flat_invocation_without_subagents_array(self):
        good = f"Follow {W / 'tasks' / '0004-agy-guards.md'}"
        for t in ("writer", "writer-pro", "tester"):
            out = json.loads(self.call("invoke_subagent", {"TypeName": t, "Prompt": "do it", "Role": "x"}).stdout)
            self.assertEqual(out["decision"], "deny", t)
            self.assertTrue(out["reason"])
            self.assertEqual(self.decision("invoke_subagent", {"TypeName": t, "Prompt": good, "Role": "x"}), "allow")
        self.assertEqual(self.decision("invoke_subagent", {"TypeName": "reviewer", "Prompt": "do it", "Role": "x"}), "allow")

    def test_ac1_checks_each_entry(self):
        good = f"Follow {W / 'tasks' / '0004-agy-guards.md'}"
        self.assertEqual(self.decision("invoke_subagent", self.sub(("writer", good), ("tester", "do it"))), "deny")
        self.assertEqual(self.decision("invoke_subagent", self.sub(("reviewer", "do it"), ("writer", good))), "allow")

    def test_ac2_read_guard(self):
        self.assertEqual(self.decision("read_file", {"Path": str(self.d / "big.txt")}), "deny")
        self.assertEqual(self.decision("read_file", {"Path": str(self.d / "small.txt")}), "allow")

    def test_ac2_ranged_read_allowed(self):
        r = self.call("read_file", {"Path": str(self.d / "big.txt"), "StartLine": 1, "EndLine": 50})
        self.assertEqual((r.returncode, r.stdout), (0, ""))

    def test_ac2_cat_guard(self):
        self.assertEqual(self.decision("run_command", {"CommandLine": "cat big.txt"}), "deny")
        self.assertEqual(self.decision("run_command", {"CommandLine": "cat big.txt | head"}), "allow")

    def test_ac2_rule_edit_guard(self):
        target = {"Path": str(W / "shared" / "AGENTS.user.md")}
        for tool in ("edit_file", "write_file"):
            self.assertEqual(self.decision(tool, target), "ask", tool)
            self.assertEqual(self.decision(tool, target, cwd=W), "allow", tool)
        out = json.loads(self.call("edit_file", target).stdout)
        self.assertTrue(out["reason"])

    def test_ac3_push_merge_still_blocked_for_agy(self):
        # block-push-merge.sh stays the guard; the plugin hooks.json must keep registering it for agy.
        for c in BLOCK:
            out = run([str(GUARD), "agy"], {"toolCall": {"name": "run_command", "args": {"CommandLine": c}}}).stdout
            self.assertEqual(json.loads(out)["decision"], "deny", c)

    def test_ac4_allow_prints_nothing(self):
        cases = [("read_file", {"Path": str(self.d / "small.txt")}),
                 ("run_command", {"CommandLine": "echo hi"}),
                 ("edit_file", {"Path": str(self.d / "small.txt")}),
                 ("invoke_subagent", self.sub(("reviewer", "x"))),
                 ("some_unknown_tool", {})]
        for name, args in cases:
            r = self.call(name, args)
            self.assertEqual((r.returncode, r.stdout), (0, ""), name)

    def test_ac4_crash_allows(self):
        for bad in ("not json", "[]", '{"toolCall": null}', '{"toolCall": {"name": "read_file", "args": 5}}'):
            r = subprocess.run(["python3", str(PRETOOL), "agy"], input=bad, capture_output=True, text=True)
            self.assertEqual((r.returncode, r.stdout), (0, ""), bad)

    def test_0007_ac5_bypass_sandbox_denied(self):
        r = self.call("run_command", {"CommandLine": "echo hi", "BypassSandbox": True})
        self.assertEqual(r.returncode, 0)
        out = json.loads(r.stdout)
        self.assertEqual(out["decision"], "deny")
        self.assertIn("sandbox", out["reason"].lower())

    def test_0007_ac5_no_bypass_allowed(self):
        for extra in ({"BypassSandbox": False}, {}):
            r = self.call("run_command", {"CommandLine": "echo hi", **extra})
            self.assertEqual((r.returncode, r.stdout), (0, ""), extra)

    def test_0007_ac5_claude_bash_unchanged(self):
        p = {"tool_name": "Bash", "cwd": str(self.d), "tool_input": {"command": "echo hi", "BypassSandbox": True}}
        r = run(["python3", str(PRETOOL)], p)
        self.assertEqual((r.returncode, r.stdout), (0, ""))

    def test_0007_hardening_lowercase_bypass_denied(self):
        r = self.call("run_command", {"CommandLine": "echo hi", "bypassSandbox": True})
        self.assertEqual(json.loads(r.stdout)["decision"], "deny")

    def test_0007_hardening_crashing_payload_with_bypass_denied(self):
        for args in ('{"CommandLine": "x", "BypassSandbox": true}', '{"bypasssandbox": true}'):
            r = self.call("run_command", args)
            self.assertEqual(r.returncode, 0)
            out = json.loads(r.stdout)
            self.assertEqual(out["decision"], "deny", args)
            self.assertIn("sandbox", out["reason"].lower())

    def test_0007_hardening_crashing_payload_without_bypass_allowed(self):
        r = self.call("run_command", '{"CommandLine": "echo hi"}')
        self.assertEqual((r.returncode, r.stdout), (0, ""))

    def test_0007_hardening_claude_decisions_unchanged(self):
        p = {"tool_name": "Bash", "cwd": str(self.d), "tool_input": {"command": f"cat {self.d / 'big.txt'}"}}
        self.assertEqual(json.loads(run(["python3", str(PRETOOL)], p).stdout)["hookSpecificOutput"]["permissionDecision"], "deny")
        p = {"tool_name": "Bash", "cwd": str(self.d), "tool_input": {"command": "echo hi"}}
        self.assertEqual(run(["python3", str(PRETOOL)], p).stdout, "")

    def test_ac5_claude_default_unchanged(self):
        for extra in ([], ["claude"]):
            p = {"tool_name": "Read", "cwd": str(self.d), "tool_input": {"file_path": str(self.d / "big.txt")}}
            out = json.loads(run(["python3", str(PRETOOL), *extra], p).stdout)
            self.assertEqual(out["hookSpecificOutput"]["permissionDecision"], "deny")


class AgyRegistration(unittest.TestCase):
    def test_ac3_hooks_json_registers_guards(self):
        hooks = json.loads((W / "gemini" / "plugins" / "agentic-pipeline" / "hooks.json").read_text())["PreToolUse"]

        def cmds(tool):
            return [h["command"] for e in hooks if e["matcher"] == tool for h in e["hooks"]]

        def runs(tool, script):
            return any(c.split()[-2].endswith(script) and c.split()[-1] == "agy" for c in cmds(tool))

        for tool in ("read_file", "edit_file", "write_file", "run_command", "invoke_subagent"):
            self.assertTrue(runs(tool, "pretool_guards.py"), tool)
        self.assertTrue(runs("run_command", "block-push-merge.sh"))

    def test_0007_ac5_install_global_hook_registers_pretool_guards(self):
        # Parse install.sh text; never run it (it writes to ~/.claude and ~/.gemini).
        text = (W / "install.sh").read_text()
        i = text.index('json_update "$G/config/hooks.json"')
        block = text[i:text.index("\necho ", i)]
        self.assertIn('matcher: "run_command"', block)
        self.assertIn("pretool_guards.py", block)
        self.assertRegex(block, r"pretool_guards\.py\s+agy")


if __name__ == "__main__":
    unittest.main()
