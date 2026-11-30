#!/usr/bin/env python3
"""Render agy subagent files from claude/agents/*.md. `--check` exits 1 if generated files differ."""
import json
import os
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent.parent
SRC = ROOT / "claude" / "agents"
OUT = ROOT / "gemini" / "plugins" / "agentic-pipeline" / "agents"
ROLES = ("writer", "tester", "reviewer")
INHERIT = ("writer", "reviewer")
FLASH_MODEL = os.environ.get("AGY_FLASH_MODEL", "flash")
PRO_MODEL = os.environ.get("AGY_PRO_MODEL", "pro")
MODELS = {"haiku": FLASH_MODEL, "sonnet": FLASH_MODEL, "opus": PRO_MODEL}
TOOLS = {
    "Read": ["read_file"],
    "Grep": ["run_command"],
    "Glob": ["run_command"],
    "Edit": ["edit_file"],
    "Write": ["write_file"],
    "Bash": ["run_command", "manage_task"],
}


def render(name, fields, body, model):
    tools = []
    for t in (x.strip() for x in fields["tools"].split(",")):
        tools += [x for x in TOOLS[t] if x not in tools]
    lines = [f"name: {name}", f"description: {json.dumps(fields['description'])}", "tools:"]
    lines += [f"  - {t}" for t in tools]
    lines += ["mainAgent: false", "subagent: true", f"model: {model}"]
    return "---\n" + "\n".join(lines) + "\n---\n" + body


def build():
    out = {}
    for role in ROLES:
        m = re.match(r"---\n(.*?)\n---\n(.*)\Z", (SRC / f"{role}.md").read_text(), re.S)
        fields = dict(l.split(":", 1) for l in m.group(1).splitlines())
        fields = {k.strip(): v.strip() for k, v in fields.items()}
        out[f"{role}.md"] = render(role, fields, m.group(2), MODELS[fields["model"]])
        if role in INHERIT:
            out[f"{role}-pro.md"] = render(f"{role}-pro", fields, m.group(2), PRO_MODEL)
            out[f"{role}-inherit.md"] = render(f"{role}-inherit", fields, m.group(2), "inherit")
    return out


def main():
    files = build()
    if "--check" in sys.argv:
        bad = [n for n, c in files.items() if not (OUT / n).is_file() or (OUT / n).read_text() != c]
        for n in bad:
            print(f"drift: {n}")
        return 1 if bad else 0
    OUT.mkdir(parents=True, exist_ok=True)
    for n, c in files.items():
        (OUT / n).write_text(c)
    return 0


if __name__ == "__main__":
    sys.exit(main())
