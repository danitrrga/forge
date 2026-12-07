#!/usr/bin/env python3
"""forge/testgroup.py run_group's exit code, what CI's `forge test fwx` job trusts: a group with a failing test file exits 1, a group
with no test file exits 1, a group whose one file passes exits 0 (the control).

Plain script: prints its FAILs and exits 1 on any. Needs git and python.
Seen red with `if failed or total == 0 or unknown ...` made `if total == 0 or unknown ...`:
  FAIL a group with one failing test file exits 1: got 0, want 1
"""
import contextlib
import io
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import sandbox  # noqa: E402
from forge import testgroup  # noqa: E402

failures = []


def want(label, got, expected):
    if got != expected:
        failures.append("FAIL %s: got %r, want %r" % (label, got, expected))


def group(name, files):
    """A git repository whose tests/ holds `files` ({name: source}); run_group over it, quietly. Returns its exit code."""
    root = os.path.join(sandbox.mkdtemp("tg-exit-"), name)
    os.makedirs(os.path.join(root, "tests"))
    subprocess.run(["git", "init", "-q", root], check=True, env=testgroup.clean_env())
    for f, src in files.items():
        with open(os.path.join(root, "tests", f), "w", encoding="utf-8") as fh:
            fh.write(src)
    with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
        return testgroup.run_group(root, [], ["1"], "toy", None, testgroup.clean_env())


def main():
    want("a group whose one file passes exits 0 (control)", group("green", {"test_ok.py": "import sys\nsys.exit(0)\n"}), 0)
    want("a group with one failing test file exits 1", group("red", {"test_bad.py": "import sys\nprint('FAIL x')\nsys.exit(1)\n"}), 1)
    want("a group with no test file exits 1", group("empty", {}), 1)
    sandbox.cleanup()
    for f in failures:
        print(f)
    print("%d failure(s)" % len(failures))
    sys.exit(1 if failures else 0)


if __name__ == "__main__":
    main()
