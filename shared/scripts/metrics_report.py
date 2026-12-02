#!/usr/bin/env python3
"""Summarize agent token use and agy runs into a Markdown report.

Usage: metrics_report.py [--days 7] [--out <dir>]   (default out: <workspace>/docs/metrics)
Reads ~/.local/state/agent-metrics/{sessions,agy-runs}.jsonl (override with AGENT_METRICS_DIR).
Writes <out>/<ISO-year>-W<week>.md for the week of the period's last day, and prints the path.
Token counts only: no prices, because subscription use is not billed per token.
"""
import argparse
import fcntl
import json
import os
from collections import defaultdict
from datetime import datetime, timedelta, timezone
from pathlib import Path

WORKSPACE = Path(__file__).resolve().parent.parent.parent
METRICS = Path(os.environ.get("AGENT_METRICS_DIR", Path.home() / ".local/state/agent-metrics"))
F = ("input_tokens", "cache_creation_input_tokens", "cache_read_input_tokens", "output_tokens")


def load(name, since):
    out = []
    p = METRICS / name
    if not p.exists():
        return out
    # Shared lock: the metrics hooks rewrite sessions.jsonl in place under LOCK_EX.
    with open(p, encoding="utf-8") as fh:
        fcntl.flock(fh.fileno(), fcntl.LOCK_SH)
        text = fh.read()
    for line in text.splitlines():
        try:
            r = json.loads(line)
            if datetime.strptime(r["ts"], "%Y-%m-%dT%H:%M:%S%z") >= since:
                out.append(r)
        except (ValueError, KeyError):
            continue
    return out


def k(n):
    return f"{n / 1000:,.1f}k" if n >= 1000 else str(n)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--days", type=int, default=7)
    ap.add_argument("--out", default=str(WORKSPACE / "docs" / "metrics"))
    a = ap.parse_args()
    now = datetime.now(timezone.utc).astimezone()
    since = now - timedelta(days=a.days)

    # Cumulative records: keep the last one per session.
    sessions = {}
    for r in load("sessions.jsonl", since):
        sessions[r.get("session") or id(r)] = r
    runs = load("agy-runs.jsonl", since)

    by_model = defaultdict(lambda: dict.fromkeys(F, 0))
    by_agy = defaultdict(lambda: dict.fromkeys(F, 0))
    by_work = defaultdict(lambda: {"sessions": 0, "out": 0, "in": 0})
    for r in sessions.values():
        key = f"{r.get('repo')} / {'task ' + r['task'] if r.get('task') else (r.get('branch') or '-')}"
        by_work[key]["sessions"] += 1
        models = by_agy if r.get("agent") == "agy" else by_model
        for m, u in r.get("models", {}).items():
            for f in F:
                models[m][f] += u.get(f, 0)
            by_work[key]["out"] += u.get("output_tokens", 0)
            by_work[key]["in"] += sum(u.get(f, 0) for f in F[:3])

    tot = {f: sum(m[f] for m in by_model.values()) for f in F}
    all_in = tot["input_tokens"] + tot["cache_creation_input_tokens"] + tot["cache_read_input_tokens"]
    top = [m for m in by_model if "opus" in m]
    cheap_out = sum(u["output_tokens"] for m, u in by_model.items() if m not in top)

    year, week, _ = now.isocalendar()
    lines = [f"# Agent metrics {year}-W{week:02d}",
             f"Period: {since:%Y-%m-%d} to {now:%Y-%m-%d} ({a.days} days). Sessions: {len(sessions)}. agy runs: {len(runs)}.", ""]
    lines += ["## Claude tokens by model", "",
              "| Model | Fresh input | Cache write | Cache read | Output |", "|---|---|---|---|---|"]
    for m, u in sorted(by_model.items(), key=lambda x: -x[1]["output_tokens"]):
        lines.append(f"| {m} | {k(u['input_tokens'])} | {k(u['cache_creation_input_tokens'])} | "
                     f"{k(u['cache_read_input_tokens'])} | {k(u['output_tokens'])} |")
    lines.append("")
    if all_in:
        lines.append(f"- Cache hit ratio (cache read / all input): {tot['cache_read_input_tokens'] / all_in:.0%}")
    if tot["output_tokens"]:
        lines.append(f"- Non-Opus share of output tokens (cheap-worker share): {cheap_out / tot['output_tokens']:.0%}")
    if by_agy:
        lines += ["", "## agy tokens by model", "", "| Model | Fresh input | Cache read | Output |", "|---|---|---|---|"]
        for m, u in sorted(by_agy.items(), key=lambda x: -x[1]["output_tokens"]):
            lines.append(f"| {m} | {k(u['input_tokens'])} | {k(u['cache_read_input_tokens'])} | {k(u['output_tokens'])} |")
    lines += ["", "## By repo and task", "", "| Repo / task | Sessions | Input | Output |", "|---|---|---|---|"]
    for w, v in sorted(by_work.items(), key=lambda x: -x[1]["out"]):
        lines.append(f"| {w} | {v['sessions']} | {k(v['in'])} | {k(v['out'])} |")
    if runs:
        fails = [r for r in runs if r.get("exit") != 0]
        mins = sum(r.get("secs", 0) for r in runs) / 60
        modes = defaultdict(int)
        for r in runs:
            modes[r.get("mode")] += 1
        lines += ["", "## agy runs", "",
                  f"- Runs: {len(runs)} ({', '.join(f'{m}: {n}' for m, n in modes.items())}), total {mins:.0f} min.",
                  f"- Failed or refused: {len(fails)}" + (f" (logs: {', '.join(r.get('log', '?') for r in fails[:5])})" if fails else "")]
    # Symbol lookups (session_end_metrics.py): is the ctags index used, or do agents still grep?
    looks = defaultdict(lambda: defaultdict(int))
    for r in sessions.values():
        for kind, n in (r.get("lookups") or {}).items():
            looks[r.get("repo")][kind] += n
    if looks:
        lines += ["", "## Symbol lookup", "", "| Repo | ctags-find | Grep tool | grep/rg in Bash | ctags share |", "|---|---|---|---|---|"]
        for repo_name, v in sorted(looks.items(), key=lambda x: -sum(x[1].values())):
            total = sum(v.values())
            lines.append(f"| {repo_name} | {v['ctags_find']} | {v['grep_tool']} | {v['grep_bash']} | {v['ctags_find'] / total:.0%} |")
        lines.append("- Grep counts include text searches that ctags cannot answer. Watch the trend, not the level.")
    # Diff size per task (diff_budget.py): keep the latest record per repo and task.
    diffs = {}
    for r in load("diffs.jsonl", since):
        diffs[(r.get("repo"), r.get("task"))] = r
    if diffs:
        over = [r for r in diffs.values() if r.get("violations")]
        code = sum(r.get("code_added", 0) for r in diffs.values())
        tests = sum(r.get("test_added", 0) for r in diffs.values())
        nets = sorted(r.get("net", 0) for r in diffs.values())
        lines += ["", "## Diff size (bloat)", "",
                  f"- Tasks: {len(diffs)}. Median net lines: {nets[len(nets) // 2]:+d}. "
                  f"Over budget or out of scope at last check: {len(over)}.",
                  f"- Test:code ratio of added lines: {tests / code:.1f}" if code else "- Test:code ratio: n/a",
                  "", "| Repo / task | Files | Net | Code + | Tests + | Budget | Deps changed | Violations |",
                  "|---|---|---|---|---|---|---|---|"]
        for (repo_name, task), r in sorted(diffs.items(), key=lambda x: -x[1].get("net", 0)):
            b = r.get("budget")
            lines.append(f"| {repo_name} / {task} | {r.get('files')} | {r.get('net', 0):+d} | {r.get('code_added')} | "
                         f"{r.get('test_added')} | {f'{b[0]} / +{b[1]}' if b else '-'} | "
                         f"{', '.join(r.get('deps_changed') or []) or '-'} | {r.get('violations')} |")

    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    path = out / f"{year}-W{week:02d}.md"
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(path)


if __name__ == "__main__":
    main()
