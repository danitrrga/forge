#!/usr/bin/env python3
"""tests/test_new.py on an account that cannot make a link (Windows without Developer Mode): its `os.symlink` raises.

The link case cannot run there, so it says `NOT RUN, NOT ARMED` once and its control, which needs the case to fail on a broken
copy, is not armed either: no FAIL, exit 0. This runs test_new.py in a child whose `os.symlink` raises OSError.
Seen failing before the change (the case went NOT_RUN, then its control ran the same case again):
  FAIL control link: the case fails on a broken copy -- it passed
  and the `NOT RUN, NOT ARMED: a link as the project's folder` line printed twice, exit 1.
Negative control: the check on a line count reads the child's stdout, so the same wrapper over the old two-line output
(`two_lines` below) fails it."""
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.realpath(__file__))
failures = []

CHILD = ("import os, runpy, sys\n"
         "def no_link(*a, **k):\n"
         "    raise OSError('no right to make a link')\n"
         "os.symlink = no_link\n"
         "path = sys.argv[1]\n"
         "sys.argv = [path]\n"
         "runpy.run_path(path, run_name='__main__')\n")


def judge(code, out):
    """The failures of a run of test_new.py without links: the exit, a FAIL line, the NOT RUN line not exactly once."""
    bad = []
    not_run = [l for l in out.splitlines() if l.startswith("NOT RUN, NOT ARMED") and "link" in l]
    if code != 0:
        bad.append("exit %d" % code)
    bad += [l for l in out.splitlines() if l.startswith("FAIL")]
    if len(not_run) != 1:
        bad.append("the NOT RUN line for the link case printed %d times" % len(not_run))
    return bad


# the judge can fail: the output the old code gave (exit 1, a FAIL line, the NOT RUN line twice)
two_lines = ("NOT RUN, NOT ARMED: a link as the project's folder (x)\nNOT RUN, NOT ARMED: a link as the project's folder (x)\n"
             "FAIL control link: the case fails on a broken copy -- it passed\n")
if len(judge(1, two_lines)) != 3:
    failures.append("control: the judge did not fail the old output -- %s" % judge(1, two_lines))

r = subprocess.run([sys.executable, "-c", CHILD, os.path.join(HERE, "test_new.py")], capture_output=True, text=True, cwd=HERE)
bad = judge(r.returncode, r.stdout + r.stderr)
if bad:
    failures.append("test_new.py without links: %s" % bad)
    failures.append("its tail: %s" % (r.stdout + r.stderr)[-600:])

for f in failures:
    print("FAIL", f)
print("test_new_nolink: %d failure(s)" % len(failures))
sys.exit(1 if failures else 0)
