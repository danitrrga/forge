#!/usr/bin/env python3
"""Signal handling in `fwx wave run` (SIGTERM, SIGHUP, SIGINT): lib/fwx/execute/run.py `drive()`.

Reuses World and fake_orca helpers from tests/test_wave_run.py without modifying it. Each signal is sent to a live
`fwx wave run` subprocess holding an active worker and a created sender terminal; the run must exit 1 cleanly, stop and
release every active dispatch, close its sender terminal, and persist `state == "failed"` with `why` naming the signal.

Seen red on unfixed execute/run.py (7b560c1):
  FAIL: SIGTERM: exits cleanly with code 1: got -15, want 1
  FAIL: SIGTERM: dispatch ctx_1 received worker-stop then worker-release: got [], want ['worker-stop', 'worker-release']
  FAIL: SIGTERM: created sender terminal was closed: terminals={'term_1': {'title': 'fwx run ...', 'worktree': '...', 'open': True}}
  FAIL: SIGTERM: state.json state is failed: got 'active', want 'failed'
  FAIL: SIGTERM: state.json why names SIGTERM: result=None
  FAIL: SIGHUP: exits cleanly with code 1: got -1, want 1
  FAIL: SIGHUP: dispatch ctx_1 received worker-stop then worker-release: got [], want ['worker-stop', 'worker-release']
  FAIL: SIGHUP: created sender terminal was closed: terminals={'term_1': {'title': 'fwx run ...', 'worktree': '...', 'open': True}}
  FAIL: SIGHUP: state.json state is failed: got 'active', want 'failed'
  FAIL: SIGHUP: state.json why names SIGHUP: result=None
  FAIL: SIGINT: exits cleanly with code 1: got -2, want 1
  FAIL: SIGINT: state.json state is failed: got 'active', want 'failed'
  FAIL: SIGINT: state.json why names SIGINT: result=None

Control (mutant removing the signal handler install in run.py `drive()`):
  FAIL: SIGTERM: exits cleanly with code 1: got -15, want 1
"""
import os
import signal
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.realpath(__file__)))
import helpers  # noqa: E402
import test_wave_run as twr  # noqa: E402

ROOT = helpers.ROOT
T = twr.T
SIGNALS = [s for s in (signal.SIGTERM, getattr(signal, "SIGHUP", None), signal.SIGINT) if s is not None]


def _start_signalable(w, root, *flags, **env):
    """Launch `fwx wave run` with SIGINT/SIGHUP/SIGTERM un-ignored in the child so signals always reach it."""
    saved = {}
    for sig in SIGNALS:
        cur = signal.getsignal(sig)
        if cur == signal.SIG_IGN:
            saved[sig] = cur
            signal.signal(sig, signal.default_int_handler if sig == signal.SIGINT else signal.SIG_DFL)
    try:
        return twr.start_run(w, root, *flags, **env)
    finally:
        for sig, prev in saved.items():
            signal.signal(sig, prev)


def case_signal(root, S, sig):
    name = signal.Signals(sig).name
    w = twr.World(tasks=[twr.task("T1", 1, ["src/a.py"])], behave={"units": {"T1": "hang"}})
    p = None
    try:
        p = _start_signalable(w, root, FWX_RUN_LIMIT_S="60")
        started = twr.wait_for(
            lambda: p.poll() is not None or (
                w.runs()
                and any(x.get("dispatch") for x in w.state(w.runs()[0])["workers"].values())
                and any(t.get("open") for t in w.terminals().values())
            ),
            secs=20 * T,
        )
        S.ok("%s: run started an active worker and sender terminal" % name,
             bool(started) and p.poll() is None,
             "poll=%r runs=%r terminals=%r" % (p.poll(), w.runs(), w.terminals()))
        if not started or p.poll() is not None:
            return
        run = w.runs()[0]
        dispatches = [x["dispatch"] for x in w.state(run)["workers"].values() if x.get("dispatch")]
        S.ok("%s: at least one active dispatch in state.json" % name, bool(dispatches), "workers=%r" % w.state(run)["workers"])

        p.send_signal(sig)
        res = twr.finish_run(p, timeout=20 * T)
        S.eq("%s: exits cleanly with code 1" % name, res.returncode, 1)
        m = twr.line_of(res)
        S.ok("%s: result line is failed naming %s" % (name, name),
             bool(m) and m.group(2) == "failed" and name in m.group(3),
             "stdout=%r stderr=%r" % (res.stdout[-300:], res.stderr[-300:]))

        calls = w.calls()
        for did in dispatches:
            ops = [c["argv"][1] for c in calls if c.get("dispatch") == did and c["argv"][:2] in (["orchestration", "worker-stop"], ["orchestration", "worker-release"])]
            S.eq("%s: dispatch %s received worker-stop then worker-release" % (name, did), ops, ["worker-stop", "worker-release"])
            S.ok("%s: dispatch %s marked released" % (name, did), bool((w.dispatches().get(did) or {}).get("released")),
                 "dispatch=%r" % w.dispatches().get(did))

        terms = w.terminals()
        S.ok("%s: created sender terminal was closed" % name,
             bool(terms) and not any(t["open"] for t in terms.values())
             and any(c["argv"][:2] == ["terminal", "close"] for c in calls),
             "terminals=%r" % terms)

        st = w.state(run)
        why = (st.get("result") or {}).get("why") or ""
        S.eq("%s: state.json state is failed" % name, st.get("state"), "failed")
        S.ok("%s: state.json why names %s" % (name, name), name in why, "result=%r" % st.get("result"))
    finally:
        w.stop()
        for d in (w.dir, w.scene.repo, w.scene.conf, os.path.dirname(w.scene.cwd)):
            helpers.remove(d)


def case_all_signals(root, S):
    for sig in SIGNALS:
        case_signal(root, S, sig)


if __name__ == "__main__":
    s = helpers.Suite()
    if not os.path.isdir("/proc"):
        s.not_run("no /proc: cleanup cannot tell a live agent from a stale lock")
    case_all_signals(ROOT, s)
    tree = twr.mutant_tree("lib/fwx/execute/run.py", "prev[s] = signal.signal(s, _on_signal)", "pass")
    try:
        needle = "SIGTERM: exits cleanly with code 1"
        m = helpers.FirstFail(lambda f: needle in f)
        m.run(case_signal, tree, m, signal.SIGTERM)
        s.ok("control: removing signal handler install makes SIGTERM fail", bool(m.fails),
             "the mutant passed all %d checks" % m.checks)
        s.ok("control: fails with %r" % needle, any(needle in f for f in m.fails),
             "FAILs: %s" % "; ".join(f[:140] for f in m.fails[:3]))
    finally:
        helpers.remove(tree)
    s.done()
