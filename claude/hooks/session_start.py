#!/usr/bin/env python3
"""SessionStart hook: point a fresh, cleared, resumed, or compacted session at its active task.

Injects about 50 tokens: the paths and statuses of active tasks in the repo's tasks/ folder.
Never the task contents. The agent reads the file only if the work continues.
"""
import json
import re
import subprocess
import sys
from pathlib import Path

ACTIVE = {"tests", "writing", "review", "blocked"}


def main() -> None:
    try:
        data = json.load(sys.stdin)
        cwd = data.get("cwd") or "."
        source = data.get("source", "startup")
        agy = "--agy" in sys.argv
        if agy:
            # Imported only for agy, so a problem there can never break the Claude hook.
            sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent / "shared" / "hooks"))
            from agy_stop_metrics import orchestrator
            if orchestrator(cwd) != "agy":
                return
        root = subprocess.run(["git", "-C", cwd, "rev-parse", "--show-toplevel"],
                              capture_output=True, text=True).stdout.strip() or cwd
        active = []
        for f in sorted(Path(root, "tasks").glob("[0-9]*.md")):
            head = f.read_text(encoding="utf-8", errors="replace")[:2000]
            m = re.search(r"^status:\s*([\w-]+)", head, re.M)
            if m and m.group(1) in ACTIVE:
                active.append(f"{f.relative_to(root)} ({m.group(1)})")
        if not active:
            return
        msg = "Active tasks: " + ", ".join(active[:5]) + "."
        if source == "compact":
            msg += " Context was just compacted: trust the task file's Log and Handoff over the summary."
        else:
            msg += " If continuing one, read its Log and Handoff sections first."
        if agy:
            print(json.dumps({"injectSteps": [{"systemMessage": {"systemMessage": msg}}]}))
        else:
            print(json.dumps({"hookSpecificOutput": {"hookEventName": "SessionStart", "additionalContext": msg}}))
    except Exception:
        pass


if __name__ == "__main__":
    main()
