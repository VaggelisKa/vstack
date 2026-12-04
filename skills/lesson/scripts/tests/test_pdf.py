"""Tests for pdf.py. Run from the repo root:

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

SCRIPT = pathlib.Path(__file__).resolve().parent.parent / "pdf.py"
spec = importlib.util.spec_from_file_location("lesson_pdf", SCRIPT)
pdf = importlib.util.module_from_spec(spec)
spec.loader.exec_module(pdf)

STUB_OK = """#!/bin/sh
for a in "$@"; do
  case "$a" in
    --print-to-pdf=*) echo '%PDF-1.4' > "${a#--print-to-pdf=}" ;;
  esac
done
exit 0
"""
STUB_FAIL = "#!/bin/sh\nexit 1\n"
STUB_NO_WRITE = "#!/bin/sh\nexit 0\n"


def run_cli(html, env, extra=()):
    return subprocess.run(
        [sys.executable, "-I", str(SCRIPT), html, *extra],
        capture_output=True, text=True, env=env,
    )


class PdfFallback(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="lesson-pdf-")
        self.addCleanup(lambda: shutil.rmtree(self.tmp, True))
        self.html = os.path.join(self.tmp, "lesson.html")
        with open(self.html, "w") as f:
            f.write("<html><body>hi</body></html>\n")
        self.bin = os.path.join(self.tmp, "bin")
        os.mkdir(self.bin)

    def env_with(self, name, script):
        path = os.path.join(self.bin, name)
        with open(path, "w") as f:
            f.write(script)
        os.chmod(path, os.stat(path).st_mode | stat.S_IEXEC)
        env = {k: v for k, v in os.environ.items() if k != "PATH"}
        env["PATH"] = self.bin
        return env

    def test_absent_chrome_falls_back(self):
        env = {k: v for k, v in os.environ.items() if k != "PATH"}
        env["PATH"] = self.bin
        # An installed /Applications Chrome would be found on macOS; hide those paths too.
        code = ("import importlib.util,sys;"
                f"s=importlib.util.spec_from_file_location('p',{str(SCRIPT)!r});"
                "m=importlib.util.module_from_spec(s);s.loader.exec_module(m);"
                "m.MAC_APPS=();sys.exit(m.main(sys.argv[1:]))")
        r = subprocess.run([sys.executable, "-I", "-c", code, self.html],
                           capture_output=True, text=True, env=env)
        self.assertEqual(r.returncode, 1)
        self.assertIn("Save as PDF", r.stdout)
        self.assertFalse(os.path.exists(pdf.pdf_path(self.html)))

    def test_chrome_fail_to_launch_falls_back(self):
        r = run_cli(self.html, self.env_with("google-chrome", STUB_FAIL))
        self.assertEqual(r.returncode, 1)
        self.assertIn("Save as PDF", r.stdout)
        self.assertFalse(os.path.exists(pdf.pdf_path(self.html)))

    def test_missing_pdf_after_run_falls_back(self):
        r = run_cli(self.html, self.env_with("google-chrome", STUB_NO_WRITE))
        self.assertEqual(r.returncode, 1)
        self.assertIn("Save as PDF", r.stdout)
        self.assertFalse(os.path.exists(pdf.pdf_path(self.html)))

    def test_writes_pdf_when_chrome_succeeds(self):
        r = run_cli(self.html, self.env_with("google-chrome", STUB_OK))
        self.assertEqual(r.returncode, 0, r.stderr)
        out = r.stdout.strip()
        self.assertTrue(out.endswith(".pdf"))
        self.assertTrue(os.path.isfile(out))
        self.assertGreater(os.path.getsize(out), 0)

    def test_deletes_existing_pdf_before_chrome(self):
        out = pdf.pdf_path(self.html)
        with open(out, "w") as f:
            f.write("OLD")
        r = run_cli(self.html, self.env_with("google-chrome", STUB_OK))
        self.assertEqual(r.returncode, 0, r.stderr)
        with open(out) as f:
            self.assertNotEqual(f.read(), "OLD")
        self.assertGreater(os.path.getsize(out), 0)

    def test_deletes_existing_pdf_when_chrome_fails(self):
        out = pdf.pdf_path(self.html)
        with open(out, "w") as f:
            f.write("OLD")
        r = run_cli(self.html, self.env_with("google-chrome", STUB_FAIL))
        self.assertEqual(r.returncode, 1)
        self.assertFalse(os.path.exists(out))

    def test_removes_empty_pdf_on_fallback(self):
        stub = """#!/bin/sh
for a in "$@"; do
  case "$a" in
    --print-to-pdf=*) : > "${a#--print-to-pdf=}" ;;
  esac
done
exit 0
"""
        r = run_cli(self.html, self.env_with("google-chrome", stub))
        self.assertEqual(r.returncode, 1)
        self.assertIn("Save as PDF", r.stdout)
        self.assertFalse(os.path.exists(pdf.pdf_path(self.html)))

    def test_no_sandbox_not_passed_by_default(self):
        stub = """#!/bin/sh
for a in "$@"; do
  case "$a" in
    --no-sandbox) echo SANDBOX >&2; exit 1 ;;
    --print-to-pdf=*) echo '%PDF-1.4' > "${a#--print-to-pdf=}" ;;
  esac
done
exit 0
"""
        r = run_cli(self.html, self.env_with("google-chrome", stub))
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertNotIn("SANDBOX", r.stderr)


if __name__ == "__main__":
    unittest.main()
