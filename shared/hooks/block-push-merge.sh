#!/usr/bin/env bash
# PreToolUse guard: blocks git push, git merge, and gh pr merge for every agent.
# Pushing and merging are reserved for the human.
#
# Usage: block-push-merge.sh [claude|agy]   (default: claude)
#   claude: reads .tool_input.command; blocks with exit 2 and a stderr message.
#   agy:    reads .toolCall.args.CommandLine; blocks with {"decision":"deny"} on stdout.
set -euo pipefail

format="${1:-claude}"
input=$(cat)

case "$format" in
  claude) cmd=$(jq -r '.tool_input.command // empty' <<<"$input") ;;
  agy)    cmd=$(jq -r '.toolCall.args.CommandLine // empty' <<<"$input") ;;
  *)      echo "unknown format: $format" >&2; exit 1 ;;
esac

# Boundary before the command word: start, whitespace, separators, quotes, subshells.
pre='(^|[[:space:];&|("'"'"'`])'
# Git global options that may sit between "git" and the subcommand.
gopts='([[:space:]]+(-C|-c)[[:space:]]+[^[:space:]]+|[[:space:]]+--[^[:space:]]+)*'
# Boundary after the subcommand.
post='([[:space:];&|)"'"'"'`]|$)'

blocked=0
msg="Blocked: pushing and merging are reserved for the human. Stop and report that the branch is ready."
if [ -n "$cmd" ]; then
  if grep -Eq "${pre}git${gopts}[[:space:]]+(push|merge)${post}" <<<"$cmd" \
     || grep -Eq "${pre}gh[[:space:]]+pr[[:space:]]+merge${post}" <<<"$cmd"; then
    blocked=1
  # Skipping git hooks would bypass the secret scan and format checks.
  # Quoted text (commit messages) is stripped first, so "-n" inside a message does not count.
  elif sed -E "s/\"[^\"]*\"//g; s/'[^']*'//g" <<<"$cmd" \
       | grep -Eq "${pre}git${gopts}[[:space:]]+(commit|merge|am|rebase|cherry-pick)([[:space:]][^;&|]*)?[[:space:]](--no-verify|-n)${post}" \
     || grep -Eq "core\.hooks[Pp]ath" <<<"$cmd"; then
    blocked=1
    msg="Blocked: skipping or redirecting git hooks (--no-verify, -n, core.hooksPath) is not allowed. Fix what the hook reports instead."
  fi
fi

if [ "$format" = agy ]; then
  # No opinion -> print nothing, so agy's normal permission flow still applies.
  # (agy treats an empty object "{}" as a deny.)
  if [ "$blocked" = 1 ]; then
    jq -cn --arg r "$msg" '{decision: "deny", reason: $r}'
  fi
  exit 0
fi

if [ "$blocked" = 1 ]; then
  echo "$msg" >&2
  exit 2
fi
exit 0
