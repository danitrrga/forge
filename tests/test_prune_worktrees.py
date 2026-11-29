#!/usr/bin/env python3
"""scripts/maintenance/prune_worktrees.py removes the git worktrees whose pull request is merged, so no agent has to.

The world is a toy git repo in a temp dir with worktrees under its .claude/worktrees/, and a fake `orca` and a fake `gh`
first on PATH: each answers from a JSON fixture and logs the argv (and the gh cwd) it was given. Nothing of this
machine's orca, gh, HOME or repos is read. Every count a test expects is a count of worktrees the fixture built, so a
run that looked at nothing cannot match.

Worktrees of the toy repo, by name: main (never removed), merged (clean, merged: removed), stale (locked by a dead
pid: unlocked and removed), rmfail (merged, but orca's rm fails), dirty, detached and nokey (no branch; the fake gh
answers a merged PR for an empty --head, the live false positive), nomerge, openpr (merged PR and an open one),
mismatch (gh answers a merged PR of another head), live (locked by a live pid), plain (locked, no reason), outside
(not under .claude/worktrees).

Seen failing first, against a stub that printed nothing and exited 0 (before the script existed), 45 FAIL lines:
  FAIL dry-run: the summary line = None, want 'looked at 13 worktree(s): 3 to remove, 10 kept'
  FAIL dry-run: line for merged = [], want ['remove <path> (feat/merged, PR #11 merged)']   (one per worktree)
  FAIL apply: orca rm calls = [], want [... 'path:<merged>', '--delete-branch', '--json' ...]
  FAIL apply: the stale pid's lock was taken off before the rm = ['locked claude agent a (pid N start 1)'], want []
  FAIL non-empty list, nothing examined: exit code = 0, want 1
  FAIL orca missing: exit code = 0, want 77  /  FAIL orca missing: stdout holds 'NOT RUN, NOT ARMED' -- stdout='' stderr=''
Controls on the finished script, one mutant each, all 13 caught (PRUNE_WORKTREES_SCRIPT points the suite at the mutant),
the first FAIL line of each:
  dirty check off: "the summary line = 'looked at 13 worktree(s): 4 to remove, 9 kept', want '... 3 to remove, 10 kept'"
  headRefName equality off, open-PR check off, lock check off, dead-pid test off, outside-.claude/worktrees check off:
    the same summary line with 4, 4, 5, 4 and 4 to remove
  empty-branch guard off: "line for detached is a keep naming 'no branch' -- got ['keep <path>: no merged PR with head
    (gh returned: unrelated)']" (the headRefName check alone still keeps it, and the suite also fails because gh was
    asked for an empty --head)
  main-worktree guard off: "line for main is a keep naming 'main worktree' -- got ['keep <repo>: not under a .claude/worktrees/ folder']"
  dry-run removing: "dry-run: exit code = 1, want 0"
  rm failure ignored: "apply (one rm fails): exit code = 0, want 1"
  no unlock before the rm: "the stale pid's lock was taken off before the rm = ['locked claude agent a (pid N start 1)'], want []"
  zero-looked-at check off: "non-empty list, nothing examined: exit code = 0, want 1"
  gh not run in the worktree: "gh runs in the worktree it asks about -- cwds: ['<top>', ...]"
"""
import json
import os
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.realpath(__file__)))
import sandbox  # noqa: E402

ROOT = sandbox.FORGE
SCRIPT = os.environ.get("PRUNE_WORKTREES_SCRIPT") or os.path.join(ROOT, "scripts", "maintenance", "prune_worktrees.py")
failures = []


def want(label, got, expected):
    if got != expected:
        failures.append("%s = %r, want %r" % (label, got, expected))


def check(label, ok, detail=""):
    if not ok:
        failures.append("%s%s" % (label, " -- " + detail if detail else ""))


FAKE_ORCA = """#!%(py)s
import json, os, sys
d = os.environ["FAKE_DIR"]
args = sys.argv[1:]
with open(os.path.join(d, "orca.log"), "a") as f:
    f.write(json.dumps(args) + "\\n")
fx = json.load(open(os.path.join(d, "fixture.json")))
if args[:2] == ["worktree", "list"]:
    if fx.get("list_fail"):
        sys.stderr.write("orca is not running\\n")
        sys.exit(1)
    if fx.get("list_garbage"):
        print("not json")
        sys.exit(0)
    print(json.dumps({"id": "x", "ok": True, "result": fx["orca_list"]}))
    sys.exit(0)
if args[:2] == ["worktree", "rm"]:
    sel = args[args.index("--worktree") + 1]
    if sel in fx.get("rm_fail", []):
        print(json.dumps({"id": "x", "ok": False, "error": {"code": "worktree_archive_hook_failed", "message": "archive hook failed"}}))
        sys.exit(1)
    print(json.dumps({"id": "x", "ok": True, "result": {}}))
    sys.exit(0)
sys.stderr.write("fake orca: unexpected %%r\\n" %% (args,))
sys.exit(2)
"""

FAKE_GH = """#!%(py)s
import json, os, sys
d = os.environ["FAKE_DIR"]
args = sys.argv[1:]
with open(os.path.join(d, "gh.log"), "a") as f:
    f.write(json.dumps({"args": args, "cwd": os.getcwd()}) + "\\n")
fx = json.load(open(os.path.join(d, "fixture.json")))
if fx.get("gh_fail"):
    sys.stderr.write("gh: not logged in\\n")
    sys.exit(1)
if args[:2] != ["pr", "list"]:
    sys.exit(2)
head = args[args.index("--head") + 1]
state = args[args.index("--state") + 1]
print(json.dumps(fx["gh"].get(state, {}).get(head, [])))
"""

GIT_ENV = dict(sandbox.GIT_ENV, GIT_AUTHOR_NAME="t", GIT_AUTHOR_EMAIL="t@example.test",
               GIT_COMMITTER_NAME="t", GIT_COMMITTER_EMAIL="t@example.test")


def git(cwd, *args):
    r = subprocess.run(["git", "-C", cwd] + list(args), env=dict(os.environ, **GIT_ENV), capture_output=True, text=True)
    if r.returncode:
        raise RuntimeError("git %s: %s" % (" ".join(args), r.stderr))
    return r.stdout


def write_exe(path, text):
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(text)
    os.chmod(path, 0o755)


def dead_pid():
    p = subprocess.Popen([sys.executable, "-c", "pass"])
    p.wait()
    return p.pid


def build(rm_fail=(), bare=False):
    """A fresh toy world. Returns a dict: top, fake (dir of the fakes), wt (name -> path), env."""
    top = sandbox.mkdtemp("prune-wt-")
    repo = os.path.join(top, "repo")
    os.makedirs(repo)
    git(repo, "init", "-q", "-b", "main")
    git(repo, "commit", "-q", "--allow-empty", "-m", "root")
    fake = os.path.join(top, "fake")
    os.makedirs(fake)
    write_exe(os.path.join(fake, "orca"), FAKE_ORCA % {"py": sys.executable})
    write_exe(os.path.join(fake, "gh"), FAKE_GH % {"py": sys.executable})
    base = os.path.join(repo, ".claude", "worktrees")
    wt = {"main": repo}
    branches = {"main": "main"}
    for name in ("merged", "stale", "rmfail", "dirty", "nomerge", "openpr", "mismatch", "live", "plain"):
        wt[name] = os.path.join(base, name)
        branches[name] = "feat/" + name
        git(repo, "worktree", "add", "-q", "-b", "feat/" + name, wt[name])
    for name in ("detached", "nokey"):
        wt[name] = os.path.join(base, name)
        git(repo, "worktree", "add", "-q", "--detach", wt[name])
    wt["outside"] = os.path.join(top, "outside")
    branches["outside"] = "feat/outside"
    git(repo, "worktree", "add", "-q", "-b", "feat/outside", wt["outside"])
    with open(os.path.join(wt["dirty"], "untracked.txt"), "w") as fh:
        fh.write("work\n")
    git(repo, "worktree", "lock", "--reason", "claude agent a (pid %d start 1)" % dead_pid(), wt["stale"])
    git(repo, "worktree", "lock", "--reason", "claude agent b (pid %d start 1)" % os.getpid(), wt["live"])
    git(repo, "worktree", "lock", wt["plain"])

    rows = []
    for name, path in wt.items():
        row = {"path": path, "isMainWorktree": name == "main", "head": "0" * 40}
        if name == "detached":
            row["branch"] = ""
        elif name != "nokey":
            row["branch"] = "refs/heads/" + branches[name]
        rows.append(row)
    merged = {"feat/" + n: [{"number": 11 + i, "headRefName": "feat/" + n}]
              for i, n in enumerate(("merged", "stale", "rmfail", "dirty", "openpr", "live", "plain", "outside"))}
    merged["main"] = [{"number": 50, "headRefName": "main"}]
    merged["feat/mismatch"] = [{"number": 60, "headRefName": "feat/mismatch-2"}]
    merged[""] = [{"number": 99, "headRefName": "unrelated"}]  # what gh answered for an empty --head, live
    fixture = {"orca_list": rows if bare else {"worktrees": rows}, "rm_fail": ["path:" + wt[n] for n in rm_fail],
               "gh": {"merged": merged, "open": {"feat/openpr": [{"number": 70, "headRefName": "feat/openpr"}]}}}
    with open(os.path.join(fake, "fixture.json"), "w") as fh:
        json.dump(fixture, fh)
    return {"top": top, "fake": fake, "wt": wt, "fixture": fixture}


def set_fixture(w, **kw):
    w["fixture"].update(kw)
    with open(os.path.join(w["fake"], "fixture.json"), "w") as fh:
        json.dump(w["fixture"], fh)


def run(w, *args, path=None):
    env = dict(os.environ, **GIT_ENV)
    env["HOME"] = w["top"]
    env["FAKE_DIR"] = w["fake"]
    env["PATH"] = path if path is not None else w["fake"] + os.pathsep + os.environ.get("PATH", "")
    r = subprocess.run([sys.executable, SCRIPT] + list(args), env=env, capture_output=True, text=True, cwd=w["top"], timeout=120)
    return r.returncode, r.stdout, r.stderr


def log(w, name):
    p = os.path.join(w["fake"], name)
    if not os.path.exists(p):
        return []
    with open(p) as fh:
        return [json.loads(line) for line in fh if line.strip()]


def lock_reason(w, name):
    out = git(w["wt"]["main"], "worktree", "list", "--porcelain")
    for block in out.split("\n\n"):
        if ("worktree " + w["wt"][name]) in block.splitlines():
            return [ln for ln in block.splitlines() if ln.startswith("locked")]
    return None


REMOVED = ("merged", "stale", "rmfail")
KEPT_WHY = {"main": "main worktree", "outside": "not under", "dirty": "uncommitted", "detached": "no branch", "nokey": "no branch",
            "nomerge": "no merged", "openpr": "open PR", "mismatch": "no merged", "live": "locked", "plain": "locked"}


def lines_for(out):
    return out.splitlines()


def expect_lines(label, w, out, applied):
    ls = lines_for(out)
    for name, path in w["wt"].items():
        mine = [ln for ln in ls if ln.startswith(("remove " + path + " ", "keep " + path + ":"))]
        if name in REMOVED:
            suffix = ""
            if applied:
                suffix = ": failed: archive hook failed" if name == "rmfail" else ": removed"
            branch = "feat/" + name
            num = {"merged": 11, "stale": 12, "rmfail": 13}[name]
            want("%s: line for %s" % (label, name), mine, ["remove %s (%s, PR #%d merged)%s" % (path, branch, num, suffix)])
        else:
            check("%s: line for %s is a keep naming %r" % (label, name, KEPT_WHY[name]),
                  len(mine) == 1 and mine[0].startswith("keep ") and KEPT_WHY[name] in mine[0], "got %r" % mine)


# -- dry run (default): everything decided, nothing touched ------------------------------------------------------
w = build(rm_fail=["rmfail"])
rc, out, err = run(w)
want("dry-run: exit code", rc, 0)
want("dry-run: the summary line", out.splitlines()[-1] if out.splitlines() else None, "looked at 13 worktree(s): 3 to remove, 10 kept")
expect_lines("dry-run", w, out, applied=False)
want("dry-run: orca calls", [a for a in log(w, "orca.log") if a[:2] != ["worktree", "list"]], [])
check("dry-run: orca rm never called", not any(a[:2] == ["worktree", "rm"] for a in log(w, "orca.log")))
want("dry-run: the stale lock is still there", bool(lock_reason(w, "stale")), True)
for name in w["wt"]:
    check("dry-run: %s still on disk" % name, os.path.isdir(w["wt"][name]))
gh = log(w, "gh.log")
check("gh is never asked about an empty --head (the false positive)", not any(c["args"][c["args"].index("--head") + 1] == "" for c in gh),
      "calls: %r" % [c["args"] for c in gh if c["args"][c["args"].index("--head") + 1] == ""])
check("gh is never asked about a worktree that is kept before its PR matters (main, outside, dirty, locked)",
      not any(c["args"][c["args"].index("--head") + 1] in ("main", "feat/outside") for c in gh))
bad_cwd = [c for c in gh if c["cwd"] not in w["wt"].values()]
check("gh runs in the worktree it asks about", not bad_cwd, "cwds: %r" % [c["cwd"] for c in bad_cwd])
check("gh asked for merged with the json fields", any(c["args"][:2] == ["pr", "list"] and "merged" in c["args"] and "number,headRefName" in c["args"] for c in gh))

# -- --apply: removes exactly the two that can go and reports the third that orca refused --------------------------
w = build(rm_fail=["rmfail"])
rc, out, err = run(w, "--apply")
want("apply (one rm fails): exit code", rc, 1)
want("apply: the summary line", out.splitlines()[-1] if out.splitlines() else None, "looked at 13 worktree(s): 2 removed, 1 failed, 10 kept")
expect_lines("apply", w, out, applied=True)
rms = [a for a in log(w, "orca.log") if a[:2] == ["worktree", "rm"]]
want("apply: orca rm calls", sorted(rms), sorted([["worktree", "rm", "--worktree", "path:" + w["wt"][n], "--delete-branch", "--json"] for n in REMOVED]))
want("apply: the stale pid's lock was taken off before the rm", lock_reason(w, "stale"), [])
want("apply: the live pid's lock is untouched", len(lock_reason(w, "live") or []), 1)
want("apply: the lock without a reason is untouched", len(lock_reason(w, "plain") or []), 1)

w = build()
rc, out, err = run(w, "--apply")
want("apply (all removals succeed): exit code", rc, 0)
want("apply (all succeed): the summary line", out.splitlines()[-1] if out.splitlines() else None, "looked at 13 worktree(s): 3 removed, 0 failed, 10 kept")

# -- the list as a bare array, the other shape orca has answered --------------------------------------------------
w = build(bare=True)
rc, out, err = run(w)
want("bare list: exit code", rc, 0)
want("bare list: the summary line", out.splitlines()[-1] if out.splitlines() else None, "looked at 13 worktree(s): 3 to remove, 10 kept")

# -- gh failing is a keep, never a removal -----------------------------------------------------------------------
w = build()
set_fixture(w, gh_fail=True)
rc, out, err = run(w, "--apply")
want("gh failing: no rm", [a for a in log(w, "orca.log") if a[:2] == ["worktree", "rm"]], [])
check("gh failing: the merged candidates are kept with the reason", "keep %s: " % w["wt"]["merged"] in out, out)

# -- looking at nothing ------------------------------------------------------------------------------------------
w = build()
set_fixture(w, orca_list={"worktrees": [None, 3]})
rc, out, err = run(w)
want("non-empty list, nothing examined: exit code", rc, 1)
w = build()
set_fixture(w, orca_list={"worktrees": []})
rc, out, err = run(w)
want("empty list: exit code", rc, 0)
check("empty list: says it looked at 0", "looked at 0 worktree(s)" in out, out)

# -- a tool that is missing or broken: NOT RUN, NOT ARMED, 77 -----------------------------------------------------
for label, setup in (
    ("orca missing", lambda w: os.remove(os.path.join(w["fake"], "orca"))),
    ("gh missing", lambda w: os.remove(os.path.join(w["fake"], "gh"))),
    ("orca list fails", lambda w: set_fixture(w, list_fail=True)),
    ("orca list is not json", lambda w: set_fixture(w, list_garbage=True)),
):
    w = build()
    setup(w)
    rc, out, err = run(w, "--apply", path=w["fake"])
    want("%s: exit code" % label, rc, 77)
    check("%s: stdout holds 'NOT RUN, NOT ARMED'" % label, "NOT RUN, NOT ARMED" in out, "stdout=%r stderr=%r" % (out, err))
    check("%s: nothing removed" % label, not any(a[:2] == ["worktree", "rm"] for a in log(w, "orca.log")))

if failures:
    for f in failures:
        print("FAIL " + f)
    sys.exit(1)
print("OK: dry-run, apply, bare list, gh failing, zero looked at and 4 NOT RUN cases")
