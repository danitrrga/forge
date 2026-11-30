#!/usr/bin/env python3
"""`fwx wave --part-dir D --facts` (lib/fwx/execute/facts.py): what a finished part left, in one short fixed shape, so no agent pipes
`fwx wave --run R --json` through a one-liner of its own (research/context-helpers.md, candidate 1; owner decision D36).

A toy repo on master with a part folder in `.fwx/`, an `evidence` row and a `stage` row with `filed:` entries written with
`state.append_audit`, and the files of the part's runs written by hand where `wave run` writes them (`<git common dir>/fwx/runs/<R>/`):
`state.json` and one `<n>-<step>.json` per call. The real `bin/fwx` runs every case.

Red before facts.py existed (the flag was unknown to the default verb):
  FAIL: facts, the whole output: exit: got 2, want 0
  FAIL: facts, the whole output: stdout: got '', want 'part 01-alpha: done (run 01-alpha-aaaaaaa-1), rounds 1/3\\n...'
A part whose run has no review (none ran, or it was cut) says `not run`, never a zero that reads as reviewed and clean (rule 4: looking at
zero is a failure). Red before:
  FAIL: facts, a run with no review: the lines say `not run`: got ['runs: 01-alpha-fffffff-1 (reported 0, fixed 0, consider 0, note 0, dismissed 0)', 'criteria: 0 checked, 0 not met', 'consider: none', 'to file: none']
  FAIL: facts, a run that reported nothing: `outside` says not run: (the output had `outside: none`)
D36 review: the part report used to read what was tried (`tried`, one line per fix round) and the protected paths the part changed, so the facts print both
(`tried: ...`, `protected: ...`, `none` when empty). Red before the lines existed:
  FAIL: facts, the whole output: stdout: got '... not run: none\\n', want '... not run: none\\ntried: 1/3: fixed the cap\\nprotected: hooks/x.sh\\n'
Controls, each seen red on a copy of facts.py with one thing changed (FAIL lines quoted):
  - a revert-only run counted like the others (its `outside` item shows, its run line carries counts):
      FAIL: facts, the whole output: stdout: got '... src/rev.py:1 - ...'
  - the `filed:` keys of the stage rows not read (a reviewer's large item says `none filed` though it was filed):
      FAIL: facts, the whole output: stdout: got '... src/z.py:9 - a large defect - the fix [none filed]', want '... [TOY-7]'
  - the gate taken from the evidence row alone, whatever the run did (an earlier run that never ran its gate passes):
      FAIL: facts, a run that merged and never ran the gate: exit: got 0, want 1
"""
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.realpath(__file__)))
import helpers  # noqa: E402

ROOT = helpers.ROOT
sys.path.insert(0, os.path.join(ROOT, "lib"))
from fwx import state  # noqa: E402

s = helpers.Suite()


class Scene:
    def __init__(self, linear="Toy"):
        self.repo = helpers.toy_repo({"README": "toy\n", ".gitignore": ".fwx/\n.claude/\n"})
        helpers.write(self.repo, ".claude/fwx.json", json.dumps({"schema": 1, "project": {"checks": ["true"], "linear_project": linear}}))
        self.part = os.path.join(self.repo, ".fwx", "milestones", "v1", "phases", "01-alpha")
        os.makedirs(self.part)
        self.head = helpers.git(self.repo, "rev-parse", "HEAD").strip()
        self.runs = os.path.join(self.repo, ".git", "fwx", "runs")
        self.n = {}

    def run(self, name, started, run_state="done", revert=None, why="the gate and the review passed"):
        folder = os.path.join(self.runs, name)
        os.makedirs(folder)
        helpers.write(folder, "state.json", json.dumps({
            "run": name, "branch": "master", "part_dir": self.part, "plane": "session", "pid": 1, "state": run_state, "step": "end",
            "workers": {}, "args": {"part_dir": self.part, "run": name, "revert": revert}, "result": {"status": run_state, "why": why},
            "started": started}))
        return name

    def call(self, run, step, result, args=None, code=0):
        self.n[run] = self.n.get(run, 0) + 1
        helpers.write(os.path.join(self.runs, run), "%d-%s.json" % (self.n[run], step), json.dumps(
            {"step": step, "exit": code, "args": dict(args or {}, part_dir=self.part, run=run), "result": result}))

    def evidence(self, rc=0):
        ev = {"sha": self.head, "clean": True, "source": "profile", "commands": [{"cmd": "true", "rc": rc}], "rc": rc}
        state.append_audit(self.part, "evidence", detail=json.dumps(ev), rc=rc, sha=self.head)

    def facts(self, *extra, cwd=None):
        return helpers.fwx(cwd or self.repo, "wave", "--part-dir", self.part, "--facts", *extra)


def item(where, what, issue=None, size="small"):
    return {"where": where, "what": what, "fix": "the fix", "size": size, "issue": issue}


def full_scene():
    sc = Scene()
    r1 = sc.run("01-alpha-aaaaaaa-1", 1)
    sc.call(r1, "report", {"next": "merge", "outside": [item("src/b.py:4", "a small defect", "TOY-1"), item("src/c.py:5", "another one")]},
            {"unit": "T1"})
    sc.call(r1, "report", {"next": "retry", "outside": [item("src/retry.py:1", "from a retried attempt")]}, {"unit": "T2"})
    sc.call(r1, "findings", {"next": "fix", "reported": 3, "fix": [{"id": "r1-F1", "severity": "high"}],
                             "consider": [{"id": "r1-F2", "file": "src/a.py", "line": 3, "claim": "a thing to think about", "severity": "low"}],
                             "note": [{"id": "r1-F3"}], "dismissed": [],
                             "file": [item("src/z.py", "a large defect", size="large") | {"where": "src/z.py:9"}],
                             "criteria": [{"id": "C1", "met": "yes", "evidence": "t.py exits 0"},
                                          {"id": "C2", "met": "no", "evidence": "the cap is not read"}]})
    sc.call(r1, "fix-round", {"ok": True, "rounds": "1/3", "why": "fixed the cap"})
    sc.call(r1, "integrate", {"ok": True}, {"findings": ["r1-F1"]})
    sc.call(r1, "integrate", {"ok": True, "verify": {"rc": 0}, "protected": ["hooks/x.sh"]}, {"final": True})
    r2 = sc.run("01-alpha-aaaaaaa-2", 2, revert=["r1-F1"])  # revert-only: its report is not the part's
    sc.call(r2, "report", {"next": "merge", "outside": [item("src/rev.py:1", "from a revert-only run")]}, {"unit": "T1"})
    sc.evidence(0)
    state.append_audit(sc.part, "round", detail="use earlier", cwd=sc.repo)
    state.append_audit(sc.part, "stage", detail="reviewing part 1 filed: src/z.py:9 - TOY-7", cwd=sc.repo)
    return sc, r1, r2


WANT = """part 01-alpha: done (run 01-alpha-aaaaaaa-2), rounds 1/3
gate: pass: evidence {head} true=0
runs: 01-alpha-aaaaaaa-1 (reported 3, fixed 1, consider 1, note 1, dismissed 0); skipped, revert only: 01-alpha-aaaaaaa-2
criteria: 2 checked, 1 not met
  C2 no: the cap is not read
consider (1):
  src/a.py:3 [low] a thing to think about
outside (2):
  src/b.py:4 - a small defect - the fix [TOY-1]
  src/c.py:5 - another one - the fix [none filed]
to file (1):
  src/z.py:9 - a large defect - the fix [TOY-7]
not run: none
tried: 1/3: fixed the cap
protected: hooks/x.sh
"""

sc, r1, r2 = full_scene()
r = sc.facts()
want = WANT.format(head=sc.head)
s.eq("facts, the whole output: exit", r.returncode, 0)
s.eq("facts, the whole output: stdout", r.stdout, want)
s.eq("facts, the whole output: stderr", r.stderr, "")
s.ok("facts: short (D35)", len(r.stdout.splitlines()) <= 20, "%d lines" % len(r.stdout.splitlines()))
s.eq("facts: from a subfolder of the checkout, the same", sc.facts(cwd=sc.part).stdout, want)

# a project with no Linear: an item with no key says so, never `none filed` as if filing had been possible
sn = Scene(linear=None)
rn = sn.run("01-alpha-bbbbbbb-1", 1)
sn.call(rn, "report", {"next": "merge", "outside": [item("src/c.py:5", "another one")]}, {"unit": "T1"})
sn.call(rn, "integrate", {"ok": True, "verify": {"rc": 0}}, {"final": True})
sn.evidence(0)
out = sn.facts().stdout
s.ok("facts, no Linear project: the item says so", "src/c.py:5 - another one - the fix [no Linear]" in out, out)

# the gate: red evidence, and a run that merged and never ran its gate (green evidence of the head from elsewhere)
sr = Scene()
sr.run("01-alpha-ccccccc-1", 1, run_state="failed", why="rounds ran out")
sr.evidence(1)
r = sr.facts()
s.eq("facts, red evidence: exit", r.returncode, 1)
s.ok("facts, red evidence: the status and the gate lines", r.stdout.startswith("part 01-alpha: failed (run 01-alpha-ccccccc-1)")
     and "\ngate: fail: evidence %s true=1\n" % sr.head in r.stdout, r.stdout)

sg = Scene()
rg = sg.run("01-alpha-ddddddd-1", 1)
sg.call(rg, "integrate", {"ok": True, "verify": {"rc": 0}}, {"branches": ["worktree-agent-x"]})
sg.evidence(0)
r = sg.facts()
s.eq("facts, a run that merged and never ran the gate: exit", r.returncode, 1)
s.ok("facts, a run that merged and never ran the gate: the gate line says why", "gate: fail: run %s merged branches and never ran the gate" % rg in r.stdout, r.stdout)

# a gap is what was not run
sp = Scene()
rp = sp.run("01-alpha-eeeeeee-1", 1)
sp.call(rp, "findings", {"next": "stop", "gap": "reviewer r1 did not return"})
sp.call(rp, "integrate", {"ok": True, "verify": {"rc": 0}}, {"final": True})
sp.evidence(0)
s.ok("facts: a gap is under `not run`", "\nnot run: reviewer r1 did not return\n" in sp.facts().stdout, sp.facts().stdout)

# a run that merged a report but never reviewed (cut, or none ran): `not run`, never a zero that reads as reviewed and clean;
# a run that reported nothing at all says so for `outside` too
sv = Scene()
rv = sv.run("01-alpha-fffffff-1", 1, run_state="needs-owner", why="cut")
sv.call(rv, "report", {"next": "merge", "outside": [item("src/c.py:5", "another one")]}, {"unit": "T1"})
sv.evidence(0)
out = sv.facts().stdout
s.eq("facts, a run with no review: the lines say `not run`", [l for l in out.splitlines() if l.split(":")[0] in ("runs", "criteria", "consider", "to file")],
     ["runs: 01-alpha-fffffff-1 (review: not run)", "criteria: not run (no review)", "consider: not run (no review)", "to file: not run (no review)"])
s.ok("facts, a run with no review: its executor's outside item still shows", "src/c.py:5 - another one - the fix [none filed]" in out, out)
sz = Scene()
sz.run("01-alpha-9999999-1", 1, run_state="failed", why="no worker started")
sz.evidence(0)
out = sz.facts().stdout
s.ok("facts, a run that reported nothing: `outside` says not run", "\noutside: not run (no executor report)\n" in out, out)

# no run, no evidence: exit 2 and a reason
se = Scene()
r = se.facts()
s.eq("facts, a part with no run: exit", r.returncode, 2)
s.ok("facts, a part with no run: the reason on stderr, nothing on stdout", r.stdout == "" and "no run" in r.stderr, r.stdout + r.stderr)

# usage
for label, args in (("with --run", ("--run", "R")), ("with --json", ("--json",))):
    r = sc.facts(*args)
    s.eq("facts %s: exit" % label, r.returncode, 2)
    s.ok("facts %s: usage on stderr" % label, "fwx wave --part-dir D --facts" in r.stderr, r.stderr)
r = helpers.fwx(sc.repo, "wave", "--facts")
s.eq("facts with no --part-dir: exit", r.returncode, 2)
# the old form is untouched
r = helpers.fwx(sc.repo, "wave", "--run", r1, "--part-dir", sc.part, "--json")
s.ok("`wave --run R --json` is still there", json.loads(r.stdout).get("gate") in ("pass", "fail"), r.stdout + r.stderr)

s.done()
