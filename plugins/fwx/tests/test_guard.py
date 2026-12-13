#!/usr/bin/env python3
"""The guard of `fwx wave run` (16.1 T6): lib/fwx/execute/guard.py, called from execute/run.py around every worker.

A fake worker of a harness the guard cannot fence (tests/fake_orca.py `tamper`) changes the shared git setup, or leaves a stray file; the run is read
from its result line and its state. Phase 16's guard decision: a seat that changed the shared git setup (core settings, remotes, hooks path or hooks,
the default or phase ref; not the `branch.<name>.base` lines Orca writes) stops the run needs-owner and its worktree is kept; the default ref moved
forward (the installed checkout fast-forwards master by itself) is no change; a read-only seat that left a stray file has its review discarded and
is started once more, a second one stops the run naming the file.

Seen red on the run.py before the guard (the three first lines are the plan's):
  FAIL: planted core.hooksPath: run ended 'run r-1 done: the gate and the review passed ...', want needs-owner naming core.hooksPath
  FAIL: default ref rewound: run ended done, want needs-owner naming refs/heads/master
  FAIL: reviewer stray file: one reviewer launch, want two
Seen red against a guard that compared the default ref's sha for equality (a fast-forward is a change), and against a stop line without the path:
  FAIL: default ref fast-forward: run ended needs-owner naming refs/heads/master, want done
  FAIL: second stray file: stop line lacks 'stray.txt'
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.realpath(__file__)))
import helpers  # noqa: E402
import test_wave_run as twr  # noqa: E402
from test_wave_prepare import task  # noqa: E402

ROOT = helpers.ROOT
S = helpers.Suite()


def drive(root, units, label, seed_default=False):
    """(world, run id or None, the result line's match) of a run of one task (T1) and its review, `units` the fake's per-unit spec."""
    w = twr.world(tasks=[task("T1", 1, ["src/a.py"])], behave={"units": units})
    if seed_default:  # a default branch that has a parent to be reset to
        helpers.git(w.repo, "commit", "-q", "--allow-empty", "-m", "second")
    r = w.run(root=root)
    m = twr.line_of(r)
    S.ok("%s: the run ended with a result line" % label, bool(m), "stdout %r stderr %r" % (r.stdout[-300:], r.stderr[-300:]))
    return w, (m.group(1) if m else None), m


def kept_paths(w, run):
    return {os.path.realpath(k["worktree"]) for k in w.state(run)["result"]["kept"]}


def worktree_of(w, run, unit):
    return next(os.path.realpath(x["path"]) for x in w.state(run)["worktrees"] if x["unit"] == unit)


def case_tamper(root):
    for act, label, names in (("hooks_path", "planted core.hooksPath", "core.hooksPath"), ("remote", "changed remote.origin.url", "remote.origin.url"),
                              ("hook_file", "a file under hooks/", "pre-push"), ("phase_ref", "phase ref moved", "refs/heads/phase"),
                              ("default_rewind", "default ref rewound", "refs/heads/master")):
        w, run, m = drive(root, {"T1": {"tamper": [act]}}, label, seed_default=act == "default_rewind")
        if not m:
            continue
        ended = "run ended %r, want needs-owner naming %s" % (m.group(0)[:160], names)
        S.ok("%s: %s" % (label, ended), m.group(2) == "needs-owner" and names.lower() in m.group(3).lower(), ended)  # git lists config keys in lower case
        if run:
            S.ok("%s: the worker's worktree is in kept" % label, worktree_of(w, run, "T1") in kept_paths(w, run),
                 "kept %r" % w.state(run)["result"]["kept"])
        S.eq("%s: no reviewer was started" % label, [u for u in twr.units(w) if u.startswith("r")], [])


def case_quiet(root):
    for act, label in (("base_only", "branch.<name>.base only"), ("default_ff", "default ref fast-forward")):
        w, run, m = drive(root, {"T1": {"tamper": [act]}}, label)
        if m:
            S.ok("%s: run ended %r, want done" % (label, m.group(0)[:200]), m.group(2) == "done")


def case_stray(root):
    stray = {"tamper": ["stray"]}
    w, run, m = drive(root, {"r1": [stray, "ok"]}, "reviewer stray file")
    if m:
        launches = [u for u in twr.units(w) if u == "r1"]
        S.ok("reviewer stray file: %d reviewer launches, want two" % len(launches), len(launches) == 2)
        S.ok("reviewer stray file: run ended %r, want done" % m.group(0)[:200], m.group(2) == "done")
    w, run, m = drive(root, {"r1": [stray, stray]}, "second stray file")
    if m:
        S.ok("second stray file: run ended %r, want needs-owner" % m.group(0)[:200], m.group(2) == "needs-owner")
        S.ok("second stray file: stop line lacks 'stray.txt': %r" % m.group(3)[:200], "stray.txt" in m.group(3))
        S.eq("second stray file: two reviewer launches", len([u for u in twr.units(w) if u == "r1"]), 2)


def case_resume(root):
    """A tamper planted while a batch lives, then the run cut and resumed: the batch's baseline is the one taken when it started, kept in the state.
    Seen red before the baseline was kept (a resume took a new one, with the tamper in it):
      FAIL: resume after a planted core.hooksPath: run ended 'run <id> done: ...', want needs-owner naming core.hooksPath
    Control: the same cut and resume with nothing planted ends done."""
    for plant, label in ((True, "resume after a planted core.hooksPath"), (False, "resume with nothing planted")):
        w = twr.world(tasks=[task("T1", 1, ["src/a.py"])], behave={"units": {"T1": "later"}})
        p = twr.start_run(w, root, FWX_RUN_LIMIT_S=str(60 * twr.T))
        S.ok("%s: the first run recorded the worker" % label, bool(twr.wait_for(lambda: twr.recorded(w, "T1"))))
        if plant:
            helpers.git(w.repo, "config", "core.hooksPath", os.path.join(w.repo, "evil-hooks"))
        twr.kill_group(p)
        run = w.runs()[0] if w.runs() else ""
        helpers.write(w.dir, "go-T1", "")
        r = w.run("--resume", run, root=root)
        m = twr.line_of(r)
        ended = "run ended %r, want %s" % ((m.group(0)[:160] if m else r.stdout[-200:] + r.stderr[-200:]), "needs-owner naming core.hooksPath" if plant else "done")
        if plant:
            S.ok("%s: %s" % (label, ended), bool(m) and m.group(2) == "needs-owner" and "core.hookspath" in m.group(3).lower(), ended)
        else:
            S.ok("%s: %s" % (label, ended), bool(m) and m.group(2) == "done", ended)


if __name__ == "__main__":
    try:
        for case in (case_tamper, case_quiet, case_stray, case_resume):
            case(ROOT)
    finally:
        with twr.WORLDS_LOCK:
            worlds = list(twr.WORLDS)
        for w in worlds:
            w.stop()
    S.done()
