#!/usr/bin/env python3
r"""`fwx wave close --phase DIR [--pr N] [--issue KEY]` (12.4 T4): lib/fwx/execute/close.py, lib/fwx/commands/wave.py, lib/fwx/routes.py,
templates/phase/report.md, skills/execute/references/closing.md.

A phase closes with ONE review record at its head that core.record accepts: every part's review was judged over its own diff, so the records of the parts
alone fail the gate's rule (`reviewer 1 (...) did not read <the other part's file>`, the control below). `wave close` computes the parcel of the whole phase
(default branch's merge-base to HEAD, the plan's task tags and ui), then:
  low                                      no record (a `record: not owed` line), the `Parcel:` line only;
  a one-part phase whose review covered the head   that review stands, no second pass (`reused the review of run R`);
  anything else                            a closing review: fresh reviewer workers started through orca.start for the parcel's seats over base..HEAD;
and writes `<phase>/research/close-record.json`, posts it with `fwx tags record --post --pr N` and labels the PR with `fwx tags label` when the origin is GitHub (a fake
`gh` on PATH records the calls); otherwise the post and the labels are SKIP lines and the record stays in the phase folder.

The fake Orca is tests/fake_orca.py behind a wrapper that makes each reviewer report read the files in FAKE_LOOKED (the fake always says it read `a`).

Seen red on the code before it (python3 tests/test_close_record.py, 27 checks, 12 FAIL; `wave close` was no verb: `fwx wave` read `close` as the summary's first word):
  FAIL: low: exit and the lines: got (2, []), want (0, ['Parcel: low [area:docs]: README.md is area:docs', 'record: not owed (a low parcel needs no review)'])
  FAIL: github: exit: got (2, 'usage: fwx wave --run R [--part-dir D] [--json]   |   fwx wave --part-dir D --facts'), want (0, '')
  FAIL: reuse (True): exit: got 2, want 0
  FAIL: reuse (True): the record passes the head check: got (1, "cannot read the record .../close-record.json: [Errno 2] No such file or directory ...")
  FAIL: close, control: a reviewer that read one file only: exit 1 naming the other: exit 2, ''
The control that the per-part records alone fail passes before and after, as a control must: `fwx tags record --check` of a part's record prints
`reviewer 1 (opus) did not read src/b.py` over the phase's head.
"""
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.realpath(__file__)))
import helpers  # noqa: E402
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.realpath(__file__))), "lib"))
from fwx import layout  # noqa: E402
import test_wave_prepare as wp  # noqa: E402

ROOT = helpers.ROOT
sys.path.insert(0, os.path.join(ROOT, "lib"))
from fwx import plan  # noqa: E402

for k in [k for k in os.environ if k.startswith("GIT_")]:
    del os.environ[k]

s = helpers.Suite()


def lookers(w):
    """The world's `orca` as a wrapper of the fake that rewrites `looked_at` of every report the fake writes at worker-start to the JSON list in FAKE_LOOKED."""
    fake = os.path.join(ROOT, "tests", "fake_orca.py")
    code = ("import glob, json, os, subprocess, sys\n"
            "r = subprocess.run([sys.executable, %r] + sys.argv[1:], capture_output=True, text=True)\n"
            "if sys.argv[1:3] == ['orchestration', 'worker-start'] and r.returncode == 0 and os.environ.get('FAKE_LOOKED'):\n"
            "    wt = sys.argv[sys.argv.index('--worktree') + 1][len('path:'):]\n"
            "    for p in glob.glob(os.path.join(wt, '.fwx-agent', '*', '*', 'report.json')):\n"
            "        rep = json.load(open(p))\n"
            "        if 'looked_at' in rep:\n"
            "            want = json.loads(os.environ['FAKE_LOOKED'])\n"
            "            rep['looked_at'] = want.get(os.path.basename(os.path.dirname(p)), want.get('*', [])) if isinstance(want, dict) else want\n"
            "            json.dump(rep, open(p, 'w'))\n"
            "sys.stdout.write(r.stdout)\nsys.stderr.write(r.stderr)\nsys.exit(r.returncode)\n" % fake)
    helpers.stub(w.bin, "orca", code)


def fake_gh(d):
    """A `gh` on PATH that logs each call's arguments and body to calls.log in `d`. It answers a GET of PR 7 with a closed PR (so
    `tags arm` says SKIP), any other GET with [] and anything else with {}; with FAKE_GH_FAIL_PULL set, the GET of PR 7 alone fails, with FAKE_GH_FAIL_LABELS set the POST of its labels does."""
    code = ("import json, os, sys\n"
            "a = sys.argv[1:]\n"
            "body = sys.stdin.read() if '--input' in a else ''\n"
            "open(os.path.join(%r, 'calls.log'), 'a').write(json.dumps({'argv': a, 'body': body}) + '\\n')\n"
            "method = a[a.index('--method') + 1]\n"
            "pull = a[a.index('--method') + 2].split('?')[0].endswith('/pulls/7')\n"
            "if method == 'POST' and a[a.index('--method') + 2].endswith('issues/7/labels') and os.environ.get('FAKE_GH_FAIL_LABELS'):\n"
            "    sys.stderr.write('HTTP 500')\n    sys.exit(1)\n"
            "if pull and os.environ.get('FAKE_GH_FAIL_PULL'):\n"
            "    sys.stderr.write('HTTP 500')\n    sys.exit(1)\n"
            "print(json.dumps({'state': 'closed', 'draft': False, 'base': {'ref': 'master'}, 'head': {'sha': 'a' * 40}, 'labels': []}) if method == 'GET' and pull else\n"
            "      '[]' if method == 'GET' else '{}')\n" % d)
    helpers.stub(os.path.join(d, "bin"), "gh", code)
    return os.path.join(d, "bin"), os.path.join(d, "calls.log")


def two_part(wr, tasks=None):
    """A world whose phase has two parts (01.1-first holds T1, 01.2-second T2), their work on the phase branch, a fake Orca that reports what FAKE_LOOKED says."""
    w = wr.world(tasks=tasks or [wp.task("T1", 1, ["src/a.py"]), wp.task("T2", 1, ["src/b.py"])])
    lookers(w)
    base = plan.load_plan(os.path.join(w.part, "plan.md"))
    body = open(os.path.join(w.part, "plan.md"), encoding="utf-8").read()
    for i, (name, t) in enumerate((("01.1-first", base["tasks"][0]), ("01.2-second", base["tasks"][1])), 1):
        helpers.write(os.path.join(w.part, name), "plan.md", wp.front(dict(base, tasks=[dict(t, part=i)])))
    w.behave["criteria"] += ["%s/%s" % (n, c) for n in ("01.1", "01.2") for c in ("C1", "C2")]  # a closing review answers each part's criteria, namespaced
    w.set_behave()
    w.put_done(tasks=("T1", "T2"))
    return w


def close(w, *extra, looked=("src/a.py", "src/b.py"), **env):
    return helpers.fwx(w.cwd, "wave", "close", "--phase", w.part, *extra, env=w.env(FAKE_LOOKED=json.dumps(looked if isinstance(looked, dict) else list(looked)), **env))


def per_part_record(w, files):
    """What a part's own review leaves: a record of one reviewer who read only that part's files."""
    head = helpers.git(w.cwd, "rev-parse", "HEAD").strip()
    return {"version": 1, "head": head, "severity": "medium", "author": {"model": "sonnet", "session": "author"},
            "reviewers": [{"model": "opus", "session": "r-part", "lens": "general", "looked_at": files}], "findings": []}


def case_two_part(wr):
    w = two_part(wr)
    try:
        # the control: each part's record alone fails the head check over both parts
        path = helpers.write(w.dir, "part1.json", json.dumps(per_part_record(w, ["src/a.py"])))
        r = helpers.fwx(w.cwd, "tags", "record", "--check", path, "--base", "master", env=w.env())
        s.ok("close, the per-part records alone: the head record check names the file the reviewer did not read",
             r.returncode == 1 and "did not read src/b.py" in r.stdout, "exit %d, %r" % (r.returncode, r.stdout[-200:]))
        r = close(w)
        s.eq("close, a two-part phase: exit", (r.returncode, r.stderr.strip()[-200:] if r.returncode else ""), (0, ""))
        lines = r.stdout.splitlines()
        s.ok("close: the Parcel line comes first", bool(lines) and lines[0].startswith("Parcel: medium []: "), r.stdout[:200])
        s.ok("close: it says the seats were fresh workers", any(x.startswith("record: closing review run ") and "fresh seats" in x for x in lines), r.stdout)
        started = [(x["unit"], x["agent"], x["model"]) for x in w.starts()]
        s.eq("close: one fresh reviewer, a Claude Opus beside the Sonnet author", started, [("r1", "claude", "opus")])
        rec_path = os.path.join(w.part, "research", "close-record.json")
        s.ok("close: the record is in the phase's research folder", os.path.isfile(rec_path), r.stdout)
        # where close writes it is a path the .fwx naming rule of `forge commit` accepts (it refused `<phase>/close-record.json`:
        # "close-record.json is not a file of a phase; belongs in research/close-record.json of the phase")
        fwx_root = w.part[:w.part.index(os.sep + ".fwx" + os.sep) + 5]
        s.eq("close: the .fwx layout check accepts the record's path",
             layout.check(fwx_root, [os.path.relpath(rec_path, fwx_root)])[0], [])
        s.eq("close: control, the layout check refuses the old path",
             len(layout.check(fwx_root, [os.path.relpath(os.path.join(w.part, "close-record.json"), fwx_root)])[0]), 1)
        if os.path.isfile(rec_path):
            rec = json.load(open(rec_path))
            s.eq("close: the record's reviewer read the files of both parts", rec["reviewers"][0]["looked_at"], ["src/a.py", "src/b.py"])
            r2 = helpers.fwx(w.cwd, "tags", "record", "--check", rec_path, "--base", "master", env=w.env())
            s.eq("close: the record passes the head check over both parts", (r2.returncode, r2.stdout.strip()), (0, "record valid"))
        s.ok("close: no GitHub origin, so the post and the labels are SKIP lines",
             "post: SKIP (origin is not GitHub)" in r.stdout and "labels: SKIP (origin is not GitHub)" in r.stdout, r.stdout)
        # negative control: reviewers that read one file only make the record fail, and the close says which
        w2 = two_part(wr)
        try:
            r = close(w2, looked=("src/a.py",))
            s.ok("close, control: a reviewer that read one file only: exit 1 naming the other",
                 r.returncode == 1 and "did not read src/b.py" in r.stdout, "exit %d, %r" % (r.returncode, r.stdout[-300:]))
        finally:
            wr._cleanup_world(w2)
    finally:
        wr._cleanup_world(w)


def case_reuse(wr):
    """A part's run ends at its gate and reviews nothing (DTC-304), so a one-part phase has no review of the part to reuse: the close makes its own, fresh seats."""
    w = wr.world(tasks=[wp.task("T1", 1, ["src/a.py"])])
    lookers(w)
    try:
        r = w.run(root=ROOT)
        m = wr.line_of(r)
        s.ok("reuse: the part's run is done", bool(m) and m.group(2) == "done", "exit %d, %r" % (r.returncode, r.stdout[-200:]))
        before = [x["unit"] for x in w.starts()]
        r = close(w, looked=("src/a.py",))
        s.eq("reuse: exit", r.returncode, 0)
        after = [x["unit"] for x in w.starts()]
        s.ok("reuse: no review of the part stands, a closing review runs", any(x.startswith("record: closing review run ") for x in r.stdout.splitlines()) and len(after) == len(before) + 1, "%r\n%s" % (after, r.stdout))
        r2 = helpers.fwx(w.cwd, "tags", "record", "--check", os.path.join(w.part, "research", "close-record.json"), "--base", "master", env=w.env())
        s.eq("reuse: the record passes the head check", (r2.returncode, r2.stdout.strip()), (0, "record valid"))
    finally:
        wr._cleanup_world(w)


def case_reuse_base():
    """`_reuse` stands a run's review for the phase only when the review began at the phase's base: its first review's `from` is compared with `base`. A run whose
    review began later covers fewer commits than base..head, whatever its `to` says (PR 369: `base` was a parameter nothing read). Seen red before the fix:
      FAIL: reuse: a review that began at another commit than the base is not reused: got ('rec', 'run-1'), want None"""
    from fwx.execute import close as close_mod
    st = {"run": "run-1", "state": "done", "args": {"part_dir": "/p", "from": "close"}}
    def steps(frm):
        return [{"step": "review", "result": {"from": frm, "to": "H"}}, {"step": "findings", "result": {"next": "done"}}]
    saved = (close_mod.run_mod.all_states, close_mod.run_mod.steps, close_mod.record_of_run, close_mod.record.record_problems)
    close_mod.run_mod.all_states = lambda top: [st]
    close_mod.record_of_run = lambda top, st, head, parcel: "rec"
    close_mod.record.record_problems = lambda *a: []
    try:
        for label, frm, want in (("a review that began at the base is reused (control)", "B", ("rec", "run-1")),
                                 ("a review that began at another commit than the base is not reused", "X", None)):
            close_mod.run_mod.steps = lambda top, run, frm=frm: steps(frm)
            s.eq("reuse: " + label, close_mod._reuse("/t", "/p", "B", "H", {"severity": "medium"}, []), want)
    finally:
        close_mod.run_mod.all_states, close_mod.run_mod.steps, close_mod.record_of_run, close_mod.record.record_problems = saved


def case_reuse_close(wr):
    """A closing review that already finished at the head (a run finished by `fwx wave run --resume` after a seat hit its quota, or a close whose post failed) is
    turned into the record again, with no fresh pass (DTC-215); once the head moved, a fresh closing review runs. Seen red before close.py reused it:
      FAIL: reuse a closing run: a second close says it reused the closing review: ...pha-close-0834f91-2: fresh seats over ab4a80e4..0834f91c
      FAIL: reuse a closing run: no worker is started again: got ['r1', 'r1'], want ['r1']"""
    w = two_part(wr)
    try:
        r = close(w)
        s.eq("reuse a closing run: the first close: exit", r.returncode, 0)
        first = [x for x in r.stdout.splitlines() if x.startswith("record: closing review run ")]
        run = first[0].split()[4].rstrip(":") if first else "?"
        before = [x["unit"] for x in w.starts()]
        r = close(w)
        s.eq("reuse a closing run: the second close: exit", r.returncode, 0)
        s.ok("reuse a closing run: a second close says it reused the closing review",
             "record: reused the closing review of run %s" % run in r.stdout, r.stdout[-400:])
        s.eq("reuse a closing run: no worker is started again", [x["unit"] for x in w.starts()], before)
        rec_path = os.path.join(w.part, "research", "close-record.json")
        r2 = helpers.fwx(w.cwd, "tags", "record", "--check", rec_path, "--base", "master", env=w.env())
        s.eq("reuse a closing run: the record passes the head check", (r2.returncode, r2.stdout.strip()), (0, "record valid"))
        # control: a commit after the closing review moves the head, so that review covers it no more and a fresh one runs
        helpers.write(w.cwd, "src/a.py", "moved\n")
        helpers.git(w.cwd, "commit", "-qam", "after the close")
        before = len(w.starts())
        r = close(w)
        s.ok("reuse a closing run, control: after a new commit a fresh closing review runs",
             r.returncode == 0 and "record: closing review run " in r.stdout and len(w.starts()) == before + 1, "exit %d, %r" % (r.returncode, r.stdout[-400:]))
    finally:
        wr._cleanup_world(w)


FINDING = {"id": "F1", "file": "src/a.py", "line": 1, "claim": "a.py drops the last row", "evidence": "line 1", "severity": "medium"}


def case_reuse_failed(wr):
    """A run that failed is never reused, and a finding is `fixed` only when its fix landed and a later pass concluded (council fix O2). Seen red on 53df866:
      FAIL: reuse, a failed run (its fixer never returned): exit: got 0, want 3
      FAIL: reuse, a failed run: the record claims no fix that never landed -> a close that exited 0 wrote `fixed: a.py drops the last row`"""
    w = wr.world(tasks=[wp.task("T1", 1, ["src/a.py"])], behave={"units": {"r1": {"mode": "ok", "findings": [FINDING]}, "fix-1": ["failed-report"]}})
    lookers(w)
    try:
        r = w.run(root=ROOT, FAKE_LOOKED=json.dumps(["src/a.py"]))
        m = wr.line_of(r)
        s.ok("reuse, a failed fix: the part run is done (it reviews nothing)", bool(m) and m.group(2) == "done", "exit %d, %r" % (r.returncode, r.stdout[-200:]))
        before = len(w.starts())
        r = close(w, looked=("src/a.py",))
        s.ok("reuse, a failed fix (the close's fixer never returned): the close does not pass", r.returncode != 0, "exit %d" % r.returncode)
        s.ok("reuse, a failed run: no review of it is reused", not any("reused the review" in x for x in r.stdout.splitlines()), r.stdout)
        s.ok("reuse, a failed run: a fresh closing review ran", len(w.starts()) > before, "")
        p = os.path.join(w.part, "research", "close-record.json")
        s.ok("reuse, a failed run: the record claims no fix that never landed", not os.path.exists(p) or "fixed:" not in open(p).read(), open(p).read() if os.path.exists(p) else "")
    finally:
        wr._cleanup_world(w)
    # control: the fix landed and the next pass concluded: the record says fixed, and a fixed blocker is re-checked at the head
    for sev, key in (("high", "rechecked_at"), ("medium", None)):
        w = wr.world(tasks=[wp.task("T1", 1, ["src/a.py"])],
                     behave={"units": {"r1": {"mode": "ok", "findings": [dict(FINDING, severity=sev)]}, "fix-1": {"mode": "ok", "files": {"src/a.py": "fixed "}, "findings": ["r1-F1"]}}})
        lookers(w)
        try:
            r = w.run(root=ROOT, FAKE_LOOKED=json.dumps(["src/a.py"]))
            m = wr.line_of(r)
            s.ok("reuse, control (%s): the run is done" % sev, bool(m) and m.group(2) == "done", "exit %d, %r" % (r.returncode, r.stdout[-200:]))
            r = close(w, looked=("src/a.py",))
            s.eq("reuse, control (%s): exit" % sev, r.returncode, 0)
            p = os.path.join(w.part, "research", "close-record.json")
            rows = json.load(open(p))["findings"] if os.path.exists(p) else []
            s.ok("reuse, control (%s): the finding is fixed, and re-checked at the head when a blocker" % sev,
                 len(rows) == 1 and rows[0]["why"].startswith("fixed:") and (key is None or bool(rows[0].get(key))), str(rows))
        finally:
            wr._cleanup_world(w)


def case_low(wr):
    w = wr.world(tasks=[wp.task("T1", 1, ["README.md"])], behave={"files": {"T1": {"README.md": "x\n"}}})
    try:
        r = w.run(root=ROOT)
        before = [x["unit"] for x in w.starts()]
        r = close(w)
        s.eq("low: exit and the lines", (r.returncode, r.stdout.splitlines()[:2]),
             (0, ["Parcel: low [area:docs]: README.md is area:docs", "record: not owed (a low parcel needs no review)"]))
        s.eq("low: no worker is started", [x["unit"] for x in w.starts()], before)
        s.ok("low: no record file", not os.path.exists(os.path.join(w.part, "research", "close-record.json")), "")
    finally:
        wr._cleanup_world(w)


def case_github(wr):
    """With a GitHub origin and --pr, the record is posted by `fwx tags record --post` and the PR is labelled by `fwx tags label` (a fake gh records the calls)."""
    w = two_part(wr)
    try:
        helpers.git(w.cwd, "remote", "add", "origin", "https://" + "github" + ".com/o/r.git")
        d = helpers.mkdtemp("fwx-gh-")
        gbin, log = fake_gh(d)
        # the post waits for the push: with no `refs/remotes/origin/<branch>` at the head the line is SKIP and names the head to push.
        # Red before: FAIL github: unpushed head, the post is SKIP naming the head -> got 'post: record valid; comment created on #7'
        r = close(w, "--pr", "7", PATH=gbin + os.pathsep + w.env()["PATH"])
        head = helpers.git(w.cwd, "rev-parse", "HEAD").strip()
        s.ok("github: unpushed head, the post is SKIP naming the head", any(x.startswith("post: SKIP") and head in x for x in r.stdout.splitlines()), r.stdout)
        # a close that did not post is not done: closing.md reads exit 0 as finished and the gate would wait for a record nobody posts, and
        # the arm waits for the post. Red before: FAIL github: unpushed head, the close fails and does not arm: got (0, ['merge: ...SKIP...'])
        s.ok("github: unpushed head, the close fails and does not arm",
             r.returncode == 1 and not any(x.startswith("merge: ") for x in r.stdout.splitlines()), "exit %d, %r" % (r.returncode, r.stdout[-300:]))
        branch = helpers.git(w.cwd, "symbolic-ref", "--short", "HEAD").strip()
        helpers.git(w.cwd, "update-ref", "refs/remotes/origin/" + branch, head)
        open(log, "w").close()
        r = close(w, "--pr", "7", PATH=gbin + os.pathsep + w.env()["PATH"])
        s.eq("github: exit", (r.returncode, r.stderr.strip()[-200:] if r.returncode else ""), (0, ""))
        calls = [json.loads(x) for x in open(log).read().splitlines()] if os.path.exists(log) else []
        posts = [c for c in calls if "--method" in c["argv"] and c["argv"][c["argv"].index("--method") + 1] == "POST"]
        comment = [c for c in posts if "issues/7/comments" in " ".join(c["argv"])]
        s.ok("github: the record is posted as a PR comment with the marker", len(comment) == 1 and "fwx:review-record" in json.loads(comment[0]["body"])["body"], str(posts)[:300])
        s.ok("github: the PR gets its labels", any("issues/7/labels" in " ".join(c["argv"]) for c in posts), str(posts)[:300])
        s.ok("github: the post and the labels are reported", "post: record valid; comment created on #7" in r.stdout and any(x.startswith("labels: github: #7 added") for x in r.stdout.splitlines()), r.stdout)
        # the close labels, then posts the record, then arms: the order the gate and the arm need (the label raises the severity the
        # arm reads; the arm reads the record's status). Red on close() before: FAIL close --pr 7: fwx calls ['record', 'label'], want ['label', 'record', 'arm']
        def first(match):
            return next((i for i, c in enumerate(calls) if match(c["argv"])), None)
        seen = [(n, i) for n, i in (("label", first(lambda a: "POST" in a and any(x.endswith("issues/7/labels") for x in a))),
                                    ("record", first(lambda a: "POST" in a and any(x.endswith("issues/7/comments") for x in a))),
                                    ("arm", first(lambda a: "GET" in a and any(x.split("?")[0].endswith("/pulls/7") for x in a)))) if i is not None]
        s.eq("close --pr 7: fwx calls", [n for n, _ in sorted(seen, key=lambda x: x[1])], ["label", "record", "arm"])
        s.ok("github: the arm's answer is a merge: line, and a SKIP leaves the exit code 0", any(x.startswith("merge: ") and "SKIP" in x for x in r.stdout.splitlines()), r.stdout)
        r = close(w, "--pr", "7", PATH=gbin + os.pathsep + w.env()["PATH"], FAKE_GH_FAIL_PULL="1")
        s.eq("github: control, a gh failure of the arm alone makes the close exit 1", (r.returncode, any(x.startswith("merge: ") and "HTTP 500" in x for x in r.stdout.splitlines())), (1, True))
        # the labels carry what can raise a PR to owner-merges and the arm reads them from GitHub: no labels, no arm.
        # Red before: FAIL github: control, labels failed: gh was asked for the PR the arm reads: got True, want False
        open(log, "w").close()
        r = close(w, "--pr", "7", PATH=gbin + os.pathsep + w.env()["PATH"], FAKE_GH_FAIL_LABELS="1")
        calls = [json.loads(x) for x in open(log).read().splitlines()]
        asked = any("GET" in c["argv"] and any(x.split("?")[0].endswith("/pulls/7") for x in c["argv"]) for c in calls)
        s.eq("github: labels failed, the arm is not asked", asked, False)
        s.ok("github: labels failed, the close says so and exits 1",
             r.returncode == 1 and "merge: SKIP (labels failed; not arming without the PR's labels)" in r.stdout.splitlines(), r.stdout[-400:])
        # A post or a label call that fails makes the close fail (council fix O3). Seen red on 53df866: FAIL: a failing gh: exit: got 0, want 1
        d_fail = helpers.mkdtemp("fwx-gh-fail-")
        helpers.stub(os.path.join(d_fail, "bin"), "gh", "import sys\nsys.stderr.write('HTTP 500')\nsys.exit(1)\n")
        r = close(w, "--pr", "7", PATH=os.path.join(d_fail, "bin") + os.pathsep + w.env()["PATH"])
        s.eq("a failing gh: exit", r.returncode, 1)
        s.ok("a failing gh: the lines say which step failed", "post: " in r.stdout and "labels: " in r.stdout and "HTTP 500" in r.stdout, r.stdout[-400:])
        s.ok("a failing gh: the labels failed, so the arm is skipped and says why", "merge: SKIP (labels failed; not arming without the PR's labels)" in r.stdout.splitlines(), r.stdout[-400:])
    finally:
        wr._cleanup_world(w)


def case_seat_units():
    """The second seat's unit is `rN-review`; a run folder of an earlier phase names it `rN-council` and must give the same record (DTC-323). Seen red on the
    code before it:  FAIL: seat units: rN-review is the second seat: got [('opus', 'd1')], want [('opus', 'd1'), ('gemini-4-neon', 'd2')]"""
    from fwx.execute import close as close_mod
    def run(unit2):
        st = {"run": "run-1", "args": {"models": {"reviewer": "opus", "council": "gemini-4-neon", "security_reviewer": "opus", "fixer": "sonnet"}},
              "workers": {"a": {"unit": "r1", "started": 1, "model": "opus", "dispatch": "d1"},
                          "b": {"unit": unit2, "started": 2, "model": "gemini-4-neon", "agent": "antigravity", "dispatch": "d2"}}}
        saved = close_mod.run_mod.steps
        close_mod.run_mod.steps = lambda top, r: [{"step": "review", "result": {}}]
        try:
            rec = close_mod.record_of_run("/t", st, "H", {"severity": "high"})
        finally:
            close_mod.run_mod.steps = saved
        return [(x["model"], x["session"]) for x in rec["reviewers"]]
    want = [("opus", "d1"), ("gemini-4-neon", "d2")]
    s.eq("seat units: rN-review is the second seat", run("r1-review"), want)
    s.eq("seat units: rN-council of an earlier run gives the same record", run("r1-council"), want)
    s.eq("seat units: control, an unknown suffix is no seat", run("r1-other"), want[:1])


def case_passes():
    """One reviewer entry per pass and session: the seats of r1 read at r1's head (`read_at`), the `rN-recheck` of a fix round at its own head with `recheck: true`.
    Seen red on the code before it: FAIL: the entries of a closed fix round: got [('opus', 'd1', None, None, ['a.py']), ('gemini-4-neon', 'd2', None, None, ['a.py'])], want the three with read_at and recheck"""
    from fwx.execute import close as close_mod
    st = {"run": "run-1", "args": {"models": {"reviewer": "opus", "council": "gemini-4-neon", "security_reviewer": "opus", "fixer": "sonnet"}},
          "workers": {"a": {"unit": "r1", "started": 1, "model": "opus", "dispatch": "d1"},
                      "b": {"unit": "r1-review", "started": 2, "model": "gemini-4-neon", "agent": "antigravity", "dispatch": "d2"},
                      "c": {"unit": "r2-recheck", "started": 3, "model": "opus", "dispatch": "d3"}}}
    steps = [{"step": "review", "result": {"pass": "r1", "to": "H0"}},
             {"step": "findings", "result": {"looked_at": {"r1": ["a.py"], "r1-review": ["a.py"], "r2-recheck": ["a.py", "new.py"]}, "next": "fix"}},
             {"step": "review", "result": {"pass": "r2", "to": "H1"}}]
    saved = close_mod.run_mod.steps
    close_mod.run_mod.steps = lambda top, r: steps
    try:
        rec = close_mod.record_of_run("/t", st, "H1", {"severity": "high"})
    finally:
        close_mod.run_mod.steps = saved
    s.eq("the entries of a closed fix round", [(x["model"], x["session"], x.get("read_at"), x.get("recheck"), x["looked_at"]) for x in rec["reviewers"]],
         [("opus", "d1", "H0", None, ["a.py"]), ("gemini-4-neon", "d2", "H0", None, ["a.py"]), ("opus", "d3", "H1", True, ["a.py", "new.py"])])


def case_fix_head(wr):
    """A fix of the closing run adds new.py: the record is judged at the head the fix made, the first pass's seats read at the first head and the re-check at the new one.
    Seen red on the code before it: FAIL: fix head: the record passes the head check: got (1, 'stale: the record is for <H0>, the head is <H1>'), want (0, 'record valid');
    and the close itself: 'record: reviewer 1 (opus) did not read new.py'"""
    finding = {"id": "F1", "file": "src/a.py", "line": 1, "claim": "a.py drops the last row", "evidence": "line 1", "severity": "medium"}

    def world():
        w = wr.world(tasks=[wp.task("T1", 1, ["src/a.py"])], behave={"units": {"r1": {"mode": "ok", "findings": [finding]},
                     "fix-1": {"mode": "ok", "files": {"new.py": "x\n"}, "findings": ["r1-F1"]}}})
        lookers(w)
        r = w.run(root=ROOT)
        s.eq("fix head: the part run is done", r.returncode, 0)
        return w
    w = world()
    try:
        r = close(w, looked={"r1": ["src/a.py"], "r2-recheck": ["src/a.py", "new.py"]})
        s.eq("fix head: the close exit", (r.returncode, r.stdout[-300:] if r.returncode else ""), (0, ""))
        head = helpers.git(w.cwd, "rev-parse", "HEAD").strip()
        rec_path = os.path.join(w.part, "research", "close-record.json")
        rec = json.load(open(rec_path)) if os.path.isfile(rec_path) else {}
        s.eq("fix head: the record is for the head the fix made", rec.get("head"), head)
        s.eq("fix head: the entries", [(x.get("recheck"), x.get("read_at") == head) for x in rec.get("reviewers", [])], [(None, False), (True, True)])
        r2 = helpers.fwx(w.cwd, "tags", "record", "--check", rec_path, "--base", "master", env=w.env())
        s.eq("fix head: the record passes the head check", (r2.returncode, r2.stdout.strip()), (0, "record valid"))
    finally:
        wr._cleanup_world(w)
    w = world()  # control: a re-check that did not read new.py leaves the record failing
    try:
        r = close(w, looked={"r1": ["src/a.py"], "r2-recheck": ["src/a.py"]})
        s.ok("fix head: control, a recheck that missed new.py fails the close", r.returncode == 1 and "new.py" in r.stdout, "exit %d, %r" % (r.returncode, r.stdout[-300:]))
    finally:
        wr._cleanup_world(w)
    # C2: high parcel whose close fix adds new.py passes the gate and starts zero antigravity seats after fix-1
    cat = json.dumps({"schema": 1, "unmatched": "medium", "tags": {"area:core": {"floor": "high", "paths": ["src/core/**"], "description": "core"}}})
    wh = wr.world(tasks=[wp.task("T1", 1, ["src/core/a.py"])],
                  behave={"files": {"T1": {"src/core/a.py": "a\n"}},
                          "units": {"r1": {"mode": "ok", "findings": [dict(finding, file="src/core/a.py")]},
                                    "r1-verifier": {"mode": "ok", "verdicts": [{"id": "r1-F1", "verdict": "fix", "severity": "medium", "reason": "real"}]},
                                    "fix-1": {"mode": "ok", "files": {"new.py": "x\n"}, "findings": ["r1-F1"]}}})
    lookers(wh)
    try:
        helpers.write(wh.cwd, ".github/tags.json", cat)
        helpers.git(wh.cwd, "add", ".github/tags.json")
        helpers.git(wh.cwd, "commit", "-qm", "catalogue")
        helpers.git(wh.repo, "update-ref", "refs/heads/master", helpers.git(wh.cwd, "rev-parse", "HEAD").strip())
        helpers.write(wh.cwd, "src/core/a.py", "a\n")
        helpers.git(wh.cwd, "add", "src/core/a.py")
        helpers.git(wh.cwd, "commit", "-qm", "T1")
        r = close(wh, looked={"r1": ["src/core/a.py"], "r1-review": ["src/core/a.py"], "r2-recheck": ["src/core/a.py", "new.py"]})
        s.eq("fix head (high): close exit", (r.returncode, r.stdout[-300:] if r.returncode else ""), (0, ""))
        rec_path = os.path.join(wh.part, "research", "close-record.json")
        r2 = helpers.fwx(wh.cwd, "tags", "record", "--check", rec_path, "--base", "master", env=wh.env())
        s.eq("fix head (high): record passes gate check", (r2.returncode, r2.stdout.strip()), (0, "record valid"))
        starts = wh.starts()
        fix_idx = next((i for i, x in enumerate(starts) if x["unit"] == "fix-1"), len(starts))
        s.eq("fix head (high): zero antigravity seats after fix-1", [x for x in starts[fix_idx + 1:] if x["agent"] == "antigravity"], [])
    finally:
        wr._cleanup_world(wh)


def case_sec_fix():
    """The security seat re-seated over a fix diff (r2-sec, r3-sec) is a fix-diff recheck (`recheck: true`) with only the files that worker actually read,
    not a copy of earlier rounds' `looked_at`. A 2-round critical close where Fix 1 adds src/b.py (no security seat) and Fix 2 adds hooks/c.py (r3-sec) passes."""
    from fwx.execute import close as close_mod
    from fwx.core import record as record_mod
    M = {"reviewer": "claude-opus-5-5", "council": "gemini-4-neon", "security_reviewer": "claude-opus-5-5", "fixer": "claude-sonnet-5-5"}
    st = {"run": "run-1", "args": {"models": M},
          "workers": {"a": {"unit": "r1", "started": 1, "model": M["reviewer"], "dispatch": "d1"},
                      "b": {"unit": "r1-review", "started": 2, "model": M["council"], "agent": "antigravity", "dispatch": "d2"},
                      "c": {"unit": "r1-sec", "started": 3, "model": M["security_reviewer"], "dispatch": "d3"},
                      "d": {"unit": "r2-recheck", "started": 4, "model": "claude-opus-5-5", "dispatch": "d4"},
                      "e": {"unit": "r2-sec", "started": 5, "model": M["security_reviewer"], "dispatch": "d5"}}}
    steps = [{"step": "review", "result": {"pass": "r1", "to": "H0"}},
             {"step": "findings", "result": {"looked_at": {"r1": ["hooks/a.py"], "r1-review": ["hooks/a.py"], "r1-sec": ["hooks/a.py"],
                                                          "r2-recheck": ["hooks/a.py", "hooks/b.py"], "r2-sec": ["hooks/b.py"]}, "next": "done"}},
             {"step": "review", "result": {"pass": "r2", "to": "H1",
                                           "reviewers": [{"unit": "r2-recheck", "recheck": True}, {"unit": "r2-sec", "recheck": True}]}}]
    saved = close_mod.run_mod.steps
    close_mod.run_mod.steps = lambda top, r: steps
    try:
        rec = close_mod.record_of_run("/t", st, "H1", {"severity": "critical"})
    finally:
        close_mod.run_mod.steps = saved
    rec["author"] = {"model": "claude-sonnet-5-5", "session": "run:run-1"}
    s.eq("sec seat over a fix diff", record_mod.record_problems(rec, "critical", "H1", ["hooks/a.py", "hooks/b.py"]), [])
    r2_sec = [r for r in rec["reviewers"] if r["session"] == "d5"][0]
    s.eq("sec seat over a fix diff: truthful looked_at and recheck flag", (r2_sec.get("recheck"), r2_sec["looked_at"]), (True, ["hooks/b.py"]))
    # two fix rounds: Fix 1 adds src/b.py (recheck only), Fix 2 adds hooks/c.py (recheck + r3-sec)
    st2 = {"run": "run-2", "args": {"models": M},
           "workers": {"a": {"unit": "r1", "started": 1, "model": M["reviewer"], "dispatch": "d1"},
                       "b": {"unit": "r1-review", "started": 2, "model": M["council"], "agent": "antigravity", "dispatch": "d2"},
                       "c": {"unit": "r1-sec", "started": 3, "model": M["security_reviewer"], "dispatch": "d3"},
                       "d": {"unit": "r2-recheck", "started": 4, "model": "claude-opus-5-5", "dispatch": "d4"},
                       "e": {"unit": "r3-recheck", "started": 5, "model": "claude-opus-5-5", "dispatch": "d5"},
                       "f": {"unit": "r3-sec", "started": 6, "model": M["security_reviewer"], "dispatch": "d6"}}}
    steps2 = [{"step": "review", "result": {"pass": "r1", "to": "H0"}},
              {"step": "findings", "result": {"looked_at": {"r1": ["hooks/a.py"], "r1-review": ["hooks/a.py"], "r1-sec": ["hooks/a.py"]}, "next": "fix"}},
              {"step": "review", "result": {"pass": "r2", "to": "H1", "reviewers": [{"unit": "r2-recheck", "recheck": True}]}},
              {"step": "findings", "result": {"looked_at": {"r2-recheck": ["src/b.py"]}, "next": "fix"}},
              {"step": "review", "result": {"pass": "r3", "to": "H2",
                                            "reviewers": [{"unit": "r3-recheck", "recheck": True}, {"unit": "r3-sec", "recheck": True}]}},
              {"step": "findings", "result": {"looked_at": {"r3-recheck": ["hooks/c.py"], "r3-sec": ["hooks/c.py"]}, "next": "done"}}]
    close_mod.run_mod.steps = lambda top, r: steps2
    try:
        rec2 = close_mod.record_of_run("/t", st2, "H2", {"severity": "critical"})
    finally:
        close_mod.run_mod.steps = saved
    s.eq("two-round critical close: r3-sec over fix 2 passes without copying r1-sec",
         record_mod.record_problems(rec2, "critical", "H2", ["hooks/a.py", "src/b.py", "hooks/c.py"]), [])
    r3_sec = [r for r in rec2["reviewers"] if r["session"] == "d6"][0]
    s.eq("two-round critical close: r3-sec truthful looked_at and recheck flag", (r3_sec.get("recheck"), r3_sec["looked_at"]), (True, ["hooks/c.py"]))


def case_subphase_order():
    """`_tasks` uses state.subphases so 01.2 sorts before 01.10 and non-subphase folders like research/ are ignored."""
    from fwx.execute import close as close_mod
    d = helpers.mkdtemp("fwx-sub-")
    phase = os.path.join(d, "01-demo")
    mk = lambda tid: wp.front({"size": {"tag": "small", "parts": 1, "agents": 1}, "criteria": wp.CRIT,
                               "tasks": [wp.task(tid, 1, ["a.py"])], "not_built": [], "later": []})
    helpers.write(phase, "plan.md", mk("T1"))
    for name, tid in (("01.10-ten", "T10"), ("01.2-two", "T2")):
        helpers.write(os.path.join(phase, name), "plan.md", mk(tid))
    helpers.write(os.path.join(phase, "research"), "plan.md", "not a plan")
    _, tasks, parts, _ = close_mod._tasks(phase)
    s.eq("subphase order: numeric order and ignores research/", [os.path.basename(p) for p in parts], ["01.2-two", "01.10-ten"])
    s.eq("subphase order: tasks match subphase order", [t["id"] for t in tasks], ["T1", "T2", "T10"])


def case_landed_after_ci_repair():
    """A blocker fix merged on integrate #1 (findings_check ok, CI red) then repaired by integrate #2 (findings=[], ok=True) lands once rechecked;
    controls: findings_check ok=False never lands via a later findings=[] integrate, and a failed repair with no ok integrate stays not fixed."""
    from fwx.execute import close as close_mod, integrate as int_mod
    from fwx.core import record as record_mod
    M = {"reviewer": "claude-opus-5-5", "council": "gemini-4-neon", "security_reviewer": "claude-opus-5-5", "fixer": "claude-sonnet-5-5"}
    st = {"run": "run-ci", "args": {"models": M},
          "workers": {"a": {"unit": "r1", "started": 1, "model": M["reviewer"], "dispatch": "d1"},
                      "b": {"unit": "r2-recheck", "started": 2, "model": M["reviewer"], "dispatch": "d2"}}}
    row = {"id": "r1-F1", "severity": "blocker", "disposition": "fix", "why": "fixed: dropped row"}

    def make_steps(check_ok=True, repair_ok=True):
        out = [{"step": "review", "result": {"pass": "r1", "to": "H0"}},
               {"step": "findings", "result": {"looked_at": {"r1": ["a.py"]}, "record": [dict(row)], "next": "fix"}},
               {"step": "integrate", "args": {"final": True, "findings": ["r1-F1"]}, "result": {"ok": False, "findings_check": {"ok": check_ok}, "locked": []}}]
        if repair_ok is not None:
            out.append({"step": "integrate", "args": {"final": True, "findings": []}, "result": {"ok": repair_ok, "findings_check": {"ok": None}, "locked": []}})
        out += [{"step": "review", "result": {"pass": "r2", "to": "H1", "reviewers": [{"unit": "r2-recheck", "recheck": True}]}},
                {"step": "findings", "result": {"looked_at": {"r2-recheck": ["a.py"]}, "next": "done"}}]
        return out

    saved = close_mod.run_mod.steps
    try:
        steps_ok = make_steps(check_ok=True, repair_ok=True)
        close_mod.run_mod.steps = lambda top, r: steps_ok
        rec = close_mod.record_of_run("/t", st, "H1", {"severity": "medium"})
        s.eq("ci repair: blocker is rechecked at head", rec["findings"][0].get("rechecked_at"), "H1")
        s.eq("ci repair: record passes gate rules", record_mod.record_problems(rec, "medium", "H1", ["a.py"]), [])
        kept = int_mod._kept("/t", steps_ok, head="")
        s.eq("ci repair: integrate._kept records r1-F1 as fixed", [x["id"] for x in kept["findings"]["fixed"]], ["r1-F1"])
        # control 1: findings_check failed -> branch never merged, must not land
        steps_bad = make_steps(check_ok=False, repair_ok=True)
        close_mod.run_mod.steps = lambda top, r: steps_bad
        rec_bad = close_mod.record_of_run("/t", st, "H1", {"severity": "medium"})
        s.eq("ci repair, control: findings_check=False does not land",
             (rec_bad["findings"][0].get("rechecked_at"), rec_bad["findings"][0]["why"].startswith("not fixed:")), (None, True))
        s.eq("ci repair, control: integrate._kept skips findings_check=False", int_mod._kept("/t", steps_bad, head="")["findings"]["fixed"], [])
        # control 2: repair itself failed -> never landed
        steps_fail = make_steps(check_ok=True, repair_ok=False)
        close_mod.run_mod.steps = lambda top, r: steps_fail
        rec_fail = close_mod.record_of_run("/t", st, "H1", {"severity": "medium"})
        s.eq("ci repair, control: failed repair does not land",
             (rec_fail["findings"][0].get("rechecked_at"), rec_fail["findings"][0]["why"].startswith("not fixed:")), (None, True))
    finally:
        close_mod.run_mod.steps = saved


def case_text(S=s):
    tpl = open(os.path.join(ROOT, "templates", "phase", "report.md"), encoding="utf-8").read()
    body = [x for x in tpl.splitlines() if x.strip() and not x.startswith("<!--")]
    s.ok("report.md opens with the Parcel line", bool(body) and body[0].startswith("Parcel: <severity> [<tags>]"), str(body[:1]))
    closing = open(os.path.join(ROOT, "skills", "execute", "references", "closing.md"), encoding="utf-8").read()
    s.ok("closing.md runs `fwx wave close --phase` with the PR number and puts its Parcel line at the top of the body",
         "fwx wave close --phase" in closing and "--pr <number>" in closing and "Parcel:" in closing, "missing in closing.md")
    s.ok("closing.md: the close is after the pull request exists", closing.find("gh pr create") >= 0 and closing.find("fwx wave close") > closing.find("gh pr create"), "")


if __name__ == "__main__":
    import wave_run_world as wr
    case_text()
    case_seat_units()
    case_passes()
    case_sec_fix()
    case_subphase_order()
    case_landed_after_ci_repair()
    case_fix_head(wr)
    case_two_part(wr)
    case_reuse(wr)
    case_reuse_base()
    case_reuse_close(wr)
    case_low(wr)
    case_github(wr)
    case_reuse_failed(wr)
    s.done()
