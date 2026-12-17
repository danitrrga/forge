#!/usr/bin/env python3
"""`fwx wave run` with CI after every wave (`project.wave_ci`; lib/fwx/execute/run.py, core/ci_gate.py `start` and `look`, execute/integrate.py `wave_fix_brief`).

The toy world, its fake `orca` and the helpers are wave_run_world.py's. On top: the repo's `origin` is a GitHub-looking URL whose push goes to a bare
repository, the phase worktree holds the CI workflow, and `gh` is a script that answers from `gh.json`: entry k is the verdict of the k-th head sha it is asked
about (run id 100 + k), `hold` keeps that run `in_progress` until the test creates `ci-go-<k>`, and every call is logged in `gh-calls`.

Seen red before the code (no `project.wave_ci` in run.py, no `ci_gate.start`):
  FAIL: on: the phase branch is pushed after wave 1: got '', want '<head of wave 1>'
  FAIL: on: wave 2's executor starts while wave 1's CI is still running: no start of T2
  FAIL: red: a fixer starts beside wave 2: got ['T1', 'T2', 'T3'], want [..., 'fix-1', ...]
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
from wave_run_world import ORCH, orchestra, kill_group, ROOT, T, WORLDS, WORLDS_LOCK, finish_run, journal_units, line_of, sent, start_run, wait_for, world  # noqa: E402
from fwx import state as state_mod  # noqa: E402

s = helpers.Suite()
URL = "https://github.com/example/toy.git"
CI = ".github/workflows/ci.yml"

FAKE_GH = '''import json, os, subprocess, sys, time
D = %r
args = sys.argv[1:]
with open(os.path.join(D, "gh-calls"), "a") as f:
    f.write(" ".join(args) + "\\n")
SC = json.load(open(os.path.join(D, "gh.json")))
ST = os.path.join(D, "gh-state.json")
LOCK = os.path.join(D, "gh-lock")
for _ in range(6000):  # one gh at a time: the run's poll and its other calls read, change and write the state file, and an unlocked pair lost an update
    try:
        os.mkdir(LOCK)
        break
    except FileExistsError:
        try:
            if time.time() - os.path.getmtime(LOCK) > 5:  # a gh killed with the run left it
                os.rmdir(LOCK)
        except OSError:
            pass
        time.sleep(0.01)
state = json.load(open(ST)) if os.path.exists(ST) else {"shas": [], "prs": []}


def unlock():
    try:
        os.rmdir(LOCK)
    except OSError:
        pass


def done(obj):
    with open(ST + ".tmp", "w") as f:
        json.dump(state, f)
    os.replace(ST + ".tmp", ST)
    unlock()
    print(json.dumps(obj))
    sys.exit(0)


def fail(msg):
    unlock()
    sys.stderr.write(msg + "\\n")
    sys.exit(1)


P = "repos/example/toy"
entries = SC["entries"]


def entry(k):
    return entries[min(k, len(entries) - 1)]


if args[:2] == ["run", "view"]:
    k = int(args[2]) - 100
    unlock()
    print("\\n".join("suite\\ttest step\\t20" + "00-01-01T10:00:00.0000000Z " + x for x in entry(k).get("log", [])))
    sys.exit(0)
if args[:1] != ["api"]:
    fail("unexpected: " + " ".join(args))
method, path, rest = "GET", None, args[1:]
while rest:
    a = rest.pop(0)
    if a == "--method":
        method = rest.pop(0)
    elif a == "--input":
        rest.pop(0)
        json.load(sys.stdin)
    else:
        path = a
route, _, query = path.partition("?")
q = dict(kv.split("=", 1) for kv in query.split("&") if "=" in kv)
if route == P + "/pulls" and method == "GET":
    done([pr for pr in state["prs"]])
if route == P + "/pulls" and method == "POST":
    pr = {"number": 7, "head": {"ref": "phase"}}
    state["prs"].append(pr)
    done(pr)
if route == P + "/pulls/7":
    tip = subprocess.run(["git", "--git-dir", SC["bare"], "rev-parse", "refs/heads/phase"], capture_output=True, text=True).stdout.strip()
    done({"number": 7, "mergeable": True, "head": {"ref": "phase", "sha": tip}})
if route == P:
    done({"default_branch": "master"})
if route == P + "/actions/runs":
    if q.get("event") != "pull_request":
        done({"workflow_runs": []})
    sha = q["head_sha"]
    if sha not in state["shas"]:
        state["shas"].append(sha)
    k = state["shas"].index(sha)
    e = entry(k)
    if e.get("norun"):
        done({"workflow_runs": []})
    held = e.get("hold") and not os.path.exists(os.path.join(D, "ci-go-%%d" %% k))
    run = {"id": 100 + k, "path": ".github/workflows/ci.yml", "html_url": "https://github.com/example/toy/actions/runs/%%d" %% (100 + k)}
    if held:
        run.update(status="in_progress", conclusion=None)
    else:
        run.update(status="completed", conclusion=e.get("conclusion", "success"))
        with open(os.path.join(D, "gh-verdicts"), "a") as f:
            f.write("%%d %%s\\n" %% (k, sha))
    done({"workflow_runs": [run]})
if route.startswith(P + "/actions/runs/") and route.endswith("/jobs"):
    k = int(route.split("/")[-2]) - 100
    done({"jobs": [{"name": j, "conclusion": "failure"} for j in entry(k).get("jobs", [])]})
fail("unexpected: " + " ".join(args))
'''


def saved(w, unit):
    """True once the run's state holds the worker of `unit` with its dispatch: the fake orca's record of a start comes before it, and a run cut between the two
    leaves a worktree and no worker (a resume then refuses). Cut only after this."""
    try:
        run = w.runs()[0]
        return any(k.startswith(unit + "/") and r.get("dispatch") for k, r in (w.state(run).get("workers") or {}).items())
    except (IndexError, OSError, ValueError, AttributeError):
        return False


class CiWorld:
    """A wave-run world (cap 2 unless told) with CI: `entries` are gh's verdicts in the order the head shas are asked about."""

    def __init__(self, tasks, entries, wave_ci=True, cap=2, behave=None):
        self.w = world(tasks=tasks, cap=cap, behave=behave)
        w, sc = self.w, self.w.scene
        cfg_path = os.path.join(sc.repo, ".claude", "fwx.json")
        cfg = json.load(open(cfg_path))
        if wave_ci:
            cfg["project"]["wave_ci"] = True
        open(cfg_path, "w").write(json.dumps(cfg))
        helpers.write(w.cwd, CI, "name: CI\n")
        helpers.git(w.cwd, "add", "-A")
        helpers.git(w.cwd, "commit", "-q", "-m", "the CI workflow")
        self.bare = os.path.join(w.dir, "origin.git")
        helpers.git(w.dir, "init", "-q", "--bare", self.bare)
        helpers.git(sc.repo, "remote", "add", "origin", URL)
        helpers.git(sc.repo, "config", "remote.origin.pushurl", self.bare)
        helpers.git(sc.repo, "config", "url.%s.insteadOf" % self.bare.replace("\\", "/"), URL)
        head = helpers.git(w.cwd, "rev-parse", "HEAD").strip()
        ev = {"sha": head, "clean": True, "source": "ci", "commands": [{"cmd": "ci:%s:run-9" % CI, "rc": 0}], "rc": 0}
        state_mod.append_audit(w.part, "evidence", detail=json.dumps(ev), rc=0, sha=head)  # the base's green CI record: the base check reuses it
        helpers.write(os.path.join(self.bare, "hooks"), "update", "#!/bin/sh\necho \"$3\" >> \"%s\"\n" % os.path.join(w.dir, "pushes").replace("\\", "/"))
        os.chmod(os.path.join(self.bare, "hooks", "update"), 0o755)
        self.dir = os.path.join(w.dir, "gh")
        helpers.write(self.dir, "gh.json", json.dumps({"entries": entries, "bare": self.bare}))
        helpers.stub(w.bin, "gh", FAKE_GH % self.dir)

    def go(self, k):
        helpers.write(self.dir, "ci-go-%d" % k, "")

    def calls(self):
        p = os.path.join(self.dir, "gh-calls")
        return open(p).read().splitlines() if os.path.exists(p) else []

    def pushed(self):
        r = subprocess.run(["git", "-C", self.bare, "rev-parse", "--verify", "-q", "refs/heads/phase"], env=helpers.clean_env(), capture_output=True, text=True)
        return r.stdout.strip()

    def verdicts(self):
        p = os.path.join(self.dir, "gh-verdicts")
        return open(p).read().splitlines() if os.path.exists(p) else []

    def start(self, root, no_run="20"):
        return start_run(self.w, root, FWX_RUN_LIMIT_S="120", FWX_CI_POLL_S="0.05", FWX_CI_NO_RUN_S=no_run)

    def pushes(self):
        p = os.path.join(self.w.dir, "pushes")
        return open(p).read().split() if os.path.exists(p) else []

    def resume(self, root, run):
        return self.w.run("--resume", run, root=root, FWX_RUN_LIMIT_S="120", FWX_CI_POLL_S="0.05", FWX_CI_NO_RUN_S="20")

    def merged(self, unit):
        return bool(helpers.git(self.w.cwd, "log", "--format=%H", "--grep", "work %s" % unit).split())


def finish(p):
    r = finish_run(p, timeout=120 * T)
    return r, line_of(r)


TWO = [task("T1", 1, ["src/a.py"]), task("T2", 2, ["src/b.py"])]
GREEN = {"conclusion": "success"}


def case_off(root, S):
    """The switch is off (the default): the project has CI, but no push follows a wave; only the final gate pushes."""
    c = CiWorld(TWO, [GREEN], wave_ci=False)
    r, m = finish(c.start(root))
    S.ok("off: the run is done", bool(m) and m.group(2) == "done", "got %r %r" % (r.stdout[-300:], r.stderr[-300:]))
    S.eq("off: gh is asked about one head only (the final gate's)", len(c.verdicts()), 1)
    S.ok("off: no wave CI line", "wave 1 CI" not in r.stdout)


def case_on(root, S):
    """On: after wave 1 merges the branch is pushed and wave 2's executor starts at once, while CI still runs; wave 2's merge waits for the verdict.
    Red before: see the module's lines."""
    c = CiWorld(TWO, [{"hold": True, "conclusion": "success"}, GREEN], behave={"units": {"T2": "later"}})
    w = c.w
    p = c.start(root)
    started = wait_for(lambda: "T2" in [x["unit"] for x in w.starts()])
    S.ok("on: wave 2's executor starts while wave 1's CI is still running: no start of T2", bool(started) and not c.verdicts(), "starts %r verdicts %r" % ([x["unit"] for x in w.starts()], c.verdicts()))
    head1 = helpers.git(w.cwd, "log", "--format=%H", "--first-parent", "-1").strip()
    S.eq("on: the phase branch is pushed after wave 1: got '', want '<head of wave 1>'", c.pushed(), head1)
    t2 = next((x for x in w.starts() if x["unit"] == "T2"), None)
    S.ok("on: wave 2's executor starts at the head wave 1 left", bool(t2) and subprocess.run(["git", "-C", w.repo, "merge-base", "--is-ancestor", head1, t2["head"]]).returncode == 0,
         "head %r, wave 1's %s" % ((t2 or {}).get("head"), head1))
    helpers.write(w.dir, "go-T2", "")
    time.sleep(1.5 * T)
    S.ok("on: wave 2's merge waits for the verdict of wave 1's CI", not c.merged("T2"), "T2 already merged")
    c.go(0)
    r, m = finish(p)
    S.ok("on: the run is done", bool(m) and m.group(2) == "done", "got %r %r" % (r.stdout[-300:], r.stderr[-300:]))
    S.ok("on: wave 2 merged after the verdict", c.merged("T2"))
    S.ok("on: the stdout says wave 1's CI is green", "wave 1 CI green" in r.stdout, r.stdout[-600:])
    S.eq("on: gh is asked about two heads: wave 1's and the final gate's", len(c.verdicts()), 2)


def case_red(root, S):
    """Red on wave 1: a fixer scoped to wave 1's files, with the log tail, starts beside wave 2 and its branch merges before wave 2's; the running wave 2
    executors get one note; a job red again after its wave fixer gets no second one (wave 2's CI is red on the same job: wave 3 has no `fix-2`)."""
    three = [task("T1", 1, ["src/a.py"]), task("T2", 2, ["src/b.py"]), task("T3", 3, ["src/c.py"])]
    red = {"conclusion": "failure", "jobs": ["suite"], "log": ["AssertionError: expected 3"]}
    c = CiWorld(three, [red, red, GREEN], cap=2, behave={"units": {"T2": "later"}, "files": {"T1": {"src/a.py": "a1\n"}, "T2": {"src/b.py": "b1\n"}, "T3": {"src/c.py": "c1\n"}, "fix-1": {"src/a.py": "a2\n"}}})
    w = c.w
    p = c.start(root)
    got = wait_for(lambda: "fix-1" in [x["unit"] for x in w.starts()])
    S.ok("red: a fixer starts beside wave 2: got %r" % [x["unit"] for x in w.starts()], bool(got))
    fx = next((x for x in w.starts() if x["unit"] == "fix-1"), None) or {}
    spec = fx.get("spec") or ""
    brief_path = next((l.split()[-1] for l in spec.splitlines() if "Your brief is" in l), "")
    folder = os.path.join(w.common, "fwx", "runs")
    briefs = [os.path.join(d, f) for d, _, fs in os.walk(folder) for f in fs if f.startswith("_fix") and f.endswith(".md")]
    text = open(briefs[0], encoding="utf-8").read() if briefs else ""
    S.ok("red: the fixer's brief holds the log tail", "AssertionError: expected 3" in text, text[-400:])
    S.ok("red: the fixer's scope is wave 1's file, not wave 2's", "\n- src/a.py" in text and "\n- src/b.py" not in text and "\n- src/c.py" not in text, text[:600])
    # Seen red: FAIL: red: the brief says wave 2's executors run beside the fixer, with their files: 'nothing else runs beside you' and no src/b.py
    S.ok("red: the brief says wave 2's executors run beside the fixer, with their files", "run beside you, in these files: src/b.py" in text and "nothing else runs beside you" not in text, text[-1500:])
    t2 = next((d for d in w.dispatches().items() if d[1]["unit"] == "T2"), None)
    notes = sent(w, "dispatch:%s" % t2[0]) if t2 else []
    S.eq("red: the running wave 2 executor got one note", len(notes), 1)
    S.ok("red: the note names the job and says a fixer owns it", bool(notes) and "suite" in notes[0]["body"] and "do not fix them" in notes[0]["body"], repr(notes))
    helpers.write(w.dir, "go-T2", "")
    r, m = finish(p)
    S.ok("red: the run is done", bool(m) and m.group(2) == "done", "got %r %r" % (r.stdout[-300:], r.stderr[-300:]))
    from wave_run_world import units
    S.eq("red: no second wave fixer for the job that stayed red", [u for u in units(w) if u.startswith("fix")], ["fix-1"])
    merges = helpers.git(w.cwd, "log", "--merges", "--first-parent", "--reverse", "--format=%s").splitlines()
    order = [re.search(r"-(T\d+|fix-\d+)'", x).group(1) for x in merges if x.startswith("Merge branch 'fwx-wt/")]
    S.eq("red: the fixer's branch merges before wave 2's", order[:3], ["T1", "fix-1", "T2"])


def case_lost(root, S):
    """A wave CI that never shows a run is no stop: the run says it has no verdict and goes on to the final gate, which decides.
    Seen red (the lost branch returning a stop): FAIL: lost: the run is done: got 'failed'"""
    c = CiWorld(TWO, [{"norun": True}, GREEN])
    r, m = finish(c.start(root, no_run="0.3"))
    S.ok("lost: the run is done", bool(m) and m.group(2) == "done", "got %r %r" % (r.stdout[-300:], r.stderr[-300:]))
    S.ok("lost: it said there was no verdict", "wave 1 CI gave no verdict" in r.stdout, r.stdout[-500:])


def case_resume_pending(root, S):
    """A run cut while wave 1's CI verdict is pending: the resumed run asks the verdict again by the same sha (one sha known to gh), pushes nothing new for
    the wave, and goes on to done. Seen red when `wave_ci_start` did not know the head a resume replays: FAIL: resume pending: gh was asked about 3 shas"""
    c = CiWorld(TWO, [{"hold": True, "conclusion": "success"}, GREEN], behave={"units": {"T2": "later"}})
    w = c.w
    p = c.start(root)
    wait_for(lambda: saved(w, "T2") and c.pushed() and any("head_sha" in x for x in c.calls()))  # wave 1's head is pushed and gh was asked about it
    head1 = c.pushed()
    kill_group(p)
    run = w.runs()[0]
    S.ok("resume pending: cut with the verdict pending and wave 1 pushed", bool(head1) and not c.verdicts(), "pushed %r verdicts %r" % (head1, c.verdicts()))
    helpers.write(w.dir, "go-T2", "")
    c.go(0)
    r = c.resume(root, run)
    m = line_of(r)
    S.ok("resume pending: the run goes on to done", bool(m) and m.group(2) == "done" and m.group(1) == run, "got %r %r" % (r.stdout[-300:], r.stderr[-300:]))
    shas = json.load(open(os.path.join(c.dir, "gh-state.json")))["shas"]
    S.eq("resume pending: gh was asked about two shas (wave 1's, asked again by sha, and the final gate's)", len(shas), 2)
    S.eq("resume pending: the first sha asked is wave 1's head", shas[:1], [head1])
    S.eq("resume pending: pushed twice in all (wave 1's head, the final head), never wave 1's again", (len(c.pushes()), c.pushes()[:1]), (2, [head1]))
    from wave_run_world import units
    S.eq("resume pending: no worker started again", units(w), ["T1", "T2"])


def case_resume_fixer(root, S):
    """A run cut while wave 1's fixer runs: the resumed run starts no second fixer, merges the first one's branch before wave 2's, and goes on to done."""
    red = {"conclusion": "failure", "jobs": ["suite"], "log": ["AssertionError: expected 3"]}
    c = CiWorld(TWO, [red, GREEN], behave={"units": {"T2": "later", "fix-1": "later"}, "files": {"fix-1": {"src/a.py": "a2\n"}}})
    w = c.w
    p = c.start(root)
    wait_for(lambda: saved(w, "fix-1"))
    kill_group(p)
    run = w.runs()[0]
    helpers.write(w.dir, "go-T2", "")
    helpers.write(w.dir, "go-fix-1", "")
    r = c.resume(root, run)
    m = line_of(r)
    S.ok("resume fixer: the run goes on to done", bool(m) and m.group(2) == "done" and m.group(1) == run, "got %r %r" % (r.stdout[-300:], r.stderr[-300:]))
    from wave_run_world import units
    S.eq("resume fixer: one fixer, no worker started again", sorted(units(w)), ["T1", "T2", "fix-1"])
    merges = helpers.git(w.cwd, "log", "--merges", "--first-parent", "--reverse", "--format=%s").splitlines()
    order = [re.search(r"-(T\d+|fix-\d+)'", x).group(1) for x in merges if x.startswith("Merge branch 'fwx-wt/")]
    S.eq("resume fixer: the fixer's branch merged before wave 2's", order, ["T1", "fix-1", "T2"])


def case_resume_three(root, S):
    """3 waves, wave 1's CI red and fixed beside wave 2, the run cut during wave 3, `--resume`: replaying wave 1 and 2 pushes nothing again (the records are
    kept per wave, one slot overwritten by wave 2's made the replay start wave 1's CI again), the replayed merge of wave 2 still names the fixer's branch, no
    second fixer starts, and the run is done.
    Seen red: FAIL: resume three waves: the run goes on to done: ... run <id> failed: the journal of run <id> has `wave merge` at step ... the run now makes `wave merge`"""
    three = [task("T1", 1, ["src/a.py"]), task("T2", 2, ["src/b.py"]), task("T3", 3, ["src/c.py"])]
    red = {"conclusion": "failure", "jobs": ["suite"], "log": ["AssertionError: expected 3"]}
    c = CiWorld(three, [red, GREEN, GREEN], behave={"units": {"T3": "later"}, "files": {"T1": {"src/a.py": "a1\n"}, "T2": {"src/b.py": "b1\n"}, "T3": {"src/c.py": "c1\n"}, "fix-1": {"src/a.py": "a2\n"}}})
    w = c.w
    p = c.start(root)
    wait_for(lambda: saved(w, "T3"), secs=90 * T)
    kill_group(p)
    run = w.runs()[0]
    infos = lambda: len([x for x in c.calls() if x.endswith(" repos/example/toy")])
    before = infos()
    helpers.write(w.dir, "go-T3", "")
    r = c.resume(root, run)
    m = line_of(r)
    S.ok("resume three waves: the run goes on to done", bool(m) and m.group(2) == "done" and m.group(1) == run, "got %r %r" % (r.stdout[-400:], r.stderr[-300:]))
    from wave_run_world import units
    S.eq("resume three waves: one fixer, no worker started again", sorted(units(w)), ["T1", "T2", "T3", "fix-1"])
    S.eq("resume three waves: the resume asked gh once for the repository (the final gate's push), not for waves 1 and 2 again", infos() - before, 1)


def case_note_skips_asking(root, S):
    """The note of a red wave CI goes to no worker that is parked on a question of its own (it would read as the answer): wave 2's executor asks, wave 1's CI
    then turns red, the fixer starts, and the asking worker gets no note.
    Seen red: FAIL: note: the asking executor got no note: got 1, want 0
    The waits are on the conditions the run records (the forwarded question in its state, the fixer's start), with generous bounds: a pause and a 20 s bound flaked once under load."""
    red = {"hold": True, "conclusion": "failure", "jobs": ["suite"], "log": ["AssertionError: expected 3"]}
    c = CiWorld(TWO, [red, GREEN], behave={"units": {"T2": {"mode": "ask", "question": "which colour?"}}, "files": {"fix-1": {"src/a.py": "a2\n"}}})
    w = c.w
    p = start_run(w, root, "--orchestrator", ORCH, FWX_RUN_LIMIT_S="120", FWX_CI_POLL_S="0.05", FWX_CI_NO_RUN_S="20")
    def forwarded():  # the run records the forwarded question in its state after the send: the condition, not a pause; a read that races the save is "not yet"
        try:
            return bool(w.runs() and w.state(w.runs()[0]).get("forwarded"))
        except (OSError, ValueError):
            return False
    S.ok("note: the executor's question reached the orchestrator and the run recorded it", bool(wait_for(lambda: (forwarded() and sent(w, ORCH)) or p.poll() is not None, secs=120 * T)) and forwarded())
    c.go(0)
    S.ok("note: the fixer started", bool(wait_for(lambda: "fix-1" in [x["unit"] for x in w.starts()] or p.poll() is not None, secs=120 * T)))
    t2 = next((k for k, d in w.dispatches().items() if d["unit"] == "T2"), None)
    S.eq("note: the asking executor got no note", len(sent(w, "dispatch:%s" % t2)) if t2 else -1, 0)
    orchestra(w, "orchestration", "send", "--to", "dispatch:%s" % t2, "--subject", "Answer", "--body", "blue")
    r = finish_run(p, timeout=120 * T)
    m = line_of(r)
    S.ok("note: the run is done", bool(m) and m.group(2) == "done", "got %r %r" % (r.stdout[-300:], r.stderr[-300:]))


def case_settle_fixer(root, S):
    """A wave fixer started after wave 2's executors finished (the verdict came late, at the settle) is not told that wave 2's executors run beside it: none does.
    Seen red: FAIL: settle fixer: the brief does not say executors run beside it: ... 'run beside you, in these files: src/b.py'"""
    red = {"hold": True, "conclusion": "failure", "jobs": ["suite"], "log": ["AssertionError: expected 3"]}
    c = CiWorld(TWO, [red, GREEN], behave={"files": {"fix-1": {"src/a.py": "a2\n"}}})
    w = c.w
    p = c.start(root)
    wait_for(lambda: "T2" in [x["unit"] for x in w.starts()] and "worker T2 done" in "".join((w.state(w.runs()[0]).get("events") or [])) if w.runs() else False, secs=60 * T)
    time.sleep(0.5 * T)
    c.go(0)
    r, m = finish(p)
    S.ok("settle fixer: the run is done", bool(m) and m.group(2) == "done", "got %r %r" % (r.stdout[-300:], r.stderr[-300:]))
    briefs = [os.path.join(d, f) for d, _, fs in os.walk(os.path.join(w.common, "fwx", "runs")) for f in fs if f.startswith("_fix") and f.endswith(".md")]
    text = open(briefs[0], encoding="utf-8").read() if briefs else ""
    S.ok("settle fixer: the brief does not say executors run beside it", bool(text) and "run beside you" not in text and "nothing else runs beside you" in text.lower(), text[text.find("## OUTSIDE"):][:300].replace("\n", " ") or "no OUTSIDE: %r" % briefs)


def case_old_record_shape(root, S):
    """A state written before the records were kept per wave holds one record (or None) under `wave_ci`: it reads as no records, never as a record of wave 1.
    Seen red with the dict-of-dicts guard of `wave_ci_recs` removed (only `isinstance(recs, dict)` left):
      FAIL: old shape: one record and None read as none, a per-wave dict as itself (... if r["wave"] < self.wave_now] ... TypeError: string indices must be integers)"""
    code = ("import sys\nsys.path.insert(0, %r)\nfrom fwx.execute import run\nr = object.__new__(run.Run)\nr.wave_now = 3\nout = []\n"
            "for old in ({'sha': 'abc', 'wave': 1, 'verdict': 'red'}, None, {'1': {'wave': 1, 'verdict': 'green'}}):\n"
            "    r.st = {'wave_ci': old}\n    out.append(r.wave_ci_prev() and r.wave_ci_prev()['verdict'])\nprint(out)\n") % os.path.join(ROOT, "lib")
    r = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, env=helpers.clean_env())
    S.eq("old shape: one record and None read as none, a per-wave dict as itself (%s)" % r.stderr.strip()[-150:], r.stdout.strip(), "[None, None, 'green']")


def case_resume_two_red(root, S):
    """3 waves, wave 1's CI red on one job and wave 2's on another (two fixers), cut during wave 3 while wave 2's fixer runs, `--resume`: the wave 2 replay
    must not leave wave 1's fixer job in `ci_job`, or wave 3 never queues wave 2's fixer. Both fixers merge once, in order, no extra push.
    Seen red: FAIL: resume two red: the run goes on to done: ... failed: the journal of run <id> has ... (the wave 3 tick returned no fixer)"""
    three = [task("T1", 1, ["src/a.py"]), task("T2", 2, ["src/b.py"]), task("T3", 3, ["src/c.py"])]
    red1 = {"conclusion": "failure", "jobs": ["suite"], "log": ["AssertionError: expected 3"]}
    red2 = {"conclusion": "failure", "jobs": ["lint"], "log": ["unused import os"]}
    files = {"T1": {"src/a.py": "a1\n"}, "T2": {"src/b.py": "b1\n"}, "T3": {"src/c.py": "c1\n"}, "fix-1": {"src/a.py": "a2\n"}, "fix-2": {"src/b.py": "b2\n"}}
    c = CiWorld(three, [red1, red2, GREEN], behave={"units": {"T3": "later", "fix-2": "later"}, "files": files})
    w = c.w
    p = c.start(root)
    wait_for(lambda: saved(w, "fix-2"), secs=90 * T)
    kill_group(p)
    run = w.runs()[0]
    infos = lambda: len([x for x in c.calls() if x.endswith(" repos/example/toy")])
    before = infos()
    helpers.write(w.dir, "go-T3", "")
    helpers.write(w.dir, "go-fix-2", "")
    r = c.resume(root, run)
    m = line_of(r)
    S.ok("resume two red: the run goes on to done", bool(m) and m.group(2) == "done" and m.group(1) == run, "got %r %r" % (r.stdout[-400:], r.stderr[-300:]))
    from wave_run_world import units
    S.eq("resume two red: two fixers, no worker started again", sorted(units(w)), ["T1", "T2", "T3", "fix-1", "fix-2"])
    merges = helpers.git(w.cwd, "log", "--merges", "--first-parent", "--reverse", "--format=%s").splitlines()
    order = [re.search(r"-(T\d+|fix-\d+)'", x).group(1) for x in merges if x.startswith("Merge branch 'fwx-wt/")]
    S.eq("resume two red: each fixer merged once, before the wave after its own", order, ["T1", "fix-1", "T2", "fix-2", "T3"])
    S.eq("resume two red: the resume asked gh once for the repository (the final gate's), not for waves 1 and 2 again", infos() - before, 1)


CASES = [case_off, case_on, case_red, case_lost, case_resume_pending, case_resume_fixer, case_resume_three, case_resume_two_red, case_old_record_shape, case_settle_fixer, case_note_skips_asking]


if __name__ == "__main__":
    for case in [c for c in CASES if not sys.argv[1:] or c.__name__ in sys.argv[1:]]:
        case(ROOT, s)
    with WORLDS_LOCK:
        left = list(WORLDS)
    for x in left:
        x.stop()
    s.done()
