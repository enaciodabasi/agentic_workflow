#!/usr/bin/env bash
# Wires this workspace's agent config into ~/.claude (Claude Code) and ~/.gemini (Antigravity agy).
# Idempotent: safe to rerun after adding a skill, hook, or agent.
# Anything already in the way is moved to <home>/backup-<timestamp>/, never deleted.
set -euo pipefail

W="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
C="${CLAUDE_HOME:-$HOME/.claude}"
G="${GEMINI_HOME:-$HOME/.gemini}"
TS="$(date +%Y%m%d-%H%M%S)"
GUARD="$W/shared/hooks/block-push-merge.sh"

link() {  # link <source> <target> <backup-dir>
  local src="$1" dst="$2" bak="$3"
  if [ -L "$dst" ] && [ "$(readlink -f "$dst")" = "$(readlink -f "$src")" ]; then
    return
  fi
  if [ -e "$dst" ] || [ -L "$dst" ]; then
    mkdir -p "$bak"
    mv "$dst" "$bak/"
    echo "backed up: $dst -> $bak/"
  fi
  mkdir -p "$(dirname "$dst")"
  ln -s "$src" "$dst"
  echo "linked: $dst -> $src"
}

link_items() {  # link_items <source-dir> <target-dir> <backup-dir>: one link per child
  local item
  for item in "$1"/*; do
    [ -e "$item" ] || continue
    link "$item" "$2/$(basename "$item")" "$3"
  done
}

json_update() {  # json_update <file> <backup-dir> <jq-filter> [jq args...]: rewrite only if changed
  local file="$1" bak="$2" filter="$3" tmp
  shift 3
  [ -f "$file" ] || echo '{}' > "$file"
  tmp="$(mktemp)"
  jq "$@" "$filter" "$file" > "$tmp"
  if ! cmp -s <(jq -S . "$file") <(jq -S . "$tmp"); then
    mkdir -p "$bak"
    # Back up only the first time per run, so the backup is the pre-run state.
    [ -e "$bak/$(basename "$file")" ] || cp "$file" "$bak/$(basename "$file")"
    cat "$tmp" > "$file"   # keep the original file's permissions
    echo "updated: $file (backup: $bak/$(basename "$file"))"
  fi
  rm -f "$tmp"
}

remove_stale_links() {  # remove_stale_links <dir>: drop dangling symlinks that point into this workspace
  local l
  for l in "$1"/*; do
    if [ -L "$l" ] && [ ! -e "$l" ] && [[ "$(readlink "$l")" == "$W"/* ]]; then
      rm "$l"
      echo "removed stale link: $l"
    fi
  done
}

chmod +x "$W"/shared/hooks/* "$W"/claude/hooks/* "$W"/shared/scripts/*.py "$W"/shared/git-hooks/dispatch

# ---------- Claude Code ----------
CB="$C/backup-$TS"
link "$W/claude/agents"    "$C/agents"    "$CB"
link "$W/claude/scripts"   "$C/scripts"   "$CB"
link "$W/shared/templates" "$C/templates" "$CB"
remove_stale_links "$C/skills"
remove_stale_links "$C/hooks"
link_items "$W/claude/skills" "$C/skills" "$CB"
# shared/skills is the per-repo pack store (agent-profile), so it must not be linked globally.
for l in "$C/skills"/*; do
  if [ -L "$l" ] && [[ "$(readlink "$l")" == "$W/shared/skills/"* ]]; then
    rm "$l"; echo "unlinked (now per-repo): $l"
  fi
done
link_items "$W/claude/hooks"  "$C/hooks"  "$CB"
link_items "$W/shared/hooks"  "$C/hooks"  "$CB"
link "$W/claude/CLAUDE.user.md" "$C/CLAUDE.md" "$CB"
link "$W/claude/statusline-command.sh" "$C/statusline-command.sh" "$CB"

add_hook() {  # add_hook <event> <matcher or ""> <command>: register once in Claude settings
  json_update "$C/settings.json" "$CB" '
    if ([.hooks[$e][]?.hooks[]?.command] | index($c)) then .
    else .hooks[$e] = ((.hooks[$e] // []) + [
      (if $m == "" then {} else {matcher: $m} end) + {hooks: [{type: "command", command: $c}]}])
    end' --arg e "$1" --arg m "$2" --arg c "$3"
}
add_hook PreToolUse  "Bash"                                     "$C/hooks/block-push-merge.sh"
add_hook PreToolUse  "Read|Bash|Edit|Write|MultiEdit|Agent|Task" "$C/hooks/pretool_guards.py"
add_hook PostToolUse "Edit|Write|MultiEdit"                     "$C/hooks/autoformat.sh"
add_hook SessionStart ""                                        "$C/hooks/session_start.py"
add_hook SessionEnd   ""                                        "$C/hooks/session_end_metrics.py"

# ---------- Per-repo skill packs (agent-profile) ----------
mkdir -p "$HOME/.local/bin"
link "$W/shared/scripts/agent_profile.py" "$HOME/.local/bin/agent-profile" "$CB"
# ctags symbol lookup for every agent (the ctags pack's skill calls these).
CT="$W/plugins/universal-ctags-plugin/scripts"
chmod +x "$CT/ctags-index" "$CT/ctags-find"
link "$CT/ctags-index" "$HOME/.local/bin/ctags-index" "$CB"
link "$CT/ctags-find"  "$HOME/.local/bin/ctags-find"  "$CB"
command -v readtags >/dev/null || echo "WARNING: universal-ctags not installed; ctags-find will not work (apt install universal-ctags)."
src_line="[ -f \"$W/shared/shell/agent-wrappers.sh\" ] && . \"$W/shared/shell/agent-wrappers.sh\"  # agentic_workflow"
if ! grep -qF "$W/shared/shell/agent-wrappers.sh" "$HOME/.bashrc" 2>/dev/null; then
  printf '\n%s\n' "$src_line" >> "$HOME/.bashrc"
  echo "added to ~/.bashrc: agent wrappers (open a new shell to activate)"
fi

# ---------- Git: global hooks for every agent and the human ----------
current="$(git config --global --get core.hooksPath || true)"
if [ -z "$current" ]; then
  git config --global core.hooksPath "$W/shared/git-hooks"
  echo "set: git config --global core.hooksPath $W/shared/git-hooks"
elif [ "$current" != "$W/shared/git-hooks" ]; then
  echo "WARNING: global core.hooksPath is already '$current'. Left unchanged; the workspace git hooks are not active."
fi

# This workspace's own pre-commit: the context budget audit (called by the global dispatcher).
if [ -d "$W/.git" ]; then
  ws_hook="$W/.git/hooks/pre-commit"
  if [ ! -e "$ws_hook" ] || grep -q "context_audit.py" "$ws_hook"; then
    printf '#!/bin/sh\n# agentic_workflow: context budget audit, then the test suite.\npython3 "%s/shared/scripts/context_audit.py" --quiet || exit 1\nexec python3 -m unittest discover -s "%s/tests" -q\n' "$W" "$W" > "$ws_hook"
    chmod +x "$ws_hook"
  else
    echo "WARNING: $ws_hook exists and is not ours. Add the context audit to it manually."
  fi
fi

# ---------- Weekly metrics report (systemd user timer) ----------
if systemctl --user show-environment >/dev/null 2>&1; then
  U="$HOME/.config/systemd/user"
  mkdir -p "$U"
  sed "s#@WORKSPACE@#$W#g" "$W/shared/systemd/agent-metrics-report.service" > "$U/agent-metrics-report.service"
  cp "$W/shared/systemd/agent-metrics-report.timer" "$U/agent-metrics-report.timer"
  systemctl --user daemon-reload
  systemctl --user enable --now agent-metrics-report.timer >/dev/null 2>&1 \
    && echo "timer: agent-metrics-report.timer enabled (Mondays 09:00)" \
    || echo "WARNING: could not enable agent-metrics-report.timer"
else
  echo "WARNING: no systemd user session; weekly report not scheduled. Run shared/scripts/metrics_report.py manually."
fi

# ---------- Antigravity (agy) ----------
GB="$G/backup-$TS"
mkdir -p "$G/config"
python3 "$W/shared/scripts/build_agy_agents.py"
link "$W/gemini/GEMINI.user.md" "$G/GEMINI.md" "$GB"

# Global agy skills: gemini/skills only. Pack skills (shared/skills) are added per repo by agent-profile.
json_update "$G/config/skills.json" "$GB" '
  .entries = ([(.entries // [])[] | select(.path | startswith($w) | not)] + [{path: $a}])' \
  --arg w "$W/" --arg a "$W/gemini/skills"

json_update "$G/config/hooks.json" "$GB" '
  .["agentic-workflow"] = {PreToolUse: [{matcher: "run_command", hooks: [{type: "command", command: $c, timeout: 10}]}, {matcher: "run_command", hooks: [{type: "command", command: $p, timeout: 10}]}]}' \
  --arg c "$GUARD agy" --arg p "python3 $W/claude/hooks/pretool_guards.py agy"

echo "done"
