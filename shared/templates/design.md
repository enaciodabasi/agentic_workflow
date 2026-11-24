---
title: <feature title>
status: draft       # draft | approved | superseded. Only the human sets approved.
slug: <feature-slug>
---

## Problem
<What is wrong or missing today, who it affects, and why it matters now. 3-6 lines.>

## Requirements
<!-- One line per requirement, in EARS form. Ids are stable: never renumber, only append.
  Ubiquitous: THE SYSTEM SHALL <response>
  Event:      WHEN <trigger> THE SYSTEM SHALL <response>
  State:      WHILE <state> THE SYSTEM SHALL <response>
  Unwanted:   IF <condition> THEN THE SYSTEM SHALL <response>
  Optional:   WHERE <feature is present> THE SYSTEM SHALL <response>
  Unchanged:  THE SYSTEM SHALL CONTINUE TO <existing behavior that must not break> -->
- R1: <EARS requirement>
- R2: <EARS requirement>

## Architecture
<Components and how they interact. Name real modules as path:line. Add a mermaid sequence diagram only when the flow is not obvious.>

## Interfaces
<New or changed public signatures, types, CLI flags, file formats, or endpoints. Exact names.>

## Data model
<New or changed data structures and storage. Write "none" if nothing changes.>

## Error handling
<Each failure mode, what the user or caller sees, and what is logged.>

## Test strategy
<Which test level covers which requirement (R1: unit, R2: integration). Name the existing test files or patterns to follow.>

## Alternatives considered
<At least one other design and why it lost. One or two lines each.>

## Risks and open questions
<Unknowns, performance or security concerns, and migration needs. Write "none" if there are none.>

## Task breakdown
<!-- Proposed tasks for /new-task, in dependency order. Each covers one or more requirements. -->
- T1: <task title> (R1) <depends on: none>
- T2: <task title> (R2) <depends on: T1>
