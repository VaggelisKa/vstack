# How the scripts keep this safe

Background for when a script's output surprises you. You don't need it to
run the skill.

## show

`show` prints each file name JSON-escaped on its own line, then per comment a
header line (id, line, `kind`, `placement`, `protected` reason, `flags`,
`group`, and for docstrings the owner, private, only statement) and one
`<untrusted-finding>` block made by the review skill's `wrap-untrusted.py`:
the comment's lines start with `> `, up to two code lines on either side with
two spaces. The wrapper escapes any tag that would end the block early;
control and invisible characters show as escapes (`\x1b`, `​`). If
`show` ends with `INJECTION ATTEMPT`, some text tried to break out of its
block; the report lists those comments under Needs a human. `show` needs the
review skill next to this one (same plugin); it exits 2 if
`wrap-untrusted.py` is missing.

Flags are hints: `change-log`, `banner`, `looks-like-code`,
`todo-without-owner`, `needs-reason`, `doctest`, `addresses-agent`. The
`addresses-agent` regex is advisory: a hit flags a comment, a miss proves
nothing (look-alike letters, zero-width characters, other languages, "Dear
reviewer", "TOOLS: ..." slip past it).

## apply

It fails closed and changes nothing if any pending id lacks a decision, a
decision targets a protected or out-of-scope comment, a rewrite isn't exactly
one comment of the same kind, an edit would change a code token, or a
cross-check says an edited file differs ("cross-check <tool> differs (...);
file left untouched": the scanner misread that file). A file changed since
`list` is skipped ("file changed since list", or "file changed while apply
was checking it"); re-run `list` and decide again for it. Each file is
written atomically.

## verify

It compares each file's snapshot (taken by `list`, so earlier uncommitted
work isn't mistaken for your edit) with the working tree, after removing
comments and normalising whitespace: the code tokens must be identical,
including which tokens sit inside a C preprocessor directive and, in CSS,
whether whitespace separates two tokens (in SCSS a comment counts as
whitespace, so apply turns `.a/**/.b` into `.a .b`). A Less comment that
touches code, sits inside `( )` or `[ ]`, sits between an `@name` and its `:`
or `(`, or is a `//` comment with a `/* */` one right after it in a value is
protected, because lessc can read it as code (`.a-b /**/.c` compiles to
`.a-b.c`, `1 /**/-2` to `-1`); verify fails if one goes. Docstring edits are
listed separately (`--strict` fails on them).

Because `apply` and the token check share one scanner, verify also asks
tools that don't, for every edited file, and prints
`cross-check <tool>: <status> (<reason>)`:

- `ok`: an independent check found the same code: Python's `ast`,
  TypeScript's emitter for JS/TS, `gcc`/`cc`/`clang -E` for C and C++;
- `weak`: syntax only: `node --check` for `.js`/`.mjs`/`.cjs` when
  TypeScript isn't available, `gofmt -e` for Go;
- `skipped (<reason>)`: no independent check (other languages, a missing
  tool, a C file whose `#include "..."` isn't a system header);
- `differs`: exit 1.

A missing tool is a skip, never a failure; `--no-cross-check` turns them off.
Don't call a weak or skipped file cross-checked.

## What runs repo code

`list`, `show`, `apply`, `verify` and `report` never run the repo's code. The
cross-checks run only tools from outside the repo: Python's `ast`
in-process, and `node --check`, `gofmt -e` and `gcc -E` on copies or stdin in
an empty scratch directory, with only `HOME`, locale, temp-dir and npm-prefix
variables passed on (so `NODE_OPTIONS`, `CPATH` and the like are dropped),
PATH entries inside the repo dropped, and memory (4 GiB), CPU time (30 s) and
output (16 MiB) capped; a timeout kills the tool and everything it started.
The caps are best effort, not a sandbox. TypeScript is loaded only from
`RC_TS_ROOT` (a directory the user pins, whose `node_modules` has
`typescript`) or the global npm root, and never when its real path is inside
the repo. `RC_TS_ROOT` inside the repo is refused. The formatter, lint and
tests in [checks.md](checks.md) do run repo code, which is why they are gated.

## Protected comments

Licence and SPDX headers, shebangs, encoding cookies, lint/type/format/
coverage directives, bundler magic comments, build tags, parser directives,
and SCSS and Less comments the compiler could read as code stay
byte-identical. A directive without a reason is reported, never "fixed".

## Files the scanner won't touch

Markdown and prose, JSON, unknown types, generated, minified and vendored
files, and `<script>`/`<style>` contents in HTML are skipped. A file the
scanner can't decide (unterminated string, template, heredoc or block
scalar, a JS `/` after `}` or a TS `/` after type arguments that could start
a regex or a division, non-UTF-8, bare CR) is an error and isn't touched; a
file name that isn't valid UTF-8 is skipped.
