---
name: design
description: Write a reviewed design (specs/<slug>/design.md, EARS requirements) before tasks, for features that touch several components, add a module, or change a public interface.
argument-hint: <feature request>
---

# Design

Request: $ARGUMENTS

Do this step on the top-tier model, in the main session. Follow the steps in `/home/naci/projects/personal/agentic_workflow/shared/pipeline/design.md`.

Claude additions:
- Locate: a cheap locator subagent (`Explore`, model `haiku`) may return `path:line`. For repo-wide reading, use `agy-delegate.sh plan`.
