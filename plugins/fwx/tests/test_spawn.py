#!/usr/bin/env python3
"""execute/spawn.py makes and removes a worker's worktree: with `orca` on PATH it is an Orca worktree (path and branch are what Orca's
reply says, a taken name with a new branch comes back `-2`, an existing branch is checked out as it is), without it a git worktree under `<main>/.claude/worktrees/`; with orca on PATH and failing
nothing is made and the error is Orca's. The record goes into the state before Orca is asked, so a run cut inside the call leaves a
trace. The HEAD asked for is checked. `remove` of an Orca record is `worktree rm --worktree id:<id> --delete-branch`, never `--force`,
then `git branch -d` of the branch Orca kept. The fake orca (tests/fake_orca.py) makes real git worktrees under $FAKE_ORCA_DIR/workspaces/.

Seen red against a spawn that falls back to git when Orca fails and rebuilds the path from the name:
  FAIL orca failing: a worktree was made at <main>/.claude/worktrees/r-1-T1, want none and a WaveError naming orca
  FAIL taken name: record path .../01.1-T1, want .../01.1-T1-2
CI at 77097d3e, after the fake checked an existing --branch out unrenamed (as Orca does): the taken-name case asked for the branch the first
worktree held and got a git refusal, not `-2`; it now asks for a new branch.
"""
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.realpath(__file__)))
import helpers  # noqa: E402

sys.path.insert(0, os.path.join(helpers.ROOT, "lib"))
from fwx.execute import spawn  # noqa: E402
from fwx.execute.base import WaveError  # noqa: E402

FAKE = os.path.join(helpers.ROOT, "tests", "fake_orca.py")
s = helpers.Suite()
real = os.environ["PATH"]
real_name = os.path.realpath


def world(**behave):
    """A toy repo, a fake orca on a PATH of its own (with git) and the state a run keeps: (repo, dir, st, saves)."""
    repo = real_name(helpers.toy_repo())
    d = helpers.mkdtemp("fwx-spawn-orca-")
    helpers.stub(os.path.join(d, "bin"), "orca", "import runpy, sys\nsys.argv[0] = %r\nrunpy.run_path(%r, run_name='__main__')\n" % (FAKE, FAKE))
    helpers.write(d, "behave.json", json.dumps(behave))
    os.environ["FAKE_ORCA_DIR"] = d
    os.environ["PATH"] = os.path.join(d, "bin") + os.pathsep + real
    return repo, d, {"worktrees": []}


def calls(d):
    try:
        with open(os.path.join(d, "calls.jsonl"), encoding="utf-8") as f:
            return [json.loads(x)["argv"] for x in f if x.strip()]
    except OSError:
        return []


def asked(d, *prefix):
    return [a for a in calls(d) if a[:len(prefix)] == list(prefix)]


def make(repo, d, st, name="T1", sha=None, branch="fwx-wt/r-1-T1", saves=None, **kw):
    sha = sha or helpers.git(repo, "rev-parse", "HEAD").strip()
    seen = saves if saves is not None else []

    def save():
        seen.append((json.loads(json.dumps(st["worktrees"])), len(asked(d, "worktree", "create"))))
    return spawn.create(st, save, main=repo, repo=repo, run="r-1", name=name, sha=sha, branch=branch, role="executor", unit="T1",
                        comment="executor claude sonnet", **kw)


def worktree_list(repo):
    return sorted(real_name(l[len("worktree "):]) for l in helpers.git(repo, "worktree", "list", "--porcelain").splitlines() if l.startswith("worktree "))


# ---- Orca on PATH: the path and the branch are Orca's ---------------------------------------------------------------------
repo, d, st = world()
head = helpers.git(repo, "rev-parse", "HEAD").strip()
saves = []
rec = make(repo, d, st, saves=saves, parent="/phase/worktree")
workspaces = real_name(os.path.join(d, "workspaces"))
s.ok("orca: the worktree is under Orca's workspaces", real_name(rec["path"]).startswith(workspaces + os.sep), rec["path"])
s.ok("orca: the folder exists and holds the branch asked for",
     os.path.isdir(rec["path"]) and helpers.git(rec["path"], "symbolic-ref", "--short", "HEAD").strip() == "fwx-wt/r-1-T1")
s.eq("orca: the record names the branch", rec["branch"], "fwx-wt/r-1-T1")
s.ok("orca: the record holds Orca's id", bool(rec.get("id")) and rec["id"].startswith("wt_"), repr(rec.get("id")))
s.eq("orca: the state holds that one record", [(w["path"], w["branch"], w["id"]) for w in st["worktrees"]], [(rec["path"], rec["branch"], rec["id"])])
create = asked(d, "worktree", "create")
s.eq("orca: one worktree create", len(create), 1)
argv = create[0] if create else []
for flag_, want in (("--repo", "path:" + repo), ("--name", "T1"), ("--branch", "fwx-wt/r-1-T1"), ("--base-branch", head), ("--setup", "skip"),
                    ("--comment", "executor claude sonnet"), ("--parent-worktree", "path:/phase/worktree")):
    s.eq("orca create %s" % flag_, argv[argv.index(flag_) + 1] if flag_ in argv else None, want)
s.ok("orca create asks for json and names one parent", "--json" in argv and "--no-parent" not in argv, repr(argv))
s.eq("orca: the record was saved before Orca was asked (no path yet), and again once it answered",
     [(n, [w["path"] for w in rows]) for rows, n in saves], [(0, [None]), (1, [rec["path"]])])
s.ok("orca: the pending record names the branch it will hold", saves and saves[0][0][0]["branch"] == "fwx-wt/r-1-T1", repr(saves[:1]))

rec0 = make(repo, d, st, name="T0", branch="fwx-wt/r-1-T0", parent=None)  # no parent: `--no-parent`
argv = asked(d, "worktree", "create")[-1]
s.ok("orca: no parent asks `--no-parent` and no `--parent-worktree`", "--no-parent" in argv and "--parent-worktree" not in argv, repr(argv))

# a taken name with a new branch: Orca answers `-2` on the folder and the branch (Orca 1.4.291), and the record says so
rec2 = make(repo, d, st, name="T1", branch="fwx-wt/r-1-T1b")
s.ok("taken name: record path %s, want %s" % (rec2["path"], rec["path"] + "-2"), real_name(rec2["path"]) == real_name(rec["path"]) + "-2")
s.eq("taken name: the record's branch is the one Orca made", rec2["branch"], "fwx-wt/r-1-T1b-2")
s.ok("taken name: the folder of the record exists", os.path.isdir(rec2["path"]))

# an existing branch is checked out as it is, never renamed: one already checked out in another worktree is refused and leaves no record
n = len(st["worktrees"])
try:
    make(repo, d, st, name="T1", branch="fwx-wt/r-1-T1")
    s.ok("branch checked out elsewhere: raised", False, "no WaveError")
except WaveError as e:
    s.ok("branch checked out elsewhere: a WaveError (%s)" % e, "orca" in str(e).lower())
s.eq("branch checked out elsewhere: no record is left", len(st["worktrees"]), n)

# ---- the HEAD asked for is checked ---------------------------------------------------------------------------------------
repo, d, st = world(wrong_head=True)
before = worktree_list(repo)
try:
    make(repo, d, st)
    s.ok("wrong head: raised", False, "no WaveError")
except WaveError as e:
    s.ok("wrong head: a WaveError naming the HEAD (%s)" % e, "HEAD" in str(e))
s.eq("wrong head: the worktree is removed", worktree_list(repo), before)
rm = asked(d, "worktree", "rm")
s.eq("wrong head: removed through Orca by id, with its branch, never forced", [(a[a.index("--worktree") + 1], "--delete-branch" in a, "--force" in a) for a in rm],
     [("id:wt_1", True, False)])
s.eq("wrong head: no record is left in the state", st["worktrees"], [])

# ---- Orca on PATH and failing: no worktree, Orca's error ------------------------------------------------------------
repo, d, st = world(worktree_create_fail="no room left for the worktree")
before = worktree_list(repo)
try:
    rec = make(repo, d, st)
    s.ok("orca failing: a worktree was made at %s, want none and a WaveError naming orca" % rec["path"], False)
except WaveError as e:
    s.ok("orca failing: the WaveError names Orca's error (%s)" % e, "no room left for the worktree" in str(e) and "orca" in str(e).lower())
s.eq("orca failing: no git worktree was made", worktree_list(repo), before)
s.ok("orca failing: no folder under .claude/worktrees", not os.path.exists(os.path.join(repo, ".claude", "worktrees")))
s.eq("orca failing: the state keeps no record of a worktree that was never made", st["worktrees"], [])

# ---- no orca on PATH: a git worktree under the main checkout ---------------------------------------------------------
repo = real_name(helpers.toy_repo())
only_git = helpers.mkdtemp("fwx-spawn-nogit-")
os.environ["PATH"] = helpers.git_tools(only_git)
st = {"worktrees": []}
head = helpers.git(repo, "rev-parse", "HEAD").strip()
saves = []
rec = spawn.create(st, lambda: saves.append(len(st["worktrees"])), main=repo, repo=repo, run="r-1", name="T1", sha=head, branch="fwx-wt/r-1-T1",
                   role="executor", unit="T1", comment="c")
s.eq("no orca: the path is <main>/.claude/worktrees/<run>-<name>", real_name(rec["path"]), real_name(os.path.join(repo, ".claude", "worktrees", "r-1-T1")))
s.ok("no orca: it is a worktree of the repo on the branch asked for", rec["path"] in worktree_list(repo) and
     helpers.git(rec["path"], "symbolic-ref", "--short", "HEAD").strip() == "fwx-wt/r-1-T1")
s.ok("no orca: the record has no Orca id", rec.get("id") is None, repr(rec.get("id")))
s.ok("no orca: the state holds the record", [w["path"] for w in st["worktrees"]] == [rec["path"]] and saves != [], repr(st))
det = spawn.create(st, lambda: None, main=repo, repo=repo, run="r-1", name="R1", sha=head, branch=None, role="reviewer", unit="R1", comment="c")
s.ok("no orca: no branch asked makes a detached worktree", helpers.git(det["path"], "rev-parse", "--abbrev-ref", "HEAD").strip() == "HEAD" and det["branch"] is None)

# git remove: the worktree and the branch it merged
helpers.git(rec["path"], "commit", "-q", "--allow-empty", "-m", "work")
helpers.git(repo, "merge", "-q", "--no-edit", "fwx-wt/r-1-T1")
notes = spawn.remove(rec, repo)
s.ok("git remove: the folder is gone", not os.path.exists(rec["path"]))
s.ok("git remove: the merged branch is deleted", "fwx-wt/r-1-T1" not in helpers.git(repo, "branch", "--list", "fwx-wt/*"), "")
s.eq("git remove: nothing left to say", notes, [])

# ---- remove of an Orca record ---------------------------------------------------------------------------------------------
repo, d, st = world()
phase = helpers.add_worktree(repo, "phase")  # the phase worktree: where the worker's branch is merged, and where `git branch -d` runs
rec = make(repo, d, st)
helpers.git(rec["path"], "commit", "-q", "--allow-empty", "-m", "work")
helpers.git(phase, "merge", "-q", "--no-edit", rec["branch"])
notes = spawn.remove(rec, phase)
rm = asked(d, "worktree", "rm")
s.eq("orca remove: `worktree rm --worktree id:<id> --delete-branch --json`, never --force", rm, [["worktree", "rm", "--worktree", "id:" + rec["id"], "--delete-branch", "--json"]])
s.ok("orca remove: the folder is gone", not os.path.exists(rec["path"]))
s.ok("orca remove: Orca kept the branch (merged only into the phase branch) and git branch -d took it",
     helpers.git(repo, "branch", "--list", rec["branch"]).strip() == "" and notes == [], repr(notes))

rec = make(repo, d, st, name="T2", branch="fwx-wt/r-1-T2")  # unmerged: the branch stays and the note says so
helpers.git(rec["path"], "commit", "-q", "--allow-empty", "-m", "unmerged work")
notes = spawn.remove(rec, phase)
s.ok("orca remove of an unmerged branch: the branch stays and the note names it", helpers.git(repo, "branch", "--list", rec["branch"]).strip() != ""
     and len(notes) == 1 and rec["branch"] in notes[0], repr(notes))

rec = make(repo, d, st, name="T3", branch="fwx-wt/r-1-T3")  # dirty: Orca refuses without --force and so does spawn
helpers.write(rec["path"], "dirty.txt", "x\n")
try:
    spawn.remove(rec, phase)
    s.ok("orca remove of a dirty worktree: raised", False, "no WaveError")
except WaveError as e:
    s.ok("orca remove of a dirty worktree: a WaveError naming Orca's refusal (%s)" % e, "uncommitted" in str(e))
s.ok("orca remove of a dirty worktree: it is still there and nothing was forced",
     os.path.isdir(rec["path"]) and all("--force" not in a for a in asked(d, "worktree", "rm")))

os.environ["PATH"] = real
helpers.cleanup()
s.done()
