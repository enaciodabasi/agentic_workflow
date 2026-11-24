#!/usr/bin/env python3
"""Validate a task spec file (tasks/<id>-<slug>.md) against shared/templates/task.md.

Usage: check_task.py <task-file>     exit 0 if valid, 1 with a list of problems otherwise.
Also imported by the Claude spec-check hook (claude/hooks/pretool_guards.py).
"""
import re
import sys
from pathlib import Path

REQUIRED_FIELDS = ("id", "title", "status", "branch", "worktree", "base")
REQUIRED_SECTIONS = ("Goal", "Scope", "Acceptance criteria")
STATUSES = {"todo", "tests", "writing", "review", "ready-for-human", "blocked"}
TEMPLATE = Path(__file__).resolve().parent.parent / "templates" / "task.md"


def _placeholder_re() -> re.Pattern:
    # Flag only the template's own placeholders (e.g. "<observable behavior 1>"), so real code
    # such as Vec<u8> or std::map<int, int> in a spec is not mistaken for an unfilled field.
    try:
        tokens = set(re.findall(r"<[^<>\n!]+>", TEMPLATE.read_text(encoding="utf-8")))
    except OSError:
        tokens = set()
    alts = [re.escape(t) for t in sorted(tokens, key=len, reverse=True)] + [r"\bNNNN\b"]
    return re.compile("|".join(alts))


PLACEHOLDER = _placeholder_re()


def parse(text: str):
    """Return (frontmatter dict, {section title: body})."""
    fields, body = {}, text
    m = re.match(r"^---\n(.*?)\n---\n(.*)$", text, re.S)
    if m:
        for line in m.group(1).splitlines():
            k, sep, v = line.partition(":")
            if sep:
                fields[k.strip()] = v.split("#", 1)[0].strip()
        body = m.group(2)
    sections, current = {}, None
    for line in body.splitlines():
        h = re.match(r"^##\s+(.+?)\s*$", line)
        if h:
            current = h.group(1)
            sections[current] = []
        elif current:
            sections[current].append(line)
    # Drop HTML comments so template hints don't count as content.
    clean = {k: re.sub(r"<!--.*?-->", "", "\n".join(v), flags=re.S).strip() for k, v in sections.items()}
    return fields, clean


def problems(path: Path) -> list[str]:
    if not path.is_file():
        return [f"task file not found: {path}"]
    fields, sections = parse(path.read_text(encoding="utf-8", errors="replace"))
    out = []
    for k in REQUIRED_FIELDS:
        v = fields.get(k, "")
        if not v or PLACEHOLDER.search(v):
            out.append(f"frontmatter '{k}' is missing or still a placeholder")
    if fields.get("status") and fields["status"] not in STATUSES:
        out.append(f"status '{fields['status']}' is not one of {sorted(STATUSES)}")
    for s in REQUIRED_SECTIONS:
        body = sections.get(s)
        if not body:
            out.append(f"section '## {s}' is missing or empty")
        elif PLACEHOLDER.search(body):
            out.append(f"section '## {s}' still contains template placeholders (<...>)")
    scope = sections.get("Scope", "")
    if scope and not re.search(r"^-\s*In:\s*\S", scope, re.M):
        out.append("Scope needs an '- In:' line naming the files or dirs the writer may touch")
    acc = sections.get("Acceptance criteria", "")
    if acc and not re.search(r"Check command:\s*`[^`<]+`", acc):
        out.append("Acceptance criteria needs 'Check command: `<command>`' with a real command")
    return out


def main() -> int:
    if len(sys.argv) != 2:
        print(__doc__.strip().splitlines()[2], file=sys.stderr)
        return 2
    found = problems(Path(sys.argv[1]))
    for p in found:
        print(f"- {p}")
    if not found:
        print("ok")
    return 1 if found else 0


if __name__ == "__main__":
    sys.exit(main())
