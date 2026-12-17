#!/usr/bin/env python3
"""`fwx wave run` under an Orca that fails for a while, and a rejected report that goes back to its own worker (heal 13, lane L1: D1 and D2;
lib/fwx/execute/orca.py `retrying`, execute/run.py `repair`). The toy world and its fake `orca` are wave_run_world.py's and fake_orca.py's
(`down_shows`, a `send` that reopens a released worker, `send_fail`).

D1 (a transient Orca error never ends a run `failed`), seen red on the code before it:
  FAIL: down: the run goes on to done: got "run <id> failed: orca: orca orchestration worker-show failed (exit 1): runtime_unavailable: Orca is restarting", want done
  FAIL: down past the bound: the run is fenced, needs-owner, exit 3: got 'failed', want 'needs-owner'
D2 (a report rejected for its `outside` list is rewritten by the same worker), seen red on the code before it:
  FAIL: repair: one worker, started once: got ['T1', 'T1'], want ['T1']
  FAIL: repair: no worktree of attempt 2: got ['T1', 'T1-a2'] ...
"""
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.realpath(__file__)))
import helpers  # noqa: E402
from test_wave_prepare import task  # noqa: E402
sys.path.insert(0, os.path.join(os.path.dirname(os.path.realpath(__file__)), "..", "lib"))
from wave_run_world import ORCH, ROOT, T, WORLDS, WORLDS_LOCK, finish_run, kill_group, line_of, recorded, start_run, units, wait_for, world  # noqa: E402
import time  # noqa: E402

s = helpers.Suite()
FAST = {"FWX_ORCA_RETRY_POLL_S": "0.02"}


def case_retrying(root, S):
    """`orca.retrying` asks again only for a transient fault: `not_found` (not transient) is raised at the first attempt; a transient one passes after 2 tries; a retry-less call (a run
    that is ending) makes one attempt. Negative control: the same transient error with the bound spent raises OrcaDown."""
    from fwx.execute import orca
    os.environ["FWX_ORCA_RETRY_S"], os.environ["FWX_ORCA_RETRY_POLL_S"] = "5", "0.01"
    calls = []

    def flaky(n, why):
        def attempt():
            calls.append(1)
            if len(calls) <= n:
                raise orca.OrcaError(why)
            return "ok"
        return attempt
    S.eq("retrying: a transient fault is asked again", (orca.retrying(flaky(2, "worker-show failed: runtime_unavailable: Orca is restarting")), len(calls)), ("ok", 3))
    del calls[:]
    try:
        orca.retrying(flaky(2, "worker-show failed: selector_not_found: no such dispatch"))
        got = "no error"
    except orca.OrcaError as e:
        got = (type(e).__name__, len(calls))
    S.eq("retrying: another error is raised at the first attempt", got, ("OrcaError", 1))
    del calls[:]
    try:
        orca.retrying(flaky(2, "runtime_unavailable"), retry=False)
    except orca.OrcaError:
        pass
    S.eq("retrying: retry=False makes one attempt", len(calls), 1)
    os.environ["FWX_ORCA_RETRY_S"] = "0.05"
    try:
        orca.retrying(flaky(10 ** 6, "connection refused"))
        got = "no error"
    except orca.OrcaDown as e:
        got = "OrcaDown"
    S.eq("retrying: past the bound OrcaDown", got, "OrcaDown")
    del os.environ["FWX_ORCA_RETRY_S"], os.environ["FWX_ORCA_RETRY_POLL_S"]


def case_down_retried(root, S):
    """Orca answers `runtime_unavailable` to the first 6 `worker-show` calls (it is restarting): the poll loop asks again, the worker's result is judged."""
    w = world(tasks=[task("T1", 1, ["src/a.py"])], behave={"down_shows": 6, "units": {"T1": "ok"}})
    r = w.run(root=root, FWX_ORCA_RETRY_S=str(60 * T), **FAST)
    m = line_of(r)
    S.ok("down: the run goes on to done", bool(m) and m.group(2) == "done", "got %r %r" % (r.stdout[-300:], r.stderr[-200:]))
    S.eq("down: the 6 refusals were all asked, then a normal answer", len([c for c in w.calls() if c.get("refused") == "runtime_unavailable"]), 6)
    S.eq("down: T1 started once", units(w), ["T1"])


def case_down_fenced(root, S):
    """Orca stays down past the bound (FWX_ORCA_RETRY_S): the run is fenced, not failed: needs-owner, exit 3, state `active`, the worker kept (not released);
    after Orca is back `--resume` polls the recorded worker and ends done without starting it again."""
    w = world(tasks=[task("T1", 1, ["src/a.py"])], behave={"down_shows": 10 ** 6, "units": {"T1": "ok"}})
    r = w.run(root=root, FWX_ORCA_RETRY_S="1", **FAST)
    m = re.search(r"run (\S+) needs-owner: .*--resume ([^`\s]+)", r.stdout.strip().splitlines()[-1] if r.stdout.strip() else "")
    S.ok("down past the bound: the run is fenced, needs-owner, exit 3", bool(m) and m.group(1) == m.group(2) and r.returncode == 3, "got %d %r %r" % (r.returncode, r.stdout[-300:], r.stderr[-200:]))
    if not m:
        return
    run = m.group(1)
    st = w.state(run)
    S.eq("down past the bound: state stays active, the worker is kept", (st["state"], [x["released"] for x in st["workers"].values()]), ("active", [False]))
    w.behave["down_shows"] = 0
    w.set_behave()
    r2 = w.run("--resume", run, root=root, **FAST)
    m2 = line_of(r2)
    S.ok("down past the bound: --resume carries on to done", bool(m2) and m2.group(2) == "done", "got %r %r" % (r2.stdout[-300:], r2.stderr[-200:]))
    S.eq("down past the bound: T1 was not started again", units(w), ["T1"])


def case_repair(root, S):
    """T1's first report has a malformed `outside` item (rejected): the rejection note goes to the same worker as a follow-up (the fake reopens it with a new dispatch id),
    which rewrites the report: no second worker, no worktree of attempt 2, the new dispatch is released at the end."""
    w = world(tasks=[task("T1", 1, ["src/a.py"])], behave={"units": {"T1": ["bad-outside", "ok"]}})
    r = w.run(root=root)
    m = line_of(r)
    S.ok("repair: the run is done", bool(m) and m.group(2) == "done", "got %r %r" % (r.stdout[-300:], r.stderr[-200:]))
    S.eq("repair: one worker, started once", units(w), ["T1"])
    if not m:
        return
    st = w.state(m.group(1))
    S.eq("repair: one worker record, one worktree", (sorted(st["workers"]), len(st["worktrees"])), (["T1/1"], 1))
    sends = [c for c in w.calls() if c.get("reopened")]
    S.eq("repair: one follow-up, to the first dispatch, carrying the rejection note", (len(sends), "outside item 1" in (sends[0]["send"]["body"] if sends else "")), (1, True))
    rec = st["workers"]["T1/1"]
    S.ok("repair: the record holds the new dispatch, released", len(sends) == 1 and rec["dispatch"] == sends[0]["reopened"] and rec["released"] is True, "rec %r" % rec)
    S.ok("repair: every dispatch is released", all(d["released"] for d in w.dispatches().values()))
    S.eq("repair: the repaired report was judged and merged", helpers.git(w.cwd, "log", "--format=%s", "--grep", "work T1").strip(), "work T1")


def case_repair_follow_up_delivery(root, S):
    """Orca answers `delivery: follow_up` (a settled worker not yet released) with a new dispatch id: the repair takes it like `reopened`. Unit: follow_up accepts
    both deliveries and raises for another delivery or an unchanged dispatch id (the run then relaunches).
    Seen red on the code before it: FAIL: follow_up delivery: the repair, no second worker: got ['T1', 'T1'], want ['T1']"""
    w = world(tasks=[task("T1", 1, ["src/a.py"])], behave={"units": {"T1": ["bad-outside", "ok"]}, "delivery": "follow_up"})
    r = w.run(root=root)
    m = line_of(r)
    S.ok("follow_up delivery: the run is done", bool(m) and m.group(2) == "done", "got %r %r" % (r.stdout[-300:], r.stderr[-200:]))
    S.eq("follow_up delivery: the repair, no second worker", units(w), ["T1"])
    from fwx.execute import orca
    real = orca.result
    try:
        for delivery, new, want in (("reopened", "ctx_2", "ctx_2"), ("follow_up", "ctx_2", "ctx_2"), ("queued", "ctx_2", None), ("follow_up", "ctx_1", None), ("follow_up", None, None)):
            orca.result = lambda *a, d=delivery, n=new: dict({"delivery": d}, **({"dispatchId": n} if n else {}))
            try:
                got = orca.follow_up("t", "ctx_1", "s", "f")
            except orca.OrcaError:
                got = None
            S.eq("follow_up: %s with %s" % (delivery, new), got, want)
    finally:
        orca.result = real


def case_repair_send_fails(root, S):
    """The follow-up is refused (the worker is gone): the run falls back to today's relaunch, a new worker in a new worktree."""
    w = world(tasks=[task("T1", 1, ["src/a.py"])], behave={"units": {"T1": ["bad-outside", "ok"]}, "send_fail": ["T1"]})
    r = w.run(root=root)
    m = line_of(r)
    S.ok("send fails: the run is done", bool(m) and m.group(2) == "done", "got %r %r" % (r.stdout[-300:], r.stderr[-200:]))
    S.eq("send fails: the relaunch started a second T1", units(w), ["T1", "T1"])
    starts = w.starts()
    S.ok("send fails: the relaunch carries the rejection note", len(starts) == 2 and "outside item 1" in starts[1]["spec"])


def case_repair_rejected_again(root, S):
    """The repair's report is rejected again: one repair per unit, then today's relaunch (a new worker), whose good report is merged."""
    w = world(tasks=[task("T1", 1, ["src/a.py"])], behave={"units": {"T1": ["bad-outside", "bad-outside", "ok"]}})
    r = w.run(root=root)
    m = line_of(r)
    S.ok("rejected twice: the run is done", bool(m) and m.group(2) == "done", "got %r %r" % (r.stdout[-300:], r.stderr[-200:]))
    S.eq("rejected twice: one repair, then one relaunch", (len([c for c in w.calls() if c.get("reopened")]), units(w)), (1, ["T1", "T1"]))


def _resume_after_repair(root, S, label, behave_t1, want_units):
    """T1 (wave 1) is repaired (or repaired and relaunched), the run is cut while T2 (wave 2) works, then `--resume`: it goes on to done and starts no worker the state held."""
    w = world(tasks=[task("T1", 1, ["src/a.py"]), task("T2", 2, ["src/b.py"])], behave={"units": {"T1": behave_t1, "T2": "later"}})
    p = start_run(w, root, FWX_RUN_LIMIT_S=str(60 * T))
    wait_for(lambda: recorded(w, "T2") or p.poll() is not None, secs=60 * T)
    kill_group(p)
    run = w.runs()[0] if w.runs() else ""
    helpers.write(w.dir, "go-T2", "")
    r = w.run("--resume", run, root=root, FWX_RUN_LIMIT_S=str(60 * T))
    m = line_of(r)
    S.ok("%s: the resumed run goes on to done" % label, bool(m) and m.group(2) == "done" and m.group(1) == run, "got %r %r" % (r.stdout[-300:], r.stderr[-300:]))
    S.eq("%s: no worker the state held is started again" % label, units(w), want_units)


def case_resume_repair(root, S):
    """A resume after a report repair (review F1). The journal holds two `wave report` calls for one worker record: the rejection and the repaired report. Seen red on the code before the fix:
      equal lines:  FAIL: resume repair (equal lines): no worker the state held is started again: got ['T1', 'T2', 'T1'], want ['T1', 'T2']
      other lines:  FAIL: resume repair (other lines): the resumed run goes on to done: got '... failed: the journal of run ... it cannot be resumed'
      rejected again: FAIL: resume repair (rejected again): the resumed run goes on to done: got '... failed: executor T1 returned a report that was rejected ...'"""
    _resume_after_repair(root, S, "resume repair (equal lines)", ["bad-outside", "ok"], ["T1", "T2"])
    _resume_after_repair(root, S, "resume repair (other lines)", ["bad-outside", {"mode": "ok", "commits": 2}], ["T1", "T2"])
    _resume_after_repair(root, S, "resume repair (rejected again)", ["bad-outside", "bad-outside", "ok"], ["T1", "T1", "T2"])


def case_repair_refused_not_marked(root, S):
    """A follow-up Orca answered and refused (the worker is gone) leaves the unit unrepaired (review G-F4): the relaunch's own rejection then ends the run, with no third worker.
    Seen red: FAIL: repair refused: only T1 and its relaunch: got ['T1', 'T1', 'T1'], want ['T1', 'T1']"""
    w = world(tasks=[task("T1", 1, ["src/a.py"])], behave={"units": {"T1": ["bad-outside", "bad-outside", "ok"]}, "send_fail": ["T1"]})
    r = w.run(root=root)
    m = line_of(r)
    S.eq("repair refused: only T1 and its relaunch", units(w), ["T1", "T1"])
    S.ok("repair refused: the run ends failed on the rejection", bool(m) and m.group(2) == "failed" and "rejected" in m.group(3), "got %r" % r.stdout[-300:])


def case_ending_asks_once(root, S):
    """The end mail of a run asks Orca once (review F6): with every status send answering runtime_unavailable the run still ends at once, not after FWX_ORCA_RETRY_S.
    Seen red: FAIL: ending: the end mail does not wait out the retry bound: got 20+ s, want under 10"""
    w = world(tasks=[task("T1", 1, ["src/a.py"])], behave={"status_down": True})
    t0 = time.time()
    r = w.run("--orchestrator", ORCH, root=root, FWX_ORCA_RETRY_S="20", FWX_ORCA_RETRY_POLL_S="0.5")
    took = time.time() - t0
    m = line_of(r)
    S.ok("ending: the run is done", bool(m) and m.group(2) == "done", "got %r %r" % (r.stdout[-300:], r.stderr[-200:]))
    S.ok("ending: the end mail does not wait out the retry bound: got %.0f s, want under %d" % (took, 12 * T), took < 12 * T)


def case_steer_down(root, S):
    """Orca down past the bound during `steer`'s peek is OrcaDown, a fenced run that says so, not a closed terminal (review G-F7).
    Seen red: FAIL: steer down: the stop names Orca, not the terminal: got 'the run's terminal term_1 was closed ...'"""
    w = world(tasks=[task("T1", 1, ["src/a.py"])], behave={"units": {"T1": "hang"}, "down_check": 1})
    r = w.run("--orchestrator", ORCH, root=root, FWX_ORCA_RETRY_S="1", FWX_ORCA_RETRY_POLL_S="0.05")
    last = r.stdout.strip().splitlines()[-1] if r.stdout.strip() else ""
    S.ok("steer down: the stop names Orca, not the terminal: got %r" % last[:200], "did not answer" in last and "was closed" not in last, last)
    S.eq("steer down: fenced (exit 3)", r.returncode, 3)


def case_worktree_list_retried(root, S):
    """`worktree_list` is asked again while Orca restarts (review G-F9). Seen red: FAIL: worktree list: asked again: raised OrcaError runtime_unavailable"""
    from fwx.execute import orca
    real, n = orca.result, [0]

    def flaky(*a):
        n[0] += 1
        if n[0] < 3:
            raise orca.OrcaError("orca worktree list failed (exit 1): runtime_unavailable: Orca is restarting")
        return {"worktrees": [{"path": "p"}]}
    os.environ["FWX_ORCA_RETRY_S"], os.environ["FWX_ORCA_RETRY_POLL_S"] = "5", "0.01"
    orca.result = flaky
    try:
        got = orca.worktree_list()
    except orca.OrcaError as e:
        got = "raised %s" % e
    finally:
        orca.result = real
        del os.environ["FWX_ORCA_RETRY_S"], os.environ["FWX_ORCA_RETRY_POLL_S"]
    S.eq("worktree list: asked again", (got, n[0]), ([{"path": "p"}], 3))


def case_kept_gap(root, S):
    """A rejection that a later merged report of the same unit superseded is no gap in the part report (review O-F11); an unsuperseded one stays.
    Seen red: FAIL: kept: the superseded rejection is no gap: got ['executor T1 returned a report that was rejected: x'], want []"""
    from fwx.execute import integrate
    gap = "executor T1 returned a report that was rejected: x"
    stop = {"step": "report", "args": {"unit": "T1"}, "result": {"next": "stop", "gap": gap, "rejected": "x"}}
    good = {"step": "report", "args": {"unit": "T1"}, "result": {"next": "merge", "branch": "b", "outside": []}}
    S.eq("kept: the superseded rejection is no gap", integrate._kept("/t", [stop, good], head="")["gaps"], [])
    S.eq("kept: a rejection nothing superseded stays (control)", integrate._kept("/t", [stop], head="")["gaps"], [gap])


def case_resume_unknown_dispatch(root, S):
    """A resumed run whose recorded worker Orca no longer knows ends needs-owner, not failed (review O-F7). Seen red: FAIL: unknown dispatch: needs-owner: got 'failed'"""
    w = world(tasks=[task("T1", 1, ["src/a.py"])], behave={"down_shows": 10 ** 6, "units": {"T1": "ok"}})
    r = w.run(root=root, FWX_ORCA_RETRY_S="1", FWX_ORCA_RETRY_POLL_S="0.02")
    m = re.search(r"run (\S+) needs-owner", r.stdout)
    if not m:
        S.ok("unknown dispatch: the first run is fenced", False, "got %r" % r.stdout[-300:])
        return
    run = m.group(1)
    w.behave["down_shows"] = 0
    w.set_behave()
    w.edit_fake_state(lambda d: d["dispatches"].clear())
    r2 = w.run("--resume", run, root=root)
    m2 = line_of(r2)
    S.ok("unknown dispatch: needs-owner, naming the dispatch: got %r" % (m2.group(2) if m2 else r2.stdout[-200:]), bool(m2) and m2.group(2) == "needs-owner" and "dispatch" in m2.group(3), "got %r" % r2.stdout[-300:])


CASES = [case_retrying, case_down_retried, case_down_fenced, case_repair, case_repair_follow_up_delivery, case_repair_send_fails, case_repair_rejected_again, case_resume_repair, case_repair_refused_not_marked, case_ending_asks_once, case_steer_down, case_worktree_list_retried, case_kept_gap, case_resume_unknown_dispatch]

if __name__ == "__main__":
    try:
        picked = [c for c in CASES if not sys.argv[1:] or c.__name__ in sys.argv[1:]]
        s.ok("the cases named exist -> %d of %r" % (len(picked), sys.argv[1:]), len(picked) == (len(sys.argv[1:]) or len(CASES)))
        for case in picked:
            case(ROOT, s)
    finally:
        with WORLDS_LOCK:
            worlds = list(WORLDS)
        for w in worlds:
            w.stop()
    s.done()
