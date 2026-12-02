---
id: NNNN
title: <short imperative title>
status: todo        # todo | tests | writing | review | ready-for-human | blocked
mode: lite          # lite: orchestrator implements, one reviewer pass | full: tester, writer, reviewer subagents
writer: claude-sonnet   # full mode only: claude-haiku | claude-sonnet | agy-flash | agy-pro | agy:<model>
reviewer: sonnet        # sonnet | opus | agy-flash | agy-pro
worktree: ../wt/NNNN
branch: task/NNNN-<slug>
base: main
design:             # specs/<slug>/design.md when the task comes from a design, else empty
requirements:       # design requirement ids this task covers, e.g. R1, R3
budget: files<=3, lines<=+150   # max files changed and net lines added, tests included. Size it to the task.
deps: none          # new dependencies allowed (comma-separated names), or none
---

## Goal
<One or two sentences: what changes and why.>

## Scope
- In: <exact files or directories the writer may touch>
- Out: <things that look related but must not change>
- Reuse: <existing helpers or patterns to use instead of writing new ones, as path:line, or none>

## Context
<Only what the writer needs and cannot cheaply find: relevant functions as path:line,
the pattern to follow (point to an existing example), constraints, gotchas.>

## Acceptance criteria
<!-- EARS, one per line, ids AC1, AC2, and so on. The tester writes at least one test per criterion.
  WHEN <trigger> THE SYSTEM SHALL <response>      (also: WHILE / IF ... THEN / WHERE / plain THE SYSTEM SHALL)
  THE SYSTEM SHALL CONTINUE TO <behavior that must not break>
  From a design, copy the covered requirements and keep their ids: AC1 (R2): ... -->
- [ ] AC1: <EARS criterion>
- [ ] AC2: THE SYSTEM SHALL CONTINUE TO <existing behavior that must not break>
- Check command: `<exact command that must pass>`

## Log
<!-- One line per step: agent, model, result. Review rounds, escalations, and decisions go here. -->

## Handoff
<!-- Written by /handoff: state, files touched, failed attempts, decisions, next step. 15 lines max. -->
