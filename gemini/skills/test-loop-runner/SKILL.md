---
name: test-loop-runner
description: Autonomous Test-Driven Development (TDD) and self-healing test execution loop. Implements code or tests, runs the test runner, inspects compiler or test failures, and iteratively fixes errors until tests pass.
triggers: test loop, run tests, fix tests, tdd, write tests and verify, ensure tests pass
role: test-engineer
scope: execution
---

# Test-Loop Runner & Self-Healing Engine

Automate the write-test-fix loop autonomously. Do not complete a task until the test suite passes or a clear barrier is identified.

## Test Discovery

Detect the project build and test runner automatically:
- **Rust**: `cargo test`, `cargo check`
- **Go**: `go test -v ./...`
- **Python**: `pytest` or `python -m unittest`
- **Node/TS**: `npm test`, `pnpm test`, `bun test`, or `yarn test`
- **C/C++**: `ctest` or direct build targets

## Autonomous Execution Loop

1. **Pre-Check**: Run the test runner once to record the baseline state before making edits.
2. **Implement / Edit**: Write the required features, mocks, or unit/integration tests.
3. **Run & Verify**: Execute the test command.
   - If **PASSED**: Proceed to format / lint check (`cargo fmt --check`, `ruff check`, `golangci-lint`, etc.) and conclude.
   - If **FAILED**:
     1. Ingest compiler errors, panic stack traces, or assertion failures.
     2. Identify the root cause (syntax error, logic bug, missing mock, boundary condition).
     3. Apply targeted edits.
     4. Re-run tests.
     5. Repeat up to **5 iterations**.
4. **Failure Safeguard**: If after 5 iterations the tests still fail, stop cleanly and report the exact obstacle, test output, and what was attempted. Never fake a passing result.
