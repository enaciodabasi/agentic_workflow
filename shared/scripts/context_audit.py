#!/usr/bin/env python3
"""Audit this workspace's always-loaded context against token budgets.

Usage: context_audit.py [--quiet]    exit 1 if a hard budget is exceeded.
Runs in this workspace's pre-commit, so always-loaded context cannot grow unnoticed.

Hard budgets (estimated tokens, chars / 4), including resolved includes:
  Claude rules chain   claude/CLAUDE.user.md + @imports
  agy rules chain      gemini/GEMINI.user.md + @[label](path) includes
  Workspace CLAUDE.md
Warnings: skill and agent descriptions longer than DESC_MAX characters (only descriptions are
always loaded; bodies load on use).
"""
import json
import re
import sys
from pathlib import Path

W = Path(__file__).resolve().parent.parent.parent
BUDGETS = {"Claude rules chain": 2500, "agy rules chain": 2000, "Workspace CLAUDE.md": 600}
DESC_MAX = 300


def tokens(text: str) -> int:
    return len(text) // 4


def chain(path: Path, include: re.Pattern, seen=None) -> str:
    seen = seen if seen is not None else set()
    if path in seen or not path.is_file():
        return ""
    seen.add(path)
    text = path.read_text(encoding="utf-8")
    parts = [text]
    for m in include.finditer(text):
        parts.append(chain(Path(m.group(1)).expanduser(), include, seen))
    return "\n".join(parts)


def description(md: Path) -> str:
    m = re.match(r"^---\n(.*?)\n---", md.read_text(encoding="utf-8"), re.S)
    if not m:
        return ""
    d = re.search(r"^description:\s*(.*?)(?=^\w[\w-]*:|\Z)", m.group(1), re.S | re.M)
    return re.sub(r"\s+", " ", d.group(1)).strip(" >-|") if d else ""


def main() -> int:
    quiet = "--quiet" in sys.argv
    sizes = {
        "Claude rules chain": tokens(chain(W / "claude/CLAUDE.user.md", re.compile(r"^@(\S+)\s*$", re.M))),
        "agy rules chain": tokens(chain(W / "gemini/GEMINI.user.md", re.compile(r"@\[[^\]]*\]\(([^)]+)\)"))),
        "Workspace CLAUDE.md": tokens((W / "CLAUDE.md").read_text(encoding="utf-8")),
    }
    failed = False
    for name, n in sizes.items():
        over = n > BUDGETS[name]
        failed |= over
        if over or not quiet:
            print(f"{'FAIL' if over else 'ok  '} {name}: ~{n} tokens (budget {BUDGETS[name]})")

    # User-invoked skills (disable-model-invocation: true) cost nothing until typed, so skip them.
    def model_invoked(paths):
        return [p for p in paths
                if not re.search(r"^disable-model-invocation:\s*true", p.read_text(encoding="utf-8")[:1000], re.M)]

    def cost(paths):
        return sum(len(description(p)) for p in paths) // 4

    claude_global = model_invoked(list(W.glob("claude/skills/*/SKILL.md"))) + list(W.glob("claude/agents/*.md"))
    agy_global = model_invoked(list(W.glob("gemini/skills/*/SKILL.md")))
    store = model_invoked(list(W.glob("shared/skills/*/SKILL.md")))
    all_paths = claude_global + agy_global + store + model_invoked(list(W.glob(".claude/skills/*/SKILL.md")))
    descs = [(p.parent.name if p.name == "SKILL.md" else p.stem + " (agent)", description(p)) for p in all_paths]
    long = [(n, len(d)) for n, d in descs if len(d) > DESC_MAX]
    if not quiet:
        print(f"info always loaded: Claude ~{cost(claude_global)} tokens ({len(claude_global)} skills/agents), "
              f"agy ~{cost(agy_global)} tokens ({len(agy_global)} skills)")
        try:
            import tomllib
            packs = tomllib.loads((W / "profiles.toml").read_text()).get("packs", {})
            for name, p in packs.items():
                paths = [W / "shared/skills" / s / "SKILL.md" for s in sorted(set(p.get("claude", []) + p.get("agy", [])))]
                print(f"info pack {name}: ~{cost([q for q in paths if q.is_file()])} tokens per agent when selected")
        except (OSError, ValueError):
            pass
    for n, c in sorted(long, key=lambda x: -x[1]):
        print(f"warn description of {n}: {c} chars (max {DESC_MAX}). Move detail into the body.")

    try:
        plugins = [p for p, on in json.loads((Path.home() / ".claude/settings.json").read_text())
                   .get("enabledPlugins", {}).items() if on]
        if not quiet:
            print(f"info enabled Claude plugins ({len(plugins)}): {', '.join(sorted(plugins))}. Check /context for their cost.")
    except (OSError, ValueError):
        pass

    if failed:
        print("context-audit: over budget. Trim the always-loaded files, or move detail into docs/ or skill bodies.")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
