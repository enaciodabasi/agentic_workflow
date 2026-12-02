#!/usr/bin/env bash
set -euo pipefail

PLUGIN_DIR="$(cd "$(dirname "${BASH_SOURCE}")/.." && pwd)"
cd "$PLUGIN_DIR"

chmod +x scripts/update-tags.sh scripts/install-universal.sh

# 1. Verify Universal Ctags
if ! command -v ctags >/dev/null 2>&1; then
  echo "Warning: universal-ctags is not installed (sudo apt install universal-ctags)."
fi

# 2. Build the C++23 Glaze MCP server
echo "Building ctags-mcp (C++23 + Glaze)..."
cmake -B build -DCMAKE_BUILD_TYPE=Release
cmake --build build -j

# 3. Symlink SKILL.md across all major AI coding tools
SKILL_SRC="$PLUGIN_DIR/skills/ctags"
TARGETS=(
  "$HOME/.claude/skills/ctags"
  "$HOME/.gemini/antigravity/skills/ctags"
  "$HOME/.cursor/skills/ctags"
  "$HOME/.copilot/skills/ctags"
  "$HOME/.codex/skills/ctags"
  "$HOME/.codeium/windsurf/skills/ctags"
)

for target in "${TARGETS[@]}"; do
  mkdir -p "$(dirname "$target")"
  ln -sfn "$SKILL_SRC" "$target"
done
echo "Symlinked ctags skill to Claude, Antigravity, Cursor, Copilot, Codex, and Windsurf."

# 4. Install Antigravity plugin if `agy` CLI is available
if command -v agy >/dev/null 2>&1; then
  agy plugin install "$PLUGIN_DIR" || true
  echo "Installed Antigravity plugin. Add this to ~/.gemini/antigravity/mcp_config.json:"
  echo "  \"ctags\": { \"command\": \"$PLUGIN_DIR/bin/ctags-mcp\" }"
fi

echo ""
echo "Setup complete!"
echo "-> Claude Code: run '/plugin marketplace add $PLUGIN_DIR' then '/plugin install ctags@local-ctags-marketplace'"
echo "-> Any Git repo: run '$PLUGIN_DIR/scripts/install-universal.sh --git-hooks' inside a repo to auto-update tags on commit/checkout."
