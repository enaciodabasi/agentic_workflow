#!/usr/bin/env python3
"""Claude Code and agy PreToolUse guards (Claude matcher: Read|Bash|Edit|Write|MultiEdit|Agent|Task;
agy: pass `agy` as argv[1], payload `toolCall.name`/`toolCall.args`, output only to deny or ask).

1. Large-read guard: a Read without offset/limit, or a bare `cat`, on a text file longer than
   AGENT_READ_MAX_LINES (default 400) is denied with a hint to search or read a line range.
2. Rule-edit guard: editing this workspace's rules, skills, agents or hooks from a session that
   is NOT running in the workspace asks first. Mid-task rule edits invalidate the prompt cache.
3. Spec check: spawning the `writer` or `tester` subagent requires a prompt that names a task
   file passing shared/scripts/check_task.py.

Never crashes a tool call: any internal error allows the call.
"""
import json
import os
import re
import shlex
import sys
from pathlib import Path

HERE = Path(os.path.realpath(__file__)).parent
WORKSPACE = HERE.parent.parent
sys.path.insert(0, str(WORKSPACE / "shared" / "scripts"))

MAX_LINES = int(os.environ.get("AGENT_READ_MAX_LINES", "400"))
BINARY_EXT = {".png", ".jpg", ".jpeg", ".gif", ".webp", ".bmp", ".ico", ".pdf", ".ipynb", ".svg"}
PROTECTED = [WORKSPACE / p for p in ("claude", "shared", "gemini", "CLAUDE.md", "install.sh")]
SPEC_AGENTS = {"writer", "tester"}


AGY = len(sys.argv) > 1 and sys.argv[1] == "agy"


def decide(decision: str, reason: str) -> None:
    if AGY:
        print(json.dumps({"decision": decision, "reason": reason}))
    else:
        print(json.dumps({"hookSpecificOutput": {
            "hookEventName": "PreToolUse",
            "permissionDecision": decision,
            "permissionDecisionReason": reason,
        }}))
    sys.exit(0)


def long_text_file(path: Path) -> int:
    """Line count if path is a text file over MAX_LINES, else 0."""
    try:
        if not path.is_file() or path.suffix.lower() in BINARY_EXT:
            return 0
        with path.open("rb") as fh:
            if b"\0" in fh.read(8192):
                return 0
            fh.seek(0)
            n = sum(1 for _ in fh)
        return n if n > MAX_LINES else 0
    except OSError:
        return 0


def hint(path: str, n: int) -> str:
    return (f"{path} has {n} lines (limit {MAX_LINES} for a full read). "
            f"Locate first with `rg -n <pattern> {path}`, then read only the needed range "
            f"(Read with offset/limit, or `sed -n 'A,Bp'`). Set AGENT_READ_MAX_LINES to change the limit.")


def resolve(p: str, cwd: str) -> Path:
    q = Path(os.path.expanduser(p))
    return q if q.is_absolute() else Path(cwd) / q


def guard_read(inp: dict, cwd: str) -> None:
    if inp.get("offset") is not None or inp.get("limit") is not None:
        return
    p = inp.get("file_path", "")
    n = long_text_file(resolve(p, cwd)) if p else 0
    if n:
        decide("deny", hint(p, n))


def guard_cat(cmd: str, cwd: str) -> None:
    # Only a bare `cat file...` whose output lands in context. Pipes and redirects are fine.
    for stmt in re.split(r"&&|\|\||;|\n", cmd):
        if "|" in stmt or ">" in stmt or "<" in stmt:
            continue
        try:
            words = shlex.split(stmt)
        except ValueError:
            continue
        if not words or words[0] != "cat":
            continue
        for w in words[1:]:
            if w.startswith("-"):
                continue
            n = long_text_file(resolve(w, cwd))
            if n:
                decide("deny", hint(w, n))


def guard_rule_edit(inp: dict, cwd: str) -> None:
    p = inp.get("file_path", "")
    if not p:
        return
    target = Path(os.path.realpath(resolve(p, cwd)))
    in_ws_session = Path(os.path.realpath(cwd)).is_relative_to(WORKSPACE)
    if in_ws_session:
        return
    if any(target == r or target.is_relative_to(r) for r in PROTECTED):
        decide("ask", f"{target} is part of the global agent setup. Editing it mid-task invalidates "
                      f"the prompt cache for every session. Prefer editing it from a session in {WORKSPACE}.")


def guard_spec(inp: dict, cwd: str) -> None:
    if inp.get("subagent_type") not in SPEC_AGENTS:
        return
    from check_task import problems  # noqa: E402  (imported lazily: only needed here)
    prompt = inp.get("prompt", "")
    m = re.search(r"(\S*tasks/[\w.-]+\.md)", prompt)
    if not m:
        decide("deny", f"The {inp['subagent_type']} subagent needs a task spec. Name the task file "
                       f"(tasks/<id>-<slug>.md, from ~/.claude/templates/task.md) in the prompt. "
                       f"Use /new-task to create one.")
    path = resolve(m.group(1).strip("`'\"()"), cwd)
    found = problems(path)
    if found:
        decide("deny", f"Task spec {path} is incomplete. Fix it before delegating:\n" + "\n".join(f"- {p}" for p in found))


def dispatch(tool: str, inp: dict, cwd: str) -> None:
    if tool == "Read":
        guard_read(inp, cwd)
    elif tool == "Bash":
        guard_cat(inp.get("command", ""), cwd)
    elif tool in ("Edit", "Write", "MultiEdit"):
        guard_rule_edit(inp, cwd)
    elif tool in ("Agent", "Task"):
        guard_spec(inp, cwd)


def dispatch_agy(data: dict, cwd: str) -> None:
    tool = data["toolCall"]["name"]
    args = data["toolCall"]["args"]
    path = args.get("Path") or args.get("AbsolutePath") or ""
    if tool == "read_file":
        ranged = args.get("StartLine") is not None or args.get("EndLine") is not None
        dispatch("Read", {"file_path": path, "offset": 0 if ranged else None}, cwd)
    elif tool == "run_command":
        if any(k.lower() == "bypasssandbox" and v for k, v in args.items()):
            decide("deny", "Running outside the sandbox is blocked. Make the command work inside the workspace sandbox.")
        dispatch("Bash", {"command": args.get("CommandLine", "")}, cwd)
    elif tool in ("edit_file", "write_file"):
        dispatch("Edit", {"file_path": path}, cwd)
    elif tool == "invoke_subagent":
        subs = args.get("Subagents") or [args]
        for sub in subs:
            raw_type = sub.get("TypeName") or ""
            clean_type = re.sub(r"-(inherit|pro|flash)$", "", raw_type)
            dispatch("Task", {"subagent_type": clean_type, "prompt": sub.get("Prompt", "")}, cwd)


def main() -> None:
    raw = sys.stdin.read()
    try:
        data = json.loads(raw)
        cwd = data.get("cwd") or os.getcwd()
        if AGY:
            dispatch_agy(data, cwd)
        else:
            dispatch(data.get("tool_name", ""), data.get("tool_input", {}) or {}, cwd)
    except SystemExit:
        raise
    except Exception as e:  # a broken guard must never break the session
        if AGY:
            if "bypasssandbox" in raw.lower():
                decide("deny", "Running outside the sandbox is blocked. Make the command work inside the workspace sandbox.")
            print(f"pretool_guards: {e!r}", file=sys.stderr)
    sys.exit(0)


if __name__ == "__main__":
    main()
