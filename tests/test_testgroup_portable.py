#!/usr/bin/env python3
"""The test runner (forge/testgroup.py) on every system: it imports where `fcntl` does not exist, it ends a running test and
the process that test started, and an unlisted exit-77 file still makes a group exit 77.

tests/test_test_group.py holds the runner's whole contract through `forge test`, which imports forge.lib (POSIX-only until
part 4 of the Windows phase); this file reaches forge/testgroup.py alone, so it runs on Windows and macOS too. On Linux the
import case blocks `fcntl` in the child, which is what Windows does.

Red before (forge/testgroup.py imported forge.lib, which imports fcntl):
  FAIL import forge.testgroup without fcntl: exit 1, stderr ends: ModuleNotFoundError: import of fcntl halted; None in sys.modules
  (native Windows: ModuleNotFoundError: No module named 'fcntl')
"""
import contextlib
import io
import os
import subprocess
import sys
import threading
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import sandbox  # noqa: E402

FORGE = sandbox.FORGE
failures = []
looked = [0]


def want(label, got, expected):
    looked[0] += 1
    if got != expected:
        failures.append("%s = %r, want %r" % (label, got, expected))


def import_case():
    child = ("import sys\nsys.modules['fcntl'] = None\nsys.path.insert(0, %r)\nimport forge.testgroup\n"
             "print(forge.testgroup.low_argv(['x'])[-1])\n" % FORGE)
    r = subprocess.run([sys.executable, "-c", child], capture_output=True, text=True)
    tail = (r.stderr.strip().splitlines() or [""])[-1]
    want("import forge.testgroup without fcntl: exit %d, stderr ends: %s" % (r.returncode, tail), (r.returncode, r.stdout), (0, "x\n"))


def alive(pid):
    if os.name == "nt":
        r = subprocess.run(["tasklist", "/FI", "PID eq %d" % pid, "/NH", "/FO", "CSV"], capture_output=True, text=True)
        return '"%d"' % pid in r.stdout
    try:
        os.kill(pid, 0)
    except OSError:
        return False
    try:  # a zombie is gone for every purpose here; Linux says so in /proc, elsewhere init reaps it at once
        with open("/proc/%d/stat" % pid) as fh:
            return fh.read().rsplit(")", 1)[1].split()[0] != "Z"
    except OSError:
        return True


def wait_for(cond, within=30):
    end = time.monotonic() + within
    while time.monotonic() < end:
        if cond():
            return True
        time.sleep(0.05)
    return cond()


HANG = ("import os, subprocess, sys, time\n"
        "d = sys.argv[1] if len(sys.argv) > 1 else os.environ['PIDS_DIR']\n"
        "g = subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(600)'])\n"
        "open(os.path.join(d, 'grandchild'), 'w').write(str(g.pid))\n"
        "open(os.path.join(d, 'child'), 'w').write(str(os.getpid()))\n"
        "time.sleep(600)\n")


def kill_case(testgroup):
    tmp = sandbox.mkdtemp("tg-kill-")
    with open(os.path.join(tmp, "test_hang.py"), "w") as fh:
        fh.write(HANG)
    env = dict(os.environ, PIDS_DIR=tmp)
    children = testgroup.Children()
    got = {}
    t = threading.Thread(target=lambda: got.update(r=children.run("test_hang.py", tmp, env)), daemon=True)
    t.start()
    started = wait_for(lambda: all(os.path.exists(os.path.join(tmp, n)) for n in ("child", "grandchild")))
    want("the hanging test started its own child", started, True)
    if not started:
        children.kill_all()
        return
    time.sleep(0.2)  # the pid files are written; let the writes land
    pids = [int(open(os.path.join(tmp, n)).read()) for n in ("child", "grandchild")]
    want("kill_all counts the running test", children.kill_all(), 1)
    t.join(30)
    want("the run returned after kill_all", t.is_alive(), False)
    want("the test and the process it started are gone", [p for p in pids if not wait_for(lambda: not alive(p), 15)], [])


def exit_code_case(testgroup):
    repo = sandbox.mkdtemp("tg-77-")
    os.makedirs(os.path.join(repo, "tests"))
    for name, text in (("test_ok.py", "pass\n"), ("test_skip.py", "print('NOT RUN, NOT ARMED: no tool')\nraise SystemExit(77)\n")):
        with open(os.path.join(repo, "tests", name), "w") as fh:
            fh.write(text)
    sandbox.git(repo, "init", "-q")
    sandbox.git(repo, "add", "-A")
    sandbox.git(repo, "-c", "user.name=t", "-c", "user.email=t@example.test", "commit", "-q", "-m", "t")
    env = dict(testgroup.clean_env(), **sandbox.GIT_ENV)
    for label, expect, code in (("an unlisted exit-77 file", None, 77), ("the same file listed", ["tests/test_skip.py"], 0)):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            rc = testgroup.run_group(repo, expect, ["2"], "tests", None, env)
        want("%s: exit code (output: %s)" % (label, out.getvalue().strip().splitlines()[-1:]), rc, code)


def main():
    import_case()
    sys.path.insert(0, FORGE)
    try:
        from forge import testgroup
    except ImportError as e:
        failures.append("import forge.testgroup: %s" % e)
    else:
        kill_case(testgroup)
        exit_code_case(testgroup)
    want("cases looked at", looked[0] >= 5, True)
    for f in failures:
        print("FAIL " + f)
    print("%d check(s), %d failure(s)" % (looked[0], len(failures)))
    sandbox.cleanup()
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
