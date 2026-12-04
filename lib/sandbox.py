"""Classify git/gh stderr as a sandbox block, and retry a command once.

Usage: python3 -I lib/sandbox.py classify [--git-dir DIR] [--git-common-dir DIR]

Reads stderr on stdin and prints `git-readonly`, `network-blocked`, or
`ok`. Exit 0. Used by tests; the skills follow skills/babysit/references/sandbox.md.
"""
import argparse
import os
import subprocess
import sys

READONLY = ("Read-only file system", "Operation not permitted")
NETWORK = (
    "error connecting to api.github.com",
    "Could not resolve host",
    "Network is unreachable",
    "Failed to connect to",
)


def git_dirs(cwd=None):
    env = {**os.environ, "LC_ALL": "C"}
    out = []
    for flag in ("--git-dir", "--git-common-dir"):
        try:
            r = subprocess.run(["git", "rev-parse", flag], capture_output=True, text=True,
                               cwd=cwd, env=env)
        except OSError:
            out.append(None)
            continue
        p = r.stdout.strip() if r.returncode == 0 else ""
        out.append(os.path.realpath(os.path.join(cwd or os.getcwd(), p)) if p else None)
    return tuple(out)


def classify(stderr, git_dir=None, git_common_dir=None, cwd=None):
    """Return `git-readonly`, `network-blocked`, or None. A bare Permission
    denied or 403 is not a sandbox signal."""
    text = stderr or ""
    if any(m in text for m in NETWORK):
        return "network-blocked"
    if not any(m in text for m in READONLY):
        return None
    dirs = [d for d in (git_dir, git_common_dir) if d]
    if not dirs:
        dirs = [d for d in git_dirs(cwd) if d]
    if any(d and d in text for d in dirs):
        return "git-readonly"
    return None


def first_line(stderr):
    for line in (stderr or "").splitlines():
        s = line.strip()
        if s:
            return s
    return ""


def stop_message(skill, command, stderr, klass):
    header = (f"{skill} stopped: `{command}` was blocked by the sandbox "
              f"({first_line(stderr)}). Nothing was changed after that.")
    lines = [
        header,
        "Fix, then run it again, any one of:",
        "- approve the command when the harness asks;",
    ]
    if klass == "network-blocked":
        lines.append("- Codex: add `network_access = true` under [sandbox_workspace_write] "
                     "(gh and git need the network);")
    elif klass == "git-readonly":
        lines += [
            "- Codex, main checkout only: add the repo's .git to "
            "sandbox_workspace_write.writable_roots (a linked worktree stays read-only even then);",
            "- Codex: --sandbox danger-full-access, if you accept that.",
        ]
    return "\n".join(lines)


def run_with_one_escalation(run, escalate=None, git_dir=None, git_common_dir=None, cwd=None):
    """Call run() once. If its stderr is a sandbox block, call escalate(klass)
    once; on approval, call run() once more. Never loops. escalate is skipped
    when None or when it returns a false value. Returns (result, klass_or_None):
    klass is set when the command is still blocked and the caller should stop."""
    result = run()
    klass = classify(result.stderr, git_dir, git_common_dir, cwd)
    if klass is None:
        return result, None
    if escalate is None or not escalate(klass):
        return result, klass
    result = run()
    return result, classify(result.stderr, git_dir, git_common_dir, cwd)


def main(argv):
    ap = argparse.ArgumentParser(prog="sandbox.py")
    ap.add_argument("cmd", choices=("classify",))
    ap.add_argument("--git-dir")
    ap.add_argument("--git-common-dir")
    a = ap.parse_args(argv)
    text = sys.stdin.read()
    print(classify(text, a.git_dir, a.git_common_dir) or "ok")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
