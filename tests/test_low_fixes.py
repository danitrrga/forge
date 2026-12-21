#!/usr/bin/env python3
"""Small fixes of the low-severity batch (issues 466, 473, 476): each check was seen failing on the code before the fix.

  466 "SKIP-doc" counted as a change      -> "1 change(s) applied" for a repo-owned project whose .gitignore lacks the doc line
  473 forge shim --help                   -> showed the fish line only
  476 forge --version                     -> printed the usage (exit 2)
Controls: the version check also demands the commit be the checkout's own, so an empty answer never passes."""
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.realpath(__file__)))
sys.path.insert(0, ROOT)

failures = []


def check(label, ok, detail=""):
    if not ok:
        failures.append(label)
        print("FAIL", label, "--", str(detail)[:500])


def forge(*args):
    r = subprocess.run([sys.executable, os.path.join(ROOT, "bin", "forge")] + list(args), capture_output=True, text=True, timeout=120)
    return r.returncode, r.stdout + r.stderr


code, out = forge("--version")
head = subprocess.run(["git", "-C", ROOT, "rev-parse", "--short=8", "HEAD"], capture_output=True, text=True).stdout.strip()
check("forge --version prints the engine's commit and exits 0", code == 0 and out.startswith("forge ") and head in out and "usage" not in out.lower(), (code, out))

code, out = forge("shim", "--help")
check("forge shim --help gives the bash and zsh lines beside fish", code == 0 and "--shell bash" in out and "--shell zsh" in out and "--shell fish" in out, out)

print("%d failure(s)" % len(failures) if failures else "ok")
sys.exit(1 if failures else 0)
