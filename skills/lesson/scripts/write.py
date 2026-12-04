"""Write a lesson HTML file with exclusive create.

Usage: python3 -I write.py --dir DIR --slug SLUG [--from FILE]
       python3 -I write.py --out PATH [--from FILE]

Reads the page from --from FILE, or stdin. --dir is the default folder
(${TMPDIR:-/tmp}/vstack-lessons-<uid> when omitted with --slug): created
mode 0700, refused if it is a symlink, not owned by this user, or not mode
0700. --out is a user-named file path. Files are created mode 0600 with
O_CREAT|O_EXCL|O_NOFOLLOW; a same-name clash appends -2, -3, ... and never
overwrites. Prints the absolute path on stdout.

Exit 0 ok. Exit 2 bad arguments or the directory/file was refused.
"""
import argparse
import datetime
import os
import stat
import sys

FLAGS = os.O_CREAT | os.O_EXCL | os.O_WRONLY | getattr(os, "O_NOFOLLOW", 0)
MAX_CLASH = 1000


def die(msg, code=2):
    print(f"write.py: {msg}", file=sys.stderr)
    sys.exit(code)


def default_dir():
    root = os.environ.get("TMPDIR") or "/tmp"
    return os.path.join(root, f"vstack-lessons-{os.getuid()}")


def prepare_dir(path):
    path = os.path.abspath(path)
    try:
        st = os.lstat(path)
    except FileNotFoundError:
        try:
            os.mkdir(path, 0o700)
        except FileExistsError:
            st = os.lstat(path)
        except OSError as e:
            die(f"{path}: {e}")
        else:
            try:
                os.chmod(path, 0o700)
            except OSError as e:
                die(f"{path}: {e}")
            st = os.lstat(path)
    if stat.S_ISLNK(st.st_mode):
        die(f"{path} is a symlink")
    if not stat.S_ISDIR(st.st_mode):
        die(f"{path} is not a directory")
    if st.st_uid != os.getuid():
        die(f"{path} is not owned by the current user")
    if stat.S_IMODE(st.st_mode) != 0o700:
        die(f"{path} is not mode 0700")
    return path


def open_exclusive(directory, stem, suffix):
    directory = os.path.abspath(directory)
    n = 1
    while n <= MAX_CLASH:
        name = f"{stem}{suffix}" if n == 1 else f"{stem}-{n}{suffix}"
        path = os.path.join(directory, name)
        try:
            fd = os.open(path, FLAGS, 0o600)
        except FileExistsError:
            n += 1
            continue
        except OSError as e:
            die(f"{path}: {e}")
        return fd, path
    die(f"too many name clashes for {stem}{suffix} in {directory}")


def write_fd(fd, path, data):
    try:
        os.write(fd, data)
        os.fsync(fd)
    finally:
        os.close(fd)
    os.chmod(path, 0o600)
    print(os.path.abspath(path))
    return path


def write_named(out, data):
    out = os.path.abspath(out)
    directory, name = os.path.split(out)
    if not directory:
        directory = os.getcwd()
    stem, suffix = os.path.splitext(name)
    if not stem:
        die(f"not a file path: {out}")
    fd, path = open_exclusive(directory, stem, suffix or ".html")
    return write_fd(fd, path, data)


def check_slug(slug):
    if not slug or "/" in slug or "\\" in slug or ".." in slug:
        die("slug must not contain / or ..")


def write_slug(directory, slug, data):
    check_slug(slug)
    directory = prepare_dir(directory)
    date = datetime.date.today().isoformat()
    fd, path = open_exclusive(directory, f"{date}-{slug}", ".html")
    return write_fd(fd, path, data)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--dir")
    ap.add_argument("--slug")
    ap.add_argument("--out")
    ap.add_argument("--from", dest="source")
    try:
        args = ap.parse_args(argv)
    except SystemExit as e:
        return 2 if e.code else 0
    if args.out and (args.dir or args.slug):
        die("--out cannot be combined with --dir or --slug")
    if not args.out and not args.slug:
        die("need --slug (with optional --dir) or --out")
    try:
        if args.source:
            with open(args.source, "rb") as fh:
                data = fh.read()
        else:
            data = sys.stdin.buffer.read()
    except OSError as e:
        die(str(e))
    if args.out:
        write_named(args.out, data)
    else:
        write_slug(args.dir or default_dir(), args.slug, data)
    return 0


if __name__ == "__main__":
    sys.exit(main())
