#!/usr/bin/env bash
# Delegate a task to Antigravity CLI (agy) from Claude Code, headless.
#
# Usage:
#   agy-delegate.sh [options] plan  "<prompt>"
#   agy-delegate.sh [options] write "<prompt>"
#   agy-delegate.sh [options] plan  -f <prompt-file>    # or "-" to read stdin
#
# Modes:
#   plan   Read-only. agy plan mode plus a read-only command allowlist. No permission bypass.
#   write  Edits and commands allowed. Refuses unless run on a task branch (not main/master/the
#          default branch). Uses agy's terminal sandbox. Refuses if the sandbox is unavailable,
#          unless --no-sandbox is given.
#
# Options:
#   -m <model>      agy model id (see `agy models`). Defaults: $AGY_PLAN_MODEL / $AGY_WRITE_MODEL,
#                   else agy's own default.
#   -t <duration>   agy print timeout (default 15m).
#   -n <lines>      lines of output returned to the caller (default 40). The full log is kept on disk.
#   --no-sandbox    write mode only: allow running without the terminal sandbox.
#
# Pass long prompts with -f. A prompt passed inline appears in the Bash command, and words like
# "git push" in it trip the Claude push/merge guard.
#
# agy always runs in the git root of the current directory (or the current directory outside git),
# through an agy project registered for that folder. Without this, headless agy uses its default
# project's folders instead of the current directory.
set -euo pipefail

die() { echo "agy-delegate: $*" >&2; exit 2; }

model="" timeout_d="15m" lines=40 no_sandbox=0 prompt_file=""
while [ $# -gt 0 ]; do
  case "$1" in
    -m) model="${2:?-m needs a value}"; shift 2 ;;
    -t) timeout_d="${2:?-t needs a value}"; shift 2 ;;
    -n) lines="${2:?-n needs a value}"; shift 2 ;;
    --no-sandbox) no_sandbox=1; shift ;;
    -h|--help) sed -n '2,27p' "$0"; exit 0 ;;
    -*) die "unknown option: $1" ;;
    *) break ;;
  esac
done

mode="${1:-}"; shift || true
case "$mode" in plan|write) ;; *) die "mode must be 'plan' or 'write' (see --help)" ;; esac

if [ "${1:-}" = "-f" ]; then
  prompt_file="${2:?-f needs a file or -}"
  if [ "$prompt_file" = "-" ]; then prompt="$(cat)"; else prompt="$(cat -- "$prompt_file")"; fi
else
  prompt="${1:-}"
fi
[ -n "$prompt" ] || die "empty prompt"

# ---------- Workspace root ----------
if root="$(git rev-parse --show-toplevel 2>/dev/null)"; then
  in_git=1
else
  root="$(pwd -P)"; in_git=0
fi
cd "$root"
# Load this repo's skill packs for agy (no-op outside git or when already in sync).
python3 "$(cd "$(dirname "$(readlink -f "$0")")/../.." && pwd)/shared/scripts/agent_profile.py" sync --quiet || true

# ---------- Mode-specific flags ----------
flags=()
if [ "$mode" = plan ]; then
  [ -n "$model" ] || model="${AGY_PLAN_MODEL:-}"
  # Read-only commands only. find/fd are left out on purpose: -exec/-delete/-x can modify files.
  # read_file covers the repo and this agent workspace (skills and rules live there).
  agent_ws="$(cd "$(dirname "$(readlink -f "$0")")/../.." && pwd)"
  settings="$(jq -cn --arg r "$root" --arg w "$agent_ws" '{permissions: {allow: ([
    "command(pwd)","command(ls)","command(cat)","command(head)","command(tail)","command(wc)",
    "command(rg)","command(grep)","command(tree)",
    "command(git status)","command(git log)","command(git diff)","command(git show)",
    "command(git grep)","command(git ls-files)","command(git branch)","command(git rev-parse)",
    "command(git blame)"] + ["read_file(\($r))", "read_file(\($w))"] | unique)}}')"
  flags+=(--mode plan --settings "$settings")
else
  [ -n "$model" ] || model="${AGY_WRITE_MODEL:-}"
  [ "$in_git" = 1 ] || die "write mode needs a git repo"
  branch="$(git symbolic-ref --quiet --short HEAD 2>/dev/null)" || die "write mode refuses a detached HEAD"
  default_branch="$(git symbolic-ref --quiet --short refs/remotes/origin/HEAD 2>/dev/null | sed 's#^origin/##' || true)"
  case "$branch" in
    main|master|"$default_branch") die "write mode refuses branch '$branch'. Create a task branch or worktree first." ;;
  esac
  [ -z "$(git status --porcelain)" ] || die "write mode needs a clean working tree"
  if bwrap --unshare-user --ro-bind / / true >/dev/null 2>&1; then
    flags+=(--mode auto --sandbox --dangerously-skip-permissions)
  elif [ "$no_sandbox" = 1 ]; then
    echo "agy-delegate: WARNING: terminal sandbox unavailable; running unsandboxed on branch '$branch'." >&2
    flags+=(--mode accept-edits --dangerously-skip-permissions)
  else
    die "terminal sandbox unavailable (AppArmor blocks user namespaces). Fix the sandbox, or pass --no-sandbox to accept running unsandboxed."
  fi
fi
[ -n "$model" ] && flags+=(--model "$model")

# ---------- Project for this folder ----------
# shellcheck source=../../shared/shell/agy-project.sh
. "$(cd "$(dirname "$(readlink -f "$0")")/../.." && pwd)/shared/shell/agy-project.sh"
project="$(agy_project_for "$root")"
if [ -n "$project" ]; then flags+=(--project "$project"); else flags+=(--new-project); fi

# ---------- Prompt ----------
header="[Delegated by Claude Code] Mode: $mode. Workspace: $root.
Stay inside this workspace. Never push or merge. End with the structured report from your rules (20 lines max).
"
[ "$mode" = plan ] && header+="Write no files.
"

# ---------- Run ----------
log_dir="${XDG_STATE_HOME:-$HOME/.local/state}/agy-delegate"
mkdir -p "$log_dir"
log="$log_dir/$(date +%Y%m%d-%H%M%S)-$mode-$(basename "$root").log"

start=$(date +%s)
set +e
agy -p "$header
$prompt" "${flags[@]}" --print-timeout "$timeout_d" --output-format text >"$log" 2>&1
status=$?
set -e
# agy exits 0 even when a permission denial left it with no output.
if [ "$status" = 0 ] && grep -q "^jetski: no output produced" "$log"; then status=3; fi

# Depends on agy's exact message "terminal sandbox is not available" (agy fell back to unsandboxed default mode).
if [ "$mode" = write ] && [ "$no_sandbox" != 1 ] && grep -q "terminal sandbox is not available" "$log"; then
  echo "agy-delegate: sandbox unavailable: agy fell back to unsandboxed default mode, so this write run is not trusted." >&2
  [ "$status" != 0 ] || status=4
fi

if [ "$mode" = write ] && [ "$status" != 4 ] && [ -n "$(git status --porcelain)" ]; then
  now="$(git symbolic-ref --quiet --short HEAD 2>/dev/null || true)"
  case "$now" in
    ""|main|master|"$default_branch") echo "agy-delegate: not committing: agy left HEAD on '${now:-detached}'." >&2; [ "$status" != 0 ] || status=5 ;;
    *) if ! { git add -A && git commit -q -m "chore(agy): commit agy write-run changes" -m "Branch: $now"; }; then
         echo "agy-delegate: commit failed (hook rejected it?); changes kept in the tree." >&2
         [ "$status" != 0 ] || status=5
       fi ;;
  esac
fi

# Metrics: one record per run (agy reports no token counts, so duration and outcome only).
metrics="${AGENT_METRICS_DIR:-$HOME/.local/state/agent-metrics}"
mkdir -p "$metrics"
branch_now="$(git symbolic-ref --quiet --short HEAD 2>/dev/null || true)"
jq -cn --arg ts "$(date +%Y-%m-%dT%H:%M:%S%z)" --arg mode "$mode" --arg model "${model:-default}" \
  --arg repo "$(basename "$root")" --arg branch "$branch_now" --arg log "$log" \
  --argjson secs "$(( $(date +%s) - start ))" --argjson exit "$status" \
  '{ts:$ts, mode:$mode, model:$model, repo:$repo,
    branch:(if $branch == "" then null else $branch end),
    task:(($branch | capture("task/(?<t>[0-9]+)") | .t) // null),
    secs:$secs, exit:$exit, log:$log}' \
  >>"$metrics/agy-runs.jsonl" || true

tail -n "$lines" "$log"
echo "---"
if grep -q "terminal sandbox is not available" "$log"; then
  echo "WARNING: agy reported the terminal sandbox unavailable and fell back to default mode."
fi
grep -q -e "--mode auto is not available" "$log" && echo "WARNING: agy reported --mode auto is not available."
echo "agy exit: $status | workspace: $root | full log: $log ($(wc -l <"$log") lines)"
exit "$status"
