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
from wave_run_world import ROOT, T, WORLDS, WORLDS_LOCK, line_of, units, world  # noqa: E402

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


CASES = [case_retrying, case_down_retried, case_down_fenced, case_repair, case_repair_follow_up_delivery, case_repair_send_fails, case_repair_rejected_again]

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
