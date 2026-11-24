---
name: repo-wide-auditor
description: Deep codebase auditing, architecture mapping, and dead-code / dependency analysis leveraging Gemini's long context window. Analyzes relationships across multiple modules, packages, and directories.
triggers: audit, repo scan, codebase map, architecture analysis, analyze repo, find all usages
role: auditor
scope: analysis
---

# Repo-Wide Auditor

Leverage Gemini's large context window to ingest, cross-reference, and audit multi-directory repositories without losing context.

## Workflow

1. **Map Workspace Structure**:
   - Inspect the root configuration files (`Cargo.toml`, `go.mod`, `package.json`, `pyproject.toml`, `CMakeLists.txt`).
   - Identify module boundaries, entry points, and test locations.
2. **Deep Ingestion**:
   - Read key interface declarations, public APIs, and data models across directories.
   - Trace data flows and cross-module dependencies.
3. **Auditing Dimensions**:
   - **Architecture & Modularity**: Are there circular dependencies, leaky abstractions, or tight couplings?
   - **Error Handling & Resilience**: Are errors silently swallowed, unwrapped unsafely (`unwrap()`, `panic`), or unhandled?
   - **Dead Code & Duplication**: Identify orphaned functions, redundant helpers, and repeated logic across packages.
   - **Security & Concurrency**: Unsynchronized shared mutable state, SQL/Command injection vectors, race conditions.

## Reporting Guidelines

Keep findings concrete and prioritized:
- Group issues by severity: `CRITICAL`, `WARNING`, `IMPROVEMENT`.
- Always reference exact file paths and line ranges using standard markdown links (e.g. `[src/auth.rs:45-60]`).
- Propose specific, actionable refactoring steps rather than vague advice.
