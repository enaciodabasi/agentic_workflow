#!/usr/bin/env python3
"""agy Stop hook: upsert one usage record per conversation into sessions.jsonl.

Reads `{cwd, conversationId, transcriptPath}` on stdin. Writes only in repos whose orchestrator is agy.
Also holds `orchestrator()`, shared with claude/hooks/session_start.py.
"""
import fnmatch
import json
import os
import re
import subprocess
import sys
import time
import tomllib
from collections import defaultdict
from pathlib import Path

PROFILES = Path(os.environ.get("AGENT_PROFILES", Path(__file__).resolve().parent.parent.parent / "profiles.toml"))
FIELDS = {"input_tokens": "input_tokens", "output_tokens": "output_tokens",
          "cache_read_input_tokens": "cache_read_tokens"}


def git(cwd, *args):
    return subprocess.run(["git", "-C", cwd, *args], capture_output=True, text=True).stdout.strip()


def orchestrator(cwd):
    common = git(cwd, "rev-parse", "--path-format=absolute", "--git-common-dir")
    if not common:
        return "claude"
    common = Path(common)
    main = common.parent if common.name == ".git" else Path(git(cwd, "rev-parse", "--show-toplevel"))
    found = "claude"
    with open(PROFILES, "rb") as fh:
        repos = tomllib.load(fh).get("repos", {})
    for pat, e in repos.items():
        if fnmatch.fnmatch(str(main), os.path.expanduser(pat)):
            found = e.get("orchestrator", found)
    return found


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
        old = path.read_text(encoding="utf-8").splitlines() if path.exists() else []
        kept = [x for x in old if x.strip() and session_of(x) != rec["session"]]
        tmp = path.with_suffix(f".{os.getpid()}.tmp")
        tmp.write_text("\n".join(kept + [json.dumps(rec)]) + "\n", encoding="utf-8")
        os.replace(tmp, path)
    except Exception:
        pass


if __name__ == "__main__":
    main()
