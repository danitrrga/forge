#!/usr/bin/env python3
"""Unit tests for scripts/dev/live_check.py: `_rmtree`, `_run_fwx_wave` silent-hang deadline and
process-tree kill, and `run_fwx` `finally` cleanup when `_orca("repo", "hide", ...)` raises.

No real Orca call is made: `_orca` is stubbed in-process.
"""
import os
import stat
import subprocess
import sys
import tempfile
import time

ROOT = os.path.dirname(os.path.dirname(os.path.realpath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "tests"))
sys.path.insert(0, os.path.join(ROOT, "scripts", "dev"))
import sandbox  # noqa: E402
import live_check  # noqa: E402
from fwx import sysutil  # noqa: E402

FAILS = []
LOOKED = [0]


def check(cond, msg, out=""):
    LOOKED[0] += 1
    if not cond:
        FAILS.append("FAIL: %s%s" % (msg, (": " + out) if out else ""))
        print(FAILS[-1], flush=True)


def t_rmtree():
    d = sandbox.mkdtemp("live-rmtree-")
    sub = os.path.join(d, "sub")
    os.makedirs(sub)
    f = os.path.join(sub, "ro.txt")
    with open(f, "w", encoding="utf-8", newline="\n") as fh:
        fh.write("locked\n")
    os.chmod(f, stat.S_IREAD)
    live_check._rmtree(d)
    check(not os.path.exists(d), "_rmtree removes read-only files cleanly", "still exists: %s" % d)


def t_run_fwx_wave_silent_hang():
    """A child that prints nothing and spawns a sleeping grandchild must time out near `timeout`
    and leave neither the child nor its grandchild alive."""
    d = sandbox.mkdtemp("live-hang-")
    pidfile = os.path.join(d, "grandchild.pid")
    py = sys.executable
    hang_py = os.path.join(d, "fwx")
    with open(hang_py, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(
            "import os, subprocess, sys, time\n"
            "g = subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(60)'],\n"
            "                     stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)\n"
            "with open(%r, 'w', encoding='utf-8', newline='\\n') as f:\n"
            "    f.write(str(g.pid))\n"
            "time.sleep(60)\n" % pidfile
        )
    if sysutil.WINDOWS:
        cmd_path = os.path.join(d, "fwx.cmd")
        with open(cmd_path, "w", encoding="ascii", newline="\r\n") as fh:
            fh.write('@echo off\n"%s" "%s" %%*\n' % (py, hang_py))

    # Run inside a bounded subprocess so an unfixed silent hang cannot hang this test forever.
    driver = (
        "import sys, time\n"
        "sys.path.insert(0, %r)\n"
        "import live_check\n"
        "live_check.FWX_BIN = %r\n"
        "t0 = time.monotonic()\n"
        "try:\n"
        "    live_check._run_fwx_wave(%r, 'wave', 'run', timeout=5)\n"
        "    print('RETURNED', flush=True)\n"
        "except TimeoutError as e:\n"
        "    print('TIMEOUT %%.2f %%s' %% (time.monotonic() - t0, e), flush=True)\n"
        % (os.path.join(ROOT, "scripts", "dev"), d, d)
    )
    r_out = ""
    timed_out_outer = False
    try:
        r = subprocess.run([py, "-c", driver], capture_output=True, text=True, timeout=25)
        r_out = (r.stdout + r.stderr).strip()
    except subprocess.TimeoutExpired:
        timed_out_outer = True
    check(not timed_out_outer and "TIMEOUT " in r_out,
          "_run_fwx_wave enforces timeout on a silent hang (no stdout)",
          "outer_timeout=%s out=%r" % (timed_out_outer, r_out[:200]))

    gpid = None
    if os.path.exists(pidfile):
        try:
            with open(pidfile, encoding="utf-8") as pf:
                gpid = int(pf.read().strip())
        except ValueError:
            gpid = None
    check(gpid is not None, "_run_fwx_wave silent hang: grandchild started and wrote pid")
    if gpid is not None:
        end = time.monotonic() + 5.0
        while sysutil.pid_alive(gpid) and time.monotonic() < end:
            time.sleep(0.1)
        alive = sysutil.pid_alive(gpid)
        check(not alive, "_run_fwx_wave timeout kills the whole process tree (grandchild pid %d)" % gpid)
        if alive:
            subprocess.run(["taskkill", "/F", "/PID", str(gpid)] if sysutil.WINDOWS else ["kill", "-9", str(gpid)],
                           capture_output=True)


def t_finally_hide_exception():
    """If `_orca('repo', 'hide', ...)` raises in `finally`, `run_fwx` must still remove `top`."""
    saved_orca = live_check._orca
    saved_build = live_check._build_toy_repo
    saved_run = live_check._run_fwx_wave
    saved_mkdtemp = tempfile.mkdtemp
    made_top = []

    def fake_mkdtemp(*a, **kw):
        p = saved_mkdtemp(*a, **kw)
        made_top.append(os.path.realpath(p))
        return p

    def fake_build(top, agent, model):
        repo = os.path.join(top, "toy-repo")
        os.makedirs(repo, exist_ok=True)
        return repo, repo, repo

    def fake_orca(*args, timeout=120):
        if args[:2] == ("repo", "add"):
            return 0, {"ok": True, "result": {"id": "repo_test_1"}}, "", ""
        if args[:2] == ("repo", "hide"):
            raise subprocess.TimeoutExpired(["orca", "repo", "hide"], timeout)
        return 0, {"ok": True, "result": {}}, "", ""

    def fake_wave(*args, **kw):
        raise RuntimeError("boom in wave")

    live_check._orca = fake_orca
    live_check._build_toy_repo = fake_build
    live_check._run_fwx_wave = fake_wave
    tempfile.mkdtemp = fake_mkdtemp
    raised = None
    try:
        try:
            live_check.run_fwx(keep=False)
        except Exception as e:
            raised = e
    finally:
        live_check._orca = saved_orca
        live_check._build_toy_repo = saved_build
        live_check._run_fwx_wave = saved_run
        tempfile.mkdtemp = saved_mkdtemp

    top = made_top[0] if made_top else None
    check(isinstance(raised, RuntimeError) and "boom in wave" in str(raised),
          "run_fwx preserves the original exception when repo hide raises in finally",
          "got %r" % (raised,))
    check(top is not None and not os.path.exists(top),
          "run_fwx finally removes temp dir even when orca repo hide raises",
          "top=%r exists=%s" % (top, os.path.exists(top) if top else None))
    if top and os.path.exists(top):
        live_check._rmtree(top)


def main():
    for t in (t_rmtree, t_run_fwx_wave_silent_hang, t_finally_hide_exception):
        try:
            t()
        except Exception as e:
            check(False, "%s raised %s: %s" % (t.__name__, type(e).__name__, e))
    sandbox.cleanup()
    print("%d checks, %d FAIL" % (LOOKED[0], len(FAILS)))
    return 1 if FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
