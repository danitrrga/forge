#!/usr/bin/env python3
"""`fwx wave run`, part core of test_wave_run.py: the loop, failures, gate, retry, conflict, fix, revert, refusals, the registry, `wave list` (lib/fwx/commands/wave.py, execute/run.py, execute/orca.py, execute/cleanup.py).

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

sys.path.insert(0, os.path.dirname(os.path.realpath(__file__)))
import helpers  # noqa: E402
from test_wave_prepare import task  # noqa: E402
from wave_run_world import (BAD, LIMIT, ROOT, T, WORLDS, WORLDS_LOCK, end_rows, finish_run, line_of, start_run, stop_lags, units, wait_for, world)  # noqa: E402
from fwx import state as state_mod  # noqa: E402
from fwx.core import stages as stages_mod  # noqa: E402
from fwx.execute import orca as orca_mod  # noqa: E402

s = helpers.Suite()


def case_loop(root, S):
    w = world(behave={"units": {"T1": ["bad-outside", "ok"], "T2": "idle"}})
    r = w.run(root=root)
    S.eq("loop: exit, stderr", (r.returncode, r.stderr.strip()[-300:] if r.returncode else ""), (0, ""))
    m = line_of(r)
    S.ok("loop: stdout ends with the result line `run <id> done: ...`", bool(m) and m.group(2) == "done", "got %r" % r.stdout[-200:])
    if not m:
        return
    run = m.group(1)
    starts = w.starts()
    S.eq("loop: starts in order (T1's rejected report is rewritten by T1 itself, no second start; wave 2 after wave 1; no review: it belongs to the close)", units(w), ["T1", "T2", "T3"])
    most = max([x["open_before"] for x in starts] or [0]) + 1
    S.ok("never more open workers than the cap -> %d open, cap 1" % most, most <= 1)
    t3 = next((x for x in starts if x["unit"] == "T3"), None)
    wave1 = helpers.git(w.cwd, "log", "--format=%H", "--grep", "work T2").split()
    S.ok("loop: wave 2 starts at the head wave 1 merged into", bool(t3 and wave1) and subprocess.run(
        ["git", "-C", w.repo, "merge-base", "--is-ancestor", wave1[0], t3["head"]]).returncode == 0)
    back = [c["send"] for c in w.calls() if c.get("reopened")]
    S.ok("loop: the rejected report goes back to T1 as a follow-up carrying the rejection note (test_wave_run_faults.py has the repair)", len(back) == 1 and "outside item 1" in back[0]["body"]
         and "was rejected" not in [x for x in starts if x["unit"] == "T1"][0]["spec"])
    for x in starts:
        who = "loop: %s" % x["unit"]
        env = (x["settings"] or {}).get("env", {})
        S.ok("the worker's settings write the cache at 5 minutes -> env has no FORCE_PROMPT_CACHING_5M", env.get("FORCE_PROMPT_CACHING_5M") == "1", "env %r" % env)
        S.eq(who + ": the settings copy keeps the original's keys", (env.get("KEEP_ME"), (x["settings"] or {}).get("worktree")), ("1", {"baseRef": "head"}))
        S.eq(who + ": git status in the worktree is clean after the settings copy", x["status"], "")
        S.eq(who + ": the marker names role, run and unit", ((x["marker"] or {}).get("run"), (x["marker"] or {}).get("unit")), (run, x["unit"]))
        S.eq(who + ": agent claude and a model", (x["agent"], bool(x["model"])), ("claude", True))
        spec = x["spec"] or ""
        S.ok(who + ": the spec holds the agent body, the brief line and the worker_done line",
             orca_mod.agent_body(x["marker"]["role"]) in spec and "Your brief is" in spec and "worker_done" in spec, "spec %r" % spec[:200])
    S.eq("loop: roles", [(x["unit"], x["marker"]["role"]) for x in starts], [("T1", "executor"), ("T2", "executor"), ("T3", "executor")])
    calls = w.calls()
    S.ok("loop: no call carries an Orca session variable", all(not any(c["env"].values()) for c in calls), "got %r" % [c["env"] for c in calls if any(c["env"].values())][:1])
    S.eq("loop: one `orca repo add`", len([c for c in calls if c["argv"][:2] == ["repo", "add"]]), 1)
    S.ok("loop: no creation flag beside --worktree", not any(c.get("refused") for c in calls), "got %r" % [c.get("refused") for c in calls if c.get("refused")])
    refused = [c["refused"] for c in calls if c.get("refused")]
    S.ok("every dispatch is released -> %s" % (refused[0] if refused else "released"), all(d["released"] for d in w.dispatches().values()) and not refused,
         "open: %r" % [k for k, d in w.dispatches().items() if not d["released"]])
    idle = next(k for k, d in w.dispatches().items() if d["unit"] == "T2")
    order = [c["argv"][1] for c in calls if c.get("dispatch") == idle and c["argv"][1] in ("worker-stop", "worker-release")]
    S.eq("loop: the idle worker is stopped, then released", order, ["worker-stop", "worker-release"])
    S.eq("loop: the idle worker's last line was judged (its branch merged)", helpers.git(w.cwd, "log", "--format=%s", "--grep", "work T2").strip(), "work T2")
    left = [p for p in w.worktrees() if os.path.realpath(p) not in (os.path.realpath(w.repo), os.path.realpath(w.cwd))]
    S.eq("part run started review workers", [u for u in units(w) if u.startswith("r")], [])  # red before: got ['r1', 'r1-council'], want []
    S.eq("loop: no worktree of the run is left", left, [])
    S.eq("loop: a done run writes no stage row", end_rows(w, run), [])
    st = w.state(run)
    S.eq("loop: state: done, nothing kept, a pid", (st["state"], st["result"]["kept"], isinstance(st.get("pid"), int)), ("done", [], True))
    S.eq("loop: a second `wave remove` of a removed run exits 0", (w.fwx("wave", "remove", "--run", run).returncode, w.fwx("wave", "remove", "--run", run).returncode), (0, 0))
    listing = w.fwx("wave", "list")
    rows = [x for x in listing.stdout.splitlines() if x.strip()]
    S.ok("loop: `wave list` prints one line per run", listing.returncode == 0 and len(rows) == 1 and run in rows[0] and "done" in rows[0], "got %r" % listing.stdout)


def case_failure(root, S):
    w = world(cap=3, tasks=[task("T1", 1, ["src/a.py"]), task("T2", 1, ["src/b.py"]), task("T3", 1, ["src/c.py"])],
              behave={"units": {"T1": "wait", "T2": "ok", "T3": "hang"}})
    before = stages_mod.current(w.part)
    r = w.run(root=root)
    m = line_of(r)
    S.ok("failure: the result line says failed and names the kept worktree", bool(m) and m.group(2) == "failed" and "1 worktree kept" in m.group(3), "got %r %r" % (r.stdout[-300:], r.stderr[-300:]))
    S.eq("failure: exit 1", r.returncode, 1)
    if not m:
        return
    st = w.state(m.group(1))
    starts = w.starts()
    t2 = next((x["worktree"] for x in starts if x["unit"] == "T2"), "")
    kept = [k["worktree"] for k in st["result"]["kept"]]
    S.ok("an executor worktree with unmerged commits stays -> %s" % ("removed" if t2 not in kept or not os.path.exists(t2) else "stays"),
         t2 in kept and os.path.exists(t2), "kept %r" % kept)
    S.ok("failure: the kept one has its reason", all(k.get("why") for k in st["result"]["kept"]) and "unmerged" in json.dumps(st["result"]["kept"]), "got %r" % st["result"]["kept"])
    others = [x["worktree"] for x in starts if x["unit"] in ("T1", "T3")]
    S.ok("failure: the worktrees with no work are removed", all(not os.path.exists(p) for p in others), "left %r" % [p for p in others if os.path.exists(p)])
    calls = w.calls()
    earliest = min((st["workers"].get("%s/1" % u) or {}).get("started", float("inf")) for u in ("T1", "T3"))
    stops = {}
    for unit in ("T1", "T3"):
        k = next(k for k, d in w.dispatches().items() if d["unit"] == unit)
        stopped = [c["t"] for c in calls if c.get("dispatch") == k and c["argv"][1] == "worker-stop"]
        stops[unit] = stopped
        lags = stop_lags(w, m.group(1), unit, stopped, since=earliest)
        S.ok("failure: %s (%s) is left alone until its limit, then stopped" % (unit, "waiting on a prompt" if unit == "T1" else "running"),
             len(stopped) == 1 and len(lags) == 1 and lags[0] >= LIMIT - 0.05, "stopped after %r s" % ([round(t, 2) for t in lags]))
    S.ok("failure: T3 is torn down only after T1 hit its limit", bool(stops["T1"]) and bool(stops["T3"]) and stops["T3"][0] >= stops["T1"][0],
         "stops=%r" % stops)
    refused = [c["refused"] for c in calls if c.get("refused")]
    S.ok("every dispatch is released -> %s" % (refused[0] if refused else "released"), all(d["released"] for d in w.dispatches().values()) and not refused)
    S.eq("failure: no reviewer ran", [x for x in units(w) if x.startswith("r")], [])
    w.state(m.group(1))
    rows = end_rows(w, m.group(1))
    S.ok("failure: the part's audit.tsv keeps one stage row with the run, its status and the reason (DTC-150) -> %d rows" % len(rows),
         len(rows) == 1 and "failed" in rows[0]["detail"] and m.group(3).split(" (")[0][:40] in rows[0]["detail"], "got %r" % rows)
    S.ok("failure: that row keeps the stage the part was in -> %r, was %r" % (stages_mod.current(w.part), before), bool(rows) and stages_mod.current(w.part) == before, "got %r" % rows)


def case_end_row_shape(root, S):
    """Pins `record_end` (DTC-150): a reason with a tab, a newline and a CR is one row of the audit file, and the part's stage stays what it was.
    Not seen red: the behaviour already held (state.append_row cleans the cell); this keeps it from changing."""
    from types import SimpleNamespace
    from fwx.execute import run as run_mod
    w = world(tasks=[task("T1", 1, ["src/a.py"])])
    before, rows_before = stages_mod.current(w.part), len(state_mod.read_rows(os.path.join(w.part, "audit.tsv")))
    run_mod.record_end(SimpleNamespace(part=w.part, top=w.cwd), {"run": "r-1", "state": "failed"}, "first\tsecond\nthird\r\nfourth")
    rows = state_mod.read_rows(os.path.join(w.part, "audit.tsv"))
    S.eq("end row: one row more", len(rows), rows_before + 1)
    S.ok("end row: kind stage and the whole reason on that one row", rows[-1]["kind"] == "stage" and all(x in rows[-1]["detail"] for x in ("first", "second", "third", "fourth")), "got %r" % rows[-1])
    S.eq("end row: the stage is unchanged", stages_mod.current(w.part), before)


def case_end_inner_raise(root, S):
    """A run whose end cannot read the fwx folder (`config.fwx_dir` raises in `finish`) or the part's stage (`stages.current` raises in
    `record_end`) still leaves state.json ended, never `active`: both calls sat outside their try. Seen red on the code before the fix:
      FAIL: end: config.fwx_dir raises in finish(): state.json ends failed -> probe exited 1, state 'active'
      FAIL: end: stages.current raises in record_end(): state.json ends failed -> probe exited 1, state 'active'"""
    for label, patch in (("config.fwx_dir raises in finish()", "run_mod.config.fwx_dir = boom"),
                         ("stages.current raises in record_end()", "run_mod.stages.current = boom")):
        top = helpers.toy_repo()  # a real checkout, so the one call patched to raise is the only one that does
        probe = r"""
import json, os, sys
sys.path.insert(0, %r)
from fwx.execute import run as run_mod
top = %r
part = os.path.join(top, "part")
os.makedirs(part, exist_ok=True)
run_mod.runs_folder = lambda _t: os.path.join(top, "runs")
run_mod.config.main_checkout = lambda _t: top
run_mod.config.repo_checkout = lambda _t: top
def boom(*a, **k):
    raise run_mod.config.ConfigError("unreadable")
def execute(self):
    %s
    raise run_mod.Stop("failed", "a worker failed")
run_mod.Run.execute = execute
args = {"run": "01-alpha-0000000-1", "branch": "phase", "part_dir": part, "plane": "session", "cap": 1, "base": "0" * 40, "waves": []}
try:
    run_mod.drive(args, top, {})
finally:
    print(json.load(open(os.path.join(top, "runs", args["run"], "state.json"), encoding="utf-8")).get("state"))
""" % (os.path.join(root, "lib"), top, patch)
        try:
            res = subprocess.run([sys.executable, "-c", probe], env=helpers.clean_env(), capture_output=True, text=True, timeout=30 * T)
        finally:
            helpers.remove(top)
        got = (res.stdout.strip().splitlines() or [""])[-1]
        S.ok("end: %s: state.json ends failed -> probe exited %d, state %r" % (label, res.returncode, got), res.returncode == 0 and got == "failed",
             res.stderr[-300:])


def case_error(root, S):
    w = world(tasks=[task("T1", 1, ["src/a.py"])], behave={"units": {"T1": "showfail"}})
    r = w.run(root=root)
    m = line_of(r)
    S.ok("error: a raised error ends the run failed, with the cause", bool(m) and m.group(2) == "failed" and "orca" in m.group(3).lower(), "got %r %r" % (r.stdout[-200:], r.stderr[-200:]))
    refused = [c["refused"] for c in w.calls() if c.get("refused")]
    S.ok("every dispatch is released -> %s (after a raised error)" % (refused[0] if refused else "released"), bool(w.dispatches()) and all(d["released"] for d in w.dispatches().values()))
    S.ok("error: the worktree of the worker is gone", all(not os.path.exists(x["worktree"]) for x in w.starts()))


def case_gate_red(root, S):
    w = world(tasks=[task("T1", 1, ["src/a.py"])], recipe=(BAD,), behave={"units": {"T1": {"mode": "ok", "files": {"src/a.py": "a1\n", "BAD": "1\n"}},
                                                                                        "fix-1": {"mode": "ok", "files": {"BAD": None}}}})
    r = w.run(root=root)
    m = line_of(r)
    S.ok("gate: a red gate is fixed and the run is done", bool(m) and m.group(2) == "done", "got %r %r" % (r.stdout[-300:], r.stderr[-300:]))
    S.eq("gate: one fixer after the executor, no review", units(w), ["T1", "fix-1"])
    if m:
        finals = [x for x in w.steps(m.group(1), "integrate") if x["args"]["final"]]
        S.eq("gate: the final merge ran twice, red then green", [x["exit"] for x in finals], [1, 0])
        S.eq("gate: one round spent", len(w.steps(m.group(1), "fix-round")), 1)


def case_retry(root, S):
    w = world(tasks=[task("T1", 1, ["src/a.py"])], behave={"units": {"T1": ["failed-report", "ok"]}})
    r = w.run(root=root)
    m = line_of(r)
    S.ok("retry: a failed report is retried in a new worktree and the run is done", bool(m) and m.group(2) == "done", "got %r %r" % (r.stdout[-300:], r.stderr[-300:]))
    S.eq("retry: the same task is started twice, no review", units(w), ["T1", "T1"])
    starts = w.starts()
    S.ok("retry: the second spec quotes the last report as data, the first does not", len(starts) > 1 and "new attempt in a new worktree" in starts[1]["spec"]
         and "could not do it" in starts[1]["spec"] and "new attempt" not in starts[0]["spec"])
    S.ok("retry: the two worktrees differ", len(starts) > 1 and starts[0]["worktree"] != starts[1]["worktree"])
    if m:
        S.eq("retry: one round spent", len(w.steps(m.group(1), "fix-round")), 1)
    w = world(tasks=[task("T1", 1, ["src/a.py"])], behave={"units": {"T1": "question"}})
    r = w.run(root=root)
    m = line_of(r)
    S.ok("owner: a question ends the run needs-owner with the question, exit 3", bool(m) and m.group(2) == "needs-owner" and "which one do you mean?" in m.group(3) and r.returncode == 3,
         "exit %d, got %r" % (r.returncode, r.stdout[-300:]))
    S.eq("owner: no reviewer started", units(w), ["T1"])
    rows = end_rows(w, m.group(1)) if m else []
    S.ok("owner: the part's audit.tsv keeps a stage row with the run, needs-owner and the question (DTC-150)",
         len(rows) == 1 and "needs-owner" in rows[0]["detail"] and "which one do you mean?" in rows[0]["detail"], "got %r" % rows)


def case_conflict(root, S):
    tasks = [task("T1", 1, ["src/a.py"]), task("T2", 1, ["src/a.py"]), task("T3", 1, ["src/c.py"])]
    w = world(tasks=tasks, behave={"files": {"T1": {"src/a.py": "one\n"}, "T2": {"src/a.py": "two\n"}, "T3": {"src/c.py": "c1\n"}},
                                   "units": {"resolve-1": {"mode": "ok", "merge": "T2"}}})
    r = w.run(root=root)
    m = line_of(r)
    S.ok("conflict: a conflicting branch goes to a resolver and the run is done", bool(m) and m.group(2) == "done", "got %r %r" % (r.stdout[-300:], r.stderr[-300:]))
    S.eq("conflict: the serial wave, the resolver, no review", units(w), ["T1", "T2", "T3", "resolve-1"])
    S.eq("conflict: the branch after the conflicting one is merged after the resolver", open(os.path.join(w.cwd, "src", "c.py")).read() if os.path.exists(os.path.join(w.cwd, "src", "c.py")) else None, "c1\n")
    S.eq("conflict: no worktree of the run is left", [p for p in w.worktrees() if os.path.realpath(p) not in (os.path.realpath(w.repo), os.path.realpath(w.cwd))], [])


def case_mechanical(root, S):
    """A merge conflict and a red gate with no finding spend the mechanical limit (2), not the review rounds (`rounds`); when it runs out the run
    ends needs-owner (exit 3), never failed. Seen red on the code before the change:
      FAIL: mechanical: a conflict and a red gate do not spend the review rounds (rounds 1): the run is done: got '... run <id> failed: rounds exhausted (2/1): the gate failed on ...'
      FAIL: mechanical: the limit runs out: needs-owner, exit 3, naming the failure: exit 1, got '... run <id> failed: rounds exhausted (4/3): the gate failed on ...'
      FAIL: mechanical: two fixers, no third: got ['fix-1', 'fix-2', 'fix-3'], want ['fix-1', 'fix-2']
    The merge of the default branch before the work is case_update (test_wave_integrate.py has the step)."""
    tasks = [task("T1", 1, ["src/a.py"]), task("T2", 1, ["src/a.py"]), task("T3", 1, ["BAD"])]
    w = world(tasks=tasks, recipe=(BAD,), rounds=1,
              behave={"files": {"T1": {"src/a.py": "one\n"}, "T2": {"src/a.py": "two\n"}, "T3": {"BAD": "1\n"}},
                      "units": {"resolve-1": {"mode": "ok", "merge": "T2"}, "fix-1": {"mode": "ok", "files": {"BAD": None}}}})
    r = w.run(root=root)
    m = line_of(r)
    S.ok("mechanical: a conflict and a red gate do not spend the review rounds (rounds 1): the run is done", bool(m) and m.group(2) == "done",
         "got %r %r" % (r.stdout[-300:], r.stderr[-300:]))
    if m:  # seen red on the code before: got [None], want [True]
        S.eq("update: a part run merges the default branch before wave 1", [x["args"].get("update") for x in w.steps(m.group(1), "integrate")][:1], [True])
    w = world(tasks=[task("T1", 1, ["BAD"])], recipe=(BAD,),
              behave={"files": {"T1": {"BAD": "1\n"}}, "units": {"fix-1": {"mode": "ok", "files": {"BAD": "2\n"}}, "fix-2": {"mode": "ok", "files": {"BAD": "3\n"}},
                                                             "fix-3": {"mode": "ok", "files": {"BAD": "4\n"}}}})
    r = w.run(root=root)
    m = line_of(r)
    S.ok("mechanical: the limit runs out: needs-owner, exit 3, naming the failure", bool(m) and m.group(2) == "needs-owner" and r.returncode == 3 and "mechanical" in m.group(3)
         and "gate failed" in m.group(3), "exit %d, got %r %r" % (r.returncode, r.stdout[-300:], r.stderr[-300:]))
    S.eq("mechanical: two fixers, no third", [u for u in units(w) if u.startswith("fix")], ["fix-1", "fix-2"])


def case_fix(root, S):
    w = world(behave={"units": {"fix": {"mode": "ok", "files": {"src/a.py": "fixed "}, "findings": ["F1"]}}})
    path = helpers.write(w.dir, "fix.json", json.dumps([{"id": "F1", "file": "src/a.py", "line": 1, "claim": "wrong", "evidence": "seen", "severity": "high"}]))
    r = w.run("--fix", path, root=root)
    m = line_of(r)
    S.ok("fix: done", bool(m) and m.group(2) == "done", "got %r %r" % (r.stdout[-300:], r.stderr[-300:]))
    S.eq("fix: one fixer, no executor, no review", units(w), ["fix"])
    if m:
        final = [x for x in w.steps(m.group(1), "integrate") if x["args"]["final"]]
        S.eq("fix: the final merge carries the findings", [x["args"]["findings"] for x in final], [["F1"]])


def case_gate_entry(root, S):
    w = world()
    w.put_done()
    r = w.run("--from", "gate", root=root)
    m = line_of(r)
    S.ok("from gate: done", bool(m) and m.group(2) == "done", "got %r %r" % (r.stdout[-300:], r.stderr[-300:]))
    S.eq("from gate: no executor and no review", units(w), [])
    if m:
        S.eq("from gate: the gate ran with no branch", [(x["args"]["branches"], x["args"]["final"]) for x in w.steps(m.group(1), "integrate")], [([], True)])


def case_revert(root, S):
    w = world()
    w.put_done(tasks=("T1",), findings=("X1",))
    r = w.run("--revert", "X1", root=root)
    m = line_of(r)
    S.ok("revert: done", bool(m) and m.group(2) == "done", "got %r %r" % (r.stdout[-300:], r.stderr[-300:]))
    S.eq("revert: no worker, no Orca call", (w.starts(), w.calls()), ([], []))
    S.ok("revert: the finding's commit is reverted on the phase branch", helpers.git(w.cwd, "log", "-1", "--format=%s").startswith("Revert"))
    # verify exits 2 when HEAD moves during checks: routed to needs-owner (exit 3), not failed (exit 1).
    # Seen red before the fix: FAIL: revert with HEAD moving during verify: needs-owner (exit 3): exit 1, got 'run ... failed: the gate failed after the revert: ...'
    move = "python3 -c \"import os,subprocess; os.path.exists('src/f-X1.txt') or subprocess.check_call(['git','commit','--allow-empty','-q','-m','moved'])\""
    w = world(recipe=(move,))
    w.put_done(tasks=("T1",), findings=("X1",))
    r = w.run("--revert", "X1", root=root)
    m = line_of(r)
    S.ok("revert with HEAD moving during verify: needs-owner (exit 3)", r.returncode == 3 and bool(m) and m.group(2) == "needs-owner" and "verify could not run" in m.group(3),
         "exit %d, got %r %r" % (r.returncode, r.stdout[-300:], r.stderr[-300:]))
    # verify exits 2 with no JSON (e.g. reverting the commit that provided package.json's only check script): needs-owner (exit 3), not failed.
    # Seen red before the fix: FAIL: revert with verify exiting 2 and no JSON: needs-owner (exit 3): exit 1, got 'run ... failed: fwx verify --json exited 2 with no JSON: ...'
    w = world(recipe=())
    helpers.stub(w.bin, "npm", "import sys\nsys.exit(0)\n")
    base = helpers.git(w.cwd, "rev-parse", "HEAD").strip()
    run_id = "01-alpha-%s-1" % base[:7]
    helpers.write(w.cwd, "package.json", json.dumps({"scripts": {"test": "true"}}))
    helpers.git(w.cwd, "add", "-A")
    helpers.git(w.cwd, "commit", "-q", "-m", "fix X1\n\nFwx-Finding: X1\nFwx-Run: %s" % run_id)
    r = w.run("--revert", "X1", root=root)
    m = line_of(r)
    S.ok("revert with verify exiting 2 and no JSON: needs-owner (exit 3)", r.returncode == 3 and bool(m) and m.group(2) == "needs-owner" and "verify could not run" in m.group(3),
         "exit %d, got %r %r" % (r.returncode, r.stdout[-300:], r.stderr[-300:]))


def case_security(root, S):
    w = world(tasks=[task("T1", 1, ["src/a.py"])])
    r = w.run("--security", root=root)
    S.eq("security: exit", r.returncode, 0)
    S.eq("security: a part run starts no security reviewer either (the close reviews)", [(x["unit"], x["marker"]["role"]) for x in w.starts()], [("T1", "executor")])


def case_refusals(root, S):
    w = world(recipe=("false",))
    r = w.run(root=root)
    S.eq("red base: exit 1 and no Orca call", (r.returncode, w.calls()), (1, []))
    w = world(tasks=[task("T1", 1, ["src/a.py"])])
    r = w.run(root=root)
    starts = [x for x in w.starts() if x["marker"]["role"] == "executor"]
    S.ok("no base-context file: the run starts its executor -> %d start, exit %d, stderr %r" % (len(starts), r.returncode, r.stderr[-200:]),
         r.returncode == 0 and len(starts) == 1)
    spec = starts[0]["spec"] if starts else ""
    S.ok("no base-context file: the spec holds the agent body and the brief line, and no `# Base context` mark",
         orca_mod.agent_body("executor") in spec and "Your brief is" in spec and "# Base context" not in spec, "spec %r" % spec[:200])


def case_registered(root, S):
    w = world(tasks=[task("T1", 1, ["src/a.py"])])
    w.behave["registered"] = [os.path.realpath(w.repo)]
    w.set_behave()
    w.run(root=root)
    S.eq("registered: a repo Orca already lists is not added again", len([c for c in w.calls() if c["argv"][:2] == ["repo", "add"]]), 0)


def case_one_run(root, S):
    sys.path.insert(0, os.path.join(ROOT, "lib"))
    from fwx.execute import run as run_mod
    w = world(tasks=[task("T1", 1, ["src/a.py"])])
    folder = os.path.join(w.common, "fwx", "runs", "01-alpha-0000000-9")
    helpers.write(folder, "state.json", json.dumps({"run": "01-alpha-0000000-9", "branch": "phase", "part_dir": w.part, "pid": os.getpid(), "state": "active",
                                                   "step": "executing", "workers": {}, "worktrees": [], "steps": []}))
    lock = run_mod.lock_branch(w.repo, "phase")
    try:
        r = w.run(root=root)
        rows = [x for x in w.fwx("wave", "list").stdout.splitlines() if "01-alpha-0000000-9" in x]  # while the lock is held: the lock is the run's life
    finally:
        lock.close()
    S.ok("one run per branch: a second run exits 2 naming the run and --resume", r.returncode == 2 and "01-alpha-0000000-9" in r.stderr and "--resume" in r.stderr,
         "exit %d, stderr %r" % (r.returncode, r.stderr[-300:]))
    S.eq("one run per branch: it started nobody", w.starts(), [])
    S.ok("`wave list` shows the live run", len(rows) == 1 and "alive" in rows[0], "got %r" % rows)


def case_list_order(root, S):
    """`wave list` is oldest run first, by the time the run started: the session takes the newest run of a part from the last line. Run ids sort wrong as text
    (`-10` before `-2`, a sha `f123456` after `2a3b4c5` whatever the order of the runs).
    Seen red with the list sorted by run id:
      FAIL: wave list: oldest first by start time: got ['01-alpha-aaaaaaa-1', '01-alpha-aaaaaaa-10', '01-alpha-aaaaaaa-2', '01-alpha-bbbbbbb-1'], want ['01-alpha-aaaaaaa-1', '01-alpha-aaaaaaa-2', '01-alpha-aaaaaaa-10', '01-alpha-bbbbbbb-1']"""
    w = world(tasks=[task("T1", 1, ["src/a.py"])])
    order = ["01-alpha-aaaaaaa-1", "01-alpha-aaaaaaa-2", "01-alpha-aaaaaaa-10", "01-alpha-bbbbbbb-1"]
    for n, name in enumerate(order):
        helpers.write(os.path.join(w.common, "fwx", "runs", name), "state.json", json.dumps({"run": name, "branch": "phase", "part_dir": w.part, "pid": 0, "state": "done",
                      "step": "done", "workers": {}, "worktrees": [], "steps": [], "started": 1000.0 + n}))
    listed = subprocess.run([sys.executable, os.path.join(root, "bin", "fwx"), "wave", "list"], cwd=w.cwd, env=w.env(), capture_output=True, text=True, timeout=60)
    rows = [x.split()[0] for x in listed.stdout.splitlines() if x.strip()]
    S.eq("wave list: oldest first by start time", rows, order)


def case_list_json(root, S):
    """`fwx wave list --json` prints `{"runs": [...]}` for the Orca panel and the chip (the plain `wave list` stays as it was). A finished run, a live one, a bad flag.
    Seen red on the code before it (`wave list` took no flag; the case returns at the first missing run):
      FAIL: list --json: exit 0 and one JSON document -> exit 2, stdout '', stderr 'usage: fwx wave list\\n'
      FAIL: list --json: one run: got 0, want 1
    The plain-output check passed on the old code: it pins the line the JSON must not change."""
    w = world()

    def fwx(*args):  # through `root`, so that a control tree is the code under test
        return subprocess.run([sys.executable, os.path.join(root, "bin", "fwx")] + list(args), cwd=w.cwd, env=w.env(), capture_output=True, text=True, timeout=60)
    r = w.run(root=root)
    m = line_of(r)
    S.ok("list --json: the run is done", bool(m) and m.group(2) == "done", "got %r %r" % (r.stdout[-200:], r.stderr[-200:]))
    if not m:
        return
    run, part = m.group(1), os.path.basename(w.part)
    plain = fwx("wave", "list")
    S.ok("list: plain output is one line per run, unchanged", plain.returncode == 0 and re.fullmatch(
        r"%s part=%s branch=phase done pid=\d+ dead workers=0/3 step=\S+( \S+)?\n" % (re.escape(run), re.escape(part)), plain.stdout) is not None, "got %r" % plain.stdout)
    j = fwx("wave", "list", "--json")
    try:
        doc = json.loads(j.stdout)
    except ValueError:
        doc = None
    S.ok("list --json: exit 0 and one JSON document -> exit %d, stdout %r, stderr %r" % (j.returncode, j.stdout[:80], j.stderr[:80]), j.returncode == 0 and isinstance(doc, dict))
    runs = (doc or {}).get("runs") or []
    S.eq("list --json: one run", len(runs), 1)
    if not runs:
        return
    x = runs[0]
    S.eq("list --json: the run's identity", (x["run"], x["part"], x["branch"], x["state"], x["alive"], isinstance(x["pid"], int), isinstance(x["orca_run"], str)),
         (run, part, "phase", "done", False, True, True))
    S.eq("list --json: the planned waves with their task ids", x["waves"], [{"n": 1, "tasks": ["T1", "T2"]}, {"n": 2, "tasks": ["T3"]}])
    S.eq("list --json: every worker, released, with its role and last line", sorted((k["unit"], k["role"], k["released"], bool(k["line"])) for k in x["workers"]),
         [("T1", "executor", True, True), ("T2", "executor", True, True), ("T3", "executor", True, True)])
    S.eq("list --json: a worker has exactly the keys the panel reads", sorted(x["workers"][0]), ["line", "released", "role", "state", "unit"])
    S.eq("list --json: the events are the last 8 progress lines, the newest last", len(x["events"]), 8)
    S.ok("list --json: the last event is the last wave's merge line, the run's last step -> %r" % x["events"][-1:], x["events"] and x["events"][-1].startswith("wave 2 merged"))
    S.eq("list --json: the events are the lines the run printed", [e for e in x["events"] if e not in r.stdout.splitlines()], [])
    S.eq("list --json: the result of a finished run", (x["result"] or {}).get("status"), "done")
    bad = fwx("wave", "list", "--bogus")
    S.eq("list: any other argument exits 2 with the usage", (bad.returncode, "usage: fwx wave list [--json]" in bad.stderr), (2, True))
    bad = fwx("wave", "list", "--json", "x")
    S.eq("list: --json with another argument exits 2 too", bad.returncode, 2)
    w = world(tasks=[task("T1", 1, ["src/a.py"])], behave={"units": {"T1": "later"}})
    p = start_run(w, root, FWX_RUN_LIMIT_S="60")
    wait_for(lambda: w.runs() and any(k.get("dispatch") for k in w.state(w.runs()[0])["workers"].values()))
    doc = json.loads(fwx("wave", "list", "--json").stdout or "{}")
    live = (doc.get("runs") or [None])[0]
    S.ok("list --json: a live run: active, alive, its worker started and not released -> got %s" % ((live["state"], live["alive"], live["workers"]) if live else None,),
         bool(live) and live["state"] == "active" and live["alive"] is True and live["step"] == "wave 1" and [(k["unit"], k["released"]) for k in live["workers"]] == [("T1", False)]
         and live["result"] is None)
    S.ok("list --json: a live run's events name the worker that started", bool(live) and any(e.startswith("worker T1 started") for e in live["events"]), "events %r" % (live or {}).get("events"))
    helpers.write(w.dir, "go-T1", "")
    finish_run(p)
    # Relaunch / --fix / --revert / malformed state.json: `done` is emitted, --fix/--revert suppress planned waves, and a broken state never crashes `wave list --json`.
    # Seen red before the fixes (blocker 1 & blocker 3):
    #   FAIL: list --json: --fix suppresses planned waves and carries done -> got ([{'n': 1, 'tasks': ['T1']}], None), want ([], ['T1'])
    #   FAIL: list --json: a malformed state.json does not crash wave list --json -> exit 1
    runs_dir = os.path.join(w.common, "fwx", "runs")
    helpers.write(os.path.join(runs_dir, "01-alpha-fix-1"), "state.json", json.dumps({
        "run": "01-alpha-fix-1", "part_dir": w.part, "branch": "phase", "state": "done", "pid": 1, "step": "fix",
        "args": {"waves": [{"n": 1, "tasks": [{"id": "T1"}]}], "done": ["T1"], "fix": {"brief": "b", "findings": []}},
        "workers": {}, "events": []}))
    helpers.write(os.path.join(runs_dir, "01-alpha-bad-1"), "state.json", json.dumps({
        "run": "01-alpha-bad-1", "part_dir": None, "branch": "phase", "state": "failed", "pid": True, "step": "start",
        "args": {"waves": [{"n": 1, "tasks": None}, "bad"], "done": None},
        "workers": {"k": "not-a-dict"}, "events": None}))
    j2 = fwx("wave", "list", "--json")
    try:
        by_id = {x["run"]: x for x in (json.loads(j2.stdout).get("runs") or [])}
    except ValueError:
        by_id = {}
    S.ok("list --json: a malformed state.json does not crash wave list --json -> exit %d, stderr %r" % (j2.returncode, j2.stderr[:120]),
         j2.returncode == 0 and "01-alpha-bad-1" in by_id and by_id["01-alpha-bad-1"]["pid"] is None and by_id["01-alpha-bad-1"]["workers"] == [] and by_id["01-alpha-bad-1"]["events"] == [])
    fx = by_id.get("01-alpha-fix-1") or {}
    S.eq("list --json: --fix suppresses planned waves and carries done", (fx.get("waves"), fx.get("done")), ([], ["T1"]))


# ---------------------------------------------------------------------------------------------------------------------- what the owner sees


def case_orca_missing(root, S):
    """With no `orca` on PATH a session-plane `wave run`, fresh or resumed, is refused before the base checks, a run record or any Orca call (exit 2, one line that
    names what to install). Before the preflight a fresh one ran the base, then ended `run <R> failed: orca: orca repo list: [Errno 2] No such file or directory:
    'orca'` with its record left in `wave list`. Seen failing on the code before it (PATH of the VCS and the shells only):
      FAIL: orca missing: a fresh run is refused, no run record: got (1, ['01-alpha-5d676eb-1']), want (2, [])
      FAIL: orca missing: a resumed run is refused: got (1, False, []), want (2, True, [])"""
    w = world()
    tools = helpers.git_tools(helpers.mkdtemp("fwx-tools-"))
    r = w.run(root=root, PATH=tools)
    S.eq("orca missing: a fresh run is refused, no run record", (r.returncode, w.runs()), (2, []))
    S.ok("orca missing: one line names what to install", "install Orca" in r.stderr and len(r.stderr.strip().splitlines()) == 1, "stderr %r" % r.stderr[-300:])
    S.eq("orca missing: no Orca call", w.calls(), [])
    name = "01-alpha-0000000-8"
    helpers.write(os.path.join(w.common, "fwx", "runs", name), "state.json", json.dumps({
        "run": name, "branch": "phase", "part_dir": w.part, "pid": 2 ** 22 + 1, "state": "active", "step": "wave 1", "workers": {}, "worktrees": [], "steps": [],
        "flags": {"control": None}, "args": {"plane": "session", "unattended": False}}))
    r = w.run("--resume", name, root=root, PATH=tools)
    S.eq("orca missing: a resumed run is refused", (r.returncode, "install Orca" in r.stderr, w.calls()), (2, True, []))


CASES = [case_loop, case_failure, case_end_row_shape, case_end_inner_raise, case_error, case_gate_red, case_retry, case_conflict, case_mechanical, case_fix, case_gate_entry, case_revert, case_security, case_refusals, case_registered, case_one_run, case_list_order, case_list_json, case_orca_missing]

if __name__ == "__main__":
    try:
        picked = [c for c in CASES if not sys.argv[1:] or c.__name__ in sys.argv[1:]]  # `test_wave_run_core.py case_x ...` runs only those cases
        s.ok("the cases named exist -> %d of %r" % (len(picked), sys.argv[1:]), len(picked) == (len(sys.argv[1:]) or len(CASES)))
        for case in picked:
            case(ROOT, s)
    finally:
        with WORLDS_LOCK:
            worlds = list(WORLDS)
        for w in worlds:
            w.stop()
    s.done()
