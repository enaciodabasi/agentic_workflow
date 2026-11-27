---
name: shell-scripting
description: Writes, reviews, and debugs bash scripts. Use when editing a .sh file, a shell library, or a script piped to a remote host over ssh, or when a script fails on quoting, exit codes, traps, or an older remote bash.
---

# Shell scripting

Write bash that fails loudly, quotes everything, and runs the same on the oldest host it targets.

## Before editing

1. Read the script's header: shebang, `set` line, sourced libraries. Match the file's conventions (strict mode, `die`/`log` helpers, exit codes) before adding your own.
2. Find the script's tests (`rg -l <script name> tests/ test/`) and the hosts it runs on. A script streamed to a remote host runs on that host's bash, not yours.

## Rules

### Errors and exit codes
- New scripts start with `set -euo pipefail`. In a script that turns `-e` off on purpose, check every command's status by hand.
- `set -e` does not fire inside `if`, `while`, `&&`/`||` lists, or a function called from one of them. Check the status explicitly there.
- `local x=$(cmd)` hides `cmd`'s status. Declare first, assign on its own line: `local x; x=$(cmd)`.
- `$(...)` in an argument (`echo "$(cmd)"`) hides the status too. Assign it to a variable first.
- Keep the script's documented exit codes. Add a new code only with a comment and a test.
- Errors go to stderr through the file's helper (`die`, `log`) or `>&2`.

### Quoting and data
- Quote every expansion: `"$var"`, `"${arr[@]}"`, `"$(cmd)"`. Unquoted is correct only for intentional word splitting, so leave a comment there.
- Lists of arguments live in arrays, never in a space-joined string.
- `read -r`, always. Loop over lines with `while IFS= read -r line; do ...; done < file`.
- Use `--` before user-supplied paths: `rm -- "$f"`, `grep -- "$pat"`.
- `printf '%s\n'` over `echo` for data. `echo` mangles `-n`, `-e` and backslashes.
- Validate input at the boundary (profile values, CLI args) with an anchored pattern: `[[ $port =~ ^[0-9]+$ ]]`.

### Remote execution over ssh
- `ssh host "cmd $arg"` is parsed by the remote shell a second time. Quote each argument with `printf '%q'`, or send a script on stdin: `ssh host 'bash -s' -- "$arg" < script.sh`.
- ssh inside a `while read` loop eats the loop's stdin. Use `ssh -n`, or `< /dev/null`.
- A remote script runs the remote bash version. Check it before using a newer feature: `mapfile -d` and `${var@Q}` need 4.4, `EPOCHSECONDS` and `wait -p` need 5.x.
- Remote paths are untrusted text. Quote them on both sides.

### Secrets
- Secrets never go on argv (other users see them in `ps`) or in logs. Pass them through stdin, an environment variable, or a `0600` file from `mktemp`.
- Create secret files with `umask 077` set first, not `chmod` afterwards.

### Temp files and cleanup
- Make temp paths with `mktemp` or `mktemp -d`, then register cleanup at once: `trap 'rm -rf -- "$tmp"' EXIT`.
- One `EXIT` trap per script. Add to it, so a later `trap` does not replace an earlier one.
- Clean up remote state (locks, port forwards, processes) in the same trap, so it runs on failure too.

### Portability
- Use `#!/bin/bash` (or `#!/usr/bin/env bash`) when the script uses bash features. Never put bash syntax in a `#!/bin/sh` script.
- GNU and BusyBox tools differ (`sed -i`, `date -d`, `stat -c`, `readlink -f`). On a remote host, check the tool before relying on a flag.

## Verify

1. `bash -n <file>` on every changed script.
2. `shellcheck -x <file>` when installed. Fix each finding, or disable that one code on that line with a comment saying why.
3. Run the script's tests. When a test needs a remote host or a network tool, fake the command on `PATH` (a stub `ssh` in a test dir) rather than mocking inside the script.
4. Done when the syntax check, ShellCheck (if available) and the tests pass, and the output was shown.
