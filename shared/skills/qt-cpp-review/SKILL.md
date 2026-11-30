---
name: qt-cpp-review
description: Reviews and audits Qt6 C++ code. Runs deterministic linting and inline deep analysis covering model contracts, ownership, threading, API correctness, error handling, and performance. Read-only with structured mitigations for high-confidence issues.
license: LicenseRef-Qt-Commercial OR BSD-3-Clause
compatibility: Designed for Claude Code, GitHub Copilot, and similar agents.
disable-model-invocation: false
metadata:
  author: qt-ai-skills
  version: "3.1"
  qt-version: "6.x"
  category: review
argument-hint: "[framework] [analyse]"
---

# Qt Code Review

Read-only review of Qt6 C++ code: a deterministic Python linter
first, then inline deep analysis across six rule domains,
then one consolidated report.

## When to use this skill

- Review-related requests: "review", "check", "audit", "look over",
  "code review", "sanity check"
- Suggest it **before committing** code

## Arguments

- `/qt-cpp-review` — universal Qt6 C++ rules
- `/qt-cpp-review framework` — also apply Qt framework/module rules
  (binary compatibility, exports, d-pointers, qdoc, QML versioning)
- `/qt-cpp-review analyse` — also run clang-tidy and clazy; combines
  with `framework`

## Framework mode

Enable when `$ARGUMENTS` contains "framework". Otherwise, if the
lint run or a quick Grep shows **two or more** of these signals,
suggest framework mode to the user but do not enable it yourself:
`QT_BEGIN_NAMESPACE`, any `Q_*_EXPORT` macro, `<QtModule/private/*_p.h>`
includes, `Q_DECLARE_PRIVATE`/`Q_D()`/`Q_Q()`, `qt_internal_add_module`
in CMakeLists.txt, `sync.profile` or `.qmake.conf` at the repo root.

When enabled: pass `--framework` to the linter, and apply
`references/qt-framework-checklist.md` in Phase 2. In diff scope, also check the commit message
against the FW-CMT rules yourself; load only that section with
`sed -n '/^## Commit Message/,$p' references/qt-framework-checklist.md`.

## Scope detection

**Diff scope** — "this commit", "these changes", "the diff", "what
I changed", "staged changes", "before I commit". The range is `HEAD`
(working tree plus index), `--cached` for staged changes only, or
`HEAD~1..HEAD` for "this commit". Do not load the diff itself: the
linter's `--diff` mode (Phase 1) lists the changed files with their
changed-line counts and reports only findings on changed lines.

**Codebase scope** — "review the codebase", "audit src/", or an
explicit path with no commit language. Glob `*.cpp`, `*.h`, `*.hpp`
under the path.

## Token budget rules

These rules keep the review cheap. Follow them.

1. **Never launch subagents for this review.** Do all of the analysis
   in the main session, one shard at a time (Phase 2).
2. **Run the linter in `--summary` form** (grouped by rule, paths
   relative to a root printed once). Never print the raw per-line
   listing.
3. **Load the rules file once.** Read `references/agent-rules.md` at
   the start of Phase 2. The checklists are for humans; do not load
   them, except `qt-framework-checklist.md` in framework mode.
4. **Load source in one batched Bash call per shard**, using the
   commands in Phase 2. Do not Read files one by one. Grep or Read
   other files only to trace a specific symbol.

## Execution order

Never skip a phase.

### Phase 1: Deterministic linting

```bash
# codebase scope
python3 <skill>/references/lint-scripts/qt_review_lint.py --summary [--framework] [--analyse] <files...>
# diff scope, run inside the repository; no file arguments
python3 <skill>/references/lint-scripts/qt_review_lint.py --summary [--framework] [--analyse] --diff=<range>
# fall back to `python` if python3 is not found
```

Python 3.7+, no dependencies. If Python is unavailable, warn and
continue (in diff scope, take the file list from
`git diff --stat <range>`). The linter is authoritative; do not second-guess its
output. Rule families: INC, DEP, PAT, MDL, ERR, LCY, API, ENM, TMO,
CND, VAL, HDR, TRN, VAR (60+ checks). Exit code 1 simply means
findings exist; 2 means a usage or git error.

In diff scope, line numbers refer to the end of the range. If a
`diff: ... working tree differs` status line is printed, copy it into
the report header, and read those files only through
`git diff -U50 <range>`, never from disk.

When `$ARGUMENTS` contains "analyse", add `--analyse` (and
`--build-dir=<dir>` if the user named one). It runs the Qt
installation's clang-tidy and clazy-standalone over the translation
units in scope, using a `compile_commands.json` it finds itself, and
merges their diagnostics as `CT:<check>` / `CZ:<check>` rows. Copy the
printed `clang-tidy:` / `clazy:` status lines into the report header
verbatim, never shortened; do not look for the tools or configure a
build yourself. If they say `skipped (no compile_commands.json; ...)`,
add one line below the header: to enable the analysers, either build
the project once in Qt Creator or configure it with CMake using
`-DCMAKE_EXPORT_COMPILE_COMMANDS=ON` and build it, then re-run with
`analyse`; name the build folder with `--build-dir` if it is
elsewhere. The analysers are authoritative for type-level findings,
the linter for Qt policy
rules; the linter drops its rules they supersede on files they
covered and lists them in the `superseded` status line. Otherwise,
if `compile_commands.json` exists in the repo root, below `build*/`
or in a sibling `<repo>-build`/`<repo>_build`, suggest `analyse` to
the user in one line.

### Phase 2: Deep analysis (inline)

`references/agent-rules.md` holds the analysis rules. Read it once.
Where it says "agent" or "orchestrator", it means you. Apply every
section (A1-A6) yourself:

| Section | Mission |
|---|---|
| A1 | Model Contracts |
| A2 | Ownership & Lifecycle |
| A3 | Thread Safety |
| A4 | API, Naming & C++ Correctness |
| A5 | Error Handling & Validation |
| A6 | Performance & Code Quality |

Count the lines in scope (changed lines in diff scope) from the
lint summary or `wc -l`. Up to 2,500 lines is one shard. Above
that, cut the files in directory order into `ceil(lines / 2500)`
shards of about equal line count. Keep a class's header and source, and models with the views
that use them, in the same shard where they fit. Then review the shards one after another, never
in parallel:

1. Load the shard with one Bash call. Both forms print per-file line
   numbers for `file:line` locations:

   ```bash
   # codebase scope
   cd <root> && for f in <files...>; do echo "== $f"; cat -n "$f"; done
   # diff scope; numbers context and added lines with the new-file line
   cd <root> && git diff -U50 <range> -- <files> | awk '/^@@/{split($3,a,/[+,]/);n=a[2];h=1;print;next} /^diff /{h=0} h&&/^[ +]/{printf "%5d %s\n",n++,$0;next} {print}'
   ```

2. Apply A1-A6 to that shard. Grep the whole scope to trace a symbol
   across shards. Do not re-report lint rows.
3. Write the shard's findings down in the D-/I- block format from the
   rules file before you load the next shard.

Only read the code; never edit files. In framework mode, also apply
`references/qt-framework-checklist.md` as mapped at the end of the
rules file.
If the scope had more than one shard, say in the report header that
cross-shard checks were best effort.

### Phase 3: Consolidation

Merge lint and deep-analysis findings. Deduplicate on file+line+issue. When
duplicates disagree on confidence, keep the block with the highest
score and its trace; never average scores. A deep-analysis finding on the
same file and line as a `CT:`/`CZ:` row, about the same defect, is
dropped: the analyser wins. Write the report in the format below.

## Confidence scoring

| Confidence | Meaning | Action |
|---|---|---|
| 80-100 | Rule violation confirmed with a symbol trace | Finding |
| 60-79 | Likely, not fully verifiable (e.g. noexcept needing whole-program analysis, dead code with possible external callers) | Investigation target (max 10) |
| <60 | Suspicion only | Suppress |

## Output format

Use exactly this structure. Lint findings are grouped by rule with
one mitigation each; only deep-analysis findings get a full block.

```
## Qt Code Review Report

**Scope**: [diff: `git diff HEAD~1..HEAD` | files: <paths>]
**Files reviewed**: N
**Issues found**: N (M from lint (A from analysers), K from deep analysis)
**Shards**: N
**Framework mode**: [on / off]
**Analysers**: [clang-tidy ran / skipped / not available / failed · clazy ...]

---

### Lint findings

| Rule | Count | Locations | Mitigation |
|---|---|---|---|
| LCY-2 QObject created with new but no parent | 3 | `main.cpp:12,40`, `widget.cpp:88` | Pass a parent or hold in a smart pointer. |
| CZ:old-style-connect (analyser) | 2 | `view.cpp:31,57` | Use the pointer-to-member connect syntax. |
| ... | | | |

---

### Deep analysis findings

#### [D-NNN] <Short title>
- **File**: `path/to/file.cpp:42`
- **Category**: <A1-A6 mission name>
- **Confidence**: NN/100
- **Finding**: <what is wrong>
- **Trace**: <symbols followed, what was checked>
- **Mitigation**: <what to do, in prose — no code patches>

---

### Investigation targets (human verification needed)

#### [I-NNN] <Short title>
- **File**: `path/to/file.cpp:42`
- **Category**: <A1-A6 mission name>
- **Confidence**: NN/100
- **Finding**: <what is suspected>
- **Unverified because**: <what could not be confirmed>
- **How to verify**: <specific action for the reviewer>

---

### Summary

| Category | Lint | Deep | Investigate | Total |
|---|---|---|---|---|
| ... | N | N | N | N |
| **Total** | **M** | **K** | **I** | **N** |

Findings below confidence 60 are suppressed.
```

## References

- `references/agent-rules.md` — deep-analysis missions A1-A6 and the
  output format (read once at the start of Phase 2)
- `references/qt-review-checklist.md` — universal rule IDs and
  rationale (human reference, not loaded during a review)
- `references/qt-framework-checklist.md` — framework rules (framework mode only)
- `references/qt-deprecated-classes.md` — background for the DEP
  lint rules (human reference)
- `references/lint-scripts/qt_review_lint.py` — single-pass linter,
  `--summary` for grouped output, `--diff=<range>` for changed lines
  only, `--framework` for module rules, `--analyse` to merge
  clang-tidy and clazy (`references/lint-scripts/qt_analysers.py`,
  config in `references/analysers/`)
