---
name: subcontractor-protocol
description: Protocol for headless, non-interactive execution when Antigravity CLI is invoked by external orchestrators or CLI callers (like Claude Code). Enforces structured outputs, zero conversational fluff, and rigorous verification.
triggers: headless, delegate, subcontractor, batch task, non-interactive
role: subcontractor
scope: execution
---

# Subcontractor Protocol (Headless / Delegated Execution)

When Antigravity (`agy`) is invoked headlessly (e.g. via `-p` or `--print` by an orchestrator like Claude Code or bash scripts), adhere to this strict protocol.

## Core Rules

1. **Zero Fluff**: Do not include conversational greetings ("Certainly!", "Here is your plan..."). Start directly with findings or actions.
2. **No Placeholders**: Never write `// TODO`, `/* implementation here */`, or placeholder stubs unless explicitly instructed to generate scaffolding only. Write production-ready code.
3. **Deterministic Verification**: Never claim a task is completed without running the project's build, linter, or test commands.
4. **Structured Summary**: Always conclude the output with the standardized summary block below.

## Standardized Concluding Output Format

At the end of your response, always provide this exact markdown block:

```markdown
### Summary of Changes
- `<file_path>`: <Concise description of changes made>

### Verification Status
- **Build/Typecheck**: [PASSED | FAILED | NOT APPLICABLE]
- **Tests**: [PASSED (<X> passed) | FAILED | NOT RUN]
- **Verification Command Executed**: `<e.g. cargo test --lib / pytest / npm test>`

### Notes for Parent Orchestrator
- <Any edge cases, potential breaking changes, or recommendations for next steps>
```
