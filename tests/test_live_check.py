#!/usr/bin/env python3
"""scripts/dev/live_check.py decides two things without a live run: whether the failing-check control counts as
failed (`failed`, or `needs-owner` the gate refusing, with a result line) and how a dead pre-existing process is named.

Seen failing first:
  - control_failure(1, "needs-owner", ...): AttributeError: module 'live_check' has no attribute 'control_failure'
    (today the control only accepts `failed`, so the gate's `needs-owner` printed "expected status 'failed'").
"""
import os
import sys

HERE = os.path.dirname(os.path.realpath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(HERE), "scripts", "dev"))
import live_check  # noqa: E402

failures = []


def check(name, got, want):
    if got != want:
        failures.append("%s: got %r, want %r" % (name, got, want))


check("failed ends the control well", live_check.control_failure(1, "failed", "x"), None)
check("needs-owner ends the control well", live_check.control_failure(1, "needs-owner", "x"), None)
# a wave that crashes at launch (exit 127, a traceback) prints no result line: that is no proof the check gating is armed
# Seen failing first: no result line, exit 1: got None, want True (the control passed)
check("no result line is void", bool(live_check.control_failure(1, None, "x")), True)
check("any other status is void", bool(live_check.control_failure(1, "blocked", "x")), True)
# negative controls: the check can fail
check("done is void", bool(live_check.control_failure(0, "done", "x")), True)
check("done with a non-zero exit is void", bool(live_check.control_failure(1, "done", "x")), True)
check("exit 0 is void", bool(live_check.control_failure(0, "failed", "x")), True)

dead = live_check.describe_dead([11, 12], {11: "claude --resume a", 12: None})
check("dead pid carries its command line", dead, ["11: claude --resume a", "12: (command line unknown)"])

for f in failures:
    print("FAIL:", f)
sys.exit(1 if failures else 0)
