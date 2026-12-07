#!/usr/bin/env python3
"""S3 of the memory design doc: a session start in the memory project that finds the local Hindsight
(127.0.0.1:9077) not answering waits a bounded time for it, then says so in its systemMessage, so a
session is never silently memory-less. Every other project's session start never looks at it.
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from forge import cli  # noqa: E402

failures = []


def check(label, ok, got):
    if not ok:
        failures.append("%s: %s" % (label, got))


cli.MEMORY_WAIT = 30  # the shipped cap
budget = getattr(cli, 'memory_budget', lambda elapsed: 'no cli.memory_budget')
# a wait that does not fit: the budget is the hook's 60 s minus the 10 s margin minus what the sync took
check("budget caps at 30", budget(0) == 30, budget(0))
check("budget shrinks with elapsed", budget(35) == 15, budget(35))
check("budget never negative", budget(80) == 0, budget(80))

for m in failures:
    print("FAIL", m)
print("%d failure(s)" % len(failures))
sys.exit(1 if failures else 0)
