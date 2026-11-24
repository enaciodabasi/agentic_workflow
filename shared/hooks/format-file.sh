#!/usr/bin/env bash
# Format or check files with the project's own formatter.
# Usage: format-file.sh check|fix <file>...
#
# A formatter runs only when the project opts in with a config file found between the file's
# directory and the repo root. This tool never imposes a style on a repo that has none.
#   C/C++   clang-format   .clang-format or _clang-format
#   Rust    rustfmt        rustfmt.toml, .rustfmt.toml, or Cargo.toml (edition read from Cargo.toml)
#   Python  ruff format    ruff.toml, .ruff.toml, or pyproject.toml with [tool.ruff]
#   JS/TS   prettier       .prettierrc* or prettier.config.*
# Missing formatter binaries are skipped silently.
# Exit: 0 if all files are clean (check) or formatted (fix); 1 if any check failed.
set -uo pipefail

mode="${1:-}"; shift || true
case "$mode" in check|fix) ;; *) echo "usage: format-file.sh check|fix <file>..." >&2; exit 2 ;; esac

# find_up <start-dir> <name>...: print the first matching path walking up to the repo root or /.
find_up() {
  local dir="$1"; shift
  local stop; stop="$(git -C "$dir" rev-parse --show-toplevel 2>/dev/null || echo /)"
  while :; do
    local n
    for n in "$@"; do
      # shellcheck disable=SC2086
      for m in "$dir"/$n; do [ -e "$m" ] && { echo "$m"; return 0; }; done
    done
    [ "$dir" = "$stop" ] || [ "$dir" = / ] && return 1
    dir="$(dirname "$dir")"
  done
}

rc=0
fail() { echo "format: $1 needs formatting ($2)"; rc=1; }

for f in "$@"; do
  [ -f "$f" ] || continue
  d="$(cd "$(dirname "$f")" && pwd)"
  case "$f" in
    *.c|*.cc|*.cpp|*.cxx|*.h|*.hh|*.hpp|*.hxx|*.ipp|*.tpp|*.cu|*.cuh)
      command -v clang-format >/dev/null || continue
      find_up "$d" .clang-format _clang-format >/dev/null || continue
      if [ "$mode" = check ]; then
        clang-format --dry-run -Werror "$f" >/dev/null 2>&1 || fail "$f" "clang-format -i $f"
      else
        clang-format -i "$f"
      fi ;;
    *.rs)
      command -v rustfmt >/dev/null || continue
      find_up "$d" rustfmt.toml .rustfmt.toml Cargo.toml >/dev/null || continue
      edition=2021
      if cargo_toml="$(find_up "$d" Cargo.toml)"; then
        e="$(sed -n 's/^[[:space:]]*edition[[:space:]]*=[[:space:]]*"\([0-9]*\)".*/\1/p' "$cargo_toml" | head -n 1)"
        [ -n "$e" ] && edition="$e"
      fi
      if [ "$mode" = check ]; then
        rustfmt --check --edition "$edition" "$f" >/dev/null 2>&1 || fail "$f" "rustfmt --edition $edition $f"
      else
        rustfmt --edition "$edition" "$f" 2>/dev/null
      fi ;;
    *.py|*.pyi)
      command -v ruff >/dev/null || continue
      if ! find_up "$d" ruff.toml .ruff.toml >/dev/null; then
        p="$(find_up "$d" pyproject.toml)" || continue
        grep -q '^\[tool\.ruff' "$p" || continue
      fi
      if [ "$mode" = check ]; then
        ruff format --check --quiet "$f" >/dev/null 2>&1 || fail "$f" "ruff format $f"
      else
        ruff format --quiet "$f"
      fi ;;
    *.js|*.jsx|*.ts|*.tsx|*.mjs|*.cjs|*.css|*.scss|*.json|*.md|*.yaml|*.yml)
      command -v prettier >/dev/null || continue
      find_up "$d" '.prettierrc*' 'prettier.config.*' >/dev/null || continue
      if [ "$mode" = check ]; then
        prettier --check --log-level warn "$f" >/dev/null 2>&1 || fail "$f" "prettier --write $f"
      else
        prettier --write --log-level warn "$f" >/dev/null
      fi ;;
  esac
done
exit "$rc"
