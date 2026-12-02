#!/usr/bin/env python3
"""SessionEnd hook: append one token-usage record per session to the metrics log.

Log: ~/.local/state/agent-metrics/sessions.jsonl (override with AGENT_METRICS_DIR).
Sums usage per model over the main transcript and its subagent transcripts, deduped by message id
(Claude Code writes one transcript line per content block, each repeating the message's usage).
A resumed session logs again with cumulative totals. The report keeps the last record per session.
Also counts symbol-lookup tool calls (ctags-find against grep), to show whether agents use the index.
"""
import fcntl
import json
import os
import re
import subprocess
import sys
import time
from collections import defaultdict
from pathlib import Path

FIELDS = ("input_tokens", "output_tokens", "cache_creation_input_tokens", "cache_read_input_tokens")
GREP_CMD = re.compile(r"(^|[|;&(\s])(rg|grep|egrep|git\s+grep)\s")


def lookup_kind(name, inp):
    """Classify one tool call as a symbol-lookup kind, or None."""
    if name == "Grep":
        return "grep_tool"
    if name == "Bash":
        cmd = (inp or {}).get("command") or ""
        if "ctags-find" in cmd:
            return "ctags_find"
        if GREP_CMD.search(cmd):
            return "grep_bash"
    return None


def usage(paths):
    seen, per_model = set(), defaultdict(lambda: dict.fromkeys(FIELDS, 0))
    tools_seen, lookups = set(), defaultdict(int)
    for p in paths:
        try:
            with open(p, encoding="utf-8", errors="replace") as fh:
                for line in fh:
                    if '"usage"' not in line and '"tool_use"' not in line:
                        continue
                    try:
                        rec = json.loads(line)
                    except ValueError:
                        continue
                    msg = rec.get("message") or {}
                    # One transcript line per content block, so tool calls are deduped by their own id.
                    for b in msg.get("content") if isinstance(msg.get("content"), list) else []:
                        if isinstance(b, dict) and b.get("type") == "tool_use" and b.get("id") not in tools_seen:
                            tools_seen.add(b.get("id"))
                            kind = lookup_kind(b.get("name"), b.get("input"))
                            if kind:
                                lookups[kind] += 1
                    mid, u = msg.get("id"), msg.get("usage")
                    if not u or not mid or mid in seen:
                        continue
                    seen.add(mid)
                    m = per_model[msg.get("model", "unknown")]
                    for k in FIELDS:
                        m[k] += int(u.get(k) or 0)
        except OSError:
            pass
    return dict(per_model), len(seen), dict(lookups)


def main() -> None:
    try:
        data = json.load(sys.stdin)
        transcript = data.get("transcript_path")
        if not transcript:
            return
        t = Path(transcript)
        paths = [t] + sorted(t.with_suffix("").glob("subagents/*.jsonl"))
        models, messages, lookups = usage(paths)
        if not messages:
            return
        cwd = data.get("cwd") or "."
        git = lambda *a: subprocess.run(["git", "-C", cwd, *a], capture_output=True, text=True).stdout.strip()
        root = git("rev-parse", "--show-toplevel")
        branch = git("symbolic-ref", "--quiet", "--short", "HEAD")
        task = re.search(r"task/(\d+)", branch or "")
        rec = {
            "ts": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
            "session": data.get("session_id"),
            "reason": data.get("reason"),
            "repo": os.path.basename(root) if root else os.path.basename(os.path.abspath(cwd)),
            "branch": branch or None,
            "task": task.group(1) if task else None,
            "messages": messages,
            "models": models,
        }
        if lookups:
            rec["lookups"] = lookups
        out = Path(os.environ.get("AGENT_METRICS_DIR", Path.home() / ".local/state/agent-metrics"))
        out.mkdir(parents=True, exist_ok=True)
        path = out / "sessions.jsonl"
        with open(path, "a", encoding="utf-8") as fh:
            fcntl.flock(fh.fileno(), fcntl.LOCK_EX)
            try:
                fh.write(json.dumps(rec) + "\n")
                fh.flush()
            finally:
                fcntl.flock(fh.fileno(), fcntl.LOCK_UN)
    except Exception:
        pass


if __name__ == "__main__":
    main()
