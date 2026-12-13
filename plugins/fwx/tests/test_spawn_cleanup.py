#!/usr/bin/env python3
"""What a run starts ends with it, through a process group or a Windows job, and nothing is killed by name: a process started
outside the run (a stand-in for an agy session the owner runs beside it) lives on. And `fwx wave remove` (execute/cleanup.py) works
where there is no /proc (Windows, macOS): a lock's pid is asked through sysutil.pid_alive, and the leftover processes are not
listed there.

Seen red on Windows 11 before the change:
  FAIL: cleanup without /proc: raised NoProc: NOT RUN, NOT ARMED: no /proc

And `cleanup` removes an Orca-made worktree through spawn (`worktree rm --delete-branch`, then `git branch -d`), after the checks of a git one; seen red
before that, with today's remove():
  FAIL orca-made worktree: removed by git worktree remove, orca calls [], want [['worktree', 'rm', '--worktree', 'id:wt_1', '--delete-branch', '--json']]
"""
import json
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

# ---- an Orca-made worktree goes through Orca, after the same checks --------------------------------------------------
def orca_case():
    """A toy repo on `phase` (a worktree), a fake orca on PATH, and the state.json of the run holding Orca's records: (repo, phase, run, dir, restore, make)."""
    from fwx.execute import spawn
    repo = os.path.realpath(helpers.toy_repo())
    phase = helpers.add_worktree(repo, "phase")
    sha = helpers.git(repo, "rev-parse", "HEAD").strip()
    run_id = "p1-%s-1" % sha[:7]
    d = helpers.mkdtemp("fwx-cleanup-orca-")
    fake = os.path.join(helpers.ROOT, "tests", "fake_orca.py")
    helpers.stub(os.path.join(d, "bin"), "orca", "import runpy, sys\nsys.argv[0] = %r\nrunpy.run_path(%r, run_name='__main__')\n" % (fake, fake))
    helpers.write(d, "behave.json", "{}")
    before = {k: os.environ.get(k) for k in ("PATH", "FAKE_ORCA_DIR")}
    os.environ["FAKE_ORCA_DIR"] = d
    os.environ["PATH"] = os.path.join(d, "bin") + os.pathsep + before["PATH"]
    st = {"worktrees": []}
    folder = os.path.join(repo, ".git", "fwx", "runs", run_id)

    def save():
        helpers.write(folder, "state.json", json.dumps(dict(st, run=run_id, state="done")))

    def make(name, id_less=False):
        rec = spawn.create(st, save, main=repo, repo=repo, run=run_id, name=name, sha=sha, branch="fwx-wt/" + name, role="executor", unit=name)
        if id_less:  # a git record of a run before Orca made them
            rec["id"] = None
        save()
        return rec

    def restore():
        for k, v in before.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v
    return repo, phase, run_id, d, restore, make


def rm_calls(d):
    try:
        with open(os.path.join(d, "calls.jsonl"), encoding="utf-8") as f:
            return [json.loads(x)["argv"] for x in f if x.strip() and json.loads(x)["argv"][:2] == ["worktree", "rm"]]
    except OSError:
        return []


def branches(repo):
    return helpers.git(repo, "branch", "--list", "--format=%(refname:short)", "fwx-wt/*").split()


repo, phase, run_id, d, restore, make = orca_case()
try:
    merged = make("T1")
    helpers.git(merged["path"], "commit", "-q", "--allow-empty", "-m", "work")
    helpers.git(phase, "merge", "-q", "--no-ff", "--no-edit", merged["branch"])  # merged into the phase branch only, not master: Orca keeps the branch
    review = make("rev")  # a reviewer: its branch has no commit and is the phase branch's head
    unmerged = make("T3")
    helpers.git(unmerged["path"], "commit", "-q", "--allow-empty", "-m", "not merged")
    dirty = make("T4")
    helpers.write(dirty["path"], "stray.txt", "x\n")
    plain = make("T5", id_less=True)
    got = cleanup.cleanup(phase, run_id, *cleanup.recorded_of(os.path.join(repo, ".git", "fwx"), run_id))
    removed = sorted(i["branch"] for i in got["removed"])
    s.eq("orca-made worktrees: merged, commit-less and id-less ones go", removed, ["fwx-wt/T1", "fwx-wt/T5", "fwx-wt/rev"])
    s.eq("orca-made worktree: removed through Orca, by id, with its branch, and nothing forced",
         sorted(a[a.index("--worktree") + 1] for a in rm_calls(d)), sorted("id:" + r["id"] for r in (merged, review)))
    s.ok("orca-made worktree: never forced", all("--force" not in a and "--delete-branch" in a for a in rm_calls(d)), repr(rm_calls(d)))
    s.ok("orca-made worktree: the folders are gone", not os.path.exists(merged["path"]) and not os.path.exists(review["path"]))
    s.eq("orca-made worktree: the branch Orca kept is deleted too, the unmerged and dirty ones' stay", branches(repo), ["fwx-wt/T3", "fwx-wt/T4"])
    kept = {i["branch"]: i["why"] for i in got["kept"]}
    s.ok("orca-made worktree: unmerged and dirty are kept with their reason and Orca is not asked",
         "unmerged" in kept.get("fwx-wt/T3", "") and "dirty" in kept.get("fwx-wt/T4", ""), repr(kept))
    s.ok("a record with no Orca id: removed by git, Orca not asked", not os.path.exists(plain["path"]) and "fwx-wt/T5" not in branches(repo))

    # Orca on PATH and not answering: the worktree stays with the reason
    os.remove(os.path.join(dirty["path"], "stray.txt"))
    helpers.git(unmerged["path"], "reset", "-q", "--hard", "HEAD~1")  # back at the base: merged, so only Orca can refuse it
    helpers.write(d, "behave.json", json.dumps({"rm_fail": "no answer"}))
    got = cleanup.cleanup(phase, run_id, *cleanup.recorded_of(os.path.join(repo, ".git", "fwx"), run_id))
    kept = {i["branch"]: i["why"] for i in got["kept"]}
    s.ok("orca not answering: the worktrees stay with the reason `Orca did not answer`",
         all("Orca did not answer" in kept.get(b, "") for b in ("fwx-wt/T3", "fwx-wt/T4")) and os.path.isdir(unmerged["path"]) and os.path.isdir(dirty["path"]), repr(kept))
    s.eq("orca not answering: nothing removed", got["removed"], [])
finally:
    restore()

helpers.deliberate_kill("test_spawn_cleanup: the foreign stand-in, at the end")
foreign.kill()
foreign.wait()
helpers.cleanup()
s.done()
