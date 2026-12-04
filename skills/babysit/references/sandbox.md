# Sandbox blocks (git writes and network)

Codex's default `workspace-write` sandbox, and similar policies on other
harnesses, can block `git` writes to `.git` and `gh` (the network is off).
State and reports go under `.vstack/` at this worktree's toplevel, which is
writable; that does not make `git commit`, `git fetch`, `git push` or `gh`
work. When a command is blocked, stop. Never skip the step, never work
around it (no `config.toml` edit, no `danger-full-access` unless the user
chose that, no `chmod`, no `GIT_DIR` elsewhere, no clone elsewhere, no
`--no-verify`, no switching to the API to push). Do not `cd` to the
toplevel as a workaround.

## Start at the worktree root

Start the agent at the repo or worktree root. From a subdirectory, a
cwd-scoped sandbox may not cover the toplevel. If the first `.vstack`
write is read-only, stop with `start the agent at the repo or worktree
root`. Do not `cd`.

## Detect

Exit codes are useless (`git` 128, `gh` 1, and `git push` can exit **0**
when only the local tracking ref failed). Match **stderr**. A bare
`Permission denied` or `403` is not a sandbox signal: those are publickey,
auth and branch-protection errors.

| Class | Match (any one) |
|---|---|
| `git-readonly` | A path under `git rev-parse --git-dir` or `--git-common-dir` (Git may print a relative `.git/...` path) **and** `Read-only file system` (Linux) or `Operation not permitted` (macOS Seatbelt) |
| `network-blocked` | A sandbox sign **and** (`error connecting to` (any host), `Could not resolve host`, `Network is unreachable`, `Failed to connect to`). The sign is `CODEX_SANDBOX_NETWORK_DISABLED=1`. On macOS, `CODEX_SANDBOX=seatbelt` is an additional sign if present. `CODEX_SANDBOX` is not set on Linux; do not treat its absence as a sign. |

If stderr looks like a connect failure and neither sign is set, it is
**offline or GitHub unreachable**: print the raw error, retry the command
once, and do not suggest a sandbox fix.

Babysit's first git write is `gh pr checkout` in Setup step 3, and its first
network call is `gh pr view` in step 1. A blocked sandbox stops the run
before any fix round.

## One approved retry, then stop

1. Run the command normally (one command, never a compound command or a
   script).
2. If stderr matches `git-readonly`, or `network-blocked` (a sandbox sign
   as in the table), request the harness's own per-command
   escalation **once**, with a justification naming the class. Codex:
   `sandbox_permissions: "require_escalated"`. Other harnesses: their own
   escalation prompt. Never request it for a second try, and never loop.
3. If there is no escalation tool, the policy is `never` (`codex exec`),
   the user declines, or the same command is blocked again: **stop**. Put
   the message below in the final report and, for babysit and
   autonomous-merge, in the result file's `last_action`.

## Push is the exception

A successful `git push` still writes `To <remote>...` on stderr, so do not
treat every push stderr as a sandbox block. The push rule fires only when
stderr matches `git-readonly`: a path under `.git` (`git rev-parse --git-dir`
or `--git-common-dir`; Git may print a relative `.git/...` path) together
with `Read-only file system` or `Operation not permitted`. Then confirm the
push landed with `git ls-remote origin <branch>` compared to `HEAD`. If they
match, the push landed. Record it with `coordination.py pushed --pr N --sha
HEAD`. autonomous-merge then runs `state.py fix-round` before reporting
`git-readonly` (the tracking ref is stale). Never push again.

## Stop message

Print only the lines for the matched class. For `network-blocked`, only the
network and approval lines apply.

```
<skill> stopped: `<command>` was blocked by the sandbox (<first stderr line>). Nothing was changed after that.
Fix, then run it again, any one of:
- approve the command when the harness asks;
- Codex: add `network_access = true` under [sandbox_workspace_write] (gh and git need the network);
- Codex, main checkout only: add the repo's .git to sandbox_workspace_write.writable_roots (a linked worktree stays read-only even then);
- Codex: --sandbox danger-full-access, if you accept that.
```
