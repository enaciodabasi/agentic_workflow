---
name: ctags
description: Symbol lookup through the repo's ctags index. Use to find where a class, function, method, type, or macro is defined or used, or to outline the symbols of a file before reading it.
---

# ctags symbol lookup

`ctags-find` answers "where is X defined" with one binary search over a ctags index, returning `path:line` instead of grep pages. Read only the returned line range afterwards.

## Lookup

```bash
ctags-find Name                 # definitions; qualified works too: ns::Class::method
ctags-find -p Pre               # prefix: overloads, families, partial names
ctags-find -k class Name        # one kind; several with 'function|prototype'
ctags-find -f src/file.cpp      # outline: every symbol in the file, in line order
ctags-find -r Name              # usages: whole-word matches, capped by -n (default 30)
```

Output, paths relative to the repo root:

```text
src/c.cpp:6  function  bar  class:ns::Foo  (int x)
```

A C++ name usually returns a `prototype` (header) and a `function` (definition). Kind names follow each language's ctags parser: `-k method` also matches Python `member` and Go `methodSpec`, `-k function` also matches Go `func`.

## Index

The index refreshes itself on every `ctags-find` call: it re-tags files changed since the last call (edits, untracked files, commits, checkouts) and builds from scratch when missing. Edits made a moment ago are already in it. `ctags-index --full` rebuilds by hand.

## Scope

The index holds definitions and declarations, plus `#include` and `import` lines. `-r` finds usages by name, so it also lists same-named symbols from other scopes; for exact C++ references, the clangd LSP is precise. Use grep for string literals, comments, and when `ctags-find` prints `no tags match`.
