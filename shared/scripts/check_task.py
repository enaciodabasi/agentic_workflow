#!/usr/bin/env python3
"""Validate a task spec (tasks/<id>-<slug>.md) or a design (specs/<slug>/design.md).

Usage: check_task.py <file>     exit 0 and print "ok" if valid, else exit 1 with a list of problems.
The file type is chosen by name: design.md is a design, anything else is a task.
Also imported by the Claude spec-check hook (claude/hooks/pretool_guards.py).

Task rules: required frontmatter (incl. budget and deps), Goal/Scope/Acceptance sections filled,
"- In:" and "- Reuse:" scope lines,
EARS acceptance criteria with unique AC ids, a real check command. If `design:` is set, the design
must exist, be valid and approved, and every id in `requirements:` must exist there and appear
in an acceptance criterion.
Design rules: required frontmatter and sections, EARS requirements with unique R ids, and a task
breakdown that covers every requirement and references only existing ones.
"""
import re
import sys
from pathlib import Path

TEMPLATES = Path(__file__).resolve().parent.parent / "templates"

TASK_FIELDS = ("id", "title", "status", "branch", "worktree", "base", "budget", "deps")
TASK_SECTIONS = ("Goal", "Scope", "Acceptance criteria")
TASK_STATUSES = {"todo", "tests", "writing", "review", "ready-for-human", "blocked"}

DESIGN_FIELDS = ("title", "status", "slug")
DESIGN_SECTIONS = ("Problem", "Requirements", "Architecture", "Interfaces", "Error handling",
                   "Test strategy", "Alternatives considered", "Task breakdown")
DESIGN_STATUSES = {"draft", "approved", "superseded"}

SHALL = re.compile(r"\bSHALL\b", re.I)
BUDGET = re.compile(r"^files\s*<=\s*(\d+)\s*,\s*lines\s*<=\s*\+?(\d+)$")
DEPS = re.compile(r"^(none|[\w@./-]+(\s*,\s*[\w@./-]+)*)$")
WRITER = re.compile(r"^(agy-flash|agy-pro|claude-haiku|claude-sonnet|agy:[\w.@/-]+)$")
REVIEWER = re.compile(r"^(sonnet|opus|agy-flash|agy-pro)$")


def parse_budget(value: str):
    """'files<=3, lines<=+150' -> (3, 150), or None if malformed."""
    m = BUDGET.match(value.strip())
    return (int(m.group(1)), int(m.group(2))) if m else None


def parse_deps(value: str) -> list[str]:
    """'none' -> [], 'serde, tokio' -> ['serde', 'tokio']."""
    v = value.strip()
    return [] if v in ("", "none") else [d.strip() for d in v.split(",") if d.strip()]


def _placeholder_re(template: str) -> re.Pattern:
    # Flag only the template's own placeholders (e.g. "<EARS criterion>"), so real code
    # such as Vec<u8> or std::map<int, int> in a spec is not mistaken for an unfilled field.
    try:
        tokens = set(re.findall(r"<[^<>\n!]+>", (TEMPLATES / template).read_text(encoding="utf-8")))
    except OSError:
        tokens = set()
    alts = [re.escape(t) for t in sorted(tokens, key=len, reverse=True)] + [r"\bNNNN\b"]
    return re.compile("|".join(alts))


TASK_PH = _placeholder_re("task.md")
DESIGN_PH = _placeholder_re("design.md")
PLACEHOLDER = TASK_PH  # kept for callers of the previous version


def parse(text: str):
    """Return (frontmatter dict, {section title: body without HTML comments})."""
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
    clean = {k: re.sub(r"<!--.*?-->", "", "\n".join(v), flags=re.S).strip() for k, v in sections.items()}
    return fields, clean


def _common(fields, sections, required_fields, required_sections, statuses, ph):
    out = []
    for k in required_fields:
        v = fields.get(k, "")
        if not v or ph.search(v):
            out.append(f"frontmatter '{k}' is missing or still a placeholder")
    if fields.get("status") and fields["status"] not in statuses:
        out.append(f"status '{fields['status']}' is not one of {sorted(statuses)}")
    for s in required_sections:
        body = sections.get(s)
        if not body:
            out.append(f"section '## {s}' is missing or empty")
        elif ph.search(body):
            out.append(f"section '## {s}' still contains template placeholders (<...>)")
    return out


def _ids(lines, prefix):
    """[(id, text)] for list items like '- R1: ...' or '- [ ] AC1: ...'."""
    found = []
    for line in lines:
        m = re.match(rf"^-\s*(?:\[[ xX]\]\s*)?({prefix}\d+)\b[^:]*:\s*(.*)$", line.strip())
        if m:
            found.append((m.group(1), m.group(2)))
    return found


def _dupes(ids):
    seen, d = set(), set()
    for i in ids:
        (d if i in seen else seen).add(i)
    return sorted(d)


def design_problems(path: Path) -> list[str]:
    if not path.is_file():
        return [f"design file not found: {path}"]
    fields, sections = parse(path.read_text(encoding="utf-8", errors="replace"))
    out = _common(fields, sections, DESIGN_FIELDS, DESIGN_SECTIONS, DESIGN_STATUSES, DESIGN_PH)
    reqs = _ids(sections.get("Requirements", "").splitlines(), "R")
    if sections.get("Requirements") and not reqs:
        out.append("Requirements needs lines like '- R1: WHEN <trigger> THE SYSTEM SHALL <response>'")
    for rid, text in reqs:
        if not SHALL.search(text):
            out.append(f"{rid} is not in EARS form (needs 'THE SYSTEM SHALL ...')")
    for d in _dupes([r for r, _ in reqs]):
        out.append(f"requirement id {d} is used more than once")
    req_ids = {r for r, _ in reqs}
    tasks = _ids(sections.get("Task breakdown", "").splitlines(), "T")
    if sections.get("Task breakdown") and not tasks:
        out.append("Task breakdown needs lines like '- T1: <title> (R1, R2)'")
    covered = set()
    for tid, text in tasks:
        refs = set(re.findall(r"\bR\d+\b", text))
        if not refs:
            out.append(f"{tid} names no requirement (add the R ids it covers)")
        for r in sorted(refs - req_ids):
            out.append(f"{tid} references unknown requirement {r}")
        covered |= refs
    for r in sorted(req_ids - covered, key=lambda x: int(x[1:])):
        out.append(f"requirement {r} is not covered by any task in the Task breakdown")
    return out


def _repo_root(task_path: Path) -> Path:
    p = task_path.resolve().parent
    return p.parent if p.name == "tasks" else p


def task_problems(path: Path) -> list[str]:
    if not path.is_file():
        return [f"task file not found: {path}"]
    fields, sections = parse(path.read_text(encoding="utf-8", errors="replace"))
    out = _common(fields, sections, TASK_FIELDS, TASK_SECTIONS, TASK_STATUSES, TASK_PH)
    scope = sections.get("Scope", "")
    if scope and not re.search(r"^-\s*In:\s*\S", scope, re.M):
        out.append("Scope needs an '- In:' line naming the files or dirs the writer may touch")
    if scope and not re.search(r"^-\s*Reuse:\s*\S", scope, re.M):
        out.append("Scope needs a '- Reuse:' line: existing helpers to use (path:line), or 'none'")
    if fields.get("budget") and parse_budget(fields["budget"]) is None:
        out.append(f"budget '{fields['budget']}' must look like 'files<=3, lines<=+150'")
    if fields.get("deps") and not DEPS.match(fields["deps"]):
        out.append(f"deps '{fields['deps']}' must be 'none' or comma-separated package names")
    if fields.get("mode") and fields["mode"] not in ("lite", "full"):
        out.append(f"mode '{fields['mode']}' must be lite or full")
    if fields.get("writer") and not WRITER.match(fields["writer"]):
        out.append(f"writer '{fields['writer']}' must be claude-haiku, claude-sonnet, agy-flash, agy-pro, or agy:<model>")
    if fields.get("reviewer") and not REVIEWER.match(fields["reviewer"]):
        out.append(f"reviewer '{fields['reviewer']}' must be sonnet, opus, agy-flash, or agy-pro")
    acc = sections.get("Acceptance criteria", "")
    if acc and not re.search(r"Check command:\s*`[^`<]+`", acc):
        out.append("Acceptance criteria needs 'Check command: `<command>`' with a real command")
    criteria = [l.strip() for l in acc.splitlines() if re.match(r"^\s*-\s*\[[ xX]\]", l)]
    if acc and not criteria:
        out.append("Acceptance criteria needs checklist lines like '- [ ] AC1: WHEN ... THE SYSTEM SHALL ...'")
    acs = _ids(criteria, "AC")
    if len(acs) < len(criteria):
        out.append("every acceptance criterion needs an id: '- [ ] AC1: ...'")
    for aid, text in acs:
        if not SHALL.search(text):
            out.append(f"{aid} is not in EARS form (needs 'THE SYSTEM SHALL ...')")
    for d in _dupes([a for a, _ in acs]):
        out.append(f"acceptance criterion id {d} is used more than once")

    design = fields.get("design", "")
    wanted = re.findall(r"\bR\d+\b", fields.get("requirements", ""))
    if design:
        dpath = _repo_root(path) / design
        dprobs = design_problems(dpath)
        if dprobs:
            out.append(f"linked design {design} is invalid: {dprobs[0]}" + (f" (+{len(dprobs) - 1} more)" if len(dprobs) > 1 else ""))
        else:
            dfields, dsections = parse(dpath.read_text(encoding="utf-8", errors="replace"))
            if dfields.get("status") != "approved":
                out.append(f"linked design {design} is '{dfields.get('status')}', not approved. The human approves designs.")
            known = {r for r, _ in _ids(dsections.get("Requirements", "").splitlines(), "R")}
            for r in wanted:
                if r not in known:
                    out.append(f"requirement {r} is not in {design}")
        if not wanted:
            out.append("task links a design but lists no 'requirements:' ids")
        ac_text = " ".join(criteria)
        for r in wanted:
            if not re.search(rf"\b{r}\b", ac_text):
                out.append(f"requirement {r} has no acceptance criterion (write e.g. 'AC1 ({r}): ...')")
    elif wanted:
        out.append("task lists 'requirements:' but no 'design:' file")
    return out


def problems(path: Path) -> list[str]:
    return design_problems(path) if path.name == "design.md" else task_problems(path)


def main() -> int:
    if len(sys.argv) != 2:
        print("usage: check_task.py <task-or-design-file>", file=sys.stderr)
        return 2
    found = problems(Path(sys.argv[1]))
    for p in found:
        print(f"- {p}")
    if not found:
        print("ok")
    return 1 if found else 0


if __name__ == "__main__":
    sys.exit(main())
