#!/usr/bin/env bash
# Delegate a task to Claude Code (claude -p) from another agent, headless.
#
# Usage: claude-delegate.sh [-m model] [-t timeout] [-n lines] plan|write -f <prompt-file | ->
#
#   plan   Read-only (claude --permission-mode plan).
#   write  Accepts edits. Refuses on main/master/the default branch or with a dirty tree.
#
# Runs in the git root of the current directory. Returns the last <lines> (default 40) of output;
# the full log is kept on disk.
set -euo pipefail

die() { echo "claude-delegate: $*" >&2; exit 2; }

model="" timeout_d="15m" lines=40
while [ $# -gt 0 ]; do
  case "$1" in
    -m) model="${2:?-m needs a value}"; shift 2 ;;
    -t) timeout_d="${2:?-t needs a value}"; shift 2 ;;
    -n) lines="${2:?-n needs a value}"; shift 2 ;;
    -h|--help) sed -n '2,9p' "$0"; exit 0 ;;
    -*) die "unknown option: $1" ;;
    *) break ;;
  esac
done

case "$lines" in ''|*[!0-9]*) die "-n needs a number" ;; esac

mode="${1:-}"; shift || true
case "$mode" in plan|write) ;; *) die "mode must be 'plan' or 'write' (see --help)" ;; esac
[ "${1:-}" = "-f" ] || die "pass the prompt with -f <file>"
prompt_file="${2:?-f needs a file or -}"
if [ "$prompt_file" = "-" ]; then prompt="$(cat)"; else prompt="$(cat -- "$prompt_file")"; fi
[ -n "$prompt" ] || die "empty prompt"

root="$(git rev-parse --show-toplevel 2>/dev/null)" || die "needs a git repo"
cd "$root"

flags=()
if [ "$mode" = plan ]; then
  flags+=(--permission-mode plan)
else
  branch="$(git symbolic-ref --quiet --short HEAD 2>/dev/null)" || die "write mode refuses a detached HEAD"
  default_branch="$(git symbolic-ref --quiet --short refs/remotes/origin/HEAD 2>/dev/null | sed 's#^origin/##' || true)"
  case "$branch" in
    main|master|"$default_branch") die "write mode refuses branch '$branch'. Create a task branch or worktree first." ;;
  esac
  [ -z "$(git status --porcelain)" ] || die "write mode needs a clean working tree"
  flags+=(--permission-mode acceptEdits)
fi
[ -n "$model" ] && flags+=(--model "$model")

header="[Delegated by another agent] Mode: $mode. Workspace: $root.
Stay inside this workspace. Never push or merge. End with a short structured report (20 lines max).
"
[ "$mode" = plan ] && header+="Write no files.
"

log_dir="${XDG_STATE_HOME:-$HOME/.local/state}/claude-delegate"
mkdir -p "$log_dir"
log="$log_dir/$(date +%Y%m%d-%H%M%S)-$mode-$(basename "$root").log"

set +e
timeout "$timeout_d" claude -p "$header
$prompt" "${flags[@]}" </dev/null >"$log" 2>&1
status=$?
set -e

tail -n "$lines" "$log"
echo "---"
echo "claude exit: $status | workspace: $root | full log: $log ($(wc -l <"$log") lines)"
exit "$status"
