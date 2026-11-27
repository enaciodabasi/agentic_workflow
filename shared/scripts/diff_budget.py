#!/usr/bin/env python3
"""Check a task's diff against its spec: size budget, scope, and new dependencies.

Usage: diff_budget.py <task-file> [--worktree DIR] [--no-log]
  The worktree defaults to the task's `worktree:` field (relative to the repo root), else the cwd.
  The diff is the worktree (committed and uncommitted, plus untracked files) against
  merge-base(<base>, HEAD).
Exit: 0 within budget, 1 violations (printed one per line), 2 usage or git error.
Each run appends a record to ~/.local/state/agent-metrics/diffs.jsonl (AGENT_METRICS_DIR) for
the weekly report, unless --no-log is given.
"""
import argparse
import fnmatch
import json
import os
import re
import subprocess
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from check_task import parse, parse_budget, parse_deps  # noqa: E402

MANIFESTS = ("Cargo.toml", "package.json", "pyproject.toml", "setup.py", "setup.cfg", "go.mod",
             "CMakeLists.txt", "conanfile.txt", "conanfile.py", "vcpkg.json", "meson.build", "Gemfile")
MANIFEST_RE = re.compile(r"(^|/)(requirements[\w.-]*\.txt|" + "|".join(re.escape(m) for m in MANIFESTS) + r")$")
# Lines in CMake/Meson that add a dependency (other edits to these files are normal build changes).
BUILD_DEP_RE = re.compile(r"find_package|FetchContent_Declare|CPMAddPackage|pkg_check_modules|dependency\(", re.I)
TEST_RE = re.compile(r"(^|/)(tests?|__tests__|spec)(/|$)|(^|/)test_[^/]*$|_test\.[^/]+$|\.test\.[^/]+$|_spec\.[^/]+$|Tests?\.[^/]+$")


def git(cwd, *args, check=True):
    r = subprocess.run(["git", "-C", str(cwd), *args], capture_output=True, text=True)
    if check and r.returncode != 0:
        raise RuntimeError(f"git {' '.join(args)}: {r.stderr.strip()}")
    return r.stdout


def scope_entries(scope: str):
    m = re.search(r"^-\s*In:\s*(.+)$", scope, re.M)
    if not m:
        return []
    # Drop notes like "(new)" or "(comment lines only)", then split on ; , or "and" outside braces.
    text = re.sub(r"\s*\([^()]*\)", "", m.group(1))
    out = []
    for e in re.split(r"[;,](?![^{]*\})|\s+and\s+", text):
        e = e.strip().strip("`").strip()
        b = re.search(r"\{([^{}]*)\}", e)  # fnmatch has no braces: expand a/{x,y}/z by hand
        out += [e[:b.start()] + x.strip() + e[b.end():] for x in b.group(1).split(",")] if b else [e] if e else []
    return out


def in_scope(path: str, entries) -> bool:
    for e in entries:
        e = e.rstrip("/")
        if path == e or path.startswith(e + "/") or fnmatch.fnmatch(path, e):
            return True
    return False


def diff_stats(wt: Path, base: str):
    mb = git(wt, "merge-base", base, "HEAD").strip()
    files = {}
    for line in git(wt, "diff", "--numstat", mb).splitlines():
        a, d, path = line.split("\t", 2)
        if " => " in path:  # rename: count it under the new path
            path = re.sub(r"\{([^{}]*) => ([^{}]*)\}", r"\2", path).split(" => ")[-1]
        files[path] = (int(a) if a != "-" else 0, int(d) if d != "-" else 0)
    for path in git(wt, "ls-files", "--others", "--exclude-standard").splitlines():
        try:
            n = sum(1 for _ in open(wt / path, "rb"))
        except OSError:
            n = 0
        files[path] = (n, 0)
    return mb, files


def added_manifest_lines(wt: Path, mb: str, path: str):
    if not (wt / path).exists():
        return []
    tracked = git(wt, "ls-files", "--error-unmatch", path, check=False).strip()
    if not tracked:
        lines = (wt / path).read_text(errors="replace").splitlines()
    else:
        lines = [l[1:] for l in git(wt, "diff", "-U0", mb, "--", path).splitlines()
                 if l.startswith("+") and not l.startswith("+++")]
    lines = [l.strip() for l in lines if l.strip() and not l.strip().startswith(("#", "//"))]
    if path.endswith(("CMakeLists.txt", "meson.build")):
        lines = [l for l in lines if BUILD_DEP_RE.search(l)]
    return lines


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("task")
    ap.add_argument("--worktree")
    ap.add_argument("--no-log", action="store_true")
    a = ap.parse_args()

    task = Path(a.task).resolve()
    if not task.is_file():
        print(f"task file not found: {task}", file=sys.stderr)
        return 2
    fields, sections = parse(task.read_text(encoding="utf-8", errors="replace"))
    root = task.parent.parent if task.parent.name == "tasks" else task.parent
    # `worktree:` is relative to the main checkout. When the task file is the copy inside
    # a linked worktree, resolve from the main checkout (parent of the common git dir).
    try:
        common = git(root, "rev-parse", "--path-format=absolute", "--git-common-dir").strip()
        if common and Path(common).name == ".git":
            root = Path(common).parent
    except RuntimeError:
        pass
    wt =Path(a.worktree) if a.worktree else (root / fields["worktree"] if fields.get("worktree") else Path.cwd())
    wt = wt.resolve()
    budget = parse_budget(fields.get("budget", ""))
    allowed_deps = parse_deps(fields.get("deps", ""))
    base = fields.get("base") or "main"

    try:
        mb, files = diff_stats(wt, base)
    except (RuntimeError, OSError) as e:
        print(f"diff_budget: {e}", file=sys.stderr)
        return 2

    added = sum(x for x, _ in files.values())
    deleted = sum(y for _, y in files.values())
    net = added - deleted
    test_added = sum(x for p, (x, _) in files.items() if TEST_RE.search(p))
    code_added = added - test_added
    violations, notes = [], []

    if budget is None:
        violations.append("task has no valid budget (expected 'files<=N, lines<=+N')")
    else:
        max_files, max_lines = budget
        if len(files) > max_files:
            violations.append(f"files changed: {len(files)} > budget {max_files}")
        if net > max_lines:
            violations.append(f"net lines added: {net:+d} > budget +{max_lines}")

    scope = scope_entries(sections.get("Scope", ""))
    outside = sorted(p for p in files if scope and not in_scope(p, scope))
    if outside:
        violations.append("outside Scope In: " + ", ".join(outside[:10]) + (" ..." if len(outside) > 10 else ""))

    dep_changes = {}
    for p in files:
        if MANIFEST_RE.search(p):
            lines = added_manifest_lines(wt, mb, p)
            if lines:
                dep_changes[p] = lines
    for p, lines in dep_changes.items():
        unlisted = [l for l in lines if not any(d.lower() in l.lower() for d in allowed_deps)]
        if unlisted:
            violations.append(f"possible new dependency in {p} not allowed by deps ({fields.get('deps') or 'none'}): "
                              + "; ".join(unlisted[:3]))
        else:
            notes.append(f"{p}: dependency lines match allowed deps")

    ratio = f"{test_added / code_added:.1f}" if code_added else ("n/a" if not test_added else "tests only")
    print(f"diff vs {base} ({mb[:8]}): {len(files)} files, +{added} -{deleted} (net {net:+d}); "
          f"code +{code_added}, tests +{test_added} (test:code {ratio})"
          + (f"; budget files<={budget[0]}, lines<=+{budget[1]}" if budget else ""))
    for v in violations:
        print(f"VIOLATION: {v}")
    for n in notes:
        print(f"note: {n}")
    print("result: " + ("over budget or out of scope" if violations else "within budget"))

    if not a.no_log:
        out = Path(os.environ.get("AGENT_METRICS_DIR", Path.home() / ".local/state/agent-metrics"))
        out.mkdir(parents=True, exist_ok=True)
        rec = {"ts": time.strftime("%Y-%m-%dT%H:%M:%S%z"), "repo": root.name, "task": fields.get("id"),
               "files": len(files), "added": added, "deleted": deleted, "net": net,
               "code_added": code_added, "test_added": test_added,
               "budget": list(budget) if budget else None, "deps_changed": sorted(dep_changes),
               "violations": len(violations)}
        with open(out / "diffs.jsonl", "a", encoding="utf-8") as fh:
            fh.write(json.dumps(rec) + "\n")
    return 1 if violations else 0


if __name__ == "__main__":
    sys.exit(main())
