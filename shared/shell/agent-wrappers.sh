# Sourced from ~/.bashrc (added by install.sh).
# Applies the repo's skill packs (agent-profile sync) right before claude or agy starts,
# because both agents read their skill list at session start.
# Bypass for one call: `command claude ...` or `command agy ...`.

_AGENT_WS="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"

_agent_profile_sync() {
  python3 "$_AGENT_WS/shared/scripts/agent_profile.py" sync --quiet || true
}

claude() { _agent_profile_sync; command claude "$@"; }
. "$_AGENT_WS/shared/shell/agy-project.sh"

# Headless agy uses its default project's folders, not the cwd. Pin the git root's project
# unless the caller chose a project or conversation.
agy() {
  _agent_profile_sync
  local a root project pin=()
  # Subcommands (agy models, agy mcp ...) reject extra flags: pin only bare or flag-led calls.
  if [ $# -gt 0 ] && [ "${1#-}" = "$1" ]; then command agy "$@"; return; fi
  for a in "$@"; do
    case "$a" in --project|--project=*|--conversation|--conversation=*|-r|--resume|-c|--continue|--new-project|--remote-agent|--remote-agent=*) command agy "$@"; return ;; esac
  done
  if root="$(git rev-parse --show-toplevel 2>/dev/null)"; then
    project="$(agy_project_for "$root")"
    if [ -n "$project" ]; then pin=(--project "$project"); else pin=(--new-project); fi
  fi
  command agy "$@" "${pin[@]}"
}
