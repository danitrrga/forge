#!/usr/bin/env python3
"""`fwx wave run`, part spawn of test_wave_run.py: the run's terminals, the own terminal, a fenced consumer, nested runs, the workers' worktrees (lib/fwx/commands/wave.py, execute/run.py, execute/orca.py, execute/cleanup.py).

The toy world, its fake `orca` and the helpers are wave_run_world.py's; the rest of what the former single file said:

The command runs against a fake `orca` (tests/fake_orca.py) on a PATH of its own, which records every call with the Orca variables it
carried, refuses `worker-release` of a dispatch that is not settled (`dispatch_inactive`, as Orca does) and the creation flags beside
`--worktree path:`, and plays each worker at `worker-start`: it commits in the worktree and writes its report as an executor does. The
toy repos are test_wave_prepare.py's. Nothing here reads the real HOME, the real Orca or a real project.

Seen red before the code existed (python3 tests/test_wave_run.py, first lines; `fwx wave run` was not a verb):
  FAIL: loop: exit: got 2, want 0 (stderr 'fwx wave: unknown verb: run' ...)
  FAIL: loop: stdout is the result line: got '', want 'run <id> done: ...'

Orchestrator steering (`--orchestrator`; case_steer*; Orca 1.4.273 live probe), seen red on the code before it, each case's docstring has its lines:
  FAIL: a question reaches the orchestrator once -> 0 sends over many ticks: got 0, want 1
  FAIL: lines: the run is done -> usage: fwx wave run --part-dir D ...
  FAIL: unreachable: needs-owner naming the address, exit 3 -> exit 2, got ''
  FAIL: refusals: --plane factory: stderr names the orchestrator: stderr 'usage: fwx wave run ...'

Visible runs (case_own_terminal, case_fenced), seen red on the code before them (the first lines):
  FAIL: own terminal (success): no terminal was created -> got ['term_8']: got ['term_8'], want []
  FAIL: own terminal (success): run-create names the terminal of the environment: got ['term_8'], want ['term_ext']
  FAIL: fenced: the run stops needs-owner naming its closed terminal: got '... run <id> failed: orca: orca orchestration worker-start failed (exit 1): consumer_fenced: ...'
  FAIL: fenced: exit 3 -> exit 1: got 1, want 3
"""
import json
import os
import re
import subprocess
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.realpath(__file__)))
import helpers  # noqa: E402
from test_wave_prepare import task  # noqa: E402
from wave_run_world import (ORCH, ROOT, T, WORLDS, WORLDS_LOCK, creates, flag_of, kill_group, line_of, seed_phase_row, start_run, units, wait_for, world)  # noqa: E402
from fwx import sysutil  # noqa: E402
from fwx.execute import orca as orca_mod  # noqa: E402

s = helpers.Suite()


def case_nested(root, S):
    """A workspace whose code lives in nested repos (DTC-64): a part runs in the repo it names, with that repo's worktrees, branch and checks,
    and everything fwx keeps is the workspace's. Seen red on the code before it (python3 tests/test_wave_run.py):
      FAIL: nested: the run is done: got 'run <id> failed: git worktree add <ws>/.claude/worktrees/<id>-T1 failed: fatal: invalid reference: <sha>'
      FAIL: nested: `wave remove` from a worktree of repo b removes repo a's leftover worktree: exit 2, 'run <id> does not end in -<sha>-<n> of a commit of this repository'
    `wave --run R` from the workspace root (resolved the run's branch in the workspace, not in repo a), seen red before it read the run's checkout:
      FAIL: nested: `wave --run R` from the workspace root reads the gate of repo a's branch: gate 'fail', why '': got (1, 'fail'), want (0, 'pass')
    The run's recorded checkout gone fell back to the workspace repo and read its branch:
      FAIL: nested: `wave --run R` with the run's checkout gone: gate 'fail', why 'branch phase not found': got (1, 'fail', 'branch phase not found'), want (1, 'fail', 'checkout <tmp>/a-gone not found')"""
    checks = {"a": ["test -f MARK_A"], "b": ["test -f MARK_B"]}
    w = world(nested=checks, tasks=[task("T1", 1, ["src/a.py"])])
    sc = w.scene
    a, b, ws = sc.nested["a"], sc.nested["b"], sc.repo
    r = w.run(root=root)
    m = line_of(r)
    S.ok("nested: the run is done", bool(m) and m.group(2) == "done", "got %r %r" % (r.stdout[-300:], r.stderr[-300:]))
    if not m:
        return
    run = m.group(1)
    S.ok("nested: the task commit is on a's phase branch", "work T1" in helpers.git(a, "log", "--format=%s", "phase"), helpers.git(a, "log", "--format=%s", "phase"))
    S.eq("nested: the workspace has no branch but its own", helpers.git(ws, "branch", "--format=%(refname:short)").split(), ["master"])
    S.eq("nested: the run's files are under the workspace's .git/fwx/runs", sorted(w.runs()), [run])
    S.ok("nested: nothing of fwx's is in a's own .git", not os.path.exists(os.path.join(a, ".git", "fwx")))
    S.eq("nested: `orca repo add` named a", w.state_json().get("repos"), [a])
    S.eq("nested: no worktree of the run is left in a", [p for p in w.worktrees() if os.path.realpath(p) not in (a, sc.cwd)], [])
    # `fwx wave --run R` from the workspace root: the run's branch is repo a's, so the gate reads a's head (the run's own checkout, as `wave remove` does)
    got = subprocess.run([sys.executable, os.path.join(root, "bin", "fwx"), "wave", "--run", run], cwd=ws, env=helpers.clean_env(CLAUDE_CONFIG_DIR=sc.conf),
                         capture_output=True, text=True)
    try:
        gate = json.loads(got.stdout)
    except ValueError:
        gate = {}
    S.eq("nested: `wave --run R` from the workspace root reads the gate of repo a's branch: gate %r, why %r" % (gate.get("gate"), gate.get("why")),
         (got.returncode, gate.get("gate")), (0, "pass"))
    # the run's checkout is gone: the gate fails closed and names it; it never reads the workspace repo, which may hold a branch of the same name
    sj = os.path.join(w.common, "fwx", "runs", run, "state.json")
    with open(sj, encoding="utf-8") as f:
        saved = f.read()
    gone = a + "-gone"
    kept = json.loads(saved)
    kept["args"]["checkout"] = gone
    with open(sj, "w", encoding="utf-8") as f:
        json.dump(kept, f)
    got = subprocess.run([sys.executable, os.path.join(root, "bin", "fwx"), "wave", "--run", run], cwd=ws, env=helpers.clean_env(CLAUDE_CONFIG_DIR=sc.conf),
                         capture_output=True, text=True)
    try:
        gate = json.loads(got.stdout)
    except ValueError:
        gate = {}
    S.eq("nested: `wave --run R` with the run's checkout gone: gate %r, why %r" % (gate.get("gate"), gate.get("why")),
         (got.returncode, gate.get("gate"), gate.get("why")), (1, "fail", "checkout %s not found" % gone))
    with open(sj, "w", encoding="utf-8") as f:
        f.write(saved)
    # a second part, in repo b, on the same branch name: its worktrees are b's and the check that decides is b's
    bwt, bpart = w.second_part("b")
    r2 = w.run(cwd=bwt, part=bpart, root=root)
    m2 = line_of(r2)
    S.ok("nested: the part of repo b runs after it and is done (its check, `test -f MARK_B`, passes only in b)", bool(m2) and m2.group(2) == "done",
         "got %r %r" % (r2.stdout[-300:], r2.stderr[-300:]))
    S.ok("nested: the task commit of the second part is on b's phase branch", "work T1" in helpers.git(b, "log", "--format=%s", "phase"))
    S.ok("nested: and not on a's", "02-beta" not in helpers.git(a, "log", "--format=%B", "phase"))
    S.eq("nested: the workspace still has no branch but its own", helpers.git(ws, "branch", "--format=%(refname:short)").split(), ["master"])
    S.eq("nested: both runs are in the workspace's folder", len(w.runs()), 2)
    S.eq("nested: `orca repo add` named b after a", w.state_json().get("repos"), [a, b])
    S.eq("nested: no worktree of the second run is left in b", [p for p in helpers.git(b, "worktree", "list", "--porcelain").split("\n") if p.startswith("worktree ")
                                                                and os.path.realpath(p.split(" ", 1)[1]) not in (b, bwt)], [])
    # a leftover worktree of a's run, removed from a worktree of b: `wave remove` works in the checkout the run's own state names
    left = world(nested=checks, tasks=[task("T1", 1, ["src/a.py"])], behave={"release_fail": ["T1"], "units": {"T1": "failed-report"}})  # no commit: `wave remove` refuses a worktree with unmerged commits
    rl = left.run(root=root)
    ml = line_of(rl)
    reviewer = next((x["worktree"] for x in left.starts() if x["unit"] == "T1"), "")
    S.ok("nested: a worker whose release failed leaves its worktree", bool(ml) and os.path.isdir(reviewer), "got %r %r" % (rl.stdout[-200:], rl.stderr[-200:]))
    if not ml or not os.path.isdir(reviewer):
        return
    lsc = left.scene
    common = os.path.realpath(helpers.git(reviewer, "rev-parse", "--path-format=absolute", "--git-common-dir").strip())
    S.eq("nested: the worker's worktree is a worktree of a, in the folder Orca chose (its workspaces folder for a)", (common, os.path.realpath(reviewer).startswith(os.path.join(os.path.realpath(left.dir), "workspaces", os.path.basename(lsc.nested["a"])) + os.sep)),
         (os.path.realpath(os.path.join(lsc.nested["a"], ".git")), True))
    away = lsc.worktree("b")
    rr = subprocess.run([sys.executable, os.path.join(root, "bin", "fwx"), "wave", "remove", "--run", ml.group(1)], cwd=away,
                        env=left.env(), capture_output=True, text=True)  # the fake orca on PATH: the worktree is Orca's, so Orca removes it
    S.eq("nested: `wave remove` from a worktree of repo b removes repo a's leftover worktree: exit", (rr.returncode, rr.stderr.strip()[-200:]), (0, ""))
    S.ok("nested: the leftover worktree is gone", not os.path.exists(reviewer), "still there")


def case_nested_resume(root, S):
    """A cut run of repo a resumed from a worktree of repo b (the same branch name in both, by design) is refused before any step, naming both repos,
    and goes on from a's own worktree. Seen red on the code before the check (python3 tests/test_wave_run.py):
      FAIL: nested resume from repo b: exit 2, no worker, both repos named: got (1, ..., ['T1']), want (2, True, ['T1'])"""
    w = world(nested={"a": ["true"], "b": ["true"]}, tasks=[task("T1", 1, ["src/a.py"])], behave={"units": {"T1": "later"}})
    sc = w.scene
    a, b = sc.nested["a"], sc.nested["b"]
    p = start_run(w, root, FWX_RUN_LIMIT_S=str(60 * T))
    end = time.time() + 20 * T
    while time.time() < end and not (w.runs() and any(x.get("dispatch") for x in w.state(w.runs()[0])["workers"].values())):
        time.sleep(0.1)
    kill_group(p)  # the whole group: a fake orca call in flight would save a stale state.json after the kill
    run = w.runs()[0] if w.runs() else ""
    S.eq("nested resume: the first run started T1", units(w), ["T1"])
    bwt, _ = w.second_part("b")
    r = w.run("--resume", run, root=root, cwd=bwt)
    S.eq("nested resume from repo b: exit 2, no worker, both repos named", (r.returncode, a in r.stderr and bwt in r.stderr, units(w)), (2, True, ["T1"]))
    helpers.write(w.dir, "go-T1", "")
    r = w.run("--resume", run, root=root)
    m = line_of(r)
    S.ok("nested resume from a's own worktree: the run goes on to done", bool(m) and m.group(2) == "done", "got %r %r" % (r.stdout[-300:], r.stderr[-300:]))


def case_terminal(root, S):
    """Orca 1.4.273 refuses `orchestration run-create` with no sender terminal once the session variables are stripped (`no_active_sender_terminal`), so
    the run makes one terminal (`fwx run <R>`, in the phase worktree it runs from: a terminal in the main checkout would put a tab in the owner's own workspace), names it
    with `--from` and closes it however the run ends.
    Seen red on the code that made it in the main checkout (`self.main`): FAIL: terminal (success): one made, titled for the run, in the phase worktree ->
    got [('fwx run <id>', 'path:<main checkout>')], want [('fwx run <id>', 'path:<phase worktree>')]. The Orca run's objective names the part and the run:
    FAIL: terminal (success): run-create objective -> got 'fwx wave run <id>', want 'fwx 01-alpha (<id>)'.
    Seen red on the code before the fix (every case that runs a part): FAIL: loop: exit, stderr -> got (1, 'orca: orca orchestration run-create failed
    (exit 1): no_active_sender_terminal: Could not determine the calling terminal ...'), want (0, '').
    The same for `worker-start` (live, Orca 1.4.273, run 10-nested-repos-0c34fbb-1: `orca orchestration worker-start failed (exit 1):
    no_active_sender_terminal`): the fake refuses it, and `send`, with no `--from`. Seen red on the code before that fix: test_wave_run.py exit 1, the first case
    reached no worker (`IndexError: list index out of range` at case_loop's `starts[0]["spec"]`), and its mutant below fails with
    FAIL: terminal (success): every worker-start names that terminal -> got [], terminals ['term_1']."""
    for name, behave, status in (("success", {}, "done"), ("failure", {"units": {"T1": "failed-report"}}, "failed"), ("raised error", {"units": {"T1": "showfail"}}, "failed")):
        w = world(tasks=[task("T1", 1, ["src/a.py"])], behave=behave)
        r = w.run(root=root)
        m = line_of(r)
        S.ok("terminal: the %s ends %s" % (name, status), bool(m) and m.group(2) == status, "got %r %r" % (r.stdout[-300:], r.stderr[-300:]))
        terms = w.terminals()
        S.eq("terminal (%s): one made, titled for the run, in the phase worktree" % name, [(t["title"], t["worktree"]) for t in terms.values()],
             [("fwx run " + m.group(1), "path:" + os.path.realpath(w.cwd))] if m else [])
        objectives = [c["objective"] for c in w.calls() if c["argv"][:2] == ["orchestration", "run-create"] and "objective" in c]
        S.eq("terminal (%s): run-create objective names the part and the run" % name, objectives, ["fwx %s (%s)" % (os.path.basename(w.part), m.group(1))] if m else [])
        S.ok("the terminal is closed after a %s -> open" % name, bool(terms) and not any(t["open"] for t in terms.values()), "terminals %r" % terms)
        sent = [c["sender"] for c in w.calls() if c["argv"][:2] == ["orchestration", "run-create"] and "sender" in c]
        S.eq("terminal (%s): run-create names that terminal" % name, sent, list(terms)[:1])
        starts = [c["start"]["sender"] for c in w.calls() if c["argv"][:2] == ["orchestration", "worker-start"] and "start" in c]
        S.ok("terminal (%s): every worker-start names that terminal" % name, bool(starts) and starts == [list(terms)[0]] * len(starts), "got %r, terminals %r" % (starts, list(terms)))
        S.ok("terminal (%s): no call carries an Orca session variable" % name, all(not any(c["env"].values()) for c in w.calls()))
        if m:
            S.ok("terminal (%s): the state no longer holds an open terminal" % name, not w.state(m.group(1)).get("terminal"), "got %r" % w.state(m.group(1)).get("terminal"))


def case_terminal_resume(root, S):
    """A resumed run uses the terminal its state names while it is live, makes a new one when Orca lost it, and closes it at the end.
    Orca answers `terminal show` of a closed handle ok with `terminal.orphaned: true`, not an error. Seen red on code that read only an error as gone:
    FAIL: terminal resume (gone): terminals made: got 1, want 2.
    The same FAIL came on CI (PR 252, shard 3/3) from a race older than that PR: `p.kill()` killed only fwx, and a fake orca call of its poll still in flight
    saved the `state.json` it had read before the `open: False` edit below, so the resumed run found its terminal open again. With a fake whose `worker-show`
    sleeps 0.25 s before it saves, on master f97847b: FAIL: terminal resume (gone): terminals made: got 1, want 2 (2 runs of 4, and 6 of 6 clean with the group kill). Killing the process group
    ends the in-flight fake with fwx. A kill is not an ending, though: a fake still dying (a signal that waits on the kernel) can write after the edit,
    so the edit takes `state.lock` as every fake call does (DTC-340: the same FAIL on CI at a head that does not touch this path; case_edit_fake_state)."""
    for name, lose in (("live", False), ("gone", True)):
        w = world(tasks=[task("T1", 1, ["src/a.py"])], behave={"units": {"T1": "later"}})
        p = sysutil.spawn_group(w.argv(root), cwd=w.cwd, env=w.env(FWX_RUN_LIMIT_S="60"), stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        w.procs.append(p)
        end = time.time() + 20
        while time.time() < end and not (w.runs() and any(x.get("dispatch") for x in w.state(w.runs()[0])["workers"].values())):
            time.sleep(0.1)
        helpers.deliberate_kill("edit case")
        sysutil.kill_group(p)  # the whole group: a fake orca of the run still in flight would save its stale state.json after the edit below
        p.wait()
        run = w.runs()[0] if w.runs() else ""
        first = (w.state(run).get("terminal") if run else None) or ""
        end = time.time() + 20  # the fake saves its registry atomically, but the check waits for what it reads rather than reading once
        while time.time() < end and not w.terminals().get(first, {}).get("open"):
            time.sleep(0.05)
        S.ok("terminal resume (%s): the killed run's state names its open terminal" % name, bool(first) and w.terminals().get(first, {}).get("open") is True, "got %r %r" % (first, w.terminals()))
        if lose and first:
            w.edit_fake_state(lambda data: data["terminals"][first].update(open=False))  # under state.lock: see edit_fake_state
        helpers.write(w.dir, "go-T1", "")
        r = subprocess.run(w.argv(root, "--resume", run), cwd=w.cwd, env=w.env(), capture_output=True, text=True, timeout=120)
        m = line_of(r)
        S.ok("terminal resume (%s): the run goes on to done" % name, bool(m) and m.group(2) == "done", "got %r %r" % (r.stdout[-300:], r.stderr[-300:]))
        terms = w.terminals()
        S.eq("terminal resume (%s): terminals made" % name, len(terms), 2 if lose else 1)
        S.ok("terminal resume (%s): none left open" % name, not any(t["open"] for t in terms.values()), "terminals %r" % terms)
        S.eq("terminal resume (%s): Orca runs made (a Run is bound to its terminal: a new terminal makes a new one)" % name,
             len([c for c in w.calls() if c["argv"][:2] == ["orchestration", "run-create"]]), 2 if lose else 1)


def case_edit_fake_state(root, S):
    """`World.edit_fake_state` edits the fake's registry between calls: a fake call still in flight (it holds state.lock from its load to its save, as every call does)
    cannot save its stale copy over the edit. The stale writer below is such a call: it loads, waits, then saves.
    Seen red: AttributeError: 'World' object has no attribute 'edit_fake_state' (before the helper); the control shows the race itself: an edit without the lock is lost."""
    writer = ("import json, os, sys, time\n"
              "sys.path.insert(0, %r)\n"
              "from fwx import sysutil\n"
              "d = sys.argv[1]\n"
              "f = open(os.path.join(d, 'state.lock'), 'a+b')\n"
              "sysutil.wait_lock(f)\n"
              "data = sysutil.read_json(os.path.join(d, 'state.json'))\n"
              "open(os.path.join(d, 'loaded'), 'w').close()\n"
              "time.sleep(1.0)\n"
              "json.dump(data, open(os.path.join(d, 'state.json'), 'w'))\n" % os.path.join(root, "lib"))

    def race(edit):
        w = world(tasks=[task("T1", 1, ["src/a.py"])])
        helpers.write(w.dir, "state.json", json.dumps({"terminals": {"t": {"open": True}}}))
        p = subprocess.Popen([sys.executable, "-c", writer, w.dir])
        w.procs.append(p)
        wait_for(lambda: os.path.exists(os.path.join(w.dir, "loaded")))
        edit(w)
        p.wait()
        return w.terminals()["t"]["open"]

    def unlocked(w):
        data = json.load(open(os.path.join(w.dir, "state.json"), encoding="utf-8"))
        data["terminals"]["t"]["open"] = False
        helpers.write(w.dir, "state.json", json.dumps(data))
    S.eq("edit_fake_state control: an edit without state.lock is lost to a call in flight (the race is real)", race(unlocked), True)
    S.eq("edit_fake_state: an edit under state.lock survives a call in flight", race(lambda w: w.edit_fake_state(lambda d: d["terminals"]["t"].update(open=False))), False)


def case_terminal_discover(root, S):
    """The sender terminal is made in the phase worktree, which Orca may not have discovered yet (`selector_not_found` from `terminal create`, as `worker-start` answers
    for a worktree made with git): `terminal_create` retries it for DISCOVER_S, like `start`, and past that ends the run failed naming the worktree.
    Seen red on the code before the retry (the fake refuses the first 2 `terminal create` calls):
      FAIL: terminal discover: the run is done -> run <id> failed: orca: orca terminal create failed (exit 1): selector_not_found: No workspace matches --worktree path:...
      FAIL: terminal discover: the terminal was asked for 3 times (2 refused, then made): got 1, want 3"""
    fast = {"FWX_ORCA_DISCOVER_POLL_S": "0.05"}
    w = world(tasks=[task("T1", 1, ["src/a.py"])], behave={"terminal_discover_after": 2})
    r = w.run(root=root, **fast)
    m = line_of(r)
    S.ok("terminal discover: the run is done -> %s" % (r.stdout.strip().splitlines() or ["no output"])[-1][:200], bool(m) and m.group(2) == "done", "got %r %r" % (r.stdout[-300:], r.stderr[-300:]))
    tries = [c for c in w.calls() if c["argv"][:2] == ["terminal", "create"]]
    S.eq("terminal discover: the terminal was asked for 3 times (2 refused, then made)", len(tries), 3)
    S.eq("terminal discover: the one terminal made is in the phase worktree", [t["worktree"] for t in w.terminals().values()], ["path:" + os.path.realpath(w.cwd)])
    w = world(tasks=[task("T1", 1, ["src/a.py"])], behave={"terminal_discover_after": 10 ** 6})
    r = w.run(root=root, FWX_ORCA_DISCOVER_POLL_S="0.05", FWX_ORCA_DISCOVER_S=str(0.4 * T))
    m = line_of(r)
    S.ok("terminal discover: a worktree Orca never knows ends the run failed, naming it", bool(m) and m.group(2) == "failed" and "never discovered" in m.group(3)
         and os.path.realpath(w.cwd) in m.group(3), "got %r %r" % (r.stdout[-300:], r.stderr[-300:]))
    S.eq("terminal discover: no worker started", units(w), [])


def case_own_terminal(root, S):
    """Run inside an Orca terminal (ORCA_TERMINAL_HANDLE set), `fwx wave run` uses that terminal as the sender and creates none; the run never closes
    a terminal it did not create, however it ends. Without the variable it makes and closes its own, as before (case_terminal).
    Seen red on the code before it:
      FAIL: own terminal (success): no terminal was created -> got ['term_1'] ... """
    mine = {"term_ext": {"title": "the owner's shell", "worktree": "path:elsewhere", "open": True}}
    for name, behave, status in (("success", {}, "done"), ("failure", {"units": {"T1": "failed-report"}}, "failed"), ("raised error", {"units": {"T1": "showfail"}}, "failed")):
        w = world(tasks=[task("T1", 1, ["src/a.py"])], behave=behave)
        helpers.write(w.dir, "state.json", json.dumps({"repos": [], "runs": 0, "n": 0, "dispatches": {}, "launches": {}, "terminals": mine, "n_terms": 7}))
        r = w.run(root=root, ORCA_TERMINAL_HANDLE="term_ext")
        m = line_of(r)
        S.ok("own terminal (%s): the run ends %s" % (name, status), bool(m) and m.group(2) == status, "got %r %r" % (r.stdout[-300:], r.stderr[-300:]))
        calls = w.calls()
        made = [c["terminal"] for c in calls if c["argv"][:2] == ["terminal", "create"]]
        S.eq("own terminal (%s): no terminal was created -> got %r" % (name, made), made, [])
        sent = [c["sender"] for c in calls if c["argv"][:2] == ["orchestration", "run-create"] and "sender" in c]
        S.eq("own terminal (%s): run-create names the terminal of the environment" % name, sent, ["term_ext"])
        starts = [c["start"]["sender"] for c in calls if c["argv"][:2] == ["orchestration", "worker-start"] and "start" in c]
        S.ok("own terminal (%s): every worker-start names it" % name, bool(starts) and set(starts) == {"term_ext"}, "got %r" % starts)
        closed = [c for c in calls if c["argv"][:2] == ["terminal", "close"]]
        S.eq("own terminal (%s): no terminal was closed -> got %r" % (name, [c["argv"] for c in closed]), closed, [])
        S.ok("own terminal (%s): the owner's terminal is still open" % name, w.terminals().get("term_ext", {}).get("open") is True, "got %r" % w.terminals())
        S.ok("own terminal (%s): the three session variables are still stripped from every call" % name, all(not any(c["env"].values()) for c in calls))
        if m:
            S.ok("own terminal (%s): the state no longer holds a terminal" % name, not w.state(m.group(1)).get("terminal"), "got %r" % w.state(m.group(1)).get("terminal"))
    w = world(tasks=[task("T1", 1, ["src/a.py"])])
    r = w.run(root=root)
    calls = w.calls()
    S.eq("own terminal: without the variable one terminal is created and then closed", ([c["argv"][:2] for c in calls if c["argv"][:2] in (["terminal", "create"], ["terminal", "close"])]),
         [["terminal", "create"], ["terminal", "close"]])
    # Non-PTY structured worker handle or stale/closed handle must NOT be adopted: fall back to terminal_create.
    # Seen red before validating ORCA_TERMINAL_HANDLE:
    #   FAIL: own terminal (structworker): falls back to a created terminal and ends done: exit 1, ... terminal_not_found: sender structworker_deadbeef is not a live terminal
    #   FAIL: own terminal (closed): falls back to a created terminal and ends done: exit 1, ... terminal_not_found: sender term_gone is not a live terminal
    for label, handle in (("structworker", "structworker_deadbeef"), ("closed", "term_gone")):
        w = world(tasks=[task("T1", 1, ["src/a.py"])])
        r = w.run(root=root, ORCA_TERMINAL_HANDLE=handle)
        m = line_of(r)
        S.ok("own terminal (%s): falls back to a created terminal and ends done" % label, bool(m) and m.group(2) == "done" and r.returncode == 0,
             "exit %d, got %r %r" % (r.returncode, r.stdout[-240:], r.stderr[-200:]))
        made = [c["terminal"] for c in w.calls() if c["argv"][:2] == ["terminal", "create"]]
        S.eq("own terminal (%s): created its own terminal instead of adopting %s" % (label, handle), len(made), 1)
        sent = [c["sender"] for c in w.calls() if c["argv"][:2] == ["orchestration", "run-create"] and "sender" in c]
        S.eq("own terminal (%s): run-create used the created terminal" % label, sent, made)


def case_fenced(root, S):
    """The owner closes the run's sender terminal mid-run (live, run 10-nested-repos-f97847b-3: `worker-start failed (exit 1): consumer_fenced`). Before each
    worker-start and on OrcaError in steer/announce/launch, a gone sender ends the run needs-owner (exit 3) naming the terminal and the resume command,
    leaves its state active, and `--resume` makes a new terminal and a new Orca run, then carries on.
    Seen red on the code before it:
      FAIL: fenced: the run stops needs-owner naming its closed terminal: got 'run <id> failed: orca: orca orchestration worker-start failed (exit 1): consumer_fenced: worker-start needs the coordinator bound to the Run ...'
      FAIL: fenced: exit 3 -> exit 1
      FAIL: fenced (orchestrator): the run stops needs-owner naming its closed terminal: got '... failed: orca: orca orchestration check failed (exit 1): terminal_not_found: no live terminal term_1 (1 worktree kept)'"""
    for label, extra in (("plain", ()), ("orchestrator", ("--orchestrator", ORCH))):
        w = world(tasks=[task("T1", 1, ["src/a.py"]), task("T2", 2, ["src/b.py"])], behave={"close_sender_after": 1})
        r = w.run(*extra, root=root)
        m = re.search(r"run (\S+) needs-owner: the run's terminal (\S+) was closed; resume with `fwx wave run --resume (\S+)`\Z", r.stdout.strip().splitlines()[-1] if r.stdout.strip() else "")
        S.ok("fenced (%s): the run stops needs-owner naming its closed terminal" % label, bool(m) and m.group(1) == m.group(3) and m.group(2) in w.terminals(), "got %r %r" % (r.stdout[-300:], r.stderr[-200:]))
        S.eq("fenced (%s): exit 3 -> exit %d" % (label, r.returncode), r.returncode, 3)
        S.ok("fenced (%s): no raw consumer_fenced in the output" % label, "consumer_fenced" not in r.stdout + r.stderr, "got %r" % (r.stdout[-300:] + r.stderr[-300:]))
        S.eq("fenced (%s): only T1 was started" % label, units(w), ["T1"])
        if not m:
            continue
        run = m.group(1)
        S.eq("fenced (%s): the state stays active, so --resume is allowed" % label, w.state(run)["state"], "active")
        del w.behave["close_sender_after"]
        w.set_behave()
        r2 = w.run("--resume", run, *extra, root=root)
        m2 = line_of(r2)
        S.ok("fenced (%s): the resume goes on to done" % label, bool(m2) and m2.group(2) == "done", "got %r %r" % (r2.stdout[-300:], r2.stderr[-300:]))
        S.eq("fenced (%s): the resume started T2, not T1 again" % label, units(w), ["T1", "T2"])
        S.eq("fenced (%s): the resume made a new terminal and a new Orca run" % label, (len(w.terminals()), len([c for c in w.calls() if c["argv"][:2] == ["orchestration", "run-create"]])), (2, 2))
        S.ok("fenced (%s): the new terminal is closed at the end" % label, not any(t["open"] for t in w.terminals().values()), "terminals %r" % w.terminals())


# ---------------------------------------------------------------------------------------------------------------------- orchestrator steering


def case_terminal_alive(root, S):
    """Orca 1.4.285 reports `orphaned: true` with `connected: true` (no `exitCause`) for a live background terminal not adopted by a UI pane;
    a closed handle has `connected: false` / `exitCause` (1.4.285) or `orphaned: true` with no `connected` field (1.4.273).
    Seen red before the fix:
      FAIL: terminal_alive: live background terminal (orphaned=True, connected=True): got False, want True"""
    real_result = orca_mod.result
    payload = [{}]
    orca_mod.result = lambda *args: payload[0]
    try:
        for label, resp, want in (
            ("live background terminal (orphaned=True, connected=True)",
             {"terminal": {"handle": "term_1", "orphaned": True, "connected": True, "writable": True, "paneRuntimeId": -1}}, True),
            ("closed terminal (connected=False, exitCause)",
             {"terminal": {"handle": "term_1", "orphaned": True, "connected": False, "writable": False, "exitCause": {"kind": "operator_close"}}}, False),
            ("exited terminal (exitCause set)",
             {"terminal": {"handle": "term_1", "orphaned": False, "connected": True, "exitCause": {"kind": "process_exit"}}}, False),
            ("legacy 1.4.273 closed terminal (orphaned=True, no connected)",
             {"terminal": {"handle": "term_1", "orphaned": True}}, False),
            ("legacy 1.4.273 live terminal (no orphaned, no connected)",
             {"terminal": {"handle": "term_1", "title": "fwx run r-1"}}, True),
        ):
            payload[0] = resp
            S.eq("terminal_alive: %s" % label, orca_mod.terminal_alive("term_1"), want)
    finally:
        orca_mod.result = real_result


def case_spawn_worktrees(root, S):
    """Each worker's worktree is made by Orca (execute/spawn.py), a child row of the phase worktree: `--parent-worktree path:<phase worktree>` when `worktree list` shows it,
    `--no-parent` when it does not, `--name <part>-<unit>[-a<k>]`, `--branch fwx-wt/<run>-<unit>[-a<k>]`, `--base-branch <the job's head>`, `--setup skip` and a comment
    naming role, agent and model. A report is copied to `reports/<unit>[-<k>]/` whatever folder Orca chose; a start cut after the record fails closed on resume
    with no second `worktree create`. Seen red on the code before the change (launch made its worktree with git):
      FAIL: child rows: orca was asked no 'worktree create' (calls: ['repo list', 'terminal create', ..., 'worktree show', 'orchestration worker-start'])
      FAIL: report kept as reports/1-T1/report.json, want reports/T1/report.json"""
    w = world(tasks=[task("T1", 1, ["src/a.py"])], behave={"units": {"T1": ["failed-report", "ok"]}})
    seed_phase_row(w)
    base = helpers.git(w.cwd, "rev-parse", "HEAD").strip()
    r = w.run(root=root)
    m = line_of(r)
    S.ok("child rows: the run is done", bool(m) and m.group(2) == "done", "got %r %r" % (r.stdout[-300:], r.stderr[-300:]))
    run = m.group(1) if m else "?"
    made = creates(w)
    S.ok("child rows: orca was asked a 'worktree create' per worker (T1, T1 again) -> %d (calls: %r)" % (len(made), [c["argv"][:2] for c in w.calls()][:12]), len(made) == 2)
    S.eq("child rows: the names", [flag_of(a, "--name") for a in made], ["01-T1", "01-T1-a2"])
    S.eq("child rows: the branches", [flag_of(a, "--branch") for a in made], ["fwx-wt/%s-T1" % run, "fwx-wt/%s-T1-a2" % run])
    S.eq("child rows: the parent is the phase worktree", {flag_of(a, "--parent-worktree") for a in made}, {"path:" + os.path.realpath(w.cwd)})
    S.ok("child rows: the first is based on the job's head, setup is skipped", bool(made) and flag_of(made[0], "--base-branch") == base and flag_of(made[0], "--setup") == "skip", "got %r" % made[:1])
    comment = flag_of(made[0], "--comment") if made else ""
    S.ok("child rows: the comment names role, agent and model -> %r" % comment, all(x in (comment or "") for x in ("executor", "claude")) and any(x in (comment or "") for x in ("sonnet", "opus")))
    kept = sorted(os.path.relpath(os.path.join(d, f), os.path.join(w.common, "fwx", "runs", run)).replace(os.sep, "/")
                  for d, _, fs in os.walk(os.path.join(w.common, "fwx", "runs", run, "reports")) for f in fs)
    S.eq("report kept as reports/T1/report.json, whatever folder Orca chose (the second attempt reports/T1-2)", kept, ["reports/T1-2/report.json", "reports/T1/report.json"])

    w = world(tasks=[task("T1", 1, ["src/a.py"])])
    r = w.run(root=root)
    made = creates(w)
    S.ok("no parent: a phase worktree `worktree list` does not show is asked with --no-parent", bool(made) and all("--no-parent" in a and "--parent-worktree" not in a for a in made), "got %r" % made)

    w = world(tasks=[task("T1", 1, ["src/a.py"])], behave={"units": {}, "start_hang": ["T1"]})
    seed_phase_row(w)
    p = start_run(w, root, FWX_RUN_LIMIT_S=str(60 * T))
    wait_for(lambda: os.path.exists(os.path.join(w.dir, "hung-T1")) or p.poll() is not None)
    kill_group(p)
    run = w.runs()[0] if w.runs() else ""
    before = len(creates(w))
    r = w.run("--resume", run, root=root, FWX_RUN_LIMIT_S=str(60 * T))
    m = line_of(r)
    S.ok("cut start: the resume fails closed on T1's recorded worktree", bool(m) and m.group(2) == "failed" and "T1" in m.group(3) and "no worker" in m.group(3), "got %r %r" % (r.stdout[-300:], r.stderr[-300:]))
    S.eq("cut start: no second `worktree create`, no worker", (len(creates(w)) - before, units(w)), (0, []))


CASES = [case_nested, case_nested_resume, case_terminal, case_terminal_resume, case_edit_fake_state, case_terminal_discover, case_own_terminal, case_fenced, case_terminal_alive, case_spawn_worktrees]

if __name__ == "__main__":
    try:
        picked = [c for c in CASES if not sys.argv[1:] or c.__name__ in sys.argv[1:]]  # `test_wave_run_spawn.py case_x ...` runs only those cases
        s.ok("the cases named exist -> %d of %r" % (len(picked), sys.argv[1:]), len(picked) == (len(sys.argv[1:]) or len(CASES)))
        for case in picked:
            case(ROOT, s)
    finally:
        with WORLDS_LOCK:
            worlds = list(WORLDS)
        for w in worlds:
            w.stop()
    s.done()
