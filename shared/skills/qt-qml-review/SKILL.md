---
name: qt-qml-review
description: Reviews and audits Qt6 QML code. Runs deterministic linting and inline deep analysis covering bindings, layouts, loaders, delegates, states, and performance, with optional qmllint checks. Read-only with structured mitigations for high-confidence issues.
license: LicenseRef-Qt-Commercial OR BSD-3-Clause
compatibility: Designed for Claude Code, GitHub Copilot, and similar agents.
disable-model-invocation: false
metadata:
  author: qt-ai-skills
  version: "2.0"
  qt-version: "6.x"
  category: review
---

# Qt QML Code Review

Read-only review of Qt6 QML code: a deterministic Python linter (with
qmllint folded in when available) first, then inline deep
analysis across seven rule domains, then one consolidated report.
Suggest it before the user commits QML code.

## Scope detection

**Diff scope** -- "this commit", "these changes", "the diff", "what
I changed", "staged changes", "before I commit". The range is `HEAD`
(working tree plus index), `--cached` for staged changes only, or
`HEAD~1..HEAD` for "this commit". Do not load the diff itself: the
linter's `--diff` mode (Phase 1) lists the changed files with their
changed-line counts and reports only findings on changed lines.

**Codebase scope** -- "review the codebase", "audit src/", or an
explicit path with no commit language. Glob `*.qml` under the path.

## Token budget rules

These rules keep the review cheap. Follow them.

1. **Never launch subagents for this review.** Do all of the analysis
   in the main session, one shard at a time (Phase 2).
2. **Run the linter in `--summary` form** (grouped by rule, paths
   relative to a root printed once). Never print the raw per-line
   listing or qmllint's JSON.
3. **Load the rules file once.** Read `references/agent-rules.md` at
   the start of Phase 2. The checklists are for humans; do not load
   them.
4. **Load source in one batched Bash call per shard**, using the
   commands in Phase 2. Do not Read files one by one. Grep or Read
   other files only to trace a specific symbol.

## Execution order

Never skip a phase.

### Phase 1: Linting (Python linter + qmllint)

```bash
# codebase scope
python3 <skill>/references/lint-scripts/qt_qml_lint.py --summary --qmllint <files...>
# diff scope, run inside the repository; no file arguments
python3 <skill>/references/lint-scripts/qt_qml_lint.py --summary --qmllint --diff=<range>
# fall back to `python` if python3 is not found
```

Python 3.7+, no dependencies. If Python is unavailable, warn and
continue (in diff scope, take the file list from
`git diff --stat <range>`). The linter is authoritative; do not
second-guess its output. Rule families: IMP, ORD, BND, LAY, LDR, DEL,
STA, IMG, PRF, STY, SIG, ERR, JS (48+ checks). Exit code 1 simply
means findings exist; 2 means a usage or git error.

`--qmllint` also runs qmllint and merges its warnings as `QL:<id>`
rows; add `--qmllint-args="-I <dir>"` for a build directory with QML
modules. The linter looks in `$QT_HOST_PATH/bin`, on PATH, in the
host bin directory reported by `qtpaths` or `qmake`, and in the
newest Qt 6 kit of a Qt online installer under `~/Qt`, `C:\Qt` or
`/opt/Qt` (`<version>/<kit>/bin`, kits such as `gcc_64`, `macos`,
`msvc2022_64`, `mingw_64`). If it reports `not available` but Qt is
installed elsewhere (a custom installer path, or `CMAKE_PREFIX_PATH`
in the project's `CMakeCache.txt`), rerun once with
`--qmllint=<that kit>/bin`; it accepts the binary or its bin
directory. Do not search further. Copy the printed `qmllint:` status
into the report header. qmllint is authoritative for
type-level issues, the Python linter for style, ordering and
performance patterns.

### Phase 2: Deep analysis (inline)

`references/agent-rules.md` holds the analysis rules. Read it once.
Where it says "agent" or "orchestrator", it means you. Apply every
section (A1-A7) yourself:

| Section | Mission |
|---|---|
| A1 | Bindings & Properties |
| A2 | Layout & Anchoring |
| A3 | Component Loading & Lifecycle |
| A4 | ListView & Delegates |
| A5 | States, Transitions & Migration |
| A6 | Performance & Code Quality |
| A7 | Logic & Wiring |

Count the lines in scope (changed lines in diff scope) from the
lint summary or `wc -l`. Up to 1,500 lines is one shard. Above
that, cut the files in directory order into `ceil(lines / 1500)`
shards of about equal line count. Keep each component and the files that instantiate it in the
same shard where they fit. Then review the shards one after another, never
in parallel:

1. Load the shard with one Bash call. Both forms print per-file line
   numbers for `file:line` locations:

   ```bash
   # codebase scope
   cd <root> && for f in <files...>; do echo "== $f"; cat -n "$f"; done
   # diff scope; numbers context and added lines with the new-file line
   cd <root> && git diff -U50 <range> -- <files> | awk '/^@@/{split($3,a,/[+,]/);n=a[2];h=1;print;next} /^diff /{h=0} h&&/^[ +]/{printf "%5d %s\n",n++,$0;next} {print}'
   ```

2. Apply A1-A7 to that shard. Grep the whole scope to trace a symbol
   across shards. Do not re-report lint rows.
3. Write the shard's findings down in the D-/I- block format from the
   rules file before you load the next shard.

Only read the code; never edit files.
If the scope had more than one shard, say in the report header that
cross-shard checks were best effort.

### Phase 3: Consolidation

Merge lint and deep-analysis findings. Deduplicate on file+line+issue; when
duplicates disagree on confidence, keep the block with the highest
score and its trace, never average scores. Keep at most 10
investigation targets, and renumber the D-/I- blocks
consecutively. Findings below confidence 60 are suppressed.
Write the report in the format below.

## Output format

Use exactly this structure. Lint and qmllint findings are grouped by
rule with one mitigation each; only deep-analysis findings get a full
block, in the format from the rules file.

```
## QML Code Review Report

**Scope**: [diff: `git diff HEAD~1..HEAD` | files: <paths>]
**Files reviewed**: N
**Issues found**: N (M from lint, K from deep analysis)
**Shards**: N
**qmllint**: [ran / not available / failed]

---

### Lint findings

| Rule | Count | Locations | Mitigation |
|---|---|---|---|
| IMP-2 Versioned import | 3 | `Main.qml:1,2`, `Panel.qml:1` | Drop the version numbers. |
| ... | | | |

---

### Deep analysis findings

<[D-NNN] blocks>

---

### Investigation targets (human verification needed)

<[I-NNN] blocks, at most 10>

---

### Summary

| Category | Lint | Deep | Investigate | Total |
|---|---|---|---|---|
| ... | N | N | N | N |
| **Total** | **M** | **K** | **I** | **N** |

Findings below confidence 60 are suppressed.
```

## References

- `references/agent-rules.md` -- deep-analysis missions A1-A7 and the
  output format (read once at the start of Phase 2)
- `references/qt-qml-review-checklist.md` -- rationale for every
  linter rule (human reference, not loaded during a review)
- `references/lint-scripts/qt_qml_lint.py` -- single-pass linter,
  `--summary` for grouped output, `--diff=<range>` for changed lines
  only, `--qmllint` to merge qmllint, `--json` for tooling

---

Copyright (C) 2026 The Qt Company.
