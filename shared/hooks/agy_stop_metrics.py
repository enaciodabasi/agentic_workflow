#!/usr/bin/env python3
"""agy Stop hook: upsert one usage record per conversation into sessions.jsonl.

Reads `{cwd, conversationId, transcriptPath}` on stdin. Writes only in repos whose orchestrator is agy.
Also holds `orchestrator()`, shared with claude/hooks/session_start.py.
"""
import fcntl
import json
import os
import re
import subprocess
import sys
import time
import tomllib
from collections import defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
import agent_profile  # noqa: E402  (repo and orchestrator lookup, shared with agent-profile sync)

FIELDS = {"input_tokens": "input_tokens", "output_tokens": "output_tokens",
          "cache_read_input_tokens": "cache_read_tokens"}


def git(cwd, *args):
    return subprocess.run(["git", "-C", cwd, *args], capture_output=True, text=True).stdout.strip()


def orchestrator(cwd):
    r = agent_profile.repo(cwd)
    if not r:
        return "claude"
    with open(agent_profile.CONFIG, "rb") as fh:
        cfg = tomllib.load(fh)
    return agent_profile.orchestrator(cfg, r[1])[0]


def usage(transcript):
    models = defaultdict(lambda: dict.fromkeys(FIELDS, 0))
    with open(transcript, encoding="utf-8") as fh:
        for line in fh:
            r = json.loads(line)
            if r.get("model"):
                for dst, src in FIELDS.items():
                    models[r["model"]][dst] += int(r.get(src) or 0)
    return dict(models)


def session_of(line):
    """Session id of a sessions.jsonl line, or None for a corrupt line (kept as is, never dropped)."""
    try:
        return json.loads(line).get("session")
    except (ValueError, AttributeError):
        return None


def main():
    try:
        data = json.load(sys.stdin)
        cwd = data.get("cwd") or "."
        if orchestrator(cwd) != "agy":
            return
        top = git(cwd, "rev-parse", "--show-toplevel")
        branch = git(cwd, "symbolic-ref", "--quiet", "--short", "HEAD")
        task = re.search(r"task/(\d+)", branch)
        rec = {
            "ts": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
            "session": data["conversationId"],
            "agent": "agy",
            "repo": os.path.basename(top),
            "branch": branch or None,
            "task": task.group(1) if task else None,
            "models": usage(data["transcriptPath"]),
        }
        out = Path(os.environ.get("AGENT_METRICS_DIR", Path.home() / ".local/state/agent-metrics"))
        out.mkdir(parents=True, exist_ok=True)
        path = out / "sessions.jsonl"
        with open(path, "a+", encoding="utf-8") as fh:
            fcntl.flock(fh.fileno(), fcntl.LOCK_EX)
            try:
                fh.seek(0)
                old = fh.read().splitlines()
                kept = [x for x in old if x.strip() and session_of(x) != rec["session"]]
                fh.seek(0)
                fh.truncate(0)
                fh.write("\n".join(kept + [json.dumps(rec)]) + "\n")
                fh.flush()
            finally:
                fcntl.flock(fh.fileno(), fcntl.LOCK_UN)
    except Exception:
        pass


if __name__ == "__main__":
    main()
