#!/usr/bin/env python3
"""`forge doctor` off Linux: the rows of the features that run on Linux only for now (cli.LINUX_ONLY: Hindsight memory, the
toolchain and forge update, the consent window, profiles) are SKIP rows saying so, and their checks never run; on Linux they run.
Every other row runs everywhere.

The rows are stubbed with checks that FAIL, so a row that runs shows; sysutil.LINUX is set either way in-process.

Red before (no platform gate; native Windows or this file with sysutil.LINUX False):
  FAIL off Linux, row memory = 'FAIL', want 'SKIP'   (and toolchain, consent, profiles)
"""
import argparse
import contextlib
import io
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.realpath(__file__)))
import sandbox  # noqa: E402

TOY = sandbox.mkdtemp("doctor-platform-test-")
HOME = os.path.join(TOY, "home")
os.makedirs(HOME)
sandbox.set_home(HOME)  # before the import: HOME-derived constants are computed there
for var in ("CLAUDE_PROJECT_DIR", "FORGE_WRITE_LOG", "CODEX_HOME", "XDG_CONFIG_HOME"):
    os.environ.pop(var, None)
sys.argv = sys.argv[:1]
sys.path.insert(0, sandbox.FORGE)
from forge import lib, sysutil  # noqa: E402
lib.SETTINGS = os.path.join(TOY, "forge.json")
with open(lib.SETTINGS, "w", encoding="utf-8") as fh:
    json.dump({"integrations": {k: False for k in lib.INTEGRATIONS}}, fh)
from forge import cli  # noqa: E402

assert lib.HOME == HOME, "forge/lib.py saw the real HOME"
failures, looked = [], [0]
EXPECT = ("memory", "toolchain", "consent", "profiles")


def want(label, got, expected):
    looked[0] += 1
    if got != expected:
        failures.append("%s = %r, want %r" % (label, got, expected))


def run(linux):
    ran = []

    def failing(name):
        def row():
            ran.append(name)
            return lib.Result("FAIL", name, "the stub ran")
        return row
    rows = [(name, failing(name), "") for name in EXPECT + ("owned",)]
    saved = cli.CHECKS, sysutil.LINUX
    cli.CHECKS, sysutil.LINUX = rows, linux
    out = io.StringIO()
    try:
        with contextlib.redirect_stdout(out):
            cli.cmd_doctor(argparse.Namespace(project=None))
    finally:
        cli.CHECKS, sysutil.LINUX = saved
    levels = {}
    for line in out.getvalue().splitlines():
        parts = line.split(None, 2)
        if len(parts) >= 2 and parts[0] in ("PASS", "WARN", "FAIL", "SKIP"):
            levels[parts[1]] = (parts[0], line)
    return levels, ran


def main():
    want("cli.LINUX_ONLY names the Linux-only rows", sorted(cli.LINUX_ONLY), sorted(EXPECT))
    want("every Linux-only row is a row of the real doctor", sorted(n for n in cli.LINUX_ONLY if n not in [r[0] for r in cli.CHECKS]), [])
    levels, ran = run(linux=False)
    for name in EXPECT:
        want("off Linux, row %s" % name, levels.get(name, ("missing",))[0], "SKIP")
        line = levels.get(name, ("", ""))[1]
        want("off Linux, row %s says it is Linux-only and not looked at" % name,
             "NOT RUN, NOT ARMED" in line and "Linux-only" in line, True)
    want("off Linux, the Linux-only checks never ran", [n for n in ran if n in EXPECT], [])
    want("off Linux, another row still runs (control)", levels.get("owned", ("missing",))[0], "FAIL")
    levels, ran = run(linux=True)
    for name in EXPECT:
        want("on Linux, row %s runs (control)" % name, levels.get(name, ("missing",))[0], "FAIL")
    want("this host's sysutil.LINUX", sysutil.LINUX, sys.platform.startswith("linux"))


if __name__ == "__main__":
    try:
        main()
    finally:
        sandbox.cleanup(bool(failures))
    for f in failures:
        print("FAIL", f)
    print("test_doctor_platform: %d checks, %d failures" % (looked[0], len(failures)))
    sys.exit(1 if failures else 0)
