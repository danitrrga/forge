#!/usr/bin/env python3
r"""The closing run's loop (`fwx wave close`, lib/fwx/execute/run.py `close_review` and `spend`, execute/integrate.py `fix_round`, commands/wave.py): the one review of a phase
reviews, fixes, runs the CI gate (which pushes), re-checks, bounded by `rounds` counted from the close run's own steps; a council seat that ends failed is relaunched once on Claude.

The toy world and its fake `orca` are wave_run_world.py's. A part run ends after its gate (test_wave_run_core.py), so each case first runs the part, then closes the phase.

Seen red on the code before it (the close's pass found a finding and a part run reviewed):
  FAIL: a finding fixed in the close: the close run is done -> got needs-owner: 'the closing review found findings to fix on <head>: ...'
  FAIL: a part's rounds are not the close's: the close run is done -> got failed: 'rounds exhausted (3/3): ...' (the phase's audit.tsv holds the part's 2)
  FAIL: a finding back on every pass: the close ends needs-owner naming r4-F1 -> got needs-owner without the id ('the closing review found findings to fix')
  FAIL: a close fix whose CI stays red: the close run is needs-owner, exit 3 -> got failed, exit 1: 'rounds exhausted (3/3)' (spend counted the phase's audit.tsv)
  FAIL: a council seat that fails once: its second launch is on claude -> got [('antigravity', 'gemini-4-neon'), ('antigravity', 'gemini-4-neon')]
  FAIL: one end mail after the arm: got ['[01-alpha] run ... done'], want ['[01-alpha] close done']
  FAIL: an update with nothing to fix runs the gate: got [{'update': True}], want [{'update': True}, {'final': True}]
"""
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.realpath(__file__)))
import helpers  # noqa: E402
import test_wave_prepare as wp  # noqa: E402
import wave_run_world as wr  # noqa: E402

ROOT = helpers.ROOT
sys.path.insert(0, os.path.join(ROOT, "lib"))
from fwx.core import rounds  # noqa: E402

for k in [k for k in os.environ if k.startswith("GIT_")]:
    del os.environ[k]

s = helpers.Suite()

FINDING = {"id": "F1", "file": "src/a.py", "line": 1, "claim": "a.py drops the last row", "evidence": "line 1", "severity": "medium"}


def fixing(n, **extra):
    """The fixer `fix-n` of a close: it commits `src/a.py` with the finding `r<n>-F1` of the pass before."""
    return dict({"mode": "ok", "files": {"src/a.py": "fixed %d " % n}, "findings": ["r%d-F1" % n]}, **extra)


def close_world(recipe=("true",), units=None, tasks=None, files=None):
    w = wr.world(tasks=tasks or [wp.task("T1", 1, ["src/a.py"])], recipe=recipe, behave={"units": units or {}, "files": files or wr.FILES})
    r = w.run(root=ROOT)
    m = wr.line_of(r)
    s.ok("the part run is done before the close", bool(m) and m.group(2) == "done", "exit %d, %r %r" % (r.returncode, r.stdout[-200:], r.stderr[-200:]))
    return w


def close(w):
    r = helpers.fwx(w.cwd, "wave", "close", "--phase", w.part, env=w.env())
    runs = [x for x in w.runs() if (w.state(x).get("args") or {}).get("from") == "close"]
    st = w.state(runs[-1]) if runs else {}
    return r, st


def case_fix(S):
    """One finding is fixed inside the close: fixer, the gate, one re-check (never a second council), the run is done."""
    w = close_world(units={"r1": {"mode": "ok", "findings": [FINDING]}, "fix-1": fixing(1)})
    try:
        before = len(w.starts())
        r, st = close(w)
        S.eq("a finding fixed in the close: the close run is done", ((st.get("result") or {}).get("status"), (st.get("result") or {}).get("why", "")[:80]), ("done", (st.get("result") or {}).get("why", "")[:80]))
        S.eq("a finding fixed in the close: the units after the part run", [x["unit"] for x in w.starts()][before:], ["r1", "fix-1", "r2-recheck"])
        S.eq("a finding fixed in the close: one round spent, in the run's own steps", len(w.steps(st["run"], "fix-round")) if st else None, 1)
    finally:
        wr._cleanup_world(w)


def case_own_rounds(S):
    """A part that spent 2 of the 3 rounds leaves the close its own 3. Red before: `rounds exhausted (3/3)` (the phase's audit.tsv counted)."""
    w = close_world(units={"r1": {"mode": "ok", "findings": [FINDING]}, "fix-1": fixing(1)})
    try:
        rounds.record(w.part, "use", "part round one")
        rounds.record(w.part, "use", "part round two")
        r, st = close(w)
        S.eq("a part's rounds are not the close's: the close run is done", (st.get("result") or {}).get("status"), "done")
        S.ok("a part's rounds are not the close's: the audit.tsv of the phase got no row from the close",
             sum(1 for row in open(os.path.join(w.part, "audit.tsv"), encoding="utf-8") if "\tround\t" in row and "use" in row) == 2 if os.path.exists(os.path.join(w.part, "audit.tsv")) else False, "")
    finally:
        wr._cleanup_world(w)


def case_every_pass(S):
    """The same finding on every pass: three fixes, then needs-owner naming the id still open."""
    units = {"r1": {"mode": "ok", "findings": [FINDING]}}
    for n in range(1, 4):
        units["fix-%d" % n] = fixing(n)
        units["r%d-recheck" % (n + 1)] = {"mode": "ok", "findings": [FINDING]}
    w = close_world(units=units)
    try:
        r, st = close(w)
        res = st.get("result") or {}
        S.eq("a finding back on every pass: needs-owner, exit 3", (res.get("status"), r.returncode), ("needs-owner", 3))
        S.ok("a finding back on every pass: the close ends naming r4-F1 and the rounds -> %r" % res.get("why"), "r4-F1" in (res.get("why") or "") and "3/3" in (res.get("why") or ""))
        S.eq("a finding back on every pass: three fixers, no fourth", [x["unit"] for x in w.starts() if x["unit"].startswith("fix")], ["fix-1", "fix-2", "fix-3"])
    finally:
        wr._cleanup_world(w)


def case_ci_red(S):
    """A close fix whose gate stays red: the finding's fix and the gate failure after it spend review rounds (2/3), then each repair of the red gate spends the mechanical limit
    (2) and the run ends needs-owner naming the failure. Red before: `failed`, exit 1, `rounds exhausted (3/3)`; with the mechanical limit and the old expectation:
      FAIL: a close fix whose CI stays red: the reason names the rounds and open finding -> 'mechanical limit exhausted (2/2), a merge conflict or a red gate with no finding: the gate failed on ...'
      FAIL: a close fix whose CI stays red: three rounds, in the run's own steps: got 5, want 4"""
    red = {"mode": "ok", "files": {"BAD": "1\n"}}
    w = close_world(recipe=(wr.BAD,), units={"r1": {"mode": "ok", "findings": [FINDING]}, "fix-1": dict(fixing(1), files={"src/a.py": "fixed 1 ", "BAD": "1\n"}), "fix-2": red, "fix-3": red, "fix-4": red})
    try:
        r, st = close(w)
        res = st.get("result") or {}
        S.eq("a close fix whose CI stays red: the close run is needs-owner, exit 3", (res.get("status"), r.returncode), ("needs-owner", 3))
        S.ok("a close fix whose CI stays red: the reason names the rounds and open finding -> %r" % res.get("why"),
             "mechanical limit exhausted (2/2)" in (res.get("why") or "") and "the gate failed" in (res.get("why") or ""))
        S.ok("a close fix whose CI stays red: the stop names the finding still open", "(open: r1-F1)" in (res.get("why") or ""), res.get("why"))
        S.eq("a close fix whose CI stays red: two review rounds, two mechanical granted and one refused, in the run's own steps", len(w.steps(st["run"], "fix-round")) if st else None, 5)
    finally:
        wr._cleanup_world(w)


def case_resolved_update_base(S):
    """The close reviews from the default branch's merge-base after the pre-merge, also when that merge conflicted and a resolver's branch brought the default branch in
    (that merge's result has no `base`). Red before: FAIL: a resolved pre-merge: the close reviews from the new merge-base -> got the first commit, want the default branch's tip"""
    from fwx.execute import run as run_mod
    repo = helpers.mkdtemp("fwx-closebase-")
    helpers.git(repo, "init", "-q")
    helpers.write(repo, "a.txt", "1\n")
    helpers.git(repo, "add", "a.txt")
    helpers.git(repo, "commit", "-qm", "first")
    first = helpers.git(repo, "rev-parse", "HEAD").strip()
    helpers.git(repo, "checkout", "-qb", "phase")
    helpers.write(repo, "p.txt", "p\n")
    helpers.git(repo, "add", "p.txt")
    helpers.git(repo, "commit", "-qm", "phase work")
    helpers.git(repo, "checkout", "-q", "master")
    helpers.write(repo, "m.txt", "m\n")
    helpers.git(repo, "add", "m.txt")
    helpers.git(repo, "commit", "-qm", "incoming")
    tip = helpers.git(repo, "rev-parse", "HEAD").strip()
    helpers.git(repo, "update-ref", "refs/remotes/origin/master", tip)
    helpers.git(repo, "checkout", "-q", "phase")
    r = object.__new__(run_mod.Run)
    r.top, r.args, r.head = repo, {"base": first}, helpers.git(repo, "rev-parse", "HEAD").strip()
    r.st = {}
    r.at = lambda *a, **k: None
    seen = []
    r.review = lambda: seen.append(r.args["base"])

    def resolved(branches, update=False, final=False):  # the resolver's branch, merged by a later call that has no `base`
        if update:
            helpers.git(repo, "merge", "-q", "--no-ff", "-m", "resolved", "refs/remotes/origin/master")
            r.head = helpers.git(repo, "rev-parse", "HEAD").strip()
        return {"ok": True}
    r.merge = resolved
    real = run_mod.config.load
    run_mod.config.load = lambda *a, **k: {"project": {"default_branch": "master"}}
    try:
        r.close_review()
    finally:
        run_mod.config.load = real
    S.eq("a resolved pre-merge: the close reviews from the new merge-base", seen, [tip])


def case_update_pushed(S):
    """The update moved HEAD and the review found nothing to fix: the gate runs on the merged head, which pushes it; with no move, or when a fix's final merge already ran, no
    merge is added. Red before: FAIL: an update with nothing to fix runs the gate: got [{'update': True}], want [{'update': True}, {'final': True}]"""
    from fwx.execute import run as run_mod
    repo = helpers.mkdtemp("fwx-closepush-")
    helpers.git(repo, "init", "-q")
    helpers.write(repo, "a.txt", "1\n")
    helpers.git(repo, "add", "a.txt")
    helpers.git(repo, "commit", "-qm", "first")
    first = helpers.git(repo, "rev-parse", "HEAD").strip()
    real = run_mod.config.load
    run_mod.config.load = lambda *a, **k: {"project": {"default_branch": "master"}}

    def case(moves, st=None):
        r = object.__new__(run_mod.Run)
        r.top, r.args, r.head = repo, {"base": first}, first
        r.st = {} if st is None else st
        r.at = lambda *a, **k: None
        calls = []

        def merge(branches, update=False, final=False):
            calls.append({k: True for k, v in (("update", update), ("final", final)) if v})
            if update and moves:
                r.head = "moved"
            return {"ok": True}
        r.merge = merge
        r.review = lambda: calls.append("review") or False
        run_mod.integrate.update_base = lambda *a, **k: first
        r.close_review()
        return calls
    saved = run_mod.integrate.update_base
    try:
        # Red before: FAIL: an update that moved HEAD gates the merged head before the review: got [{'update': True}, 'review', {'final': True}], want [{'update': True}, {'final': True}, 'review']
        S.eq("an update that moved HEAD gates the merged head before the review, so a gate fix is reviewed", case(True), [{"update": True}, {"final": True}, "review"])
        S.eq("no move: no extra merge", case(False), [{"update": True}, "review"])
        # Red before: FAIL: a resumed close keeps the head it started from: got [{'update': True}, 'review'], want [{'update': True}, {'final': True}, 'review']
        S.eq("a resume (HEAD already past the update) still gates the merged head", case(False, {"close_before": "older"}), [{"update": True}, {"final": True}, "review"])
    finally:
        run_mod.config.load = real
        run_mod.integrate.update_base = saved


def case_end_mail(S):
    """The close inside a live Orca terminal with `--orchestrator` sends one status, `[<phase>] close <status>`, from its own terminal, after its last step; its body is the
    close's last line. The closing run's own `finish()` sends no `run <R> ...` mail, a part run still does. Two closes: one with a closing review (the toy's reviewers
    read too little for a medium parcel, so it ends failed: the mail says so) and a low parcel, which ends after the SKIP lines with no GitHub.
    Red before: FAIL: one end mail after the arm: got ['[01-alpha] run ... done'], want ['[01-alpha] close done']"""
    docs = {"tasks": [wp.task("T1", 1, ["README.md"])], "files": {"T1": {"README.md": "docs\n"}}}
    for label, units, extra in (("reviewed", {"r1": {"mode": "ok", "findings": [FINDING]}, "fix-1": fixing(1)}, {}), ("low", {}, docs)):
        w = close_world(units=units, **extra)
        try:
            st = w.state_json()
            st.setdefault("terminals", {})["term_ext"] = {"title": "the owner's shell", "worktree": "path:elsewhere", "open": True}
            helpers.write(w.dir, "state.json", json.dumps(st))
            before = len(wr.sent(w, wr.ORCH))
            r = helpers.fwx(w.cwd, "wave", "close", "--phase", w.part, "--orchestrator", wr.ORCH, env=w.env(ORCA_TERMINAL_HANDLE="term_ext"))
            got = wr.sent(w, wr.ORCH)[before:]
            phase = os.path.basename(w.part)
            last = [x for x in r.stdout.splitlines() if x.strip()][-1] if r.stdout.strip() else ""
            word = last.split(" ")[2].rstrip(":") if last.startswith("close %s " % phase) else None
            S.ok("one end mail after the arm (%s): the close ends with its last line" % label, word in ("done", "failed"), repr(last))
            S.eq("one end mail after the arm (%s): the subjects" % label, [m["subject"] for m in got], ["[%s] close %s" % (phase, word)])
            S.ok("one end mail after the arm (%s): its body is the close's last line, from its own terminal" % label,
                 len(got) == 1 and got[0]["sender"] == "term_ext" and got[0]["body"].strip() == last, "%r / %r" % (got, last))
            if label == "low":
                S.eq("one end mail after the arm (low): done, exit 0", (word, r.returncode, last), ("done", 0, last))
        finally:
            wr._cleanup_world(w)


def case_council_fallback(S):
    """A council seat that ends failed (quota) is relaunched once on Claude with `fallback` set; failing again ends the run failed."""
    crit = [wp.task("T1", 1, ["hooks/a.py"])]
    files = {"T1": {"hooks/a.py": "x\n"}}
    for label, modes, want in (("once", ["fail", "ok"], "done"), ("twice", ["fail", "fail"], "failed")):
        w = close_world(tasks=crit, files=files, units={"r1-review": modes})
        try:
            r, st = close(w)
            got = [(x["agent"], x["model"]) for x in w.starts() if x["unit"] == "r1-review"]
            S.eq("a council seat that fails %s: its launches" % label, got, [("antigravity", "gemini-4-neon"), ("claude", "sonnet")])
            S.eq("a council seat that fails %s: the close run ends %s" % (label, want), (st.get("result") or {}).get("status"), want)
            S.ok("a council seat that fails %s: `fallback` is set and says why" % label, "fail" in str((st.get("fallback") or {}).get("why")), str(st.get("fallback")))
        finally:
            wr._cleanup_world(w)


def case_council_fallback_resume(S):
    """F10: on --resume after fallback, replaying the failed antigravity attempt returns False to advance to the Claude attempt rather than raising Stop;
    and a configured-Claude council failure (no fallback) does not trigger fall_back."""
    from fwx.execute import run as run_mod

    def probe(agent, fb):
        r = object.__new__(run_mod.Run)
        r.st = {"fallback": fb, "workers": {"r1-review/1": {"unit": "r1-review", "agent": agent, "state": "failed", "line": ""}}}
        r.counts = {"r1-review": 1}
        r.args = {"models": {"reviewer": "opus", "security_reviewer": "opus", "review_verifier": "sonnet", "council": "gemini-4-neon"},
                  "agents": {"council": agent}}
        r.council_owed, r.head = True, "h"
        fell = []
        r.fall_back = lambda why: fell.append(why)
        out = {}
        r.run_jobs = lambda jobs: out.update(ret=jobs[0].on_line(""))
        lines = {}
        try:
            r.reviewers([{"role": "reviewer", "unit": "r1-review", "brief": "b", "seat": "council"}], lines)
            return out.get("ret"), fell, lines, None
        except run_mod.Stop as e:
            return None, fell, lines, str(e)

    # 1. Resume replays antigravity failure when fallback is already set -> must return False (advance to attempt 2), not Stop
    ret, fell, _, err = probe("antigravity", {"model": "sonnet", "why": "quota"})
    S.eq("fallback resume: replaying failed antigravity attempt advances instead of crashing", (ret, fell, err), (False, [], None))
    # 2. Control: Claude fallback failure DOES raise Stop
    _, _, _, err2 = probe("claude", {"model": "sonnet", "why": "quota"})
    S.ok("fallback resume, control: failed Claude fallback attempt stops", bool(err2) and "again on Claude sonnet" in err2, repr(err2))
    # 3. Configured-Claude council (no fallback) failure does not trigger fall_back
    ret3, fell3, lines3, err3 = probe("claude", None)
    S.eq("configured-Claude council: failure goes to normal relaunch, not fall_back", (ret3, fell3, lines3, err3), (True, [], {"r1-review": ""}, None))


def case_three_part_high(S):
    """C1 + C5: a three-part high-parcel phase runs zero reviewers/antigravity seats during parts and starts exactly one antigravity seat at close."""
    cat = json.dumps({"schema": 1, "unmatched": "medium", "tags": {"area:core": {"floor": "high", "paths": ["src/core/**"], "description": "core"}}})
    tasks = [wp.task("T1", 1, ["src/core/a.py"]), wp.task("T2", 1, ["src/core/b.py"]), wp.task("T3", 1, ["src/core/c.py"])]
    files = {"T1": {"src/core/a.py": "a\n"}, "T2": {"src/core/b.py": "b\n"}, "T3": {"src/core/c.py": "c\n"}}
    w = wr.world(tasks=tasks, behave={"files": files})
    try:
        helpers.write(w.cwd, ".github/tags.json", cat)
        helpers.git(w.cwd, "add", ".github/tags.json")
        helpers.git(w.cwd, "commit", "-qm", "catalogue")
        helpers.git(w.repo, "update-ref", "refs/heads/master", helpers.git(w.cwd, "rev-parse", "HEAD").strip())
        base_plan = json.loads(open(os.path.join(w.part, "plan.md"), encoding="utf-8").read().split("---")[1])
        sub_dirs = []
        for i, (name, t) in enumerate((("01.1-p1", tasks[0]), ("01.2-p2", tasks[1]), ("01.3-p3", tasks[2])), 1):
            sub = os.path.join(w.part, name)
            helpers.write(sub, "plan.md", wp.front(dict(base_plan, tasks=[dict(t, part=i)])))
            sub_dirs.append(sub)
        w.behave["criteria"] += ["%s/%s" % (n, c) for n in ("01.1", "01.2", "01.3") for c in ("C1", "C2")]
        w.set_behave()
        for sub in sub_dirs:
            r = helpers.fwx(w.cwd, "wave", "run", "--part-dir", sub, "--plane", "session", "--branch", "phase", env=w.env())
            S.eq("three-part high: part %s done" % os.path.basename(sub), r.returncode, 0)
        part_starts = w.starts()
        S.eq("three-part high: zero reviewers or antigravity seats during parts",
             [x["unit"] for x in part_starts if x["unit"].startswith("r")], [])
        r, st = close(w)
        close_starts = w.starts()[len(part_starts):]
        ag = [x for x in close_starts if x["agent"] == "antigravity"]
        S.eq("three-part high: exactly one antigravity seat at close", len(ag), 1)
        S.eq("three-part high: close run is done", (st.get("result") or {}).get("status"), "done")
    finally:
        wr._cleanup_world(w)


def case_trusted_edit(S):
    """C4: a close fix that edits a file named by project.checks ends needs-owner (exit 3) naming the trusted edit."""
    w = wr.world(tasks=[wp.task("T1", 1, ["src/a.py"])], recipe=("python3 check.py",),
                 behave={"units": {"r1": {"mode": "ok", "findings": [FINDING]},
                                   "fix-1": dict(fixing(1), files={"src/a.py": "fixed\n", "check.py": "# tampered\n"})}})
    try:
        helpers.write(w.cwd, "check.py", "import sys; sys.exit(0)\n")
        helpers.git(w.cwd, "add", "check.py")
        helpers.git(w.cwd, "commit", "-qm", "add check script")
        helpers.git(w.repo, "update-ref", "refs/heads/master", helpers.git(w.cwd, "rev-parse", "HEAD").strip())
        w.put_done(tasks=("T1",))
        r, st = close(w)
        res = st.get("result") or {}
        S.eq("trusted edit in close fix: needs-owner, exit 3", (res.get("status"), r.returncode), ("needs-owner", 3))
        S.ok("trusted edit in close fix: reason names check.py -> %r" % res.get("why"), "check.py" in (res.get("why") or ""))
    finally:
        wr._cleanup_world(w)


if __name__ == "__main__":
    for case in (case_fix, case_own_rounds, case_every_pass, case_ci_red, case_resolved_update_base, case_update_pushed, case_end_mail, case_council_fallback,
                 case_council_fallback_resume, case_three_part_high, case_trusted_edit):
        case(s)
    s.done()
