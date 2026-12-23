import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[1] / "check.py"


class Evidence(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.plan = {
            "base": {"criterion": "Public API unchanged", "inputs": {"base": "b1", "head": "h1"}},
            "edit": {"criterion": "All edits under 10 ms", "inputs": {"runner": "A"}, "needs": ["base"]},
            "flow": {"criterion": "Workflow under 180 ms", "inputs": {"suite": "v1"}, "needs": ["edit"]},
            "theme": {"criterion": "No flash", "inputs": {"css": "v2"}, "blocking": False},
        }

    def check(self, evidence=None, code=0, raw=None):
        plan = self.root / "plan.json"
        plan.write_text(raw if raw is not None else json.dumps(self.plan))
        args = [sys.executable, "-I", str(SCRIPT), str(plan)]
        if evidence is not None:
            path = self.root / "results.json"
            path.write_text(json.dumps(evidence))
            args.append(str(path))
        result = subprocess.run(args, cwd=self.root, capture_output=True, text=True)
        self.assertEqual(result.returncode, code, result.stdout + result.stderr)
        if code == 2:
            self.assertNotIn("Traceback", result.stderr)
            return
        return json.loads(result.stdout)

    def passing(self):
        report = self.check(code=1)
        self.assertCountEqual(report["outstanding"], ["base", "edit", "flow"])
        return {key: {"fingerprint": item["fingerprint"], "status": "pass", "source": "run.log"}
                for key, item in report["checks"].items()}

    def test_exact_results_and_optional_work(self):
        results = self.passing()
        results["theme"]["status"] = "fail"
        results["old"] = results["flow"]
        report = self.check(results)
        self.assertEqual(report["outstanding"], [])
        self.assertEqual(report["retired"], ["old"])
        self.plan["theme"]["blocking"] = True
        self.assertEqual(self.check(results, 1)["checks"]["theme"]["status"], "fail")

    def test_changed_goal_and_rebase_only_invalidate_affected_checks(self):
        results = self.passing()
        self.plan["edit"]["criterion"] = "All edits under 7 ms"
        report = self.check(results, 1)
        self.assertCountEqual(report["outstanding"], ["edit", "flow"])
        self.assertEqual(report["checks"]["flow"]["status"], "stale")
        results = self.passing()
        self.plan["base"]["inputs"]["base"] = "b2"
        report = self.check(results, 1)
        self.assertEqual(report["checks"]["theme"]["status"], "pass")
        for key in ("base", "edit", "flow"):
            self.assertEqual(report["checks"][key]["status"], "stale")

    def test_missing_open_or_failed_prerequisite_even_when_itself_optional(self):
        results = self.passing()
        self.plan["base"]["blocking"] = False
        for status in ("open", "fail", "missing"):
            if status == "missing":
                del results["base"]
            else:
                results["base"]["status"] = status
            checks = self.check(results, 1)["checks"]
            self.assertEqual(checks["base"]["status"], status)
            self.assertEqual(checks["edit"]["blocked_by"], ["base"])
            self.assertEqual(checks["flow"]["status"], "blocked")

    def test_rejects_bad_data(self):
        for field, value in (("source", " "), ("fingerprint", None), ("status", "done")):
            result = self.passing()
            result["base"][field] = value
            self.check(result, 2)
        for bad in ("{}", "[]", "{", '{"same": {}, "same": {}}'):
            self.check(code=2, raw=bad)
        for change in ({"needs": ["flow"]}, {"needs": ["missing"]}, {"inputs": {}},
                       {"blocking": "false"}, {"criteria": "typo"}):
            with self.subTest(change=change):
                self.plan["base"] = {"criterion": "API unchanged", "inputs": {"head": "1"}, **change}
                self.check(code=2)
