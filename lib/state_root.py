"""The per-worktree vstack state folder: <git toplevel>/.vstack/.

Usage: python3 -I lib/state_root.py [subdir]

Prints the absolute path of <toplevel>/.vstack[/subdir], creating it
(mode 0700, symlink-refusing) and a `.gitignore` of `*\\n` so the folder
ignores itself. <toplevel> is `git rev-parse --show-toplevel`, or the
current directory outside a repo. A bare repo (no work tree) exits 2.
"""
import errno
import os
import stat
import subprocess
import sys

DIR_FLAGS = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW
ROOT_HINT = "start the agent at the repo or worktree root"


class Error(Exception):
    pass


def write_blocked(e):
    return isinstance(e, OSError) and e.errno in (errno.EROFS, errno.EPERM, errno.EACCES)


def run_git(*args):
    try:
        return subprocess.run(["git", *args], capture_output=True, text=True,
                              env={**os.environ, "LC_ALL": "C"})
    except OSError as e:
        raise Error(f"can't run git: {e.strerror}")


def root():
    r = run_git("rev-parse", "--show-toplevel")
    if r.returncode == 0 and r.stdout.strip():
        return os.path.realpath(r.stdout.strip())
    err = (r.stderr or "").lower()
    if r.returncode == 128 and "not a git repository" in err:
        raise Error("not a git repository")
    if r.returncode == 128 and "work tree" in err:
        raise Error("no work tree")
    why = (r.stderr.strip().splitlines() or [""])[0][:200]
    raise Error(f"can't determine the repo root: git exited {r.returncode}"
                + (f": {why}" if why else ""))


def _refuse(path, e=None):
    if e is None or e.errno in (errno.ELOOP, errno.EMLINK, errno.ENOTDIR):
        raise Error(f"refusing: {path} is a symlink or not a directory")
    raise e


def _mkdir(name, parent_fd=None):
    try:
        os.mkdir(name, 0o700, **({} if parent_fd is None else {"dir_fd": parent_fd}))
    except FileExistsError:
        pass
    except OSError as e:
        shown = name if parent_fd is None else os.path.basename(name)
        if write_blocked(e):
            raise Error(ROOT_HINT)
        _refuse(shown, e)


def _open_dir(name, shown, parent_fd=None):
    try:
        kw = {} if parent_fd is None else {"dir_fd": parent_fd}
        return os.open(name, DIR_FLAGS, **kw)
    except OSError as e:
        if write_blocked(e):
            raise Error(ROOT_HINT)
        _refuse(shown, e)


def _gitignore(dir_fd):
    try:
        gfd = os.open(".gitignore", os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600, dir_fd=dir_fd)
        with os.fdopen(gfd, "w") as f:
            f.write("*\n")
        return
    except FileExistsError:
        pass
    except OSError as e:
        if e.errno in (errno.ELOOP, errno.EMLINK):
            raise Error("refusing: .vstack/.gitignore is a symlink or not a regular file")
        raise
    try:
        gfd = os.open(".gitignore", os.O_RDONLY | os.O_NOFOLLOW, dir_fd=dir_fd)
    except OSError as e:
        if e.errno in (errno.ELOOP, errno.EMLINK):
            raise Error("refusing: .vstack/.gitignore is a symlink or not a regular file")
        raise
    try:
        if not stat.S_ISREG(os.fstat(gfd).st_mode):
            raise Error("refusing: .vstack/.gitignore is a symlink or not a regular file")
        data = os.read(gfd, 65536)
    finally:
        os.close(gfd)
    lines = [ln.strip() for ln in data.decode("utf-8", "replace").splitlines()]
    if "*" not in lines or any(ln.startswith("!") for ln in lines):
        raise Error(".vstack/.gitignore must contain a * line and no ! lines")


def ensure(top=None, subdir=None):
    """Create <top>/.vstack (0700) and its `.gitignore` of `*\\n`. Return that
    path, or `<that>/<subdir>` when subdir is a single path segment."""
    if subdir is not None and (not subdir or subdir in (".", "..") or "/" in subdir
                               or "\\" in subdir or os.sep in subdir):
        raise Error("subdir must be a single path segment")
    top = os.path.realpath(top or root())
    vstack = os.path.join(top, ".vstack")
    try:
        st = os.lstat(vstack)
        if stat.S_ISLNK(st.st_mode) or not stat.S_ISDIR(st.st_mode):
            raise Error(f"refusing: {vstack} is a symlink or not a directory")
    except FileNotFoundError:
        _mkdir(vstack)
        try:
            os.chmod(vstack, 0o700)
        except OSError:
            pass
    fd = _open_dir(vstack, vstack)
    try:
        _gitignore(fd)
        path = vstack
        if subdir is not None:
            shown = os.path.join(vstack, subdir)
            _mkdir(subdir, fd)
            sfd = _open_dir(subdir, shown, fd)
            os.close(sfd)
            path = shown
        return path
    finally:
        os.close(fd)


def main(argv):
    if len(argv) > 2:
        print("state_root: usage: state_root.py [subdir]", file=sys.stderr)
        return 2
    try:
        try:
            top = root()
        except Error as e:
            if str(e) != "not a git repository":
                raise
            top = os.path.realpath(os.getcwd())
        print(ensure(top, argv[1] if len(argv) == 2 else None))
        return 0
    except Error as e:
        print(f"state_root: {e}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv))
