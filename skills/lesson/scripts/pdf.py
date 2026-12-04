"""Best-effort HTML-to-PDF via a local Chrome. Never installs anything.

Usage: python3 -I pdf.py [--no-sandbox] HTML

Looks for google-chrome, chromium, chromium-browser, msedge on PATH, then
the macOS app paths. Runs --headless --no-pdf-header-footer
--print-to-pdf=<same name>.pdf file://<html>. --no-sandbox only when passed
(the skill passes it only if the user asked).

Exit 0 if the PDF exists and is non-empty. Exit 1 (and print the browser
print instruction) if no Chrome is found, Chrome fails to launch, or the
PDF is missing or empty afterwards. Exit 2 on bad arguments.
"""
import argparse
import os
import shutil
import subprocess
import sys
import urllib.parse

BROWSERS = ("google-chrome", "chromium", "chromium-browser", "msedge")
MAC_APPS = (
    "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
    "/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge",
    "/Applications/Chromium.app/Contents/MacOS/Chromium",
)
FALLBACK = "open it, Print → Save as PDF"


def die(msg, code=2):
    print(f"pdf.py: {msg}", file=sys.stderr)
    sys.exit(code)


def remove_pdf(path):
    try:
        os.remove(path)
    except FileNotFoundError:
        pass
    except OSError:
        pass


def remove_empty_pdf(path):
    try:
        if os.path.isfile(path) and os.path.getsize(path) == 0:
            os.remove(path)
    except OSError:
        pass


def fallback(out=None):
    if out:
        remove_empty_pdf(out)
    print(FALLBACK)
    return 1


def find_chrome():
    for name in BROWSERS:
        path = shutil.which(name)
        if path:
            return path
    for path in MAC_APPS:
        if os.path.isfile(path) and os.access(path, os.X_OK):
            return path
    return None


def pdf_path(html):
    root, ext = os.path.splitext(html)
    return root + ".pdf"


def file_url(path):
    return "file://" + urllib.parse.quote(os.path.abspath(path))


def print_pdf(html, chrome, no_sandbox=False):
    out = pdf_path(html)
    remove_pdf(out)
    cmd = [chrome, "--headless", "--no-pdf-header-footer", f"--print-to-pdf={out}"]
    if no_sandbox:
        cmd.append("--no-sandbox")
    cmd.append(file_url(html))
    try:
        r = subprocess.run(cmd, capture_output=True, timeout=60)
    except (OSError, subprocess.TimeoutExpired):
        return fallback(out)
    if r.returncode != 0:
        return fallback(out)
    try:
        if os.path.isfile(out) and os.path.getsize(out) > 0:
            print(os.path.abspath(out))
            return 0
    except OSError:
        pass
    return fallback(out)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("html")
    ap.add_argument("--no-sandbox", action="store_true")
    try:
        args = ap.parse_args(argv)
    except SystemExit as e:
        return 2 if e.code else 0
    html = os.path.abspath(args.html)
    if not os.path.isfile(html):
        die(f"not a file: {html}")
    chrome = find_chrome()
    if not chrome:
        return fallback()
    return print_pdf(html, chrome, args.no_sandbox)


if __name__ == "__main__":
    sys.exit(main())
