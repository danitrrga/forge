#!/usr/bin/env python3
"""`fwx worktree phase --phase DIR`: the one maker of a phase's worktrees, end to end through bin/fwx in a toy workspace with nested
repositories and the fake orca (tests/fake_orca.py, which makes real git worktrees under $FAKE_ORCA_DIR/workspaces/).

It asks Orca for `--name [<subproject>-]<milestone>-<phase>` (`<repo>-` first for a nested repository), `--branch fwx/[<subproject>/]<milestone>-<phase>`,
`--base-branch <default>`, `--no-parent` and `--setup skip`, and prints one JSON line {path, branch, id} per distinct repository, however many parts
name it. A second call finds the worktree that holds the branch and makes none. Without `orca` on PATH it makes the git worktree `branch.md` made by
hand. With a failing Orca it exits 1 naming Orca's error and `git worktree list` is unchanged. `--branch B` takes an existing branch (a factory job's).

Seen red before the command existed:
  FAIL: worktree phase: exit code: got 2, want 0 (stderr 'fwx: unknown command: worktree')
Controls, each seen red on commands/worktree.py changed in one place (first FAIL lines):
  - the call asks Orca for the default branch's sha instead of its name:  FAIL: orca asked: --base-branch: got '<sha>', want 'main'
  - a second call makes another worktree:                                  FAIL: second call: no worktree create: got 2, want 1
  - git fallback after an Orca failure:                                    FAIL: orca failing: git worktree list is unchanged: got 3 rows, want 2
"""
import glob
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.realpath(__file__)))
import helpers  # noqa: E402

sys.path.insert(0, os.path.join(helpers.ROOT, "lib"))
from fwx import state  # noqa: E402
from fwx.execute import guard  # noqa: E402

for k in helpers.SESSION_VARS:
    os.environ.pop(k, None)
s = helpers.Suite()
FAKE = os.path.join(helpers.ROOT, "tests", "fake_orca.py")
REAL_PATH = os.environ["PATH"]
real_name = os.path.realpath


def nested_repo(ws, name, branch):
    d = os.path.join(ws, name)
    os.makedirs(d)
    helpers.git(d, "init", "-q", "-b", branch)
    helpers.write(d, "README", "nested %s\n" % name)
    helpers.git(d, "add", "-A")
    helpers.git(d, "commit", "-q", "-m", name)
    return real_name(d)


def js(text):
    return json.loads(text)


def lines(text):
    return [json.loads(x) for x in text.splitlines() if x.strip()]


def world(**behave):
    """A workspace holding repo `a` (default branch `main`), a phase `cross` of three parts (a, the workspace, a again), and a fake orca on a
    PATH of its own: (ws, a, phase dir, fake orca dir, env for fwx)."""
    ws = real_name(helpers.toy_repo({"README": "toy\n", ".gitignore": ".fwx/\na/\n"}))
    a = nested_repo(ws, "a", "main")
    helpers.write(ws, ".claude/fwx.json", json.dumps({"schema": 1, "project": {"name": "ws", "default_branch": "master",
                                                                                 "repos": {"a": {"path": "a", "default_branch": "main"}}}}))
    env = {"CLAUDE_CODE_SESSION_ID": "sess-1"}
    phase = helpers.fwx(ws, "phase", "new", "cross", env=env).stdout.strip()
    for n, repo in (("x", "a"), ("y", None), ("z", "a")):
        folder = state.new_subphase(phase, n)
        helpers.write(folder, "plan.md", "---\n%s\n---\n" % json.dumps({"repo": repo} if repo else {}))
    d = helpers.mkdtemp("fwx-wt-cli-orca-")
    helpers.stub(os.path.join(d, "bin"), "orca", "import runpy, sys\nsys.argv[0] = %r\nrunpy.run_path(%r, run_name='__main__')\n" % (FAKE, FAKE))
    helpers.write(d, "behave.json", json.dumps(behave))
    env.update(FAKE_ORCA_DIR=d, PATH=os.path.join(d, "bin") + os.pathsep + REAL_PATH, CLAUDE_CONFIG_DIR=helpers.mkdtemp("fwx-wt-cli-conf-"))  # a seat's lean copy reads it
    return ws, a, phase, d, env


def calls(d, *prefix):
    try:
        with open(os.path.join(d, "calls.jsonl"), encoding="utf-8") as f:
            rows = [json.loads(x)["argv"] for x in f if x.strip()]
    except OSError:
        rows = []
    return [r for r in rows if r[:len(prefix)] == list(prefix)]


def flag(argv, name):
    return argv[argv.index(name) + 1] if name in argv else None


def rows(repo):
    return helpers.git(repo, "worktree", "list", "--porcelain").count("worktree ")


# ---- with orca on PATH -----------------------------------------------------------------------------------------------
ws, a, phase, d, env = world()
r = helpers.fwx(ws, "worktree", "phase", "--phase", phase, env=env)
s.eq("worktree phase: exit code", r.returncode, 0)
got = lines(r.stdout)
s.eq("worktree phase: one line per distinct repository (a and the workspace, not three)", len(got), 2)
creates = calls(d, "worktree", "create")
s.eq("orca asked: two creations", len(creates), 2)
by_repo = {flag(c, "--repo"): c for c in creates}
ca, cw = by_repo.get("path:" + a, []), by_repo.get("path:" + ws, [])
s.eq("orca asked: the nested repository's name", flag(ca, "--name"), "a-v1-01-cross")
s.eq("orca asked: the workspace's name", flag(cw, "--name"), "v1-01-cross")
s.eq("orca asked: --branch", flag(ca, "--branch"), "fwx/v1-01-cross")
s.eq("orca asked: --base-branch (the repository's default branch, a name)", flag(ca, "--base-branch"), "main")
s.eq("orca asked: --base-branch of the workspace", flag(cw, "--base-branch"), "master")
for c in (ca, cw):
    s.ok("orca asked: --no-parent and --setup skip", "--no-parent" in c and flag(c, "--setup") == "skip", " ".join(c))
s.eq("the lines: the branch of each", [x["branch"] for x in got], ["fwx/v1-01-cross"] * 2)
s.ok("the lines carry Orca's id", all(x.get("id", "").startswith("wt_") and x.get("path") for x in got), repr(got))
paths = {x["path"] for x in got}
s.ok("the paths are Orca's, under its workspaces", all(os.sep + "workspaces" + os.sep in x for x in paths), repr(paths))
held = helpers.git(a, "worktree", "list", "--porcelain")
s.ok("the nested repository's worktree holds the branch", "branch refs/heads/fwx/v1-01-cross" in held, held)

before = (rows(a), rows(ws))
r2 = helpers.fwx(ws, "worktree", "phase", "--phase", phase, env=env)
s.eq("second call: exit code", r2.returncode, 0)
s.eq("second call: the same worktrees", sorted(x["path"] for x in lines(r2.stdout)), sorted(paths))
s.eq("second call: no worktree create", len(calls(d, "worktree", "create")), 2)
s.eq("second call: git worktree lists unchanged", (rows(a), rows(ws)), before)

# `fwx session --json`: part_repos[].worktree is the worktree that holds the phase branch
# Seen red: FAIL: part_repos worktree = <ws>/.claude/worktrees/a-v1-01-cross, want <orca>/workspaces/a/a-v1-01-cross
sess = js(helpers.fwx(ws, "session", "--json", env=env).stdout)
pr = sess.get("part_repos") or []
by_name = {os.path.basename(x["path"]): x["path"] for x in got}
s.eq("part_repos: the worktrees of the parts", [e["worktree"] for e in pr],
     [by_name.get("a-v1-01-cross"), by_name.get("v1-01-cross"), by_name.get("a-v1-01-cross")])

# ---- a subproject's phase: the name and the branch carry it --------------------------------------------------------------
ws2, a2, _, d2, env2 = world()
sub = helpers.fwx(ws2, "phase", "new", "feat", "--subproject", "web", env=env2).stdout.strip()
helpers.write(sub, "plan.md", "---\n%s\n---\n" % json.dumps({"repo": "a"}))
r = helpers.fwx(ws2, "worktree", "phase", "--phase", sub, env=env2)
s.eq("subproject phase: exit code", r.returncode, 0)
c = calls(d2, "worktree", "create")
s.eq("subproject phase: name", flag(c[0], "--name") if c else None, "a-web-v1-01-feat")
s.eq("subproject phase: branch", flag(c[0], "--branch") if c else None, "fwx/web/v1-01-feat")

# ---- with no orca on PATH: the git worktree branch.md made by hand ----------------------------------------------------------
ws, a, phase, d, env = world()
only_git = helpers.mkdtemp("fwx-wt-cli-git-")
env["PATH"] = helpers.git_tools(only_git)
r = helpers.fwx(ws, "worktree", "phase", "--phase", phase, env=env)
s.eq("no orca: exit code", r.returncode, 0)
got = lines(r.stdout)
want_a = os.path.join(ws, ".claude", "worktrees", "a-v1-01-cross")
s.eq("no orca: the paths under the workspace's .claude/worktrees", sorted(x["path"] for x in got),
     sorted([want_a, os.path.join(ws, ".claude", "worktrees", "v1-01-cross")]))
s.ok("no orca: no id", all(x.get("id") is None for x in got), repr(got))
s.ok("no orca: the branch is held there", "branch refs/heads/fwx/v1-01-cross" in helpers.git(a, "worktree", "list", "--porcelain"))
s.eq("no orca: from the default branch", os.path.isdir(want_a) and helpers.git(want_a, "rev-parse", "HEAD").strip(), helpers.git(a, "rev-parse", "main").strip())
r2 = helpers.fwx(ws, "worktree", "phase", "--phase", phase, env=env)
s.eq("no orca, second call: exit code and the same paths", (r2.returncode, sorted(x["path"] for x in lines(r2.stdout))), (0, sorted(x["path"] for x in got)))

# ---- a failing orca: exit 1 naming its error, nothing made ----------------------------------------------------------------
ws, a, phase, d, env = world(worktree_create_fail="boom from orca")
before = (rows(a), rows(ws))
r = helpers.fwx(ws, "worktree", "phase", "--phase", phase, env=env)
s.eq("orca failing: exit code", r.returncode, 1)
s.ok("orca failing: stderr names Orca's error", "boom from orca" in r.stderr)
s.eq("orca failing: nothing on stdout", r.stdout.strip(), "")
s.eq("orca failing: git worktree list is unchanged", (rows(a), rows(ws)), before)
s.ok("orca failing: no .claude/worktrees folder", not os.path.exists(os.path.join(ws, ".claude", "worktrees")))

# ---- an existing branch (a factory job's): --branch B, no -b, Orca on PATH or not ---------------------------------------------
# Red before the fix: with Orca on PATH, `--branch job/2` (only on origin) came back at the default branch's commit, the factory's commit lost.
for label, with_orca in (("orca", True), ("no orca", False)):
    ws, a, phase, d, env = world()
    if not with_orca:
        env["PATH"] = helpers.git_tools(helpers.mkdtemp("fwx-wt-cli-git-"))
    helpers.git(ws, "branch", "job/1")
    helpers.git(ws, "checkout", "-q", "-b", "job/2")
    helpers.write(ws, "factory.txt", "work\n")
    helpers.git(ws, "add", "factory.txt")
    helpers.git(ws, "commit", "-q", "-m", "factory")
    want = helpers.git(ws, "rev-parse", "job/2").strip()
    helpers.git(ws, "checkout", "-q", "master")
    helpers.git(ws, "remote", "add", "origin", "https://example.test/x.git")
    helpers.git(ws, "update-ref", "refs/remotes/origin/job/2", "job/2")  # as `git fetch origin` leaves it
    helpers.git(ws, "branch", "-q", "-D", "job/2")  # now only origin/job/2 holds it
    solo = helpers.fwx(ws, "phase", "new", "solo", env=env).stdout.strip()
    r = helpers.fwx(ws, "worktree", "phase", "--phase", solo, "--branch", "job/1", env=env)
    s.eq("existing local branch (%s): exit code" % label, r.returncode, 0)
    s.eq("existing local branch (%s): the worktree holds it" % label, [x["branch"] for x in lines(r.stdout)], ["job/1"])
    solo2 = helpers.fwx(ws, "phase", "new", "solo2", env=env).stdout.strip()
    r = helpers.fwx(ws, "worktree", "phase", "--phase", solo2, "--branch", "job/2", env=env)
    s.eq("branch only on origin (%s): exit code" % label, r.returncode, 0)
    got = lines(r.stdout)
    s.eq("branch only on origin (%s): the worktree is at origin's commit" % label, got and helpers.git(got[0]["path"], "rev-parse", "HEAD").strip(), want)
    if with_orca:
        # Red before the fix: FAIL: branch only on origin (orca): an Orca worktree, with an id: got [(False, False)], want [(True, True)]; FAIL: existing branch (orca): orca created both: got 0, want 2
        orca_made = [(os.path.realpath(x["path"]).startswith(os.path.realpath(os.path.join(d, "workspaces")) + os.sep), x["id"] is not None) for x in lines(r.stdout)]
        s.eq("branch only on origin (orca): an Orca worktree, with an id", orca_made, [(True, True)])
        s.eq("existing branch (orca): orca created both", len(calls(d, "worktree", "create")), 2)
        s.ok("existing branch (orca): --branch B asked, B not renamed", [flag(c, "--branch") for c in calls(d, "worktree", "create")] == ["job/1", "job/2"])

# ---- usage ---------------------------------------------------------------------------------------------------------------------
r = helpers.fwx(ws, "worktree", "phase", env=env)
s.eq("no --phase: exit code", r.returncode, 2)
r = helpers.fwx(ws, "worktree", "phase", "--phase", os.path.join(ws, "nowhere"), env=env)
s.eq("a folder that is no phase: exit code", r.returncode, 1)

# ---- fwx worktree seat / remove: a second model's critique seat (16.3 T2) -----------------------------------------------------
# Seen red before the subcommands existed:
#   FAIL: worktree seat: exit code: got 2, want 0 (stderr 'fwx worktree: argument subcommand: invalid choice' / usage)
# and, with `remove` that skipped the guard:  FAIL: planted core.hooksPath: remove exited 0 and the worktree is gone, want exit 3 and kept
# Controls: a remove with the guard's compare dropped fails "planted core.hooksPath"; with its stray check dropped fails "stray file".
def seat_of(ws, phase, step, env):
    """The seat's printed path, "" when the command printed none."""
    try:
        return js(helpers.fwx(ws, "worktree", "seat", "--phase", phase, "--step", step, env=env).stdout).get("path", "")
    except ValueError:
        return ""


ws, a, phase, d, env = world()
r = helpers.fwx(ws, "worktree", "seat", "--phase", phase, "--step", "premortem", env=env)
s.eq("worktree seat: exit code", r.returncode, 0)
seat = js(r.stdout) if r.returncode == 0 else {}
c = calls(d, "worktree", "create")
s.eq("seat before the phase worktree: top-level (--no-parent)", ("--no-parent" in c[0], flag(c[0], "--parent-worktree")) if c else None, (True, None))
s.eq("seat: named for the phase and step", flag(c[0], "--name") if c else None, "v1-01-cross-premortem")
s.eq("seat: made in the workspace's repository", flag(c[0], "--repo") if c else None, "path:" + ws)
s.ok("seat: prints path, branch and id", bool(seat.get("path")) and bool(seat.get("branch")) and str(seat.get("id", "")).startswith("wt_"), repr(seat))
sp = seat.get("path", "")
s.eq("seat: at the default branch's head", helpers.git(sp, "rev-parse", "HEAD").strip() if sp else None, helpers.git(ws, "rev-parse", "master").strip())
gitdir = helpers.git(sp, "rev-parse", "--absolute-git-dir").strip() if sp else ""
try:
    with open(os.path.join(gitdir, "fwx-worker.json"), encoding="utf-8") as f:
        marker = json.load(f)
except OSError:
    marker = {}
s.eq("seat: marker role", marker.get("role"), "pre-mortem")
s.ok("seat: the settings copy is there", os.path.isfile(os.path.join(sp, ".claude", "settings.local.json")) if sp else False)
kept = sorted(glob.glob(os.path.join(helpers.git(ws, "rev-parse", "--path-format=absolute", "--git-common-dir").strip(), "fwx", "seats", "*.json")))
try:
    with open(kept[0], encoding="utf-8") as f:
        saved = json.load(f)
except (IndexError, OSError):
    saved = {}
s.ok("seat: the guard's snapshot is saved under the fwx folder, not in the seat's git dir", isinstance((saved.get("snapshot") or {}).get("refs"), dict) and saved.get("head")
     and not os.path.exists(os.path.join(gitdir, "fwx-seat-guard.json")), repr(saved)[:200])

r = helpers.fwx(ws, "worktree", "remove", "--path", sp, env=env)
s.eq("clean seat: remove exit code", r.returncode, 0)
s.ok("clean seat: the worktree is gone", not os.path.exists(sp))
s.eq("clean seat: Orca asked to remove it once", len(calls(d, "worktree", "rm")), 1)

# a planted core.hooksPath between seat and remove
ws, a, phase, d, env = world()
sp = seat_of(ws, phase, "postmortem", env)
helpers.git(ws, "config", "core.hooksPath", os.path.join(ws, "evil"))
r = helpers.fwx(ws, "worktree", "remove", "--path", sp, env=env)
s.eq("planted core.hooksPath: exit code", r.returncode, 3)
s.ok("planted core.hooksPath: stderr names it", "core.hookspath" in r.stderr.lower(), r.stderr)
s.ok("planted core.hooksPath: the worktree is kept", os.path.isdir(sp))
s.eq("planted core.hooksPath: Orca was not asked to remove", len(calls(d, "worktree", "rm")), 0)

# a stray file in a read-only seat: kept, named, exit 1
ws, a, phase, d, env = world()
sp = seat_of(ws, phase, "premortem", env)
if sp:
    helpers.write(sp, "notes-left-behind.txt", "x\n")
r = helpers.fwx(ws, "worktree", "remove", "--path", sp, env=env)
s.eq("stray file: exit code", r.returncode, 1)
s.ok("stray file: stderr names it", "notes-left-behind.txt" in r.stderr, r.stderr)
s.ok("stray file: the worktree is kept", os.path.isdir(sp))

# a relative core.hooksPath (forge's own `githooks`, husky's `.husky/_`) set before the seat and never touched: a clean seat is removed
# Seen red before the fix: FAIL: relative hooksPath: remove exit code: got 3, want 0 (the hooks path changed to <seat>/githooks)
ws, a, phase, d, env = world()
helpers.write(ws, "githooks/pre-commit", "#!/bin/sh\n")
helpers.git(ws, "config", "core.hooksPath", "githooks")
sp = seat_of(ws, phase, "premortem", env)
r = helpers.fwx(ws, "worktree", "remove", "--path", sp, env=env)
s.eq("relative hooksPath: remove exit code", r.returncode, 0)
s.ok("relative hooksPath: the worktree is gone", sp != "" and not os.path.exists(sp), r.stderr)
# and a change after the seat is still caught (negative control)
ws, a, phase, d, env = world()
helpers.git(ws, "config", "core.hooksPath", "githooks")
sp = seat_of(ws, phase, "premortem", env)
helpers.git(ws, "config", "core.hooksPath", "elsewhere")
r = helpers.fwx(ws, "worktree", "remove", "--path", sp, env=env)
s.eq("relative hooksPath changed after the seat: exit code", r.returncode, 3)

# a phase branch held by a worktree Orca does not list (a legacy .claude/worktrees one): the seat is top-level, and the repository is registered first
# Seen red before the fix: FAIL: legacy holder: seat is top-level: got (False, 'path:<ws>/.claude/worktrees/v1-01-cross'), want (True, None)
ws, a, phase, d, env = world()
legacy = os.path.join(ws, ".claude", "worktrees", "v1-01-cross")
helpers.git(ws, "worktree", "add", "-q", "-b", "fwx/v1-01-cross", legacy)
r = helpers.fwx(ws, "worktree", "seat", "--phase", phase, "--step", "postmortem", env=env)
s.eq("legacy holder: seat exit code", r.returncode, 0)
c = calls(d, "worktree", "create")
s.eq("legacy holder: seat is top-level", ("--no-parent" in c[-1], flag(c[-1], "--parent-worktree")) if c else None, (True, None))
s.eq("legacy holder: the repository was registered with Orca", len(calls(d, "repo", "add")), 1)

# once the phase worktree holds the phase branch the seat is its child
ws, a, phase, d, env = world()
wts = {os.path.basename(x["path"]): x["path"] for x in lines(helpers.fwx(ws, "worktree", "phase", "--phase", phase, env=env).stdout)}
r = helpers.fwx(ws, "worktree", "seat", "--phase", phase, "--step", "premortem", env=env)
s.eq("child seat: exit code", r.returncode, 0)
c = calls(d, "worktree", "create")[-1]
s.eq("child seat: --parent-worktree is the phase worktree", flag(c, "--parent-worktree"), "path:" + wts.get("v1-01-cross", ""))

# no orca on PATH: a detached git worktree, removed by git
ws, a, phase, d, env = world()
env["PATH"] = helpers.git_tools(helpers.mkdtemp("fwx-wt-cli-git-"))
r = helpers.fwx(ws, "worktree", "seat", "--phase", phase, "--step", "premortem", env=env)
s.eq("no orca seat: exit code", r.returncode, 0)
sp = js(r.stdout)["path"] if r.returncode == 0 else ""
s.ok("no orca seat: under .claude/worktrees, no id", os.sep + os.path.join(".claude", "worktrees") + os.sep in sp and "\"id\": null" in r.stdout, sp)
r = helpers.fwx(ws, "worktree", "remove", "--path", sp, env=env)
s.eq("no orca seat: remove exit code", r.returncode, 0)
s.ok("no orca seat: removed", not os.path.exists(sp))

# the baseline is not in the seat's git dir (the shared .git/worktrees/<name>/, which the watched seat can rewrite): a file planted there is not read
# Seen red before the fix: FAIL: forged baseline in the seat's git dir: remove exit code: got 0, want 3 (the worktree was removed)
ws, a, phase, d, env = world()
sp = seat_of(ws, phase, "premortem", env)
helpers.git(ws, "config", "core.hooksPath", os.path.join(ws, "evil"))
gd = helpers.git(sp, "rev-parse", "--absolute-git-dir").strip()
forged = guard.snapshot(ws, "refs/heads/fwx/v1-01-cross", ["refs/heads/master"])  # the tampered state, passed off as the baseline
with open(os.path.join(gd, "fwx-seat-guard.json"), "w", encoding="utf-8", newline="\n") as f:
    json.dump({"head": helpers.git(sp, "rev-parse", "HEAD").strip(), "snapshot": forged}, f)
r = helpers.fwx(ws, "worktree", "remove", "--path", sp, env=env)
s.eq("forged baseline in the seat's git dir: remove exit code", r.returncode, 3)
s.ok("forged baseline in the seat's git dir: the worktree is kept", os.path.isdir(sp))

# a path that is no seat: a directory outside any repository, and a path that does not exist (with a baseline file in the current folder)
# Seen red before the fix: FAIL: remove of a directory outside any repository: stderr names it, no traceback: Traceback ... TypeError: expected str, bytes or os.PathLike object, not NoneType
#   and: FAIL: remove of a path that does not exist: stderr names it and says it is no seat: ... the seat <path> is read-only and left HEAD moved ...
ws, a, phase, d, env = world()
outside = real_name(helpers.mkdtemp("fwx-wt-cli-outside-"))
r = helpers.fwx(ws, "worktree", "remove", "--path", outside, env=env)
s.eq("remove of a directory outside any repository: exit code", r.returncode, 1)
s.ok("remove of a directory outside any repository: stderr names it, no traceback", outside in r.stderr and "Traceback" not in r.stderr, r.stderr)
helpers.write(ws, "fwx-seat-guard.json", json.dumps({"head": "0" * 40, "snapshot": guard.snapshot(ws, "refs/heads/fwx/v1-01-cross", ["refs/heads/master"])}))
missing = os.path.join(ws, "nowhere")
r = helpers.fwx(ws, "worktree", "remove", "--path", missing, env=env)
s.eq("remove of a path that does not exist: exit code", r.returncode, 1)
s.ok("remove of a path that does not exist: stderr names it and says it is no seat", missing in r.stderr and "not a seat" in r.stderr, r.stderr)
s.eq("remove of a path that does not exist: Orca was not asked to remove", len(calls(d, "worktree", "rm")), 0)

# usage
r = helpers.fwx(ws, "worktree", "seat", "--phase", phase, "--step", "bogus", env=env)
s.eq("seat with an unknown step: exit code", r.returncode, 2)
r = helpers.fwx(ws, "worktree", "remove", "--path", os.path.join(ws, "nowhere"), env=env)
s.eq("remove of a folder that is no seat: exit code", r.returncode, 1)

s.done()
