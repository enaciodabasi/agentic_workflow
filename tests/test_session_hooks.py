"""Tests for the agy session hooks and the metrics report. Run: python3 -m unittest discover -s tests"""
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

# Git hooks export GIT_DIR, GIT_INDEX_FILE and friends, and `git -C` does not override them.
# Drop them so temp-repo git calls (and the scripts under test) never touch the real repo.
for _k in [k for k in os.environ if k.startswith("GIT_")]:
    del os.environ[_k]

W = Path(__file__).resolve().parent.parent
START = W / "claude" / "hooks" / "session_start.py"
STOP = W / "shared" / "hooks" / "agy_stop_metrics.py"
REPORT = W / "shared" / "scripts" / "metrics_report.py"
FIXTURE = W / "tests" / "fixtures" / "agy_transcript.jsonl"
MODEL = "gemini-4-neon-medium"
EXPECT = {"input_tokens": 18826, "output_tokens": 409, "cache_read_input_tokens": 24299}


class Env(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp = Path(tmp.name)
        self.metrics = self.tmp / "metrics"
        self.profiles = self.tmp / "profiles.toml"

    def repo(self, orchestrator):
        r = self.tmp / f"repo-{orchestrator}"
        (r / "tasks").mkdir(parents=True)
        (r / "tasks" / "0007-demo.md").write_text("---\nid: 0007\nstatus: writing\n---\n")
        (r / "tasks" / "0008-done.md").write_text("---\nid: 0008\nstatus: done\n---\n")
        subprocess.run(["git", "-C", str(r), "init", "-q"], check=True)
        self.profiles.write_text(f'[repos."{r}"]\norchestrator = "{orchestrator}"\n')
        return r

    def run_hook(self, script, payload, *args):
        env = dict(os.environ, AGENT_PROFILES=str(self.profiles), AGENT_METRICS_DIR=str(self.metrics))
        return subprocess.run([sys.executable, str(script), *args], input=json.dumps(payload),
                              capture_output=True, text=True, env=env, timeout=30)

    def records(self):
        p = self.metrics / "sessions.jsonl"
        return [json.loads(x) for x in p.read_text().splitlines()] if p.exists() else []


class SessionStart(Env):
    def test_ac1_agy_repo_injects_active_tasks(self):
        r = self.repo("agy")
        out = self.run_hook(START, {"cwd": str(r), "source": "startup"}, "--agy").stdout
        text = json.loads(out)["injectSteps"][0]["systemMessage"]["systemMessage"]
        self.assertIn("tasks/0007-demo.md (writing)", text)
        self.assertNotIn("0008", text)

    def test_ac1_claude_repo_gets_no_agy_injection(self):
        r = self.repo("claude")
        self.assertEqual(self.run_hook(START, {"cwd": str(r)}, "--agy").stdout.strip(), "")

    def test_claude_mode_works_without_agy_module(self):
        # A copy of the hook with no shared/hooks/ next to it: Claude mode must not need agy code.
        lone = self.tmp / "ws" / "claude" / "hooks" / "session_start.py"
        lone.parent.mkdir(parents=True)
        lone.write_text(START.read_text())
        r = self.repo("claude")
        out = json.loads(self.run_hook(lone, {"cwd": str(r), "source": "startup"}).stdout)
        self.assertIn("tasks/0007-demo.md (writing)", out["hookSpecificOutput"]["additionalContext"])


class StopMetrics(Env):
    def payload(self, r, cid="conv-1"):
        return {"cwd": str(r), "conversationId": cid, "transcriptPath": str(FIXTURE)}

    def test_ac2_writes_tagged_record(self):
        r = self.repo("agy")
        self.run_hook(STOP, self.payload(r))
        recs = self.records()
        self.assertEqual(len(recs), 1)
        self.assertEqual(recs[0]["agent"], "agy")
        self.assertEqual(recs[0]["session"], "conv-1")
        self.assertEqual(recs[0]["models"][MODEL], EXPECT)

    def test_ac2_same_conversation_replaced_others_kept(self):
        r = self.repo("agy")
        self.metrics.mkdir()
        old = {"ts": "2026-01-01T00:00:00+0000", "session": "claude-1", "models": {}}
        (self.metrics / "sessions.jsonl").write_text(json.dumps(old) + "\n")
        for cid in ("conv-1", "conv-2", "conv-1"):
            self.run_hook(STOP, self.payload(r, cid))
        ids = sorted(x["session"] for x in self.records())
        self.assertEqual(ids, ["claude-1", "conv-1", "conv-2"])

    def test_ac2_corrupt_and_blank_lines_do_not_block_record(self):
        r = self.repo("agy")
        self.metrics.mkdir()
        (self.metrics / "sessions.jsonl").write_text('{"session": "claude-1"}\n\nnot json\n')
        self.run_hook(STOP, self.payload(r))
        lines = (self.metrics / "sessions.jsonl").read_text().splitlines()
        self.assertIn("not json", lines)
        self.assertNotIn("", lines)
        ids = [json.loads(x)["session"] for x in lines if x != "not json"]
        self.assertEqual(ids, ["claude-1", "conv-1"])

    def test_ac2_non_agy_repo_writes_nothing(self):
        r = self.repo("claude")
        self.run_hook(STOP, self.payload(r))
        self.assertEqual(self.records(), [])

    def test_ac2_preserves_concurrent_records(self):
        import fcntl
        r = self.repo("agy")
        self.metrics.mkdir()
        p = self.metrics / "sessions.jsonl"
        # Simulate an existing file and ensure flock writes update without truncating unhandled records
        p.write_text('{"session": "claude-existing"}\n')
        self.run_hook(STOP, self.payload(r, "conv-locked"))
        recs = [json.loads(x)["session"] for x in p.read_text().splitlines()]
        self.assertEqual(recs, ["claude-existing", "conv-locked"])


class Report(Env):
    def test_ac3_record_without_agent_counts_as_claude(self):
        self.metrics.mkdir()
        now = __import__("time").strftime("%Y-%m-%dT%H:%M:%S%z")
        rec = {"ts": now, "session": "s1", "repo": "x", "branch": None, "task": None, "messages": 1,
               "models": {"claude-opus-9": {"input_tokens": 1000, "output_tokens": 2000,
                                            "cache_creation_input_tokens": 0, "cache_read_input_tokens": 0}}}
        (self.metrics / "sessions.jsonl").write_text(json.dumps(rec) + "\n")
        out = self.tmp / "out"
        env = dict(os.environ, AGENT_METRICS_DIR=str(self.metrics))
        p = subprocess.run([sys.executable, str(REPORT), "--out", str(out)], capture_output=True,
                           text=True, env=env, timeout=30)
        self.assertEqual(p.returncode, 0, p.stderr)
        text = Path(p.stdout.strip()).read_text()
        self.assertIn("Sessions: 1", text)
        self.assertIn("## Claude tokens by model", text)
        self.assertIn("claude-opus-9", text)

    def test_waits_for_writer_lock(self):
        import fcntl
        import time
        self.metrics.mkdir()
        p = self.metrics / "sessions.jsonl"
        p.write_text("")
        env = dict(os.environ, AGENT_METRICS_DIR=str(self.metrics))
        with open(p, "a") as fh:
            fcntl.flock(fh.fileno(), fcntl.LOCK_EX)
            proc = subprocess.Popen([sys.executable, str(REPORT), "--out", str(self.tmp / "out")],
                                    stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, env=env)
            self.addCleanup(proc.kill)
            time.sleep(1)
            self.assertIsNone(proc.poll(), "report read sessions.jsonl while a writer held the lock")
            fcntl.flock(fh.fileno(), fcntl.LOCK_UN)
        _, err = proc.communicate(timeout=30)
        self.assertEqual(proc.returncode, 0, err)


class LookupMetrics(unittest.TestCase):
    """session_end_metrics.py counts ctags-find against grep calls; the report shows the split."""

    def test_counts_lookups_once_and_reports_share(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        t = Path(tmp.name)
        usage = {"input_tokens": 1, "output_tokens": 1}

        def line(mid, tid, name, inp):
            return json.dumps({"type": "assistant", "message": {"id": mid, "model": "claude-x", "usage": usage,
                               "content": [{"type": "tool_use", "id": tid, "name": name, "input": inp}]}})
        rows = [line("m1", "t1", "Bash", {"command": "ctags-find -k class Foo"}),
                line("m1", "t2", "Grep", {"pattern": "Foo"}),
                line("m2", "t3", "Bash", {"command": "cd src && rg -n Foo"}),
                line("m2", "t3", "Bash", {"command": "cd src && rg -n Foo"}),  # repeated block line
                line("m3", "t4", "Bash", {"command": "ls"})]
        (t / "tr.jsonl").write_text("\n".join(rows) + "\n")
        env = {**os.environ, "AGENT_METRICS_DIR": str(t / "m")}
        hook = W / "claude" / "hooks" / "session_end_metrics.py"
        subprocess.run([sys.executable, str(hook)], input=json.dumps(
            {"transcript_path": str(t / "tr.jsonl"), "cwd": tmp.name, "session_id": "s1"}), text=True, env=env, check=True)
        rec = json.loads((t / "m" / "sessions.jsonl").read_text())
        self.assertEqual(rec["lookups"], {"ctags_find": 1, "grep_tool": 1, "grep_bash": 1})
        out = subprocess.run([sys.executable, str(REPORT), "--out", str(t / "out")], env=env,
                             capture_output=True, text=True, check=True).stdout.strip()
        self.assertIn(f"| {t.name} | 1 | 1 | 1 | 33% |", Path(out).read_text())

if __name__ == "__main__":
    unittest.main()
