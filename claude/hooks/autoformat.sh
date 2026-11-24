#!/usr/bin/env bash
# PostToolUse hook (Edit|Write|MultiEdit): format the edited file with the project's formatter.
# Silent, never blocks. No-op for projects without a formatter config (see shared/hooks/format-file.sh).
f="$(jq -r '.tool_input.file_path // empty')"
[ -n "$f" ] && [ -f "$f" ] || exit 0
here="$(cd "$(dirname "$(readlink -f "$0")")" && pwd)"
"$here/../../shared/hooks/format-file.sh" fix "$f" >/dev/null 2>&1
exit 0
