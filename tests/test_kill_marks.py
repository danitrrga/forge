#!/usr/bin/env python3
"""Every test that kills a process on purpose with SIGKILL says so (`deliberate_kill`), or forge test reruns a real hang.

forge/testgroup.py `killed` reruns a file once when its output shows a child died of SIGKILL (`rc -9`, `exit -9`, ...), because under machine-wide
load the system kills children of tests. A test that kills a process itself (a hang it checks for) would print the same words for a real
failure, so it prints `DELIBERATE-KILL` first (tests/sandbox.py and plugins/fwx/tests/helpers.py `deliberate_kill`), and `killed` ignores the text
marks of a file that did. This scan is what keeps that true: a call that kills with SIGKILL (`proc.kill()`, `os.kill(pid, 9 or signal.SIGKILL)`,
`os.killpg(pgid, signal.SIGKILL)`) in tests/, hooks/test_*.py or plugins/fwx/tests/ must have a `deliberate_kill(...)` call within the 8 lines
above it. Kills inside a string (a child script, a mutant) are not calls of the test and are not looked at.

Written first, run on the tree before any call was marked (the first lines; N unmarked kills, one FAIL line each):
  FAIL: unmarked SIGKILL: tests/test_configure.py:228: p.kill()
Control: a planted unmarked `proc.kill()` in a copy of a source is reported (the same function the scan uses), and the same source with the marker
above it is not.
"""
import ast
import glob
import io
import os
import sys
from contextlib import redirect_stdout

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "tests"))
sys.path.insert(0, os.path.join(ROOT, "plugins", "fwx", "tests"))
import sandbox  # noqa: E402
import helpers  # noqa: E402
from forge import testgroup  # noqa: E402

REACH = 8  # lines above a kill in which its deliberate_kill call must be
fails = []
checks = 0


def ok(label, cond, detail=""):
    global checks
    checks += 1
    if not cond:
        fails.append("FAIL: %s%s" % (label, (": " + detail) if detail else ""))


def _sigkill(arg):
    return (isinstance(arg, ast.Constant) and arg.value == 9) or (isinstance(arg, ast.Attribute) and arg.attr == "SIGKILL") \
        or (isinstance(arg, ast.Name) and arg.id == "SIGKILL")


def kills_and_marks(source):
    """([line of each SIGKILL call], [line of each deliberate_kill call]) of a Python source."""
    kills, marks = [], []
    for node in ast.walk(ast.parse(source)):
        if not isinstance(node, ast.Call) or not isinstance(node.func, ast.Attribute):
            continue
        f = node.func
        if f.attr == "deliberate_kill":
            marks.append(node.lineno)
        elif f.attr == "kill" and not node.args and not node.keywords:  # Popen.kill()
            kills.append(node.lineno)
        elif f.attr in ("kill", "killpg") and isinstance(f.value, ast.Name) and f.value.id == "os" and len(node.args) >= 2 and _sigkill(node.args[1]):
            kills.append(node.lineno)
    return kills, marks


def unmarked(source):
    kills, marks = kills_and_marks(source)
    return [k for k in kills if not any(k - REACH <= m <= k for m in marks)]


files = sorted(glob.glob(os.path.join(ROOT, "tests", "*.py")) + glob.glob(os.path.join(ROOT, "hooks", "test_*.py"))
               + glob.glob(os.path.join(ROOT, "plugins", "fwx", "tests", "*.py")))
looked = 0
for path in files:
    if os.path.basename(path) == os.path.basename(__file__):
        continue
    with open(path, encoding="utf-8") as fh:
        source = fh.read()
    lines = source.splitlines()
    kills, _ = kills_and_marks(source)
    looked += len(kills)
    for k in unmarked(source):
        ok("unmarked SIGKILL: %s:%d: %s" % (os.path.relpath(path, ROOT), k, lines[k - 1].strip()), False)
ok("the scan looked at kill calls (%d in %d files)" % (looked, len(files)), looked > 0 and len(files) > 20)

# The control: the function the scan uses reports a planted unmarked kill, and not a marked one, nor a kill that is no SIGKILL.
plant = "import os, signal\ndef f(proc, pid):\n    proc.kill()\n    os.kill(pid, signal.SIGKILL)\n    os.killpg(pid, 9)\n"
ok("control: a planted source with three unmarked kills is reported", unmarked(plant) == [3, 4, 5], str(unmarked(plant)))
marked = plant.replace("    proc.kill()", "    helpers.deliberate_kill('x')\n    proc.kill()")
ok("control: a marker above them clears the kills within %d lines" % REACH, unmarked(marked) == [], str(unmarked(marked)))
far = marked + "\n" * (REACH + 2) + "def g(proc):\n    proc.kill()\n"
ok("control: a kill further below the marker is reported", len(unmarked(far)) == 1, str(unmarked(far)))
ok("control: SIGTERM and signal 0 are no kill", unmarked("import os, signal\nos.kill(1, signal.SIGTERM)\nos.kill(1, 0)\n") == [])

# Both helpers print what the runner looks for.
for name, fn in (("sandbox", sandbox.deliberate_kill), ("helpers", helpers.deliberate_kill)):
    buf = io.StringIO()
    with redirect_stdout(buf):
        fn("here")
    ok("%s.deliberate_kill prints the runner's marker" % name, buf.getvalue().startswith(testgroup.DELIBERATE + ":"), buf.getvalue())

sandbox.cleanup(bool(fails))
for line in fails:
    print(line)
print("%d checks" % checks)
sys.exit(1 if fails else 0)
