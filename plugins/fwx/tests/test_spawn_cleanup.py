#!/usr/bin/env python3
"""What a run starts ends with it, through a process group or a Windows job, and nothing is killed by name: a process started
outside the run (a stand-in for an agy session the owner runs beside it) lives on. And `fwx wave remove` (execute/cleanup.py) works
where there is no /proc (Windows, macOS): a lock's pid is asked through sysutil.pid_alive, and the leftover processes are not
listed there.

Seen red on Windows 11 before the change:
  FAIL: cleanup without /proc: raised NoProc: NOT RUN, NOT ARMED: no /proc
"""
import os
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.realpath(__file__)))
import helpers  # noqa: E402

sys.path.insert(0, os.path.join(helpers.ROOT, "lib"))
from fwx import sysutil  # noqa: E402
from fwx.execute import cleanup  # noqa: E402

PY = sys.executable
s = helpers.Suite()
tmp = helpers.mkdtemp("fwx-spawn-")

foreign = subprocess.Popen([PY, "-c", "import time; time.sleep(120)"])  # started outside the run, never in its group or job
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
