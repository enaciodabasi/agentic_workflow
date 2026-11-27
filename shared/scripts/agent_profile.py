#!/usr/bin/env python3
"""agent-profile: load only the skills and plugins a repo needs, for Claude Code and agy.

Usage (run anywhere inside a git repo or worktree):
  agent-profile sync [--quiet] [--dry-run]   apply the repo's packs (profiles.toml)
  agent-profile show                         print the selection and its context cost

What sync writes, all in the current worktree and all hidden through .git/info/exclude:
  .claude/skills/<skill>        symlinks into <workspace>/shared/skills/ (Claude project skills)
  .claude/settings.local.json   enabledPlugins overrides for plugins that packs manage
  .agents/skills/<skill>/       copies for agy, marked with a .agent-profile file (agy ignores
                                symlinked skills and rejects skill paths outside the repo)
It only ever removes symlinks that point into shared/skills and copies carrying its marker, and
only edits its own settings keys. Tracked settings files are never touched (sync warns instead).
"""
import argparse
import fnmatch
import json
import os
import subprocess
import sys
import tomllib
from pathlib import Path

W = Path(os.path.realpath(__file__)).parent.parent.parent
STORE = W / "shared" / "skills"
CONFIG = Path(os.environ.get("AGENT_PROFILES", W / "profiles.toml"))
USER_SETTINGS = Path(os.environ.get("CLAUDE_HOME", Path.home() / ".claude")) / "settings.json"
BEGIN = "# >>> agent-profile (managed, do not edit) >>>"
END = "# <<< agent-profile <<<"
MAX_FILES = 200_000


class Ctx:
    def __init__(self, dry, quiet):
        self.dry, self.quiet, self.changes, self.warnings = dry, quiet, [], []

    def change(self, msg):
        self.changes.append(msg)

    def warn(self, msg):
        self.warnings.append(msg)


def git(cwd, *args):
    r = subprocess.run(["git", "-C", str(cwd), *args], capture_output=True, text=True)
    return r.stdout.strip() if r.returncode == 0 else None


def repo(cwd):
    top = git(cwd, "rev-parse", "--show-toplevel")
    if not top:
        return None
    common = Path(git(cwd, "rev-parse", "--path-format=absolute", "--git-common-dir"))
    main = common.parent if common.name == ".git" else Path(top)
    return Path(top), main, common


def tracked(top, rel):
    return git(top, "ls-files", "--error-unmatch", rel) is not None


def repo_entry(cfg, main):
    entry = {}
    for pat, e in cfg.get("repos", {}).items():
        if fnmatch.fnmatch(str(main), os.path.expanduser(pat)):
            entry = e
    return entry


def orchestrator(cfg, main_root):
    """Return (value to use, value as written). Unknown values fall back to claude."""
    raw = repo_entry(cfg, main_root).get("orchestrator", "claude")
    return (raw if raw in ("claude", "agy") else "claude"), raw


def select(cfg, top, main):
    packs = cfg.get("packs", {})
    entry = repo_entry(cfg, main)
    if "packs" in entry:
        chosen, how = set(entry["packs"]), "explicit"
    else:
        chosen, how = set(), "detected"
        pending = {n: p["detect"] for n, p in packs.items() if p.get("detect")}
        out = subprocess.run(["git", "-C", str(top), "ls-files", "--cached", "--others", "--exclude-standard"],
                             capture_output=True, text=True).stdout
        for i, line in enumerate(out.splitlines()):
            if not pending or i >= MAX_FILES:
                break
            base = line.rsplit("/", 1)[-1]
            for n in [n for n, globs in pending.items() if any(fnmatch.fnmatch(base, g) for g in globs)]:
                chosen.add(n)
                del pending[n]
        chosen |= set(entry.get("add", []))
        chosen -= set(entry.get("skip", []))
    unknown = sorted(chosen - set(packs))
    return sorted(chosen & set(packs)), how, unknown


def plan(cfg, chosen):
    packs = cfg.get("packs", {})
    claude = sorted({s for n in chosen for s in packs[n].get("claude", [])})
    agy = sorted({s for n in chosen for s in packs[n].get("agy", [])})
    managed = {k for p in packs.values() for k in p.get("plugins", {})}
    try:
        installed = set(json.loads(USER_SETTINGS.read_text()).get("enabledPlugins", {}))
    except (OSError, ValueError):
        installed = set()
    plugins = {k: any(packs[n].get("plugins", {}).get(k, False) for n in chosen)
               for k in sorted(managed & installed)}
    return claude, agy, plugins


def write_json(path, data, ctx, label):
    new = json.dumps(data, indent=2) + "\n"
    if path.exists() and path.read_text() == new:
        return
    ctx.change(label)
    if not ctx.dry:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(new)


def sync_claude_skills(top, want, ctx):
    d = top / ".claude" / "skills"
    if d.is_dir():
        for link in d.iterdir():
            if link.is_symlink() and os.path.realpath(link).startswith(str(STORE) + os.sep) and link.name not in want:
                ctx.change(f"unlink .claude/skills/{link.name}")
                if not ctx.dry:
                    link.unlink()
    for name in want:
        src, dst = STORE / name, d / name
        if not (src / "SKILL.md").is_file():
            ctx.warn(f"skill '{name}' not found in {STORE}")
        elif dst.is_symlink() and os.path.realpath(dst) == str(src):
            continue
        elif dst.exists() or dst.is_symlink():
            ctx.warn(f".claude/skills/{name} already exists and is not ours; left as is")
        else:
            ctx.change(f"link .claude/skills/{name}")
            if not ctx.dry:
                d.mkdir(parents=True, exist_ok=True)
                dst.symlink_to(src)
    for p in (d, d.parent):  # tidy up dirs left empty
        if not ctx.dry and p.is_dir() and not any(p.iterdir()):
            p.rmdir()


def sync_plugins(top, plugins, ctx):
    rel = ".claude/settings.local.json"
    path = top / rel
    if not plugins:
        return False
    if tracked(top, rel):
        ctx.warn(f"{rel} is tracked in git; plugin overrides skipped")
        return False
    try:
        data = json.loads(path.read_text()) if path.exists() else {}
    except ValueError:
        ctx.warn(f"{rel} is not valid JSON; plugin overrides skipped")
        return False
    ep = data.setdefault("enabledPlugins", {})
    ep.update(plugins)
    write_json(path, data, ctx, f"set plugins in {rel}: {fmt_plugins(plugins)}")
    return True


def fmt_plugins(plugins):
    return ", ".join(f"{k.split('@')[0]}={'on' if v else 'off'}" for k, v in plugins.items())


MARKER = ".agent-profile"  # inside each copied skill: {"source": ..., "sig": ...}


def tree_sig(src):
    """Fingerprint of a skill folder: relative paths, sizes and mtimes."""
    parts = []
    for p in sorted(src.rglob("*")):
        if p.is_file():
            st = p.stat()
            parts.append(f"{p.relative_to(src)}:{st.st_size}:{st.st_mtime_ns}")
    import hashlib  # not hash(): str hashing is randomized per process
    return hashlib.sha1("\n".join(parts).encode()).hexdigest()[:16] if parts else ""


def ours(d):
    try:
        return json.loads((d / MARKER).read_text())
    except (OSError, ValueError):
        return None


def sync_agy(top, want, ctx):
    """agy rejects skill paths outside the repo and ignores symlinked skills, so copy them.

    Copies go to .agents/skills/<name>/ with a marker file; only marked copies are ever replaced
    or removed. A copy is refreshed when the source fingerprint changes.
    """
    import shutil
    d = top / ".agents" / "skills"
    if d.is_dir():
        for sub in d.iterdir():
            if sub.is_dir() and not sub.is_symlink() and ours(sub) is not None and sub.name not in want:
                ctx.change(f"remove .agents/skills/{sub.name}")
                if not ctx.dry:
                    shutil.rmtree(sub)
    for name in want:
        src, dst = STORE / name, d / name
        if not (src / "SKILL.md").is_file():
            ctx.warn(f"skill '{name}' not found in {STORE}")
            continue
        sig = tree_sig(src)
        mark = ours(dst) if dst.exists() else None
        if dst.exists() and mark is None:
            ctx.warn(f".agents/skills/{name} already exists and is not ours; left as is")
            continue
        if mark and mark.get("sig") == sig:
            continue
        ctx.change(f"{'refresh' if mark else 'copy'} .agents/skills/{name}")
        if not ctx.dry:
            if dst.exists():
                shutil.rmtree(dst)
            shutil.copytree(src, dst, symlinks=False)
            (dst / MARKER).write_text(json.dumps({"source": str(src), "sig": sig}) + "\n")
    # Clean up the earlier skills.json approach (agy rejected its out-of-repo path).
    legacy = top / ".agents" / "skills.json"
    if legacy.exists() and not tracked(top, ".agents/skills.json"):
        try:
            data = json.loads(legacy.read_text())
            entries = [e for e in data.get("entries", []) if not str(e.get("path", "")).startswith(str(W))]
            if entries != data.get("entries", []):
                ctx.change("remove our entries from .agents/skills.json")
                if not ctx.dry:
                    if entries:
                        data["entries"] = entries
                        legacy.write_text(json.dumps(data, indent=2) + "\n")
                    else:
                        legacy.unlink()
        except ValueError:
            pass
    for p in (d, d.parent):
        if not ctx.dry and p.is_dir() and not any(p.iterdir()):
            p.rmdir()
    return [n for n in want if (d / n).is_dir() and ours(d / n) is not None] if not ctx.dry else want


PLUGIN_REL = ".agents/plugins/agentic-pipeline"


def sync_pipeline_plugin(top, enabled, ctx):
    """Install (agy orchestrator) or remove (claude) the marked agentic-pipeline plugin copy."""
    import shutil
    src, dst = W / "gemini" / "plugins" / "agentic-pipeline", top / PLUGIN_REL
    mark = ours(dst) if dst.exists() else None
    if not enabled:
        if mark is not None:
            ctx.change(f"remove {PLUGIN_REL}")
            if not ctx.dry:
                shutil.rmtree(dst)
                for p in (dst.parent, dst.parent.parent):
                    if p.is_dir() and not any(p.iterdir()):
                        p.rmdir()
        elif dst.exists():
            ctx.warn(f"{PLUGIN_REL} already exists and is not ours; left as is")
        return False
    if not src.is_dir():
        ctx.warn(f"plugin 'agentic-pipeline' not found in {src.parent}")
        return mark is not None  # keep an existing copy git-excluded
    if dst.exists() and mark is None:
        ctx.warn(f"{PLUGIN_REL} already exists and is not ours; left as is")
        return False
    sig = tree_sig(src)
    if not (mark and mark.get("sig") == sig):
        ctx.change(f"{'refresh' if mark else 'copy'} {PLUGIN_REL}")
        if not ctx.dry:
            if dst.exists():
                shutil.rmtree(dst)
            shutil.copytree(src, dst, symlinks=False)
            (dst / MARKER).write_text(json.dumps({"source": str(src), "sig": sig}) + "\n")
    return True


def sync_exclude(common, lines, ctx):
    path = common / "info" / "exclude"
    old = path.read_text() if path.exists() else ""
    keep, inside = [], False
    for line in old.splitlines():
        if line == BEGIN:
            inside = True
        elif line == END:
            inside = False
        elif not inside:
            keep.append(line)
    block = [BEGIN, *lines, END] if lines else []
    new = "\n".join(keep + block) + "\n"
    if new.strip() != old.strip():
        ctx.change("update .git/info/exclude")
        if not ctx.dry:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(new)


def description_tokens(names):
    n = 0
    for name in names:
        try:
            text = (STORE / name / "SKILL.md").read_text(encoding="utf-8")[:2000]
            line = next((l for l in text.splitlines() if l.startswith("description:")), "")
            n += len(line) // 4
        except OSError:
            pass
    return n


def main():
    ap = argparse.ArgumentParser(description="Per-repo skill packs for Claude Code and agy.")
    ap.add_argument("command", choices=["sync", "show"])
    ap.add_argument("--quiet", action="store_true", help="print only warnings")
    ap.add_argument("--dry-run", action="store_true", help="print what sync would change")
    a = ap.parse_args()

    r = repo(Path.cwd())
    if not r:
        if a.command == "show":
            print("not a git repo: only the global skills load here")
        return 0
    top, main_root, common = r
    try:
        cfg = tomllib.loads(CONFIG.read_text())
    except (OSError, tomllib.TOMLDecodeError) as e:
        print(f"agent-profile: cannot read {CONFIG}: {e}", file=sys.stderr)
        return 1
    chosen, how, unknown = select(cfg, top, main_root)
    orch, raw_orch = orchestrator(cfg, main_root)
    claude, agy, plugins = plan(cfg, chosen)

    if a.command == "show":
        print(f"repo:    {top}" + (f" (worktree of {main_root})" if top != main_root else ""))
        print(f"packs:   {', '.join(chosen) or 'none'} ({how})")
        print(f"claude:  {', '.join(claude) or 'none'}  (~{description_tokens(claude)} tokens of descriptions)")
        print(f"agy:     {', '.join(agy) or 'none'}  (~{description_tokens(agy)} tokens)")
        print(f"plugins: {fmt_plugins(plugins) or 'no overrides'}")
        print(f"orchestrator: {orch}")
        if raw_orch != orch:
            print(f"warn:    unknown orchestrator '{raw_orch}' in profiles.toml; using claude")
        for u in unknown:
            print(f"warn:    unknown pack '{u}' in profiles.toml")
        return 0

    ctx = Ctx(a.dry_run, a.quiet)
    for u in unknown:
        ctx.warn(f"unknown pack '{u}'")
    if raw_orch != orch:
        ctx.warn(f"unknown orchestrator '{raw_orch}'; using claude")
    sync_claude_skills(top, claude, ctx)
    wrote_plugins = sync_plugins(top, plugins, ctx)
    agy_copies = sync_agy(top, agy, ctx)
    exclude = [f"/.claude/skills/{n}" for n in claude]
    if wrote_plugins:
        exclude.append("/.claude/settings.local.json")
    exclude += [f"/.agents/skills/{n}" for n in agy_copies]
    if sync_pipeline_plugin(top, orch == "agy", ctx):
        exclude.append("/" + PLUGIN_REL)
    sync_exclude(common, exclude, ctx)

    prefix = "agent-profile: " + ("would " if a.dry_run else "")
    if not a.quiet:
        for c in ctx.changes:
            print(prefix + c)
        if not ctx.changes:
            print(f"agent-profile: up to date ({', '.join(chosen) or 'no packs'})")
    for w in ctx.warnings:
        print(f"agent-profile: warning: {w}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
