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
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.realpath(__file__)))
import helpers  # noqa: E402

sys.path.insert(0, os.path.join(helpers.ROOT, "lib"))
from fwx import state  # noqa: E402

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
    env.update(FAKE_ORCA_DIR=d, PATH=os.path.join(d, "bin") + os.pathsep + REAL_PATH)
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

# ---- usage ---------------------------------------------------------------------------------------------------------------------
r = helpers.fwx(ws, "worktree", "phase", env=env)
s.eq("no --phase: exit code", r.returncode, 2)
r = helpers.fwx(ws, "worktree", "phase", "--phase", os.path.join(ws, "nowhere"), env=env)
s.eq("a folder that is no phase: exit code", r.returncode, 1)

s.done()
