"""Tests for shared/scripts/check_task.py (task specs and designs). Run: python3 -m unittest discover -s tests"""
import sys
import tempfile
import textwrap
import unittest
from pathlib import Path

W = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(W / "shared" / "scripts"))
import check_task  # noqa: E402

DESIGN = """\
---
title: Rate limiter
status: {status}
slug: rate-limit
---

## Problem
API clients can flood the ingest endpoint.

## Requirements
- R1: WHEN a client exceeds 100 requests per minute THE SYSTEM SHALL reject further requests with HTTP 429
- R2: THE SYSTEM SHALL CONTINUE TO accept requests from clients under the limit
{extra_req}
## Architecture
Token bucket in src/limit.rs:10, called from src/server.rs:42.

## Interfaces
fn allow(client: &ClientId) -> bool

## Data model
HashMap<ClientId, Bucket> in memory.

## Error handling
429 with Retry-After header.

## Test strategy
R1: unit test on Bucket. R2: integration test.

## Alternatives considered
Fixed window counter: rejected, bursty at window edges.

## Risks and open questions
none

## Task breakdown
- T1: Add token bucket ({t1_refs})
- T2: Wire limiter into server (R1, R2) depends on T1
"""

TASK = """\
---
id: 0001
title: Add token bucket
status: todo
writer: {writer}
reviewer: {reviewer}
worktree: ../wt/x-0001
branch: task/0001-bucket
base: main
design: {design}
requirements: {reqs}
budget: {budget}
deps: {deps}
---

## Goal
Add a token bucket so the server can limit clients. Uses Vec<u8> and std::map<int, int> in examples.

## Scope
- In: src/limit.rs
- Out: src/server.rs
- Reuse: {reuse}

## Context
Follow src/cache.rs:20-60.

## Acceptance criteria
{criteria}
- Check command: `cargo test limit`
"""

GOOD_AC = ("- [ ] AC1 (R1): WHEN a client exceeds 100 requests per minute THE SYSTEM SHALL reject with 429\n"
           "- [ ] AC2 (R2): THE SYSTEM SHALL CONTINUE TO accept clients under the limit")


class Repo:
    """A temp repo root with tasks/ and specs/rate-limit/design.md."""

    def __init__(self, status="approved", extra_req="", t1_refs="R1"):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        (self.root / "tasks").mkdir()
        d = self.root / "specs" / "rate-limit"
        d.mkdir(parents=True)
        self.design = d / "design.md"
        self.design.write_text(DESIGN.format(status=status, extra_req=extra_req, t1_refs=t1_refs))

    def task(self, criteria=GOOD_AC, design="specs/rate-limit/design.md", reqs="R1, R2",
             budget="files<=2, lines<=+120", deps="none", reuse="src/cache.rs:20 (Bucket pattern)",
             writer="claude-sonnet", reviewer="sonnet"):
        p = self.root / "tasks" / "0001-bucket.md"
        p.write_text(TASK.format(criteria=criteria, design=design, reqs=reqs, budget=budget, deps=deps, reuse=reuse,
                                    writer=writer, reviewer=reviewer))
        return p

    def close(self):
        self.tmp.cleanup()


def joined(probs):
    return "\n".join(probs)


class DesignTests(unittest.TestCase):
    def test_blank_template_fails(self):
        probs = check_task.problems(W / "shared" / "templates" / "design.md")
        self.assertTrue(any("placeholder" in p for p in probs), probs)

    def test_valid_design_passes(self):
        r = Repo()
        self.assertEqual(check_task.problems(r.design), [])
        r.close()

    def test_non_ears_requirement(self):
        r = Repo(extra_req="- R3: make it fast\n")
        self.assertIn("R3 is not in EARS form", joined(check_task.problems(r.design)))
        r.close()

    def test_duplicate_requirement_id(self):
        r = Repo(extra_req="- R2: THE SYSTEM SHALL log rejections\n")
        self.assertIn("R2 is used more than once", joined(check_task.problems(r.design)))
        r.close()

    def test_uncovered_requirement(self):
        r = Repo(extra_req="- R3: THE SYSTEM SHALL log rejections\n")
        self.assertIn("requirement R3 is not covered", joined(check_task.problems(r.design)))
        r.close()

    def test_unknown_reference(self):
        r = Repo(t1_refs="R9")
        self.assertIn("T1 references unknown requirement R9", joined(check_task.problems(r.design)))
        r.close()

    def test_bad_status(self):
        r = Repo(status="done")
        self.assertIn("status 'done'", joined(check_task.problems(r.design)))
        r.close()

    def test_missing_section(self):
        r = Repo()
        r.design.write_text(r.design.read_text().replace("## Alternatives considered\n", "## Other\n"))
        self.assertIn("'## Alternatives considered' is missing", joined(check_task.problems(r.design)))
        r.close()


class TaskTests(unittest.TestCase):
    def test_blank_template_fails(self):
        probs = check_task.problems(W / "shared" / "templates" / "task.md")
        self.assertTrue(any("placeholder" in p for p in probs), probs)

    def test_valid_task_with_approved_design(self):
        r = Repo()
        self.assertEqual(check_task.problems(r.task()), [])
        r.close()

    def test_valid_task_without_design(self):
        r = Repo()
        self.assertEqual(check_task.problems(r.task(design="", reqs="")), [])
        r.close()

    def test_code_generics_are_not_placeholders(self):
        r = Repo()
        self.assertNotIn("placeholder", joined(check_task.problems(r.task())))
        r.close()

    def test_criterion_not_ears(self):
        r = Repo()
        p = r.task(criteria="- [ ] AC1: the bucket works", design="", reqs="")
        self.assertIn("AC1 is not in EARS form", joined(check_task.problems(p)))
        r.close()

    def test_criterion_without_id(self):
        r = Repo()
        p = r.task(criteria="- [ ] THE SYSTEM SHALL work", design="", reqs="")
        self.assertIn("needs an id", joined(check_task.problems(p)))
        r.close()

    def test_duplicate_criterion_id(self):
        r = Repo()
        p = r.task(criteria="- [ ] AC1: THE SYSTEM SHALL a\n- [ ] AC1: THE SYSTEM SHALL b", design="", reqs="")
        self.assertIn("AC1 is used more than once", joined(check_task.problems(p)))
        r.close()

    def test_draft_design_blocks_task(self):
        r = Repo(status="draft")
        self.assertIn("not approved", joined(check_task.problems(r.task())))
        r.close()

    def test_unknown_requirement(self):
        r = Repo()
        self.assertIn("requirement R7 is not in", joined(check_task.problems(r.task(reqs="R1, R7"))))
        r.close()

    def test_requirement_without_criterion(self):
        r = Repo()
        p = r.task(criteria="- [ ] AC1 (R1): THE SYSTEM SHALL reject with 429")
        self.assertIn("requirement R2 has no acceptance criterion", joined(check_task.problems(p)))
        r.close()

    def test_missing_design_file(self):
        r = Repo()
        self.assertIn("design file not found", joined(check_task.problems(r.task(design="specs/nope/design.md"))))
        r.close()

    def test_requirements_without_design(self):
        r = Repo()
        self.assertIn("no 'design:' file", joined(check_task.problems(r.task(design=""))))
        r.close()


class BudgetTests(unittest.TestCase):
    def test_parse_budget(self):
        self.assertEqual(check_task.parse_budget("files<=3, lines<=+150"), (3, 150))
        self.assertEqual(check_task.parse_budget("files <= 10 , lines <= 400"), (10, 400))
        self.assertIsNone(check_task.parse_budget("small"))

    def test_parse_deps(self):
        self.assertEqual(check_task.parse_deps("none"), [])
        self.assertEqual(check_task.parse_deps("serde, tokio"), ["serde", "tokio"])

    def test_bad_budget(self):
        r = Repo()
        self.assertIn("must look like 'files<=3", joined(check_task.problems(r.task(budget="small"))))
        r.close()

    def test_missing_deps(self):
        r = Repo()
        self.assertIn("'deps' is missing", joined(check_task.problems(r.task(deps=""))))
        r.close()

    def test_bad_deps(self):
        r = Repo()
        self.assertIn("deps 'add some libs!'", joined(check_task.problems(r.task(deps="add some libs!"))))
        r.close()

    def test_missing_reuse_line(self):
        r = Repo()
        p = r.task()
        p.write_text(p.read_text().replace("- Reuse: src/cache.rs:20 (Bucket pattern)\n", ""))
        self.assertIn("'- Reuse:' line", joined(check_task.problems(p)))
        r.close()

    def test_reuse_none_is_fine(self):
        r = Repo()
        self.assertEqual(check_task.problems(r.task(reuse="none")), [])
        r.close()


class ModelValueTests(unittest.TestCase):
    def test_ac1_valid_writers(self):
        for w in ["agy-flash", "agy-pro", "claude-haiku", "claude-sonnet", "agy:gemini-2.5-pro"]:
            with self.subTest(writer=w):
                r = Repo()
                self.assertEqual(check_task.problems(r.task(writer=w)), [])
                r.close()

    def test_ac1_valid_reviewers(self):
        for v in ["sonnet", "opus", "agy-flash", "agy-pro"]:
            with self.subTest(reviewer=v):
                r = Repo()
                self.assertEqual(check_task.problems(r.task(reviewer=v)), [])
                r.close()

    def test_mode_field(self):
        for mode, ok in [("lite", True), ("full", True), ("fast", False)]:
            with self.subTest(mode=mode):
                r = Repo()
                p = r.task()
                p.write_text(p.read_text().replace("writer:", f"mode: {mode}\nwriter:", 1))
                probs = joined(check_task.problems(p))
                (self.assertNotIn if ok else self.assertIn)("mode", probs)
                r.close()

    def test_ac1_invalid_writer(self):
        for w in ["gpt-4", "sonnet", "agy:", "agy-ultra", "claude-opus"]:
            with self.subTest(writer=w):
                r = Repo()
                self.assertIn("writer", joined(check_task.problems(r.task(writer=w))))
                r.close()

    def test_ac1_invalid_reviewer(self):
        for v in ["gpt-4", "claude-sonnet", "haiku", "agy-ultra", "agy:gemini-2.5-pro"]:
            with self.subTest(reviewer=v):
                r = Repo()
                self.assertIn("reviewer", joined(check_task.problems(r.task(reviewer=v))))
                r.close()


if __name__ == "__main__":
    unittest.main()
