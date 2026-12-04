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

Seen red on 6801f69 before Run.call interrupt propagation and full-exit finish() signal guard:
  FAIL: gate grandchild: sleep grandchild dies within 2.0 s: grandchild pid 11292 still alive after SIGTERM to wave run
  FAIL: revert grandchild: sleep grandchild dies within 2.0 s: grandchild pid 11488 still alive after SIGTERM to wave run
  FAIL: finish signal guard: probe exited 0: rc=-2 stderr='... File ".../lib/fwx/execute/run.py", line 810, in _on_signal\n    raise KeyboardInterrupt\nKeyboardInterrupt\n'
"""
import json
import os
import shlex
import signal
import subprocess
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.realpath(__file__)))
import helpers  # noqa: E402
import test_wave_run as twr  # noqa: E402

ROOT = helpers.ROOT
T = twr.T
SIGNALS = [s for s in (signal.SIGTERM, getattr(signal, "SIGHUP", None), signal.SIGINT) if s is not None]


def _pid_dead(pid):
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return True
    except PermissionError:
        return False
    try:
        with open("/proc/%d/stat" % pid, encoding="utf-8") as f:
            return f.read().rsplit(")", 1)[1].split()[0] == "Z"
    except OSError:
        return True


def _stop_child(p):
    if p is None:
        return
    if p.poll() is None:
        try:
            p.terminate()
            p.wait(timeout=5 * T)
        except (OSError, subprocess.TimeoutExpired):
            if p.poll() is None:
                helpers.deliberate_kill("test_wave_run_signals child cleanup")
                p.kill()
                p.wait()
    for stream in (p.stdout, p.stderr):
        if stream:
            try:
                stream.close()
            except OSError:
                pass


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
        _stop_child(p)
        w.stop()
        for d in (w.dir, w.scene.repo, w.scene.conf, os.path.dirname(w.scene.cwd)):
            helpers.remove(d)


def case_check_grandchild(root, S):
    """SIGTERM to `fwx wave run` during a child `fwx` check (both echo gate path and non-echo revert verify path)
    propagates SIGINT to the child `fwx` so `verify.run_check` kills its check process group and leaves no orphan."""
    for label, flags, findings in (("gate", ("--from", "gate"), ()), ("revert", ("--revert", "X1"), ("X1",))):
        pid_dir = helpers.mkdtemp("fwx-wave-sig-gc-")
        pid_file = os.path.join(pid_dir, "grandchild.pid")
        spawn = "sleep 60 & p=$!; printf '%%d\\n' \"$p\" > %s.tmp && mv %s.tmp %s; wait" % (
            shlex.quote(pid_file), shlex.quote(pid_file), shlex.quote(pid_file))
        cmd = ("if [ -f src/f-X1.txt ]; then exit 0; fi; " + spawn) if findings else spawn
        w = twr.World(tasks=[twr.task("T1", 1, ["src/a.py"])], recipe=(cmd,))
        w.put_done(tasks=("T1",), findings=findings)
        p = None
        gpid = None
        try:
            p = _start_signalable(w, root, *flags, FWX_RUN_LIMIT_S="60")
            appeared = twr.wait_for(lambda: p.poll() is not None or os.path.exists(pid_file), secs=20 * T)
            if os.path.exists(pid_file):
                text = open(pid_file, encoding="utf-8").read().strip()
                if text.isdigit():
                    gpid = int(text)
            S.ok("%s grandchild: check spawned sleep grandchild" % label,
                 bool(appeared) and p.poll() is None and gpid is not None and not _pid_dead(gpid),
                 "gpid=%r poll=%r" % (gpid, p.poll()))
            if gpid is None or p.poll() is not None:
                continue

            p.send_signal(signal.SIGTERM)
            res = twr.finish_run(p, timeout=20 * T)
            S.eq("%s grandchild: exits cleanly with code 1" % label, res.returncode, 1)
            m = twr.line_of(res)
            S.ok("%s grandchild: result line is failed naming SIGTERM" % label,
                 bool(m) and m.group(2) == "failed" and "SIGTERM" in m.group(3),
                 "stdout=%r stderr=%r" % (res.stdout[-300:], res.stderr[-300:]))

            runs = w.runs()
            S.ok("%s grandchild: state.json recorded failed naming SIGTERM" % label,
                 bool(runs) and w.state(runs[-1]).get("state") == "failed"
                 and "SIGTERM" in ((w.state(runs[-1]).get("result") or {}).get("why") or ""),
                 "runs=%r state=%r" % (runs, w.state(runs[-1]) if runs else None))

            if label == "gate":
                terms = w.terminals()
                S.ok("gate grandchild: created sender terminal was closed",
                     bool(terms) and not any(t["open"] for t in terms.values()),
                     "terminals=%r" % terms)

            dead = False
            end = time.monotonic() + 2.0 * helpers.time_scale()
            while time.monotonic() < end:
                if _pid_dead(gpid):
                    dead = True
                    break
                time.sleep(0.05)
            S.ok("%s grandchild: sleep grandchild dies within %.1f s" % (label, 2.0 * helpers.time_scale()), dead,
                 "grandchild pid %r still alive after SIGTERM to wave run" % (gpid,))
        finally:
            if gpid is not None and not _pid_dead(gpid):
                try:
                    helpers.deliberate_kill("test_wave_run_signals grandchild cleanup")
                    os.kill(gpid, signal.SIGKILL)
                except OSError:
                    pass
            _stop_child(p)
            w.stop()
            for d in (pid_dir, w.dir, w.scene.repo, w.scene.conf, os.path.dirname(w.scene.cwd)):
                helpers.remove(d)


def case_finish_signal_guard(root, S):
    """`drive()` ignores SIGTERM, SIGHUP, and SIGINT before `finish()` through `r.save()` on all exit paths
    (normal done, KeyboardInterrupt/second SIGINT, and fenced), then restores all previous handlers."""
    probe = r"""
import json, os, shutil, signal, sys, tempfile
sys.path.insert(0, %r)
from fwx.execute import run as run_mod

top = tempfile.mkdtemp(prefix="fwx-sig-guard-")
try:
    part = os.path.join(top, "part")
    os.makedirs(part, exist_ok=True)
    run_mod.runs_folder = lambda _t: os.path.join(top, "runs")
    run_mod.config.main_checkout = lambda _t: top
    run_mod.config.repo_checkout = lambda _t: top
    run_mod.record_end = lambda r, st, why: None

    sigs = [s for s in (signal.SIGTERM, getattr(signal, "SIGHUP", None), signal.SIGINT) if s is not None]
    for s in sigs:
        signal.signal(s, signal.default_int_handler if s == signal.SIGINT else signal.SIG_DFL)
    before = {s: signal.getsignal(s) for s in sigs}

    results = {}
    for mode in ("done", "interrupt", "fenced"):
        seen = {"called": False, "all_ign": False, "survived_signals": False}

        def fake_execute(self, _mode=mode):
            if _mode == "done":
                return "ok"
            if _mode == "interrupt":
                raise KeyboardInterrupt
            raise run_mod.Fenced("terminal closed")

        def fake_finish(r, st, folder, status, why, _seen=seen):
            _seen["called"] = True
            _seen["all_ign"] = all(signal.getsignal(s) == signal.SIG_IGN for s in sigs)
            for s in sigs:
                os.kill(os.getpid(), s)
            _seen["survived_signals"] = True
            return {"kept": [], "removed": [], "leftover": []}

        run_mod.Run.execute = fake_execute
        run_mod.finish = fake_finish
        args = {"run": "01-alpha-0000000-" + mode, "branch": "phase", "part_dir": part, "plane": "session",
                "cap": 1, "base": "0" * 40, "waves": []}
        status, line, kept = run_mod.drive(args, top, {})
        st_path = os.path.join(top, "runs", args["run"], "state.json")
        st = json.load(open(st_path, encoding="utf-8"))
        after = {s: signal.getsignal(s) for s in sigs}
        results[mode] = {
            "status": status, "state": st.get("state"), "why": (st.get("result") or {}).get("why"),
            "finish_called": seen["called"], "all_ign": seen["all_ign"], "survived": seen["survived_signals"],
            "restored": after == before,
        }
    print(json.dumps(results))
finally:
    shutil.rmtree(top, ignore_errors=True)
""" % (os.path.join(root, "lib"),)
    res = subprocess.run([sys.executable, "-c", probe], env=helpers.clean_env(), capture_output=True, text=True, timeout=20 * T)
    S.ok("finish signal guard: probe exited 0", res.returncode == 0,
         "rc=%d stderr=%r" % (res.returncode, res.stderr[-400:]))
    if res.returncode != 0:
        return
    data = json.loads(res.stdout.strip().splitlines()[-1])
    for mode, want_status, want_state, want_finish in (
        ("done", "done", "done", True),
        ("interrupt", "failed", "failed", True),
        ("fenced", "needs-owner", "active", False),
    ):
        row = data[mode]
        S.eq("finish signal guard (%s): status and persisted state" % mode,
             (row["status"], row["state"], row["finish_called"]), (want_status, want_state, want_finish))
        if want_finish:
            S.ok("finish signal guard (%s): SIGTERM/SIGHUP/SIGINT ignored and survived in finish()" % mode,
                 row["all_ign"] and row["survived"], "row=%r" % row)
        S.ok("finish signal guard (%s): previous handlers restored after drive()" % mode, row["restored"], "row=%r" % row)


def case_all_signals(root, S):
    for sig in SIGNALS:
        case_signal(root, S, sig)
    case_check_grandchild(root, S)
    case_finish_signal_guard(root, S)


if __name__ == "__main__":
    s = helpers.Suite()
    if not os.path.isdir("/proc"):
        s.not_run("no /proc: cleanup cannot tell a live agent from a stale lock")
    case_all_signals(ROOT, s)
    mutants = [
        ("removing signal handler install makes SIGTERM fail",
         "prev[s] = signal.signal(s, _on_signal)", "pass",
         case_signal, (signal.SIGTERM,), "SIGTERM: exits cleanly with code 1"),
        ("removing SIGINT propagation in Run.call leaks check grandchild",
         "p.send_signal(signal.SIGINT)", "pass",
         case_check_grandchild, (), "gate grandchild: sleep grandchild dies within"),
        ("removing SIG_IGN guard before finish() lets signals abort cleanup",
         "signal.signal(s, signal.SIG_IGN)", "pass",
         case_finish_signal_guard, (), "finish signal guard: probe exited 0"),
    ]
    for label, old, new, fn, extra, needle in mutants:
        tree = twr.mutant_tree("lib/fwx/execute/run.py", old, new)
        try:
            m = helpers.FirstFail(lambda f, needle=needle: needle in f)
            m.run(fn, tree, m, *extra)
            s.ok("control: %s" % label, bool(m.fails),
                 "the mutant passed all %d checks" % m.checks)
            s.ok("control: fails with %r" % needle, any(needle in f for f in m.fails),
                 "FAILs: %s" % "; ".join(f[:140] for f in m.fails[:3]))
        finally:
            helpers.remove(tree)
    s.done()
