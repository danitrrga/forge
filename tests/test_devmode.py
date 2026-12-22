#!/usr/bin/env python3
"""Developer Mode on Windows: plasma links each skill and each project's AGENTS.md with real symbolic links, which stock Windows 11
refuses without Developer Mode (WinError 1314), and nothing stands in for a link. So, on Windows with sysutil.can_symlink() False,
`plasma init` stops (exit 1, nothing written) and `plasma doctor` prints a FAIL row, both naming Settings > System > For developers >
Developer Mode; with can_symlink() True both pass (control). On Linux and macOS the row passes without looking.

sysutil.WINDOWS and sysutil.can_symlink are set in-process, so every case runs on every system.

Red before (no such row; this file against plasma/cli.py without devmode_row):
  FAIL cli has a developer mode doctor row = False, want True
  FAIL init preflight, Windows without the privilege: broken = False, want True
"""
import argparse
import contextlib
import io
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.realpath(__file__)))
import sandbox  # noqa: E402

TOY = sandbox.mkdtemp("devmode-test-")
HOME = os.path.join(TOY, "home")
os.makedirs(HOME)
sandbox.set_home(HOME)  # before the import: HOME-derived constants are computed there
for var in ("CLAUDE_PROJECT_DIR", "PLASMA_WRITE_LOG", "CODEX_HOME", "XDG_CONFIG_HOME"):
    os.environ.pop(var, None)
sys.argv = sys.argv[:1]
sys.path.insert(0, sandbox.PLASMA)
from plasma import lib, sysutil  # noqa: E402
lib.SETTINGS = os.path.join(TOY, "plasma.json")
with open(lib.SETTINGS, "w", encoding="utf-8") as fh:
    json.dump({"integrations": {k: False for k in lib.INTEGRATIONS}}, fh)
from plasma import cli  # noqa: E402

assert lib.HOME == HOME, "plasma/lib.py saw the real HOME"
sandbox.assert_toy_homes(lib, HOME)
WHERE = "Settings > System > For developers > Developer Mode"
failures, looked = [], [0]


def want(label, got, expected):
    looked[0] += 1
    if got != expected:
        failures.append("%s = %r, want %r" % (label, got, expected))


@contextlib.contextmanager
def system(windows, can):
    saved = sysutil.WINDOWS, sysutil.can_symlink
    sysutil.WINDOWS, sysutil.can_symlink = windows, (lambda: can)
    try:
        yield
    finally:
        sysutil.WINDOWS, sysutil.can_symlink = saved


def doctor_row():
    row = getattr(cli, "devmode_row", None)
    return row() if row else None


def preflight():
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        have, broken = cli.init_preflight()
    return broken, out.getvalue()


def main():
    want("cli has a developer mode doctor row", any(name == "developer mode" for name, _, _ in cli.CHECKS), True)
    for windows, can, level in ((True, False, "FAIL"), (True, True, "PASS"), (False, False, "PASS")):
        label = "%s %s the privilege" % ("Windows" if windows else "Linux or macOS", "with" if can else "without")
        with system(windows, can):
            r = doctor_row()
            broken, out = preflight()
        want("doctor row, %s: level" % label, getattr(r, "level", None), level)
        want("doctor row, %s: names %s" % (label, WHERE), WHERE in getattr(r, "detail", ""), level == "FAIL")
        want("init preflight, %s: broken" % label, broken, level == "FAIL")
        want("init preflight, %s: names %s" % (label, WHERE), WHERE in out, level == "FAIL")
    # plasma init itself stops before writing anything
    with system(True, False):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            rc = cli.cmd_init(argparse.Namespace(yes=True, with_names=[], without_names=[], track=False))
    want("plasma init on Windows without the privilege exits", rc, 1)
    want("plasma init wrote nothing (config/plasma.json of the toy untouched)", json.load(open(lib.SETTINGS, encoding="utf-8")),
         {"integrations": {k: False for k in lib.INTEGRATIONS}})


if __name__ == "__main__":
    try:
        main()
    finally:
        sandbox.cleanup(bool(failures))
    for f in failures:
        print("FAIL", f)
    print("test_devmode: %d checks, %d failures" % (looked[0], len(failures)))
    sys.exit(1 if failures else 0)
