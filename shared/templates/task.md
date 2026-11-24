---
id: NNNN
title: <short imperative title>
status: todo        # todo | tests | writing | review | ready-for-human | blocked
writer: claude-sonnet   # claude-haiku | claude-sonnet | agy:<model>
reviewer: sonnet        # sonnet | opus
worktree: ../wt/NNNN
branch: task/NNNN-<slug>
base: main
---

## Goal
<One or two sentences: what changes and why.>

## Scope
- In: <exact files or directories the writer may touch>
- Out: <things that look related but must not change>

## Context
<Only what the writer needs and cannot cheaply find: relevant functions as path:line,
the pattern to follow (point to an existing example), constraints, gotchas.>

## Acceptance criteria
- [ ] <observable behavior 1>
- [ ] <observable behavior 2>
- Check command: `<exact command that must pass>`

## Log
<!-- One line per step: agent, model, result. Review rounds, escalations, and decisions go here. -->

## Handoff
<!-- Written by /handoff: state, files touched, failed attempts, decisions, next step. 15 lines max. -->
