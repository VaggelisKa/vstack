"""Tests for lib/state_root.py: the worktree's .vstack/ folder.

Run from the repo root: python3 -m unittest discover -s skills/review/scripts/tests
"""
import os
import pathlib
import stat
import subprocess
import sys
import unittest

from helpers import GIT_ENV, SKILL, commit_all, git, git_dir_readonly, new_repo, snapshot_tree, tmpdir, vstack_dir

LIB = SKILL.parent.parent / "lib"


def cli(*args, cwd, env=None):
    return subprocess.run([sys.executable, "-I", str(LIB / "state_root.py"), *map(str, args)],
                          capture_output=True, text=True, cwd=cwd, env=env or GIT_ENV)


class StateRoot(unittest.TestCase):
    def setUp(self):
        self.repo = new_repo(self)
        (self.repo / "src").mkdir()
        (self.repo / "src/app.py").write_text("x = 1\n")
        commit_all(self.repo, "base")
        self.top = os.path.realpath(self.repo)

    def ok(self, *args, cwd=None):
        r = cli(*args, cwd=cwd or self.repo)
        self.assertEqual(r.returncode, 0, r.stderr)
        return r.stdout.strip()

    def test_from_a_subdirectory_and_a_worktree(self):
        path = self.ok(cwd=self.repo / "src")
        self.assertEqual(path, os.path.join(self.top, ".vstack"))
        wt = tmpdir(self) / "wt"
        git(self.repo, "worktree", "add", "-q", "--detach", str(wt), "HEAD")
        wt_path = self.ok(cwd=wt)
        self.assertEqual(wt_path, os.path.join(os.path.realpath(wt), ".vstack"))
        self.assertNotEqual(wt_path, path)
        self.assertTrue(os.path.isdir(wt_path))
        self.assertFalse(os.path.samefile(path, wt_path))

    def test_mode_gitignore_and_ignored(self):
        path = self.ok()
        self.assertEqual(stat.S_IMODE(os.lstat(path).st_mode), 0o700)
        gi = os.path.join(path, ".gitignore")
        with open(gi) as f:
            self.assertEqual(f.read(), "*\n")
        self.assertEqual(stat.S_IMODE(os.lstat(gi).st_mode), 0o600)
        marker = os.path.join(path, "x")
        with open(marker, "w") as f:
            f.write("x\n")
        self.assertEqual(git(self.repo, "status", "--porcelain"), b"")
        r = git(self.repo, "check-ignore", ".vstack/x", check=False)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(self.ok(), path)

    def test_subdir_created(self):
        path = self.ok("reports")
        self.assertEqual(path, os.path.join(self.top, ".vstack", "reports"))
        self.assertEqual(stat.S_IMODE(os.lstat(path).st_mode), 0o700)

    def test_existing_without_gitignore_gets_one(self):
        vstack = vstack_dir(self.repo)
        os.mkdir(vstack, 0o700)
        path = self.ok()
        self.assertEqual(path, vstack)
        with open(os.path.join(vstack, ".gitignore")) as f:
            self.assertEqual(f.read(), "*\n")

    def test_existing_gitignore_must_contain_star(self):
        vstack = vstack_dir(self.repo)
        os.mkdir(vstack, 0o700)
        with open(os.path.join(vstack, ".gitignore"), "w") as f:
            f.write("foo\n")
        r = cli(cwd=self.repo)
        self.assertEqual(r.returncode, 2, r.stderr)
        self.assertIn(".gitignore", r.stderr)

    def test_existing_gitignore_rejects_negation(self):
        vstack = vstack_dir(self.repo)
        os.mkdir(vstack, 0o700)
        with open(os.path.join(vstack, ".gitignore"), "w") as f:
            f.write("*\n!keep\n")
        r = cli(cwd=self.repo)
        self.assertEqual(r.returncode, 2, r.stderr)
        self.assertIn("no ! lines", r.stderr)

    def test_existing_gitignore_star_must_be_its_own_line(self):
        vstack = vstack_dir(self.repo)
        os.mkdir(vstack, 0o700)
        with open(os.path.join(vstack, ".gitignore"), "w") as f:
            f.write("*.pyc\n")
        r = cli(cwd=self.repo)
        self.assertEqual(r.returncode, 2, r.stderr)
        self.assertIn("* line", r.stderr)

    def test_refuses_symlinked_gitignore(self):
        vstack = vstack_dir(self.repo)
        os.mkdir(vstack, 0o700)
        os.symlink(tmpdir(self) / "gi", os.path.join(vstack, ".gitignore"))
        r = cli(cwd=self.repo)
        self.assertEqual(r.returncode, 2, r.stderr)
        self.assertIn("refusing", r.stderr)

    def test_cannot_create_on_unwritable_worktree(self):
        if os.geteuid() == 0:
            self.skipTest("running as root")
        os.chmod(self.repo, 0o555)
        self.addCleanup(os.chmod, self.repo, stat.S_IRWXU)
        r = cli(cwd=self.repo)
        self.assertEqual(r.returncode, 2, r.stderr)
        self.assertIn("start the agent at the repo or worktree root", r.stderr)

    def test_git_dir_read_only(self):
        gitdir, before = git_dir_readonly(self, self.repo)
        path = self.ok()
        self.assertEqual(path, os.path.join(self.top, ".vstack"))
        self.assertEqual(snapshot_tree(gitdir), before)
        listing = [n for n, *_ in snapshot_tree(gitdir)]
        self.assertIn("HEAD", listing)

    def test_refuses_symlinked_vstack(self):
        elsewhere = tmpdir(self)
        os.symlink(elsewhere, vstack_dir(self.repo))
        r = cli(cwd=self.repo)
        self.assertEqual(r.returncode, 2, r.stderr)
        self.assertIn("refusing", r.stderr)
        self.assertEqual(os.listdir(elsewhere), [])

    def test_refuses_file_at_vstack(self):
        with open(vstack_dir(self.repo), "w") as f:
            f.write("x")
        r = cli(cwd=self.repo)
        self.assertEqual(r.returncode, 2, r.stderr)
        self.assertIn("refusing", r.stderr)

    def test_outside_a_repo_uses_cwd(self):
        cwd = tmpdir(self) / "plain"
        cwd.mkdir()
        env = {**GIT_ENV, "GIT_CEILING_DIRECTORIES": str(cwd.parent)}
        r = cli(cwd=cwd, env=env)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(r.stdout.strip(), os.path.join(os.path.realpath(cwd), ".vstack"))

    def test_bare_repo_is_no_work_tree(self):
        bare = tmpdir(self) / "bare.git"
        git(self.repo, "clone", "-q", "--bare", str(self.repo), str(bare))
        r = cli(cwd=bare)
        self.assertEqual(r.returncode, 2, r.stderr)
        self.assertIn("no work tree", r.stderr)
