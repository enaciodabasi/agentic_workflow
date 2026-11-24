# Sourced from ~/.bashrc (added by install.sh).
# Applies the repo's skill packs (agent-profile sync) right before claude or agy starts,
# because both agents read their skill list at session start.
# Bypass for one call: `command claude ...` or `command agy ...`.

_AGENT_WS="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"

_agent_profile_sync() {
  python3 "$_AGENT_WS/shared/scripts/agent_profile.py" sync --quiet || true
}

claude() { _agent_profile_sync; command claude "$@"; }
agy()    { _agent_profile_sync; command agy "$@"; }
