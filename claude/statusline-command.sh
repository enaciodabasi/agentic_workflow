#!/bin/bash
# Status line: model, context bar, git branch, 5h and 7d usage. Colored.
input=$(cat)

model=$(printf '%s' "$input" | jq -r '.model.display_name // "Claude"')
used=$(printf '%s' "$input" | jq -r '.context_window.used_percentage // empty')

if [ -n "$used" ]; then
  pct=$(printf '%.0f' "$used")
  [ "$pct" -gt 100 ] && pct=100
  [ "$pct" -lt 0 ] && pct=0
  width=10
  filled=$(( pct * width / 100 ))
  bar=""
  for ((i = 0; i < width; i++)); do
    if [ "$i" -lt "$filled" ]; then bar="${bar}#"; else bar="${bar}-"; fi
  done
  ctx="[${bar}] ${pct}%"
else
  ctx="[----------] --%"
fi

cwd=$(printf '%s' "$input" | jq -r '.workspace.current_dir // .cwd // empty')
branch=""
if [ -n "$cwd" ]; then
  branch=$(git --no-optional-locks -C "$cwd" symbolic-ref --short -q HEAD 2>/dev/null \
    || git --no-optional-locks -C "$cwd" rev-parse --short HEAD 2>/dev/null)
fi

five=$(printf '%s' "$input" | jq -r '.rate_limits.five_hour.used_percentage // empty')
week=$(printf '%s' "$input" | jq -r '.rate_limits.seven_day.used_percentage // empty')

# Green < 50, yellow < 80, red otherwise.
color_for() {
  if [ "$1" -ge 80 ]; then printf '\033[31m'
  elif [ "$1" -ge 50 ]; then printf '\033[33m'
  else printf '\033[32m'; fi
}

RST='\033[0m'
SEP="\033[90m | ${RST}"

effort=$(printf '%s' "$input" | jq -r '.effort.level // empty')
printf '\033[36m%s%b' "$model" "$RST"
[ -n "$effort" ] && printf ' \033[33m(%s)%b' "$effort" "$RST"

ctx_pct=${pct:-0}
printf '%b%s%s%b' "$SEP" "$(color_for "$ctx_pct")" "$ctx" "$RST"

if [ -n "$branch" ]; then
  printf '%b\033[35m%s%b' "$SEP" "$branch" "$RST"
fi

if [ -n "$five" ]; then
  p=$(printf '%.0f' "$five")
  printf '%b5h: %s%s%%%b' "$SEP" "$(color_for "$p")" "$p" "$RST"
fi
if [ -n "$week" ]; then
  p=$(printf '%.0f' "$week")
  printf '%b7d: %s%s%%%b' "$SEP" "$(color_for "$p")" "$p" "$RST"
fi

# Session cost (API-equivalent estimate; on a subscription it is a relative signal, not a bill).
cost=$(printf '%s' "$input" | jq -r '.cost.total_cost_usd // empty')
if [ -n "$cost" ]; then
  printf '%b\033[90m$%.2f%b' "$SEP" "$cost" "$RST"
fi
