#!/usr/bin/env python3
"""The guard of `fwx wave run` (16.1 T6): lib/fwx/execute/guard.py, called from execute/run.py around every worker.

A fake worker of a harness the guard cannot fence (tests/fake_orca.py `tamper`) changes the shared git setup, or leaves a stray file; the run is read
from its result line and its state. Phase 16's guard decision: a seat that changed the shared git setup (core settings, remotes, hooks path or hooks,
the default or phase ref; not the `branch.<name>.base` lines Orca writes) fences the run (needs-owner, state active, worktree kept, `--resume` goes on); the default ref moved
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
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.realpath(__file__)))
import helpers  # noqa: E402
sys.path.insert(0, os.path.join(helpers.ROOT, "lib"))
from fwx.execute import guard  # noqa: E402
import wave_run_world as twr  # noqa: E402
from test_wave_prepare import task  # noqa: E402

ROOT = helpers.ROOT
S = helpers.Suite()


def drive(root, units, label, seed_default=False):
    """(world, run id or None, the result line's match) of a run of one task (T1) and its review, `units` the fake's per-unit spec."""
    w = twr.world(tasks=[task("T1", 1, ["src/a.py"])], behave={"units": units})
    if seed_default:  # a default branch that has a parent to be reset to
        helpers.git(w.repo, "commit", "-q", "--allow-empty", "-m", "second")
    helpers.git(w.repo, "config", "remote.origin.url", "https://example.test/a.git")  # a remote the snapshot knows, as a worktree's `push -u` needs
    r = w.run(root=root)
    m = twr.line_of(r)
    S.ok("%s: the run ended with a result line" % label, bool(m), "stdout %r stderr %r" % (r.stdout[-300:], r.stderr[-300:]))
    return w, (m.group(1) if m else None), m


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
            S.ok("%s: the run is fenced (state active) and the worker's worktree is still there" % label,
                 w.state(run)["state"] == "active" and os.path.isdir(worktree_of(w, run, "T1")), "state %r" % w.state(run)["state"])
        S.eq("%s: no reviewer was started" % label, [u for u in twr.units(w) if u.startswith("r")], [])


def case_quiet(root):
    for act, label in (("base_only", "branch.<name>.base only"), ("track_only", "branch.<name>.remote and .merge only"), ("default_ff", "default ref fast-forward")):
        w, run, m = drive(root, {"T1": {"tamper": [act]}}, label)
        if m:
            S.ok("%s: run ended %r, want done" % (label, m.group(0)[:200]), m.group(2) == "done")


def config_changes(before, *sets, branches=(), drop=()):
    """What guard.compare names after `sets` ((key, value) pairs of `git config`, a None value unsets) and the deletion of the branches `drop` on a toy repo that has
    origin, a phase branch, master and the branches `branches` and, set before the snapshot, `before`."""
    repo = helpers.toy_repo()
    helpers.git(repo, "branch", "phase")
    for name in branches:
        helpers.git(repo, "branch", name)
    helpers.git(repo, "config", "remote.origin.url", "https://example.test/a.git")
    for key, value in before or ():
        helpers.git(repo, "config", key, value)
    snap = guard.snapshot(repo, "refs/heads/phase", ["refs/heads/master"])
    for key, value in sets:
        helpers.git(repo, "config", *(("--unset", key) if value is None else (key, value)))
    for name in drop:
        helpers.git(repo, "branch", "-D", name)
    return guard.compare(repo, snap)


def case_config(root):
    for label, before, sets, want in (
            ("branch.autoSetupRebase", None, [("branch.autoSetupRebase", "always")], ["git config branch.autosetuprebase changed"]),
            ("branch.<default>.rebase", None, [("branch.master.rebase", "true")], ["git config branch.master.rebase changed"]),
            ("branch.<name>.pushRemote", None, [("branch.x.pushRemote", "https://example.test/b.git")], ["git config branch.x.pushremote changed"]),
            ("branch.<default>.remote and .merge", None, [("branch.master.remote", "."), ("branch.master.merge", "refs/heads/evil")],
             ["git config branch.master.merge changed", "git config branch.master.remote changed"]),
            ("branch.<phase>.merge", None, [("branch.phase.merge", "refs/heads/evil")], ["git config branch.phase.merge changed"]),
            ("branch.<name>.base", None, [("branch.x.base", "master")], []),
            ("new branch.<name>.remote and .merge on origin", None, [("branch.x.remote", "origin"), ("branch.x.merge", "refs/heads/x")], []),
            ("new branch.<name>.remote on a raw url", None, [("branch.x.remote", "https://example.test/evil.git")], ["git config branch.x.remote changed"]),
            ("new branch.<name>.remote on a path", None, [("branch.x.remote", ".")], ["git config branch.x.remote changed"]),
            ("existing branch.<name>.remote edited", [("branch.x.remote", "origin")], [("branch.x.remote", "https://example.test/evil.git")], ["git config branch.x.remote changed"]),
            ):
        S.eq("config %s" % label, config_changes(before, *sets), want)
    pushed = [("branch.x.remote", "origin"), ("branch.x.merge", "refs/heads/x")]
    # Red before the fix: FAIL config existing branch.<name>.merge edited: got ['git config branch.x.merge changed'], want []
    S.eq("config existing branch.<name>.merge edited", config_changes(pushed, ("branch.x.merge", "refs/heads/evil"), branches=["x"]), [])
    S.eq("config existing branch.<name>.remote edited to a known remote", config_changes([("branch.x.remote", "origin"), ("remote.up.url", "https://example.test/c.git")],
                                                                                    ("branch.x.remote", "up"), branches=["x"]), [])
    S.eq("config existing branch.<name>.remote edited to a path", config_changes(pushed, ("branch.x.remote", "."), branches=["x"]), ["git config branch.x.remote changed"])
    S.eq("config the phase branch's .merge edited", config_changes([("branch.phase.merge", "refs/heads/phase")], ("branch.phase.merge", "refs/heads/evil")),
         ["git config branch.phase.merge changed"])
    S.eq("config the default branch's .remote edited to a known remote", config_changes([("branch.master.remote", "origin"), ("remote.up.url", "https://example.test/c.git")],
                                                                                  ("branch.master.remote", "up")), ["git config branch.master.remote changed"])
    # Red before the fix: FAIL config a pushed branch deleted: got ['git config branch.x.merge changed', 'git config branch.x.remote changed'], want []
    S.eq("config a pushed branch deleted", config_changes(pushed, branches=["x"], drop=["x"]), [])
    S.eq("config an existing branch's .remote edited while it exists", config_changes(pushed, ("branch.x.remote", "https://example.test/evil.git"), branches=["x"]),
         ["git config branch.x.remote changed"])
    S.eq("config an existing branch's .merge removed while it exists", config_changes(pushed, ("branch.x.merge", None), branches=["x"]), ["git config branch.x.merge changed"])
    S.eq("config the phase branch's .merge removed", config_changes([("branch.phase.merge", "refs/heads/phase")], ("branch.phase.merge", None)),
         ["git config branch.phase.merge changed"])
    S.eq("config the default branch's .merge removed", config_changes([("branch.master.merge", "refs/heads/master")], ("branch.master.merge", None)),
         ["git config branch.master.merge changed"])


def case_stray(root):
    """The reviewer seat is the close's (a part run reviews nothing), so the part runs, then `wave close` reviews."""
    stray = {"tamper": ["stray"]}

    def closed(units, label):
        w, run, m = drive(root, units, label)
        return w, helpers.fwx(w.cwd, "wave", "close", "--phase", w.part, env=w.env())
    w, r = closed({"r1": [stray, "ok"]}, "reviewer stray file")
    launches = [u for u in twr.units(w) if u == "r1"]
    S.ok("reviewer stray file: %d reviewer launches, want two" % len(launches), len(launches) == 2)
    S.ok("reviewer stray file: the close ended %r, want no closing-review failure" % r.stdout[-200:], "closing review:" not in r.stdout)
    w, r = closed({"r1": [stray, stray]}, "second stray file")
    S.ok("second stray file: the close ended needs-owner (exit 3) naming stray.txt: exit %d, %r" % (r.returncode, r.stdout[-300:]), r.returncode == 3 and "stray.txt" in r.stdout)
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


def case_pause(root):
    """The two guard stops are pauses (heal 13 L1, fix-L1-pause): the run is fenced, not ended, so `--resume` carries on without starting its workers again. Seen red
    on the code before (the stop ended the run needs-owner, `--resume` refused it):
      FAIL: pause git setup: the state stays active: got 'needs-owner', want 'active'
      FAIL: pause git setup: --resume reaches done: exit 1, 'there is nothing to resume'
      FAIL: pause seat: the state stays active: got 'needs-owner', want 'active'
    Controls: a real end (the mechanical limit) still ends needs-owner and `--resume` still refuses it; a NEW stray file after the seat stop stops the resumed run again."""
    w, run, m = drive(root, {"T1": {"tamper": ["remote"]}}, "pause git setup")
    S.eq("pause git setup: the state stays active", w.state(run)["state"] if run else None, "active")
    before = twr.units(w)
    r = w.run("--resume", run or "none", root=root)
    m = twr.line_of(r)
    S.ok("pause git setup: --resume reaches done: exit %d, %r" % (r.returncode, (r.stdout + r.stderr)[-200:]), bool(m) and m.group(2) == "done")
    S.eq("pause git setup: no worker started again", twr.units(w), before)
    stray = {"tamper": ["stray"]}
    w, run, _ = drive(root, {"r1": [stray, stray]}, "pause seat")
    r = helpers.fwx(w.cwd, "wave", "close", "--phase", w.part, env=w.env())
    m = re.search(r"run (\S+) needs-owner", r.stdout)
    if not m:
        S.ok("pause seat: the close stopped needs-owner: %r" % r.stdout[-300:], False)
        return
    run = m.group(1)
    S.eq("pause seat: the state stays active", w.state(run)["state"], "active")
    S.ok("pause seat: the message says how to go on", "--resume %s" % run in r.stdout, r.stdout[-300:])
    before = twr.units(w)
    wt = worktree_of(w, run, "r1")
    helpers.write(wt, "another.txt", "new\n")  # a write the owner never saw
    r2 = w.run("--resume", run, root=root)
    m2 = twr.line_of(r2)
    S.ok("pause seat: a new stray file stops the resumed run again, naming it: %r" % (m2.group(0)[:200] if m2 else r2.stdout[-200:]), bool(m2) and m2.group(2) == "needs-owner" and "another.txt" in m2.group(3))
    os.remove(os.path.join(wt, "another.txt"))
    r3 = w.run("--resume", run, root=root)
    m3 = twr.line_of(r3)
    S.ok("pause seat: with only the file the owner saw, --resume reaches done: exit %d, %r" % (r3.returncode, (r3.stdout + r3.stderr)[-200:]), bool(m3) and m3.group(2) == "done")
    S.eq("pause seat: the reviewer was not started again", twr.units(w), before)
    w = twr.world(tasks=[task("T1", 1, ["BAD"])], recipe=(twr.BAD,), behave={"files": {"T1": {"BAD": "1\n"}}})
    r = w.run(root=root)
    m = twr.line_of(r)
    S.ok("pause control: the mechanical limit ends needs-owner: %r" % r.stdout[-200:], bool(m) and m.group(2) == "needs-owner" and r.returncode == 3)
    if m:
        S.eq("pause control: the state is needs-owner", w.state(m.group(1))["state"], "needs-owner")
        r = w.run("--resume", m.group(1), root=root)
        S.ok("pause control: --resume refuses it: %r" % (r.stdout + r.stderr)[-200:], "nothing to resume" in r.stdout + r.stderr)


def case_pause_live(root):
    """The git-setup pause stops every live worker of the batch (R1 of fix round 3): a worker that planted the change cannot plant it again once the owner undid it.
    T1 changes the remote and settles, T2 is still running: the fence stops T2 (its record kept, `paused`), and the resume sends it a follow-up and carries on to done,
    T2 started once. Seen red on the code before:
      FAIL: pause live: T2 was stopped at the fence: got 'running', want 'stopped'
      FAIL: pause live: --resume reaches done: ..."""
    w = twr.world(tasks=[task("T1", 1, ["src/a.py"]), task("T2", 1, ["src/b.py"])], cap=2, behave={"units": {"T1": {"tamper": ["remote"]}, "T2": "later"}})
    helpers.git(w.repo, "config", "remote.origin.url", "https://example.test/a.git")
    r = w.run(root=root)
    m = twr.line_of(r)
    S.ok("pause live: the run is fenced: %r" % r.stdout[-300:], bool(m) and m.group(2) == "needs-owner")
    if not m:
        return
    run = m.group(1)
    S.ok("pause live: the message says what to do: %r" % m.group(3)[:500], "undo" in m.group(3).lower() and "new baseline" in m.group(3) and "stopped" in m.group(3))
    t2 = [d for d in w.dispatches().values() if d["unit"] == "T2"]
    S.eq("pause live: T2 was stopped at the fence", [d["state"] for d in t2], ["stopped"])
    helpers.git(w.repo, "config", "remote.origin.url", "https://example.test/a.git")  # the owner undoes the change
    helpers.write(w.dir, "go-T2", "")
    r = w.run("--resume", run, root=root)
    m = twr.line_of(r)
    S.ok("pause live: --resume reaches done: exit %d, %r" % (r.returncode, (r.stdout + r.stderr)[-300:]), bool(m) and m.group(2) == "done")
    S.eq("pause live: T2 was started once and sent a follow-up", ([u for u in twr.units(w) if u == "T2"], len([c for c in w.calls() if c.get("send") and "paused" in str(c["send"].get("body"))])), (["T2"], 1))


def case_pause_many(root):
    """A seat that left more than 5 paths: the fence message names every one (R3), and `stray_seen` is dropped once the seat is judged, strays or not (R4). Seen red:
      FAIL: pause many: the message names all 8 paths: got ... 'and 3 more'
      FAIL: pause many: stray_seen is dropped after a clean resume: got {'r1': [...]}"""
    many = {"tamper": ["stray_many"]}
    w, run, _ = drive(root, {"r1": [many, many]}, "pause many")
    r = helpers.fwx(w.cwd, "wave", "close", "--phase", w.part, env=w.env())
    m = re.search(r"run (\S+) needs-owner", r.stdout)
    if not m:
        S.ok("pause many: the close stopped needs-owner: %r" % r.stdout[-300:], False)
        return
    run = m.group(1)
    mf = re.search(r"(\S+stray-r1\.txt)", r.stdout)
    listed = open(mf.group(1), encoding="utf-8").read().split() if mf and os.path.exists(mf.group(1)) else []
    S.ok("pause many: the message names the first paths and the file with all of them: %r" % r.stdout[-500:], "stray0.txt" in r.stdout and "stray4.txt" in r.stdout and "3 more" in r.stdout and bool(mf))
    S.ok("pause many: the progress and the message stay short, stray7 is only in the file: %r" % r.stdout[-300:], "stray7.txt" not in r.stdout and any(x.endswith("stray7.txt") for x in listed))
    S.eq("pause many: the file holds all 8 paths", sorted(x[-10:] for x in listed), ["stray0.txt", "stray1.txt", "stray2.txt", "stray3.txt", "stray4.txt", "stray5.txt", "stray6.txt", "stray7.txt"])
    S.eq("pause many: stray_seen is the full list the file shows", sorted(w.state(run)["stray_seen"]["r1"]), sorted(listed))
    wt = worktree_of(w, run, "r1")
    for i in range(8):
        os.remove(os.path.join(wt, "stray%d.txt" % i))
    r2 = w.run("--resume", run, root=root)
    m2 = twr.line_of(r2)
    S.ok("pause many: a clean resume reaches done: %r" % (r2.stdout + r2.stderr)[-200:], bool(m2) and m2.group(2) == "done")
    S.eq("pause many: stray_seen is dropped after a clean resume", w.state(run).get("stray_seen"), {})


def fenced_two(root, extra=None, **env):
    """T1 (wave 1) changes the remote and settles while T2 (the same wave, cap 2) runs: (world, the result line's match, the run id or None)."""
    behave = {"units": {"T1": {"tamper": ["remote"]}, "T2": "later"}}
    behave.update(extra or {})
    w = twr.world(tasks=[task("T1", 1, ["src/a.py"]), task("T2", 1, ["src/b.py"])], cap=2, behave=behave)
    helpers.git(w.repo, "config", "remote.origin.url", "https://example.test/a.git")
    r = w.run(root=root, **env)
    m = twr.line_of(r)
    return w, m, (m.group(1) if m else None)


def case_pause_cut(root):
    """A cut run whose live worker planted a change: the resume's first run_jobs replays an EARLIER wave under the cut batch's kept baseline, so the fence fires there and the
    cut batch's live worker (T2, wave 2) is not in that batch. Every unreleased worker with no line is stopped (Q1 of fix round 4). Seen red on the code before:
      FAIL: pause cut: T2 was stopped at the fence: got ['running'], want ['stopped']"""
    w = twr.world(tasks=[task("T1", 1, ["src/a.py"]), task("T2", 2, ["src/b.py"])], behave={"units": {"T2": "later"}})
    helpers.git(w.repo, "config", "remote.origin.url", "https://example.test/a.git")
    p = twr.start_run(w, root, FWX_RUN_LIMIT_S=str(60 * twr.T))
    S.ok("pause cut: the first run recorded T2", bool(twr.wait_for(lambda: twr.recorded(w, "T2"))))
    helpers.git(w.repo, "config", "remote.origin.url", "https://example.test/planted.git")  # what T2 planted
    twr.kill_group(p)
    run = w.runs()[0] if w.runs() else ""
    r = w.run("--resume", run, root=root)
    m = twr.line_of(r)
    S.ok("pause cut: the resume is fenced, naming T2: %r" % (r.stdout + r.stderr)[-300:], bool(m) and m.group(2) == "needs-owner" and "T2" in m.group(3))
    S.eq("pause cut: T2 was stopped at the fence", [d["state"] for d in w.dispatches().values() if d["unit"] == "T2"], ["stopped"])
    helpers.git(w.repo, "config", "remote.origin.url", "https://example.test/a.git")
    helpers.write(w.dir, "go-T2", "")
    r = w.run("--resume", run, root=root)
    m = twr.line_of(r)
    S.ok("pause cut: the next resume reaches done: %r" % (r.stdout + r.stderr)[-200:], bool(m) and m.group(2) == "done")


def case_pause_unpause(root):
    """The resume's follow-up to a stopped worker (Q2): Orca answered and did not reopen it -> the job starts again; an error that is no answer (a time-out may have delivered it) ->
    the run ends needs-owner naming the worktree and the old dispatch. Seen red on the code before:
      FAIL: unpause timeout: needs-owner naming the dispatch: got 'done'"""
    for label, extra, want in (("refused", {"send_fail": ["T2"]}, "done"), ("timeout", {"send_timeout": ["T2"]}, "needs-owner")):
        w, m, run = fenced_two(root)
        if not run:
            S.ok("unpause %s: the first run is fenced" % label, False)
            continue
        old = [k for k, d in w.dispatches().items() if d["unit"] == "T2"]
        w.behave.update(extra)
        w.set_behave()
        helpers.write(w.dir, "go-T2", "")
        r = w.run("--resume", run, root=root)
        m = twr.line_of(r)
        got = (m.group(2) if m else None)
        S.ok("unpause %s: the resumed run ends %s: got %r, %r" % (label, want, got, (r.stdout + r.stderr)[-300:]), got == want)
        if want == "needs-owner" and m:
            S.ok("unpause %s: it names the old dispatch and the worktree: %r" % (label, m.group(3)[:400]), old[0] in m.group(3) and "T2" in m.group(3))
            S.eq("unpause %s: T2 was not started again" % label, [u for u in twr.units(w) if u == "T2"], ["T2"])
            S.eq("unpause %s: the state is needs-owner (finish stopped and released the workers)" % label, w.state(run)["state"], "needs-owner")
        if want == "done":
            S.eq("unpause %s: T2 started again" % label, [u for u in twr.units(w) if u == "T2"], ["T2", "T2"])


def case_pause_stop_fails(root):
    """A worker the fence cannot stop (Orca refuses, or does not answer): no fence, the run ends needs-owner through `finish` (it stops and releases every worker) with the git-setup
    message, and `--resume` refuses it (Q3, Q5). Seen red on the code before: the refusal was a fence ('COULD NOT stop') and Orca's down answer replaced the git-setup message:
      FAIL: stop refused: the run ends needs-owner, state needs-owner: got 'active'
      FAIL: stop down: the message names the git change: ... orca: ...runtime_unavailable"""
    for label, fail in (("refused", ["internal", "cannot stop"]), ("down", ["runtime_unavailable", "Orca is restarting"])):
        w, m, run = fenced_two(root, {"stop_fail": {"T2": fail}}, FWX_ORCA_RETRY_S="1", FWX_ORCA_RETRY_POLL_S="0.02")
        ok = bool(m) and m.group(2) == "needs-owner" and "remote.origin.url" in m.group(3) and "T2" in m.group(3)
        S.ok("stop %s: the run ends needs-owner naming the git change and T2: %r" % (label, m.group(0)[:400] if m else None), ok)
        if run:
            S.eq("stop %s: the state is needs-owner, not active" % label, w.state(run)["state"], "needs-owner")
            r = w.run("--resume", run, root=root)
            S.ok("stop %s: --resume refuses it" % label, "nothing to resume" in r.stdout + r.stderr)


if __name__ == "__main__":
    try:
        for case in (case_config, case_tamper, case_quiet, case_stray, case_resume, case_pause, case_pause_live, case_pause_many, case_pause_cut, case_pause_unpause, case_pause_stop_fails):
            case(ROOT)
    finally:
        with twr.WORLDS_LOCK:
            worlds = list(twr.WORLDS)
        for w in worlds:
            w.stop()
    S.done()
