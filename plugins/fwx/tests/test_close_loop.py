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
    runs = [x for x in w.runs() if x.endswith("-close-" + x.rsplit("-close-", 1)[-1])] if w.runs() else []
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
    """A close fix whose gate stays red spends the close's rounds and ends needs-owner. Red before: `failed`, exit 1, `rounds exhausted (3/3)`."""
    red = {"mode": "ok", "files": {"BAD": "1\n"}}
    w = close_world(recipe=(wr.BAD,), units={"r1": {"mode": "ok", "findings": [FINDING]}, "fix-1": dict(fixing(1), files={"src/a.py": "fixed 1 ", "BAD": "1\n"}), "fix-2": red, "fix-3": red, "fix-4": red})
    try:
        r, st = close(w)
        res = st.get("result") or {}
        S.eq("a close fix whose CI stays red: the close run is needs-owner, exit 3", (res.get("status"), r.returncode), ("needs-owner", 3))
        S.ok("a close fix whose CI stays red: the reason names the rounds -> %r" % res.get("why"), "rounds exhausted (3/3)" in (res.get("why") or ""))
        S.eq("a close fix whose CI stays red: three rounds, in the run's own steps", len(w.steps(st["run"], "fix-round")) if st else None, 4)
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


for case in (case_fix, case_own_rounds, case_every_pass, case_ci_red, case_council_fallback):
    case(s)
s.done()
