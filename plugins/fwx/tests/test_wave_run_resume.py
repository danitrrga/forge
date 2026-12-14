#!/usr/bin/env python3
"""`fwx wave run`, part resume of test_wave_run.py: --resume, kept reports, the lock and release, liveness, settings, transcripts, review fixes, discovery (lib/fwx/commands/wave.py, execute/run.py, execute/orca.py, execute/cleanup.py).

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
import subprocess
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.realpath(__file__)))
import helpers  # noqa: E402
from test_wave_prepare import task  # noqa: E402
from wave_run_world import (ROOT, T, WORLDS, WORLDS_LOCK, journal_units, kill_group, line_of, recorded, start_run, units, wait_for, world)  # noqa: E402
from fwx import sysutil  # noqa: E402

s = helpers.Suite()


def case_resume(root, S):
    w = world(tasks=[task("T1", 1, ["src/a.py"])], behave={"units": {"T1": "later"}})
    p = subprocess.Popen(w.argv(root), cwd=w.cwd, env=w.env(FWX_RUN_LIMIT_S=str(60 * T)), stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    w.procs.append(p)
    end = time.time() + 20 * T
    while time.time() < end and not (w.runs() and any(x.get("dispatch") for x in w.state(w.runs()[0])["workers"].values())):
        time.sleep(0.1)
    S.eq("resume: the first run started T1", units(w), ["T1"])
    helpers.deliberate_kill("resume case")
    p.kill()
    p.wait()
    run = w.runs()[0] if w.runs() else ""
    # a resumed run merges into whatever is checked out: on another branch it is refused before any step (CodeRabbit 4696262664).
    # Seen red on the code before the fix: FAIL: resume on another branch: exit 2, no step, no worker -> got (0, ...), want (2, ...)
    helpers.git(w.cwd, "checkout", "-q", "-b", "elsewhere")
    r = subprocess.run(w.argv(root, "--resume", run), cwd=w.cwd, env=w.env(), capture_output=True, text=True, timeout=120)
    S.eq("resume on another branch: exit 2, the branch named, no worker started", (r.returncode, "is on elsewhere" in r.stderr and "phase" in r.stderr, units(w)), (2, True, ["T1"]))
    helpers.git(w.cwd, "checkout", "-q", "phase")
    helpers.write(w.dir, "go-T1", "")
    r = subprocess.run(w.argv(root, "--resume", run), cwd=w.cwd, env=w.env(), capture_output=True, text=True, timeout=120)
    m = line_of(r)
    S.ok("resume: the run goes on to done", bool(m) and m.group(2) == "done" and m.group(1) == run, "got %r %r" % (r.stdout[-300:], r.stderr[-300:]))
    S.eq("resume: no worker the state already held is started again", units(w), ["T1", "r1"])
    S.ok("resume: every dispatch is released", all(d["released"] for d in w.dispatches().values()))


def case_resume_order(root, S):
    """A wave whose two tasks reported in the reverse of plan order (T2 before T1) is resumed, once cut during the review (DTC-190): the replay walks the
    tasks in plan order, so the journal's reports are matched by their unit, not by their position.
    Seen red on the code before the fix: FAIL: resume order: the resumed run goes on to done: got '... run 01-alpha-<sha>-1 failed: the journal of run
      01-alpha-<sha>-1 has `wave report` at step 0 and the run now makes `wave report`: it cannot be resumed' ''"""
    w = world(cap=2, tasks=[task("T1", 1, ["src/a.py"]), task("T2", 1, ["src/b.py"])], behave={"units": {"T1": "later", "T2": "later", "r1": "later"}})
    p = start_run(w, root, FWX_RUN_LIMIT_S=str(60 * T))
    S.ok("resume order: both tasks were started", bool(wait_for(lambda: len(units(w)) == 2 or p.poll() is not None)) and p.poll() is None, "units %r" % units(w))
    helpers.write(w.dir, "go-T2", "")
    wait_for(lambda: journal_units(w) == ["T2"] or p.poll() is not None)
    helpers.write(w.dir, "go-T1", "")
    wait_for(lambda: recorded(w, "r1") or p.poll() is not None, secs=60 * T)  # a bound, not a pace: about 20 s to reach r1 on Windows
    S.eq("resume order: the first run's reports came T2 then T1, and it was cut during the review", (journal_units(w), units(w), p.poll()), (["T2", "T1"], ["T1", "T2", "r1"], None))
    kill_group(p)
    run = w.runs()[0] if w.runs() else ""
    helpers.write(w.dir, "go-r1", "")
    r = w.run("--resume", run, root=root, FWX_RUN_LIMIT_S=str(60 * T))
    m = line_of(r)
    S.ok("resume order: the resumed run goes on to done", bool(m) and m.group(2) == "done" and m.group(1) == run, "got %r %r" % (r.stdout[-300:], r.stderr[-300:]))
    S.eq("resume order: no worker the state already held is started again", units(w), ["T1", "T2", "r1"])
    S.eq("resume order: each report is in the journal once, in the order the first run made them", journal_units(w), ["T2", "T1"])


def case_report_kept(root, S):
    """A run's reports outlive its worktrees (DTC-190): each worker's report.json is copied into the run's folder (`runs/<R>/reports/<unit>/report.json`)
    when the worker is released, before the cleanup removes its worktree, so a run cut during the review keeps the reviewers' evidence. Here the
    executor settles (its report is kept as it settles) and the reviewer runs past its limit (kept as it is stopped); the run ends failed.
    Seen red on the code before the fix: FAIL: report kept: r1's report.json is in the run's folder, as the reviewer wrote it: got None, want {...}"""
    finding = {"id": "f1", "severity": "blocker", "where": "src/a.py:1", "what": "kept"}
    w = world(tasks=[task("T1", 1, ["src/a.py"])], behave={"units": {"r1": {"mode": "later", "findings": [finding]}}})
    r = w.run(root=root)
    m = line_of(r)
    S.ok("report kept: the run ends failed, the reviewer past its limit", bool(m) and m.group(2) == "failed" and "r1 ran past its limit" in m.group(3), "got %r %r" % (r.stdout[-300:], r.stderr[-300:]))
    if not m:
        return
    run = m.group(1)
    wts = {x["unit"]: x["worktree"] for x in w.starts()}
    S.ok("report kept: the cleanup removed the reviewer's worktree", bool(wts.get("r1")) and not os.path.exists(wts["r1"]), "worktrees %r" % wts)

    def kept(unit):
        try:
            with open(os.path.join(w.common, "fwx", "runs", run, "reports", unit, "report.json"), encoding="utf-8") as f:
                return json.load(f)
        except (OSError, ValueError):
            return None
    got = kept("r1")
    S.eq("report kept: r1's report.json is in the run's folder, as the reviewer wrote it", got and got.get("findings"), [finding])
    S.eq("report kept: T1's report.json is in the run's folder", (kept("T1") or {}).get("status"), "done")
    S.eq("report kept: the state names where each was kept", sorted(os.path.relpath(x["report"], os.path.join(w.common, "fwx", "runs", run)).replace(os.sep, "/")
                                                                 for x in w.state(run)["workers"].values() if x.get("report")),
         ["reports/T1/report.json", "reports/r1/report.json"])


def case_resume_retry(root, S):
    """A wave whose second task in plan order reported first with a retry (its `wave fix` lies between the reports in the journal) is resumed (DTC-190 review):
    the replay finds T1's report past T2's `wave fix`, and T2's `wave fix` is still replayed in its turn, not made again.
    Seen red on the code before the fix: FAIL: resume retry: the resumed run goes on to done: got '... failed: the journal of run ... has `wave report` at step 0
      and the run now makes `wave report`: it cannot be resumed'"""
    w = world(cap=2, tasks=[task("T1", 1, ["src/a.py"]), task("T2", 1, ["src/b.py"])],
              behave={"units": {"T1": "later", "T2": ["failed-report", "ok"], "r1": "later"}})
    p = start_run(w, root, FWX_RUN_LIMIT_S=str(60 * T))
    wait_for(lambda: journal_units(w) == ["T2", "T2"] or p.poll() is not None)
    helpers.write(w.dir, "go-T1", "")
    wait_for(lambda: recorded(w, "r1") or p.poll() is not None, secs=60 * T)  # a bound, not a pace: about 20 s to reach r1 on Windows
    S.eq("resume retry: the first run's reports came T2 (retry), T2, then T1, and it was cut during the review", (journal_units(w), units(w), p.poll()),
         (["T2", "T2", "T1"], ["T1", "T2", "T2", "r1"], None))
    kill_group(p)
    run = w.runs()[0] if w.runs() else ""
    fixes = [x["words"][:2] for x in w.state(run)["steps"]].count(["wave", "fix"]) if run else None
    helpers.write(w.dir, "go-r1", "")
    r = w.run("--resume", run, root=root, FWX_RUN_LIMIT_S=str(60 * T))
    m = line_of(r)
    S.ok("resume retry: the resumed run goes on to done", bool(m) and m.group(2) == "done" and m.group(1) == run, "got %r %r" % (r.stdout[-300:], r.stderr[-300:]))
    S.eq("resume retry: no worker the state already held is started again", units(w), ["T1", "T2", "T2", "r1"])
    S.eq("resume retry: the journal's reports and its one `wave fix` are each there once", (journal_units(w), fixes,
         [x["words"][:2] for x in w.state(run)["steps"]].count(["wave", "fix"])), (["T2", "T2", "T1"], 1, 1))


def case_resume_retry_mirror(root, S):
    """The mirror of case_resume_retry (DTC-190, second review): the task replayed out of order is the one that retried. T2 reports first, then T1 reports a retry
    (its reply held back by the fake's `reply_delay`), its `wave fix`, its second attempt. On resume T1's report and its `wave fix` are both found past T2's report.
    The cut waits for r1 in the run's state, not in the fake's log: cut between the two, the resume met r1's worktree already made and failed closed (case_resume_cut_start).
    Seen red on the code before the one rule: FAIL: resume retry mirror: the resumed run goes on to done: got '... failed: the journal of run ... has `wave report`
      at step 0 and the run now makes `wave fix`: it cannot be resumed'"""
    w = world(cap=2, tasks=[task("T1", 1, ["src/a.py"]), task("T2", 1, ["src/b.py"])],
              behave={"units": {"T1": [{"mode": "failed-report", "reply_delay": 1.0 * T}, "ok"], "T2": "ok", "r1": "later"}})
    p = start_run(w, root, FWX_RUN_LIMIT_S=str(60 * T), FWX_RUN_IDLE_S=str(4 * T))
    wait_for(lambda: recorded(w, "r1") or p.poll() is not None, secs=60 * T)  # a bound, not a pace: about 20 s to reach r1 on Windows
    S.eq("resume retry mirror: the first run's reports came T2, T1 (retry), T1, and it was cut during the review", (journal_units(w), units(w), p.poll()),
         (["T2", "T1", "T1"], ["T1", "T2", "T1", "r1"], None))
    kill_group(p)
    run = w.runs()[0] if w.runs() else ""
    helpers.write(w.dir, "go-r1", "")
    r = w.run("--resume", run, root=root, FWX_RUN_LIMIT_S=str(60 * T))
    m = line_of(r)
    S.ok("resume retry mirror: the resumed run goes on to done", bool(m) and m.group(2) == "done" and m.group(1) == run, "got %r %r" % (r.stdout[-300:], r.stderr[-300:]))
    S.eq("resume retry mirror: no worker the state already held is started again", units(w), ["T1", "T2", "T1", "r1"])
    S.eq("resume retry mirror: the journal's reports and its one `wave fix` are each there once",
         (journal_units(w), [x["words"][:2] for x in w.state(run)["steps"]].count(["wave", "fix"]) if run else None), (["T2", "T1", "T1"], 1))


def case_resume_cut_start(root, S):
    """A run cut while Orca starts a worker (its worktree made and recorded in the state, the worker not yet) fails closed on resume: Orca may have started
    that worker already (its output goes to ignored paths, so the worktree reads clean), and the run cannot see the old run's dispatches, so the resume does
    not reuse the worktree and starts no second worker: it ends failed and the owner decides (its cleanup then removes the worktree as any failed run's does,
    which keeps one only when it is dirty). The fake's `start_hang` holds the start, so the cut always falls there.
    Seen red against an adopting launch (the first commit of this change): FAIL: cut start: the resume fails closed on T1's worktree: got 'run 01-alpha-<sha>-1 done: ...'"""
    w = world(tasks=[task("T1", 1, ["src/a.py"])], behave={"units": {}, "start_hang": ["T1"]})
    p = start_run(w, root, FWX_RUN_LIMIT_S=str(60 * T))
    got = wait_for(lambda: os.path.exists(os.path.join(w.dir, "hung-T1")) or p.poll() is not None)
    S.ok("cut start: the first run is cut while Orca starts T1", bool(got) and p.poll() is None, "units %r" % units(w))
    kill_group(p)
    run = w.runs()[0] if w.runs() else ""
    st = w.state(run) if run else {}
    S.eq("cut start: T1's worktree is made and recorded, no worker is", (sorted(x["unit"] for x in st.get("worktrees", [])), sorted(st.get("workers", {}))), (["T1"], []))
    r = w.run("--resume", run, root=root, FWX_RUN_LIMIT_S=str(60 * T))
    m = line_of(r)
    S.ok("cut start: the resume fails closed on T1's worktree", bool(m) and m.group(2) == "failed" and "no worker is" in m.group(3), "got %r %r" % (r.stdout[-300:], r.stderr[-300:]))
    S.eq("cut start: no worker started", units(w), [])


def case_replay_merge_fence(root, S):
    """The replay never looks past a `wave merge` (DTC-190, second review): with the journal [report T1, merge, report T2, merge], a run that now makes T2's report
    where the journal holds the first merge cannot be resumed, though an identical report lies past that merge; the same journal replayed in its own order passes.
    Seen red on the code before the one rule: FAIL: merge fence: a report asked at a merge entry cannot be resumed: got 'replayed entry 2', want 'cannot be resumed'"""
    from fwx.execute import run as run_mod

    def words(*w):
        return ["wave"] + list(w)
    journal = [{"words": words("report", "--unit", "T1"), "rc": 0, "result": {"n": 0}}, {"words": words("merge", "--branches", "a"), "rc": 0, "result": {"n": 1}},
               {"words": words("report", "--unit", "T2"), "rc": 0, "result": {"n": 2}}, {"words": words("merge", "--branches", "b"), "rc": 0, "result": {"n": 3}}]

    def replay(calls):
        r = run_mod.Run.__new__(run_mod.Run)
        r.run, r.seq, r.taken, r.st = "R-1", 0, set(), {"steps": [dict(x) for x in journal]}
        got = []
        try:
            for c in calls:
                got.append("replayed entry %d" % r.step(*c)[1]["n"])
        except run_mod.Stop as e:
            got.append("cannot be resumed" if "cannot be resumed" in e.reason else e.reason)
        return got

    S.eq("merge fence: a report asked at a merge entry cannot be resumed", replay([journal[0]["words"], journal[2]["words"]])[-1], "cannot be resumed")
    S.eq("merge fence: the journal replayed in its own order passes", replay([x["words"] for x in journal]), ["replayed entry %d" % k for k in range(4)])


def case_report_contained(root, S):
    """`keep_report` copies only a report.json whose real path stays in the worker's worktree (report.read_report_json's rule) and of at most REPORT_MAX bytes
    (DTC-190 review): a `.fwx-agent/<run>` that is a link (a symlink, or an NTFS junction on Windows) to a folder outside is not followed, a larger report is
    not copied and is named in `report_errors`; a plain report is copied.
    Seen red on the code before the fix: FAIL: contained: a report behind a linked .fwx-agent/<run> is not copied: got True, want False"""
    import types
    from fwx.execute import run as run_mod
    run = "01-alpha-0000000-1"
    base = helpers.mkdtemp("fwx-keep-")

    def keep(wt, unit):
        ns = types.SimpleNamespace(run=run, folder=os.path.join(base, "runfolder-%s" % unit), st={})
        rec = {"worktree": wt, "unit": unit}
        run_mod.Run.keep_report(ns, rec)
        return ns, rec, os.path.join(ns.folder, "reports", unit, "report.json")

    wt = os.path.join(base, "wt", "%s-T1" % run)
    helpers.write(os.path.join(wt, ".fwx-agent", run, "T1"), "report.json", json.dumps({"status": "done"}))
    ns, rec, dest = keep(wt, "T1")
    S.ok("contained: a plain report is copied and named", os.path.isfile(dest) and rec.get("report") == dest and not ns.st.get("report_errors"), "rec %r st %r" % (rec, ns.st))

    big = os.path.join(base, "wt", "%s-T2" % run)
    helpers.write(os.path.join(big, ".fwx-agent", run, "T2"), "report.json", "{\"x\": \"" + "a" * (run_mod.REPORT_MAX + 1) + "\"}")
    ns, rec, dest = keep(big, "T2")
    S.ok("contained: a report over REPORT_MAX is not copied and is named in report_errors", not os.path.exists(dest) and "report" not in rec
         and any("T2" in e and "bytes" in e for e in ns.st.get("report_errors") or []), "rec %r st %r" % (rec, ns.st))

    outside = os.path.join(base, "outside")
    helpers.write(os.path.join(outside, "T3"), "report.json", json.dumps({"status": "secret"}))
    lwt = os.path.join(base, "wt", "%s-T3" % run)
    os.makedirs(os.path.join(lwt, ".fwx-agent"))
    link = os.path.join(lwt, ".fwx-agent", run)
    if helpers.can_symlink():
        os.symlink(outside, link, target_is_directory=True)
    elif sysutil.WINDOWS:
        subprocess.run(["cmd", "/c", "mklink", "/J", link, outside], capture_output=True)
    if not os.path.isdir(link):
        helpers.not_run_case("contained: a report behind a linked .fwx-agent/<run>", helpers.NO_LINK)
        return
    ns, rec, dest = keep(lwt, "T3")
    S.eq("contained: a report behind a linked .fwx-agent/<run> is not copied", os.path.exists(dest), False)


def case_cleanup_keeps_reports(root, S):
    """`fwx wave remove --run R` (the `cleanup` step) keeps the workers' reports too (DTC-190 follow-up): a run whose coordinator was killed outright released nobody, so no report.json
    was copied, and the cleanup removed worktrees whose report.json (git-ignored, so not "uncommitted work") was the only copy. Two worker worktrees of a finished
    run (state.json names them): T8's report is not in the run's folder, T9's is, with other content. After the cleanup both worktrees are gone, T8's report
    is in `reports/T8/report.json` as written, and T9's copy is untouched (never overwritten).
    Seen red on the code before the fix: FAIL: cleanup keeps reports: T8's report is in the run's folder, as the worker wrote it: got None, want {'status': 'done', 'who': 'T8'}"""
    w = world(tasks=[task("T1", 1, ["src/a.py"])])
    r = w.run(root=root)
    m = line_of(r)
    if not S.ok("cleanup keeps reports: the toy run ends", bool(m), "got %r %r" % (r.stdout[-300:], r.stderr[-300:])):
        return
    run = m.group(1)
    folder = os.path.join(w.common, "fwx", "runs", run)
    base = helpers.mkdtemp("fwx-keepclean-")
    st = w.state(run)
    wts = {}
    for unit in ("T8", "T9"):
        wt = os.path.realpath(os.path.join(base, "%s-%s" % (run, unit)))
        helpers.git(w.cwd, "worktree", "add", "-q", "--detach", wt)
        helpers.write(os.path.join(wt, ".fwx-agent"), ".gitignore", "*\n")
        helpers.write(os.path.join(wt, ".fwx-agent", run, unit), "report.json", json.dumps({"status": "done", "who": unit}))
        st["worktrees"].append({"path": wt, "branch": None, "role": "executor", "unit": unit})
        wts[unit] = wt
    helpers.write(folder, "state.json", json.dumps(st))
    helpers.write(os.path.join(folder, "reports", "T9"), "report.json", json.dumps({"status": "kept earlier", "who": "copy"}))

    def kept(unit):
        try:
            with open(os.path.join(folder, "reports", unit, "report.json"), encoding="utf-8") as f:
                return json.load(f)
        except (OSError, ValueError):
            return None
    c = w.fwx("wave", "remove", "--run", run)
    S.ok("cleanup keeps reports: the command exits 0 and removes both worktrees", c.returncode == 0 and not any(os.path.exists(p) for p in wts.values()),
         "exit %d, %r %r, worktrees %r" % (c.returncode, c.stdout[-300:], c.stderr[-300:], {u: os.path.exists(p) for u, p in wts.items()}))
    S.eq("cleanup keeps reports: T8's report is in the run's folder, as the worker wrote it", kept("T8"), {"status": "done", "who": "T8"})
    S.eq("cleanup keeps reports: a copy already there (T9) is not overwritten", kept("T9"), {"status": "kept earlier", "who": "copy"})


def case_lock(root, S):
    """Two `wave run` on one branch cannot both pass the check for a live run before either is recorded (CodeRabbit 4696262872): a branch lock held
    for the whole command. Seen red on the code before the fix: FAIL: a branch whose lock is held: the run exits 2 and starts nobody -> got (0, ['T1', 'r1'])."""
    sys.path.insert(0, os.path.join(ROOT, "lib"))
    from fwx.execute import run as run_mod
    w = world(tasks=[task("T1", 1, ["src/a.py"])])
    if not S.ok("run.py names the branch lock", hasattr(run_mod, "lock_path")):
        return
    path = run_mod.lock_path(w.repo, "phase")
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "a+b") as held:
        sysutil.try_lock(held)
        r = w.run(root=root)
        S.eq("a branch whose lock is held: the run exits 2 and starts nobody", (r.returncode, "starting or running" in r.stderr, units(w)), (2, True, []))
    r = w.run(root=root)
    S.eq("the lock released (its holder gone): the run goes", (r.returncode, units(w)), (0, ["T1", "r1"]))
    S.ok("the lock file does not read as a run", [x for x in w.fwx("wave", "list").stdout.splitlines() if x.strip()] != [] and ".lock" not in w.fwx("wave", "list").stdout)


def case_release(root, S):
    """A worker whose release fails keeps its slot and its worktree (CodeRabbit 4696262860, 4696262886, and the null `message` of 4696262711).
    Seen red on the code before the fix:
      FAIL: cap 1, T1 cannot be released: no other worker starts -> ['T1', 'T2', 'T3', 'r1']
      FAIL: the reviewer whose release failed keeps its worktree -> removed
      FAIL: orca's error with a null message is an OrcaError, the run ends with a line -> exit 1 / script error: TypeError"""
    w = world(behave={"release_fail": ["T1"]})
    r = w.run(root=root)
    m = line_of(r)
    S.eq("cap 1, T1 cannot be released: no other worker starts", units(w), ["T1"])
    S.ok("the run ends failed naming the worker that could not be released", bool(m) and m.group(2) == "failed" and "T1 could not be released" in m.group(3), "got %r %r" % (r.stdout[-300:], r.stderr[-300:]))
    S.ok("an orca error whose message is null does not become a script error", not m or "TypeError" not in m.group(3), m.group(3) if m else r.stderr[-200:])
    w = world(tasks=[task("T1", 1, ["src/a.py"])], behave={"release_fail": ["r1"]})
    r = w.run(root=root)
    m = line_of(r)
    reviewer = next((x["worktree"] for x in w.starts() if x["unit"] == "r1"), "")
    S.ok("the reviewer whose release failed keeps its worktree -> %s" % ("kept" if os.path.isdir(reviewer) else "removed"), bool(reviewer) and os.path.isdir(reviewer))
    S.ok("and the line says it was kept", bool(m) and "kept" in r.stdout and "1 worktree kept" in m.group(3), "got %r" % r.stdout[-300:])
    S.ok("a worker whose release failed is not named a worktree to remove: the kept reason says why", "could not be released" in r.stderr, r.stderr[-300:])


def case_alive(root, S):
    """A pid whose signal 0 is refused (EPERM; ERROR_ACCESS_DENIED on Windows) is a live process (CodeRabbit 4696262805). Seen red on the code before the fix:
    FAIL: alive(pid) when kill answers EPERM -> False"""
    sys.path.insert(0, os.path.join(ROOT, "lib"))
    from fwx.execute import run as run_mod
    if sysutil.WINDOWS:
        import ctypes
        real_k32 = sysutil._kernel32

        class FakeK32:
            def OpenProcess(self, access, inherit, pid):
                ctypes.set_last_error(5)  # ERROR_ACCESS_DENIED
                return 0
        sysutil._kernel32 = lambda: FakeK32()
        try:
            got = run_mod.alive(4)
        finally:
            sysutil._kernel32 = real_k32
        S.eq("alive(pid) when OpenProcess answers ERROR_ACCESS_DENIED -> %s" % got, got, True)
    else:
        real = os.kill

        def kill(pid, sig):
            raise PermissionError(1, "Operation not permitted")
        os.kill = kill
        try:
            got = run_mod.alive(1)
        finally:
            os.kill = real
        S.eq("alive(pid) when kill answers EPERM -> %s" % got, got, True)
    S.eq("a pid that is gone is not alive", run_mod.alive(2 ** 22 + 12345), False)


def case_settings_mode(root, S):
    """The settings copy of a worker is private when the original is (CodeRabbit 4696262748). Seen red on the code before the fix:
    FAIL: a worker's settings copy is mode 0600 -> 0644"""
    w = world(tasks=[task("T1", 1, ["src/a.py"])])
    os.chmod(os.path.join(w.repo, ".claude", "settings.local.json"), 0o600)
    old = os.umask(0o022)
    try:
        r = w.run(root=root)
    finally:
        os.umask(old)
    starts = w.starts()
    modes = [x["settings_mode"] for x in starts]
    privs = [x["settings_private"] for x in starts]
    S.ok("the run ends done", bool(line_of(r)) and line_of(r).group(2) == "done", r.stderr[-200:])
    if sysutil.WINDOWS:
        S.eq("a worker's settings copy is private -> %s" % privs, privs and set(privs), {True})
    else:
        S.eq("a worker's settings copy is mode 0600 -> %s" % [oct(m) for m in modes], modes and set(modes), {0o600})


def case_transcript(root, S):
    """`orca.last_text` stops on an empty page or `limited: false` even with a non-empty end cursor, and picks the last reply line
    even when closing prose follows `worker_done`; the spec puts `worker_done` before the final reply line.
    Seen red before the fix:
      FAIL: transcript: trailing prose causes no relaunch: got ['T1', 'T1'], want ['T1', 'r1']
      FAIL: transcript: worker-read stops at end cursor (3 for 2-page limited=True, 1 for limited=False): got (50, None), want (3, 1)"""
    w = world(tasks=[task("T1", 1, ["src/a.py"])],
              behave={"units": {"T1": {"mode": "ok", "pages": 2, "trailing": "Done, I sent worker_done to the coordinator."}}})
    r = w.run(root=root)
    m = line_of(r)
    S.ok("transcript: done despite trailing prose and multi-page transcript", bool(m) and m.group(2) == "done", "got %r %r" % (r.stdout[-300:], r.stderr[-300:]))
    S.eq("transcript: trailing prose causes no relaunch", units(w), ["T1", "r1"])
    reads = {}
    for c in w.calls():
        if c["argv"][:2] == ["orchestration", "worker-read"]:
            reads[c["dispatch"]] = reads.get(c["dispatch"], 0) + 1
    by_unit = {d["unit"]: reads.get(k, 0) for k, d in w.dispatches().items()}
    S.eq("transcript: worker-read stops at end cursor (3 for 2-page limited=True, 1 for limited=False)", (by_unit.get("T1"), by_unit.get("r1")), (3, 1))
    spec = w.starts()[0]["spec"] if w.starts() else ""
    S.ok("transcript: spec puts worker_done before ending the turn with the reply line",
         "worker_done" in spec and "first" in spec[spec.rfind("worker_done") - 80:] and "When you have returned your last line" not in spec, spec[-260:])


def case_review_fix(root, S):
    """A reviewer returning findings triggers `review()`'s fixer + re-merge + second pass; `--control-findings` given as a relative path
    from a subdirectory still reaches `wave findings`.
    Seen red before the fix:
      FAIL: control-findings relative from subdir: done and fixed r1-C1: exit 1, units ['T1', 'r1'], out '... --control-findings ... cannot be read ...'"""
    finding = {"id": "F1", "file": "src/a.py", "line": 1, "claim": "wrong value", "evidence": "seen", "severity": "high"}
    w = world(tasks=[task("T1", 1, ["src/a.py"])],
              behave={"units": {"r1": {"mode": "ok", "findings": [finding]},
                                "fix-1": {"mode": "ok", "files": {"src/a.py": "fixed "}, "findings": ["r1-F1"]}}})
    r = w.run(root=root)
    m = line_of(r)
    S.ok("review fix: done after fixer and second pass", bool(m) and m.group(2) == "done", "got %r %r" % (r.stdout[-300:], r.stderr[-300:]))
    S.eq("review fix: executor, r1, fix-1, r2", units(w), ["T1", "r1", "fix-1", "r2"])
    if m:
        S.eq("review fix: one round spent", len(w.steps(m.group(1), "fix-round")), 1)
    S.ok("review fix: Fwx-Finding trailer merged on phase branch", "Fwx-Finding: r1-F1" in helpers.git(w.cwd, "log", "-n", "5"))
    # relative `--control-findings` from a subdirectory of the worktree
    w2 = world(tasks=[task("T1", 1, ["src/a.py"])],
               behave={"units": {"fix-1": {"mode": "ok", "files": {"src/a.py": "ctrl "}, "findings": ["r1-C1"]}}})
    helpers.write(w2.cwd, "sub/keep.txt", "k\n")
    helpers.git(w2.cwd, "add", "-A")
    helpers.git(w2.cwd, "commit", "-q", "-m", "add subdir")
    ctrl_abs = helpers.write(w2.dir, "ctrl.json", json.dumps([{"id": "C1", "file": "src/a.py", "line": 1, "claim": "control", "evidence": "seen", "severity": "high"}]))
    subdir = os.path.join(w2.cwd, "sub")
    ctrl_rel = os.path.relpath(ctrl_abs, subdir)
    r2 = w2.run("--control-findings", ctrl_rel, root=root, cwd=subdir)
    m2 = line_of(r2)
    S.ok("control-findings relative from subdir: done and fixed r1-C1", bool(m2) and m2.group(2) == "done" and units(w2) == ["T1", "r1", "fix-1", "r2"],
         "exit %d, units %r, out %r, err %r" % (r2.returncode, units(w2), r2.stdout[-200:], r2.stderr[-200:]))


def case_discover(root, S):
    """Orca knows a worktree only once it has discovered it: `worker-start` of one fwx had just made with `git worktree add` answered
    `selector_not_found` (live, Orca 1.4.273, run 10-nested-repos-f97847b-1: `orca orchestration worker-start failed (exit 1): selector_not_found: No workspace
    matches --worktree path:.../10-nested-repos-f97847b-1-T5. Nothing was started; no effects were applied.`). Orca has no command that makes it discover a path at once
    (`orca help worktree`, `orca help repo`: only `worktree create` and `repo add`), so fwx polls `worktree show` and retries a `selector_not_found` of `worker-start`.
    Seen red on the code before the fix (the fake knows a worktree only after 2 `worktree show` calls):
    FAIL: discover: the run is done -> got 'run <id> failed: orca orchestration worker-start failed (exit 1): selector_not_found: No workspace matches --worktree path:...'."""
    fast = {"FWX_ORCA_DISCOVER_POLL_S": "0.05"}
    w = world(tasks=[task("T1", 1, ["src/a.py"])], behave={"discover_after": 2})
    r = w.run(root=root, **fast)
    m = line_of(r)
    S.ok("discover: the run is done -> %s" % (r.stdout.strip().splitlines() or ["no output"])[-1][:200], bool(m) and m.group(2) == "done", "got %r %r" % (r.stdout[-300:], r.stderr[-300:]))
    shows = [c["show"] for c in w.calls() if "show" in c and c["argv"][:2] == ["worktree", "show"]]
    S.ok("discover: worker-start waited for Orca to know the worktree -> %d show calls" % len(shows), len(shows) >= 3 and len(set(shows)) <= len(units(w)), "shows %r" % shows)
    S.eq("discover: the units started", units(w), ["T1", "r1"])
    w = world(tasks=[task("T1", 1, ["src/a.py"])], behave={"start_not_found": 2})
    r = w.run(root=root, **fast)
    m = line_of(r)
    S.ok("discover: a selector_not_found of worker-start itself is retried and the run is done", bool(m) and m.group(2) == "done", "got %r %r" % (r.stdout[-300:], r.stderr[-300:]))
    S.eq("discover: the first worker-start of a worktree was tried 3 times", w.state_json()["start_tries"].get(w.starts()[0]["worktree"]) if w.starts() else None, 3)
    w = world(tasks=[task("T1", 1, ["src/a.py"])], behave={"discover_after": 10 ** 6})
    r = w.run(root=root, FWX_ORCA_DISCOVER_POLL_S="0.05", FWX_ORCA_DISCOVER_S=str(0.4 * T))
    m = line_of(r)
    S.ok("discover: a worktree Orca never knows ends the run failed, naming it", bool(m) and m.group(2) == "failed" and "-T1" in m.group(3) and "never discovered" in m.group(3),
         "got %r %r" % (r.stdout[-300:], r.stderr[-300:]))
    S.eq("discover: no worker started and the worktree is removed", (units(w), [p for p in w.worktrees() if "-T1" in os.path.basename(p)]), ([], []))


CASES = [case_resume, case_resume_order, case_report_kept, case_resume_retry, case_resume_retry_mirror, case_resume_cut_start, case_replay_merge_fence, case_report_contained, case_cleanup_keeps_reports, case_lock, case_release, case_alive, case_settings_mode, case_transcript, case_review_fix, case_discover]

if __name__ == "__main__":
    try:
        picked = [c for c in CASES if not sys.argv[1:] or c.__name__ in sys.argv[1:]]  # `test_wave_run_resume.py case_x ...` runs only those cases
        s.ok("the cases named exist -> %d of %r" % (len(picked), sys.argv[1:]), len(picked) == (len(sys.argv[1:]) or len(CASES)))
        for case in picked:
            case(ROOT, s)
    finally:
        with WORLDS_LOCK:
            worlds = list(WORLDS)
        for w in worlds:
            w.stop()
    s.done()
