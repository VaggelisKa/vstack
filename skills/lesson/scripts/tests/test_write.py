"""Tests for write.py. Run from the repo root:

    python3 -m unittest discover -s skills/lesson/scripts/tests
"""
import importlib.util
import os
import pathlib
import shutil
import stat
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

SCRIPT = pathlib.Path(__file__).resolve().parent.parent / "write.py"
spec = importlib.util.spec_from_file_location("lesson_write", SCRIPT)
write = importlib.util.module_from_spec(spec)
spec.loader.exec_module(write)


def run_cli(*args, stdin=b"<p>hi</p>", env=None):
    e = {**os.environ, **(env or {})}
    return subprocess.run(
        [sys.executable, "-I", str(SCRIPT), *args],
        input=stdin, capture_output=True, env=e,
    )


class DirGuards(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="lesson-write-")
        self.addCleanup(lambda: shutil.rmtree(self.tmp, True))

    def test_creates_mode_0700_owned_by_us(self):
        d = os.path.join(self.tmp, f"vstack-lessons-{os.getuid()}")
        path = write.write_slug(d, "retry", b"<html></html>")
        st = os.lstat(d)
        self.assertTrue(stat.S_ISDIR(st.st_mode))
        self.assertFalse(stat.S_ISLNK(st.st_mode))
        self.assertEqual(stat.S_IMODE(st.st_mode), 0o700)
        self.assertEqual(st.st_uid, os.getuid())
        fst = os.lstat(path)
        self.assertEqual(stat.S_IMODE(fst.st_mode), 0o600)
        self.assertFalse(stat.S_ISLNK(fst.st_mode))

    def test_symlinked_dir_refused(self):
        real = os.path.join(self.tmp, "real")
        os.mkdir(real, 0o700)
        link = os.path.join(self.tmp, "link")
        os.symlink(real, link)
        with self.assertRaises(SystemExit) as e:
            write.prepare_dir(link)
        self.assertEqual(e.exception.code, 2)

    def test_wrong_mode_refused(self):
        d = os.path.join(self.tmp, "open")
        os.mkdir(d, 0o755)
        with self.assertRaises(SystemExit) as e:
            write.prepare_dir(d)
        self.assertEqual(e.exception.code, 2)

    def test_wrong_owner_refused(self):
        d = os.path.join(self.tmp, "owned")
        os.mkdir(d, 0o700)
        other = os.stat_result((0o040700, 1, 1, 1, os.getuid() + 1, os.getgid(), 0, 0, 0, 0))
        with mock.patch("os.lstat", return_value=other):
            with self.assertRaises(SystemExit) as e:
                write.prepare_dir(d)
        self.assertEqual(e.exception.code, 2)


class ClashAndNoOverwrite(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="lesson-write-")
        self.addCleanup(lambda: shutil.rmtree(self.tmp, True))
        os.chmod(self.tmp, 0o700)

    def test_clash_suffixing_and_no_overwrite(self):
        first = write.write_slug(self.tmp, "retry", b"ONE")
        second = write.write_slug(self.tmp, "retry", b"TWO")
        self.assertTrue(first.endswith(".html"))
        self.assertNotEqual(first, second)
        self.assertTrue(second.endswith("-2.html"))
        with open(first, "rb") as f:
            self.assertEqual(f.read(), b"ONE")
        with open(second, "rb") as f:
            self.assertEqual(f.read(), b"TWO")

    def test_named_path_clash_suffixing_and_no_overwrite(self):
        target = os.path.join(self.tmp, "lesson.html")
        first = write.write_named(target, b"ONE")
        second = write.write_named(target, b"TWO")
        self.assertEqual(first, target)
        self.assertEqual(os.path.basename(second), "lesson-2.html")
        with open(first, "rb") as f:
            self.assertEqual(f.read(), b"ONE")
        with open(second, "rb") as f:
            self.assertEqual(f.read(), b"TWO")
        self.assertEqual(stat.S_IMODE(os.lstat(first).st_mode), 0o600)
        self.assertEqual(stat.S_IMODE(os.lstat(second).st_mode), 0o600)

    def test_named_path_in_0755_parent(self):
        parent = os.path.join(self.tmp, "out")
        os.mkdir(parent, 0o755)
        path = write.write_named(os.path.join(parent, "lesson.html"), b"X")
        self.assertTrue(os.path.isfile(path))
        self.assertEqual(stat.S_IMODE(os.lstat(path).st_mode), 0o600)

    def test_cli_default_dir_uses_tmpdir_and_uid(self):
        r = run_cli("--slug", "retry", stdin=b"<p>x</p>", env={**os.environ, "TMPDIR": self.tmp})
        self.assertEqual(r.returncode, 0, r.stderr)
        out = r.stdout.decode().strip()
        self.assertIn(f"vstack-lessons-{os.getuid()}", out)
        self.assertTrue(out.endswith(".html"))
        self.assertTrue(os.path.isfile(out))


class SlugRejects(unittest.TestCase):
    def test_slash_and_dotdot_refused(self):
        for slug in ("a/b", "a\\b", "..", "../x", "x/..", "foo..bar"):
            with self.subTest(slug=slug):
                with self.assertRaises(SystemExit) as e:
                    write.check_slug(slug)
                self.assertEqual(e.exception.code, 2)

    def test_plain_slug_ok(self):
        write.check_slug("retrying-5xx")


class CliErrors(unittest.TestCase):
    def test_missing_args(self):
        r = run_cli()
        self.assertEqual(r.returncode, 2)

    def test_out_and_slug_conflict(self):
        r = run_cli("--out", "x.html", "--slug", "retry")
        self.assertEqual(r.returncode, 2)

    def test_slash_slug_cli_exits_2(self):
        r = run_cli("--slug", "a/b", stdin=b"<p>x</p>")
        self.assertEqual(r.returncode, 2)


if __name__ == "__main__":
    unittest.main()
