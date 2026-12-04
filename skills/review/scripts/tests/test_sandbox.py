"""Tests for lib/sandbox.py: stderr-based sandbox block detection and a
single approval retry (exactly one, no loops).

Run from the repo root: python3 -m unittest discover -s skills/review/scripts/tests
"""
import importlib.util
import os
import unittest

from helpers import SKILL, git, pr_repo

LIB = SKILL.parent.parent / "lib"
spec = importlib.util.spec_from_file_location("vstack_sandbox", LIB / "sandbox.py")
sb = importlib.util.module_from_spec(spec)
spec.loader.exec_module(sb)


class Result:
    def __init__(self, stderr, returncode=128):
        self.stderr = stderr
        self.returncode = returncode


class Classify(unittest.TestCase):
    def setUp(self):
        self.repo, self.base, self.head = pr_repo(self)
        self.git_dir = os.path.realpath(git(self.repo, "rev-parse", "--git-dir").decode().strip())
        raw = git(self.repo, "rev-parse", "--git-common-dir").decode().strip()
        self.common = os.path.realpath(raw if os.path.isabs(raw) else os.path.join(str(self.repo), raw))

    def test_git_readonly_linux(self):
        err = f"fatal: Unable to create '{self.git_dir}/index.lock': Read-only file system\n"
        self.assertEqual(sb.classify(err, self.git_dir, self.common), "git-readonly")

    def test_git_readonly_seatbelt(self):
        err = f"error: cannot open '{self.git_dir}/FETCH_HEAD': Operation not permitted\n"
        self.assertEqual(sb.classify(err, self.git_dir, self.common), "git-readonly")

    def test_git_readonly_needs_the_git_path(self):
        self.assertIsNone(sb.classify("Read-only file system\n", self.git_dir, self.common))
        self.assertIsNone(sb.classify(
            "fatal: Unable to create '/other/repo/.git/index.lock': Read-only file system\n",
            self.git_dir, self.common))

    def test_network_blocked(self):
        for err in ("error connecting to api.github.com\n",
                    "curl: (6) Could not resolve host: api.github.com\n",
                    "Network is unreachable\n",
                    "Failed to connect to github.com port 443\n"):
            with self.subTest(err=err.strip()):
                self.assertEqual(sb.classify(err, self.git_dir, self.common), "network-blocked")

    def test_permission_denied_and_403_are_not_sandbox(self):
        for err in ("Permission denied (publickey).\n",
                    "ERROR: Permission denied to user\n",
                    "gh: HTTP 403: Resource not accessible by integration\n",
                    "remote: error: GH006: Protected branch update failed\n"):
            with self.subTest(err=err.strip()):
                self.assertIsNone(sb.classify(err, self.git_dir, self.common))

    def test_network_wins_over_readonly_wording(self):
        err = (f"Could not resolve host: api.github.com\n"
               f"fatal: Unable to create '{self.git_dir}/index.lock': Read-only file system\n")
        self.assertEqual(sb.classify(err, self.git_dir, self.common), "network-blocked")


class Retry(unittest.TestCase):
    def setUp(self):
        self.repo, _, _ = pr_repo(self)
        self.git_dir = os.path.realpath(git(self.repo, "rev-parse", "--git-dir").decode().strip())
        self.blocked = Result(f"fatal: Unable to create '{self.git_dir}/index.lock': Read-only file system\n")
        self.ok = Result("", 0)

    def run_with(self, results, escalate=None):
        calls = {"run": 0, "escalate": []}

        def run():
            i = calls["run"]
            calls["run"] += 1
            return results[i] if i < len(results) else results[-1]

        def wrap(klass):
            calls["escalate"].append(klass)
            if escalate is None:
                return False
            return escalate(klass)

        result, klass = sb.run_with_one_escalation(
            run, None if escalate is None else wrap, self.git_dir, self.git_dir)
        return result, klass, calls

    def test_success_does_not_escalate(self):
        result, klass, calls = self.run_with([self.ok], escalate=lambda k: True)
        self.assertIs(result, self.ok)
        self.assertIsNone(klass)
        self.assertEqual(calls, {"run": 1, "escalate": []})

    def test_one_retry_then_success(self):
        result, klass, calls = self.run_with([self.blocked, self.ok], escalate=lambda k: True)
        self.assertIs(result, self.ok)
        self.assertIsNone(klass)
        self.assertEqual(calls["run"], 2)
        self.assertEqual(calls["escalate"], ["git-readonly"])

    def test_declined_escalation_does_not_retry(self):
        result, klass, calls = self.run_with([self.blocked, self.ok], escalate=lambda k: False)
        self.assertIs(result, self.blocked)
        self.assertEqual(klass, "git-readonly")
        self.assertEqual(calls["run"], 1)
        self.assertEqual(calls["escalate"], ["git-readonly"])

    def test_no_escalation_hook_does_not_retry(self):
        result, klass, calls = self.run_with([self.blocked, self.ok], escalate=None)
        self.assertIs(result, self.blocked)
        self.assertEqual(klass, "git-readonly")
        self.assertEqual(calls["run"], 1)
        self.assertEqual(calls["escalate"], [])

    def test_exactly_one_retry_never_loops(self):
        results = [self.blocked, self.blocked, self.ok]
        result, klass, calls = self.run_with(results, escalate=lambda k: True)
        self.assertIs(result, self.blocked)
        self.assertEqual(klass, "git-readonly")
        self.assertEqual(calls["run"], 2)
        self.assertEqual(calls["escalate"], ["git-readonly"])

    def test_network_blocked_one_retry(self):
        blocked = Result("gh: error connecting to api.github.com\n", 1)
        ok = Result("", 0)
        calls = {"run": 0, "escalate": []}

        def run():
            i = calls["run"]
            calls["run"] += 1
            return blocked if i == 0 else ok

        def escalate(klass):
            calls["escalate"].append(klass)
            return True

        result, klass = sb.run_with_one_escalation(run, escalate)
        self.assertIs(result, ok)
        self.assertIsNone(klass)
        self.assertEqual(calls, {"run": 2, "escalate": ["network-blocked"]})

    def test_stop_message_filters_by_class(self):
        git_msg = sb.stop_message("babysit", "git commit", self.blocked.stderr, "git-readonly")
        self.assertIn("babysit stopped:", git_msg)
        self.assertIn("writable_roots", git_msg)
        self.assertNotIn("network_access", git_msg)
        net = sb.stop_message("review", "gh pr view", "Could not resolve host: api.github.com", "network-blocked")
        self.assertIn("network_access", net)
        self.assertNotIn("writable_roots", net)
        self.assertNotIn("danger-full-access", net)
