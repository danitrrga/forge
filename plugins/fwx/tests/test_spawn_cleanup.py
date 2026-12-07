#!/usr/bin/env python3
"""What a run starts ends with it, through a process group or a Windows job, and nothing is killed by name: a process started
outside the run (a stand-in for an agy session the owner runs beside it) lives on. And `fwx wave remove` (execute/cleanup.py) works
where there is no /proc (Windows, macOS): a lock's pid is asked through sysutil.pid_alive, and the leftover processes are not
listed there.

Seen red on Windows 11 before the change:
  setup command killed at its limit: AttributeError: module 'os' has no attribute 'killpg' (execute/worktree_setup.py _kill_tree)
  FAIL: cleanup without /proc: raised NoProc: NOT RUN, NOT ARMED: no /proc
"""
import os
import subprocess
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.realpath(__file__)))
import helpers  # noqa: E402

sys.path.insert(0, os.path.join(helpers.ROOT, "lib"))
from fwx import sysutil  # noqa: E402
from fwx.execute import cleanup, worktree_setup  # noqa: E402

WINDOWS = os.name == "nt"
PY = sys.executable
s = helpers.Suite()
tmp = helpers.mkdtemp("fwx-spawn-")


def wait_gone(pid, seconds=10):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        if not sysutil.pid_alive(pid):
            return True
        time.sleep(0.1)
    return False


def read_pid(path, seconds=10):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        try:
            return int(open(path).read().strip())
        except (OSError, ValueError):
            time.sleep(0.05)
    return None


# A child that leaves its parent's group (a new session on POSIX; a detached process in its own console group on Windows), the way
# agy's --bg-updater outlives the call that started it. Its pid goes to argv[1]; then the parent sleeps (or exits at once with "exit").
CHILD = ("import subprocess, sys, time\n"
         "kw = dict(creationflags=0x00000008 | 0x00000200) if sys.platform == 'win32' else dict(start_new_session=True)\n"
         "c = subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(120)'], stdin=subprocess.DEVNULL,"
         " stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, **kw)\n"
         "open(sys.argv[1], 'w').write(str(c.pid))\n"
         "time.sleep(0 if sys.argv[2] == 'exit' else 120)\n")
child_py = os.path.join(tmp, "child.py")
open(child_py, "w").write(CHILD)

foreign = subprocess.Popen([PY, "-c", "import time; time.sleep(120)"])  # started outside the run, never in its group or job


def setup_case(label, mode, timeout):
    pidfile = os.path.join(tmp, label + ".pid")
    command = '"%s" "%s" "%s" %s' % (PY.replace("\\", "/"), child_py.replace("\\", "/"), pidfile.replace("\\", "/"), mode)
    with open(os.path.join(tmp, label + ".log"), "wb") as log:
        try:
            why, _ = worktree_setup._run_one(command, tmp, log, timeout, 1 << 20, 0)
        except Exception as e:
            s.ok("%s: the setup command ran: %s: %s" % (label, type(e).__name__, e), False)
            return
    pid = read_pid(pidfile)
    s.ok("%s: the detached child wrote its pid" % label, pid is not None)
    gone = pid is not None and wait_gone(pid)
    s.ok("%s: the detached child ended with the command (pid %s)" % (label, pid), gone, "why=%r" % why)
    if pid and not gone:
        helpers.deliberate_kill("test_spawn_cleanup: %s" % label)
        subprocess.run(["taskkill", "/F", "/PID", str(pid)] if WINDOWS else ["kill", "-9", str(pid)], capture_output=True)


# The parent still runs at the limit: the group (POSIX: with the descendants found in /proc) or the job ends both.
if WINDOWS or os.path.isdir("/proc"):
    setup_case("killed at its limit", "sleep", 10)  # long enough for the parent to start its child and write the pid on a busy machine
else:
    print("NOT RUN, NOT ARMED: a child outside the group at the limit: no /proc to find it through and no job")
# The parent exits at once: only a job still holds the child (POSIX leaves it to init, as worktree_setup's docstring says).
if WINDOWS:
    setup_case("parent already gone", "exit", 30)
else:
    print("NOT RUN, NOT ARMED: a child whose parent already exited: POSIX has no job to hold it")
s.ok("the foreign stand-in started outside the run is still alive", foreign.poll() is None and sysutil.pid_alive(foreign.pid))

# ---- cleanup where there is no /proc ---------------------------------------------------------------------------------
repo = os.path.realpath(helpers.toy_repo())
head = helpers.git(repo, "rev-parse", "HEAD").strip()
run = "p1-%s-1" % head[:7]
gone_proc = subprocess.Popen([PY, "-c", "pass"])
gone_proc.wait()
wts = {}
for name, lock in (("free", None), ("live", "claude agent a (pid %d start 1)" % foreign.pid),
                   ("stale", "claude agent b (pid %d start 1)" % gone_proc.pid)):
    wts[name] = helpers.add_worktree(repo, "w-" + name)
    if lock:
        helpers.git(repo, "worktree", "lock", "--reason", lock, wts[name])
real_proc = cleanup.PROC
cleanup.PROC = os.path.join(tmp, "no-proc")
try:
    res = cleanup.cleanup(repo, run, owned=list(wts.values()))
except cleanup.WaveError as e:
    res = None
    s.ok("cleanup without /proc: raised %s: %s" % (type(e).__name__, e), False)
finally:
    cleanup.PROC = real_proc
if res is not None:
    removed = sorted(os.path.basename(i["worktree"]) for i in res["removed"])
    kept = {os.path.basename(i["worktree"]): i["why"] for i in res["kept"]}
    s.eq("cleanup without /proc removes the free worktree and the one whose lock names a dead pid", removed, ["w-free", "w-stale"])
    s.ok("cleanup without /proc keeps the one whose lock names a live pid", "live agent" in kept.get("w-live", ""), repr(kept))
    s.eq("cleanup without /proc lists no leftover process (it cannot look)", res["leftover"], [])
helpers.git(repo, "worktree", "unlock", wts["live"])

helpers.deliberate_kill("test_spawn_cleanup: the foreign stand-in, at the end")
foreign.kill()
foreign.wait()
helpers.cleanup()
s.done()
