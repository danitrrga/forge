#!/usr/bin/env python3
"""scripts/dev/live_check.py, plasma's own live check of its agy adapter and PreToolUse hook (`--harness agy`; its apex leg went to apex's
repository with apex), without a live `agy`: the pieces that keep it from touching the real machine, and the leg run against a stand-in
for the CLI.

Plain script: prints its FAILs and exits 1 on any. Needs git.
Seen failing first, on 1659d363 where the script was deleted with apex's leg:
  ModuleNotFoundError: No module named 'live_check'
Negative controls: the stand-in `agy` that answers like a working one passes leg 1 and the empty one fails it (so the leg can fail), the
bg-updater list keeps the foreign pid out only because it is asked to, and a legacy `--apex` flag is refused.
"""
import contextlib
import io
import os
import shutil
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
sys.path.insert(0, os.path.join(os.path.dirname(HERE), "scripts", "dev"))
import sandbox  # noqa: E402,F401
import live_check  # noqa: E402
from plasma import lib, sysutil  # noqa: E402

failures = []


def check(name, got, want):
    if got != want:
        failures.append("FAIL %s: got %r, want %r" % (name, got, want))


# Real folders under the temp dir, never an absolute path of the machine: point_lib_at_toy makes lib.PROJECTS, so on Linux "/toy/..." was
# PermissionError: [Errno 13] Permission denied: '/toy' (red on the phase branch's CI shard).
TOP = sandbox.mkdtemp("live-check-")
TOY_HOME, TOY_STACK, TOY_MACHINE = (os.path.join(TOP, n) for n in ("home", "stack", "machine"))

# ---- the environment the CLI runs in is the toy's, never the user's
os.environ["CLAUDE_TEST_LEAK"] = "1"
os.environ["ORCA_TERMINAL_HANDLE"] = "h"
try:
    env = live_check._agy_env(TOY_HOME)
finally:
    del os.environ["CLAUDE_TEST_LEAK"]
    del os.environ["ORCA_TERMINAL_HANDLE"]
check("_agy_env HOME", env["HOME"], TOY_HOME)
check("_agy_env drops CLAUDE_*", "CLAUDE_TEST_LEAK" in env, False)
check("_agy_env drops the Orca session", "ORCA_TERMINAL_HANDLE" in env, False)
check("_agy_env turns the auto update off", env["AGY_CLI_DISABLE_AUTO_UPDATE"], "1")

# ---- plasma's paths point at the toy and come back
saved = {n: getattr(lib, n) for n in ("HOME", "ROOT", "STACK", "MACHINE", "STATE", "LOCK", "PROJECTS", "SETTINGS", "may_write")}
restore = live_check.point_lib_at_toy(TOY_HOME, TOY_STACK, TOY_MACHINE)
try:
    check("point_lib_at_toy HOME and ROOT", (lib.HOME, lib.ROOT), (TOY_HOME, TOY_STACK))
    check("point_lib_at_toy MACHINE", lib.MACHINE, TOY_MACHINE)
    check("point_lib_at_toy may_write is open", lib.may_write(), (True, ""))
finally:
    restore()
check("point_lib_at_toy puts every value back", {n: getattr(lib, n) for n in saved}, saved)


# ---- a stand-in for the programs the check starts: `agy` answers by what it is asked, the rest (git, tasklist, ps) is real
class Shim:
    def __init__(self, answer):
        self.answer, self.agy_calls = answer, []

    def run(self, cmd, *a, **k):
        if cmd[0] == "agy":
            self.agy_calls.append(cmd)
            rc, out = self.answer(cmd)
            return subprocess.CompletedProcess(cmd, rc, out, "")
        return subprocess.run(cmd, *a, **k)

    def __getattr__(self, name):
        return getattr(subprocess, name)


def run_leg(answer, keep=False):
    """live_check.run_harness_agy with `agy` standing in: (exit code, failures, printed text, the shim)."""
    shim = Shim(answer)
    real = live_check.subprocess
    live_check.subprocess = shim
    buf = io.StringIO()
    try:
        with contextlib.redirect_stdout(buf):
            rc, fails = live_check.run_harness_agy(keep=keep)
    finally:
        live_check.subprocess = real
    return rc, fails, buf.getvalue(), shim


def none_answer(cmd):
    return 0, ""


def skills_answer(cmd):
    return 0, "toy-kept\n" if "List every skill name" in cmd[-1] else ""


home_before = (lib.HOME, lib.ROOT, lib.MACHINE)
rc, fails, text, shim = run_leg(none_answer, keep=True)
kept = [x.split(": ", 1)[1].strip() for x in text.splitlines() if x.startswith("Kept temp dir: ")]
try:
    check("an agy that answers nothing fails the leg", rc, 1)
    check("leg 1 fails when toy-kept is not listed", any(f.startswith("1. skills.json include_only") for f in fails), True)
    check("leg 2 fails when the MCP tool is not called", any(f.startswith("2. mcp ON") for f in fails), True)
    check("leg 4c is VOID when the secret is not read with both layers off", any(f.startswith("4c. control VOID") for f in fails), True)
    check("the run's temp dir is named", len(kept), 1)
    if kept:
        toy_home = os.path.join(kept[0], "home")
        # plasma's real adapter wrote into the toy HOME (the registered plugin and the agent translated for it), not the user's
        check("the adapter wrote the toy HOME's agy config", os.path.isdir(os.path.join(toy_home, ".gemini")), True)
        # plugins live in the machine folder only (plugins.folder reads <MACHINE>/plugins): no second copy in the toy checkout
        check("the toy plugin is in the toy machine folder", os.path.isdir(os.path.join(kept[0], "machine", "plugins", "apex")), True)
        check("the toy checkout holds no second copy of the plugin", os.path.exists(os.path.join(kept[0], "plasma", "plugins")), False)
        check("the toy plugin's role was translated for agy",
              any(n.startswith("researcher") for _, _, fs in os.walk(os.path.join(toy_home, ".gemini")) for n in fs), True)
finally:
    for d in kept:
        shutil.rmtree(d, ignore_errors=True)
check("plasma's paths are back after the leg", (lib.HOME, lib.ROOT, lib.MACHINE), home_before)

rc, fails, text, shim = run_leg(skills_answer)
check("control: an agy that lists the kept skill passes leg 1", any(f.startswith("1. ") for f in fails), False)
check("control: the same run still fails the legs it does not satisfy", rc, 1)
removed = [x for x in text.splitlines() if x.startswith("Removed temp dir: ")]
check("the temp dir is removed without --keep", len(removed), 1)
check("... and is gone", bool(removed) and os.path.exists(removed[0].split(": ", 1)[1].strip()), False)


# ---- the process list never names a pid it was told to leave alone
class PsShim:
    def run(self, cmd, *a, **k):
        if sysutil.WINDOWS:
            return subprocess.CompletedProcess(cmd, 0, "11\n12\n13\n", "")
        return subprocess.CompletedProcess(cmd, 0, "11 agy --bg-updater\n12 agy --bg-updater\n13 other\n", "")


real = live_check.subprocess
live_check.subprocess = PsShim()
try:
    got = live_check._agy_bg_updater_pids(exclude={12})
    every = live_check._agy_bg_updater_pids()
finally:
    live_check.subprocess = real
check("bg-updater pids without the foreign one", sorted(got), [11, 13] if sysutil.WINDOWS else [11])
check("control: nothing excluded lists them all", sorted(every), [11, 12, 13] if sysutil.WINDOWS else [11, 12])

# ---- the command line
calls = []
live_check.run_harness_agy = lambda keep=False: calls.append(keep) or (0, [])
check("main --harness agy", live_check.main(["--harness", "agy"]), 0)
check("main --harness agy --keep", live_check.main(["--harness", "agy", "--keep"]), 0)
check("the leg was asked to keep or not", calls, [False, True])
for argv in ([], ["--apex"]):
    err = io.StringIO()
    with contextlib.redirect_stderr(err):
        try:
            live_check.main(argv)
            got = None
        except SystemExit as e:
            got = e.code
    check("main %s is refused" % (argv,), got, 2)

for f in failures:
    print(f)
print("%d failed" % len(failures))
sys.exit(1 if failures else 0)
