#!/usr/bin/env python3
"""`fwx docs branch`: setting a team clone up to keep `.fwx/` on origin's `fwx-docs` branch, and the agent guide's two procedures for a live
team that moves its documents. Toy worlds only: a bare remote in a temp folder, clones of it, each clone running the real `bin/fwx`.

Seen red first, before `fwx docs branch` existed (the first FAIL lines):
  FAIL: A: docs branch: exit code: got 2, want 0   (`fwx docs: unknown verb: branch`)
Controls, each seen against a deliberately wrong version of the command:
  - origin's documents written with no per-file check: FAIL: B's other project.md refused: exit code: got 0, want 1 (B's copy overwritten)
  - a rerun that unregisters with `git worktree remove --force .fwx`: FAIL: stop after repair: own.md byte-identical after the rerun: file missing
  - a rerun that does not start with `git worktree prune`: FAIL: stop between add and repair: rerun: exit code: got 128, want 0
    (`fatal: 'fwx-docs' is already used by worktree at '.fwx-new'`)
  - `worktree add -B` with no check of the local branch: FAIL: local fwx-docs commit refused: exit code: got 0, want 1
  - an off rebuild with no `git worktree unlock`: FAIL: off rebuild: git worktree list still lists .fwx (a locked worktree survives
    `git worktree prune`, git 2.56.1)
  - no held-open probe: FAIL: held-open file refused, nothing changed: `error: unable to unlink old '.fwx/...'` and .git/info/exclude
    holds /.fwx/
  - a probe of files only: FAIL: working directory inside .fwx/ refused: exit code: got 0, want 1
"""
import json
import os
import re
import shutil
import subprocess
import sys

HERE = os.path.dirname(os.path.realpath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(os.path.dirname(HERE), "lib"))
import helpers  # noqa: E402
from fwx import sysutil  # noqa: E402

s = helpers.Suite()
A, B = "a@example.test", "b@example.test"
WINDOWS = os.name == "nt"
README = os.path.join(helpers.ROOT, "docs", "agent-guide.md")  # the procedures live in the agent guide
# git's own `maintenance run --auto --detach` would outlive a command and keep its pipes open (helpers.git switches it off for the test's
# calls; the commands under test run git themselves)
NO_SESSION = dict({k: "" for k in helpers.SESSION_VARS}, GIT_CONFIG_COUNT="2", GIT_CONFIG_KEY_0="maintenance.auto", GIT_CONFIG_VALUE_0="false",
                  GIT_CONFIG_KEY_1="gc.auto", GIT_CONFIG_VALUE_1="0")


def rev(repo, ref="HEAD"):
    try:
        return helpers.git(repo, "rev-parse", ref).strip()
    except RuntimeError:
        return "missing " + ref


def has_ref(repo, ref):
    return subprocess.run(["git", "-C", repo, "rev-parse", "-q", "--verify", ref], capture_output=True, env=helpers.clean_env()).returncode == 0


def git_bytes(repo, *args, input=None):
    r = subprocess.run(["git", "-C", repo] + list(args), capture_output=True, input=input, env=helpers.clean_env())
    if r.returncode:
        raise RuntimeError("git %s failed: %s" % (" ".join(args), r.stderr.decode("utf-8", "replace").strip()))
    return r.stdout


def tree_files(repo, ref):
    """{path: bytes} of every file of `ref`'s tree."""
    try:
        names = git_bytes(repo, "ls-tree", "-r", "--name-only", "-z", ref).decode("utf-8").split("\0")
    except RuntimeError:  # no such ref
        return {}
    return {n: git_bytes(repo, "cat-file", "blob", "%s:%s" % (ref, n)) for n in names if n}


def folder_files(root):
    """{relative path with /: bytes} of every file under `root` (an absent folder holds none)."""
    out = {}
    for d, _, names in os.walk(root):
        for n in names:
            p = os.path.join(d, n)
            with open(p, "rb") as f:
                out[os.path.relpath(p, root).replace(os.sep, "/")] = f.read()
    return out


def read(path):
    try:
        with open(path, "rb") as f:
            return f.read().decode("utf-8")
    except FileNotFoundError:
        return ""


def who(repo, email, name):
    helpers.git(repo, "config", "user.email", email)
    helpers.git(repo, "config", "user.name", name)


def seed_world(project, files=None, docs=None, shared=None):
    """A bare origin on master holding README, a tracked .gitignore and .claude/fwx.json with `project`; `files` beside them
    (default branch); `docs` ({path: text}) as an orphan branch `fwx-docs` made with plain git."""
    base = {"README": "toy\n", ".gitignore": "*.log\n"}
    if project is not None:
        base[".claude/fwx.json"] = json.dumps({"schema": 1, "project": project}) + "\n"
    base.update(files or {})
    seed = helpers.toy_repo(base)
    bare = helpers.mkdtemp("fwx-bare-")
    helpers.git(bare, "init", "-q", "--bare", "-b", "master")
    helpers.git(seed, "push", "-q", bare, "master")
    if docs is not None:
        helpers.git(seed, "checkout", "-q", "--orphan", "fwx-docs")
        helpers.git(seed, "rm", "-rqf", ".")
        for rel, text in docs.items():
            helpers.write(seed, rel, text)
        helpers.git(seed, "add", "-A")
        helpers.git(seed, "commit", "-q", "--allow-empty", "-m", "fwx documents")
        helpers.git(seed, "push", "-q", bare, "fwx-docs")
    return bare


def clone(bare, email=A, name="Ann Ay"):
    d = os.path.join(helpers.mkdtemp("fwx-clone-"), "c")
    helpers.git(os.path.dirname(d), "clone", "-q", bare, d)
    who(d, email, name)
    return d


def fwx(repo, *args, env=None):
    return helpers.fwx(repo, *args, env=dict(NO_SESSION, **(env or {})))


def docs_branch(repo):
    return fwx(repo, "docs", "branch")


def exclude(repo):
    return read(os.path.join(repo, ".git", "info", "exclude"))


def worktrees(repo):
    """{normalised path: (branch, lock reason or None)} of the worktrees `git worktree list --porcelain` names."""
    out = {}
    for block in helpers.git(repo, "worktree", "list", "--porcelain").split("\n\n"):
        rec = {}
        for line in block.splitlines():
            k, _, v = line.partition(" ")
            rec[k] = v
        if "worktree" in rec:
            out[os.path.normcase(os.path.realpath(rec["worktree"]))] = (rec.get("branch"), rec["locked"] if "locked" in rec else None)
    return out


def fwx_worktree(repo):
    return worktrees(repo).get(os.path.normcase(os.path.realpath(os.path.join(repo, ".fwx"))))


def snap(repo, bare):
    """Everything a refused command must leave as it was: the clone's HEAD, branches, `.fwx/` (every file, `.git` included), exclude
    file and worktree registrations, and origin's refs."""
    return {"head": rev(repo), "heads": helpers.git(repo, "for-each-ref", "refs/heads"), "fwx": folder_files(os.path.join(repo, ".fwx")),
            "exclude": exclude(repo), "worktrees": helpers.git(repo, "worktree", "list", "--porcelain"),
            "origin": helpers.git(bare, "for-each-ref") if bare else ""}


def lines(r):
    return [l for l in r.stderr.strip().splitlines() if l]


def refused(label, repo, bare, *names, run=docs_branch):
    """The command exits 1 with one line naming each of `names`, and changes nothing."""
    before = snap(repo, bare)
    r = run(repo)
    s.eq("%s: exit code" % label, r.returncode, 1)
    s.ok("%s: one line on stderr, no traceback" % label, len(lines(r)) == 1 and "Traceback" not in r.stderr, repr(r.stderr[-400:]))
    for n in names:
        s.ok("%s: the line names %s" % (label, n), n in r.stderr, r.stderr)
    after = snap(repo, bare)
    s.ok("%s: nothing changed" % label, before == after, "; ".join(k for k in before if before[k] != after[k]))
    return r


def set_up_ok(label, repo, bare):
    """The clone's `.fwx/` is a worktree of fwx-docs locked `fwx documents`, hidden by one `/.fwx/` line, and the main checkout is clean."""
    s.eq("%s: .fwx/ is a locked worktree of fwx-docs" % label, fwx_worktree(repo), ("refs/heads/fwx-docs", "fwx documents"))
    s.eq("%s: /.fwx/ once in .git/info/exclude" % label, exclude(repo).splitlines().count("/.fwx/"), 1)
    s.eq("%s: git status --porcelain prints nothing" % label, helpers.git(repo, "status", "--porcelain"), "")
    s.eq("%s: git add -A --dry-run prints nothing" % label, helpers.git(repo, "add", "-A", "--dry-run"), "")


# ---- A first, with two documents of its own --------------------------------------------------------------------------------------
bare = seed_world({"team": True, "docs_branch": True})
ca = clone(bare)
OWN = {"project.md": "A's project é\n", "milestones/v1/phases/01-own/context.md": "A's context\r\nline\n"}
for rel, text in OWN.items():
    p = os.path.join(ca, ".fwx", *rel.split("/"))
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p, "wb") as f:
        f.write(text.encode("utf-8"))
gitignore, master0 = read(os.path.join(ca, ".gitignore")), rev(bare, "master")
r = docs_branch(ca)
s.eq("A: docs branch: exit code", r.returncode, 0)
s.ok("A: docs branch: no traceback", "Traceback" not in r.stderr, r.stderr[-400:])
if has_ref(bare, "refs/heads/fwx-docs"):
    s.eq("A: origin's fwx-docs is one commit", helpers.git(bare, "rev-list", "--count", "fwx-docs").strip(), "1")
    empty = subprocess.run(["git", "mktree"], input=b"", capture_output=True, env=helpers.clean_env()).stdout.decode().strip()
    s.eq("A: origin's fwx-docs is an empty tree", rev(bare, "fwx-docs^{tree}"), empty)
else:
    s.ok("A: origin gained fwx-docs", False, "no refs/heads/fwx-docs on origin")
s.eq("A: origin's default branch did not move", rev(bare, "master"), master0)
set_up_ok("A", ca, bare)
s.eq("A: both documents byte-identical", {k: v for k, v in folder_files(os.path.join(ca, ".fwx")).items() if not k.startswith(".git")},
     {k: v.encode("utf-8") for k, v in OWN.items()})
s.eq("A: both documents untracked in .fwx/", sorted(helpers.git(os.path.join(ca, ".fwx"), "ls-files", "--others").split()) if fwx_worktree(ca) else None, sorted(OWN))
s.eq("A: nothing tracked in .fwx/ yet", helpers.git(os.path.join(ca, ".fwx"), "ls-files") if fwx_worktree(ca) else None, "")
s.eq("A: the tracked .gitignore is unchanged", read(os.path.join(ca, ".gitignore")), gitignore)
r = fwx(ca, "docs", "commit", "-m", "A's documents")
s.eq("A: docs commit: exit code", r.returncode, 0)
s.eq("A: docs commit published both documents to fwx-docs", sorted(tree_files(bare, "fwx-docs")) if has_ref(bare, "refs/heads/fwx-docs") else None, sorted(OWN))
s.eq("A: origin's default branch did not move after the documents", rev(bare, "master"), master0)

# ---- a second run changes nothing ---------------------------------------------------------------------------------------------
before = snap(ca, bare)
r = docs_branch(ca)
s.eq("A: second run: exit code", r.returncode, 0)
s.ok("A: second run says the clone is set up", "set up" in r.stdout, r.stdout)
s.ok("A: second run changed nothing", before == snap(ca, bare))

# ---- B: a project.md other than A's refused, then moved out ------------------------------------------------------------------
cb = clone(bare, B, "Bea Bee")
helpers.write(cb, ".fwx/project.md", "B's project\n")
helpers.write(cb, ".fwx/milestones/v1/phases/02-bees/context.md", "B's phase\n")
r = refused("B's other project.md refused", cb, bare, "project.md", "merge")
moved = os.path.join(helpers.mkdtemp("fwx-moved-"), "project.md")
os.replace(os.path.join(cb, ".fwx", "project.md"), moved)
r = docs_branch(cb)
s.eq("B: project.md moved out: exit code", r.returncode, 0)
set_up_ok("B", cb, bare)
mine = folder_files(os.path.join(cb, ".fwx"))
s.eq("B: A's documents byte-identical to origin's", {k: v for k, v in mine.items() if k in OWN}, tree_files(bare, "fwx-docs"))
s.eq("B: its own phase kept", mine.get("milestones/v1/phases/02-bees/context.md"), b"B's phase\n")
s.ok("B: the line says what is left to publish", "docs commit" in r.stdout and "02-bees" in r.stdout, r.stdout)
r = fwx(cb, "docs", "commit", "-m", "B's phase")
s.eq("B: docs commit: exit code", r.returncode, 0)
s.ok("B: docs commit published B's phase", "milestones/v1/phases/02-bees/context.md" in tree_files(bare, "fwx-docs"))

# ---- two clones, neither set up, whose first push races ----------------------------------------------------------------------
bare2 = seed_world({"team": True, "docs_branch": True})
cx, cy = clone(bare2, A, "Ann Ay"), clone(bare2, B, "Bea Bee")


def fwd(path):
    return path.replace("\\", "/")


def hook(repo, body, name="pre-push"):
    """A hook of the clone that runs `body` the first time only."""
    gitdir = os.path.join(repo, ".git")
    fired = fwd(os.path.join(gitdir, "fired"))
    helpers.write(gitdir, "hooks/" + name, "#!/bin/sh\nunset GIT_DIR GIT_WORK_TREE GIT_INDEX_FILE GIT_PREFIX\n[ -e '%s' ] && exit 0\n: > '%s'\n%s\n"
                  % (fired, fired, body), mode=0o755)
    return fired


fired = hook(cx, "cd '%s' && '%s' '%s' docs branch >/dev/null" % (fwd(cy), fwd(sys.executable), fwd(os.path.join(helpers.ROOT, "bin", "fwx"))))
r = docs_branch(cx)
s.ok("race: the hook ran Y's command during X's push", os.path.exists(fired))
s.eq("race loser: exit code", r.returncode, 1)
s.ok("race loser: one line asking to run it again", len(lines(r)) == 1 and "again" in r.stderr and "Traceback" not in r.stderr, r.stderr)
s.ok("race loser: nothing made", fwx_worktree(cx) is None and "/.fwx/" not in exclude(cx) and not os.path.exists(os.path.join(cx, ".fwx")))
set_up_ok("race winner Y", cy, bare2)
r = docs_branch(cx)
s.eq("race loser: run again: exit code", r.returncode, 0)
set_up_ok("race loser X", cx, bare2)
s.eq("race loser sets up from the winner's branch", (rev(cx, "fwx-docs"), rev(bare2, "fwx-docs")), (rev(cy, "fwx-docs"),) * 2)

# ---- each refusal changes nothing ----------------------------------------------------------------------------------------------
c = clone(seed_world({"team": True}))
refused("setting off", c, None, "project.docs_branch")

bare3 = seed_world({"team": True, "docs_branch": True})
c = clone(bare3)
helpers.git(c, "remote", "remove", "origin")
refused("no origin", c, None, "origin")

bare3 = seed_world({"team": True, "docs_branch": True}, files={".fwx/project.md": "on the default branch\n"})
refused(".fwx/ on origin's default branch", clone(bare3), bare3, "Moving the documents")

bare3 = seed_world({"team": True, "docs_branch": True}, files={".fwx/project.md": "on the default branch\n"}, docs={"project.md": "on fwx-docs\n"})
refused(".fwx/ on both branches", clone(bare3), bare3, "Moving the documents")

bare3 = seed_world({"team": True, "docs_branch": True})
c = clone(bare3)
helpers.write(c, ".fwx/project.md", "tracked locally\n")
helpers.git(c, "add", "-f", ".fwx/project.md")
helpers.git(c, "commit", "-q", "-m", "tracks .fwx")
refused("the main checkout tracks .fwx/", c, bare3, "git pull")

bare3 = seed_world({"team": True, "docs_branch": True}, docs={"project.md": "published\n"})
c = clone(bare3)
helpers.git(c, "fetch", "-q", "origin", "fwx-docs")
extra = helpers.git(c, "commit-tree", "origin/fwx-docs^{tree}", "-p", "origin/fwx-docs", "-m", "local only").strip()
helpers.git(c, "branch", "fwx-docs", extra)
refused("local fwx-docs commit refused", c, bare3, "fwx-docs")

bare3 = seed_world({"team": True, "docs_branch": True})
c = clone(bare3)
helpers.write(c, ".fwx-new", "in the way\n")
refused("a file at .fwx-new", c, bare3, ".fwx-new")

# ---- a run stopped before its last step, finished by the next ------------------------------------------------------------------
PUB = {"project.md": "published\n", "milestones/v1/phases/05-pub/context.md": "published phase\n"}


def half_world(label):
    bare_h = seed_world({"team": True, "docs_branch": True}, docs=PUB)
    c = clone(bare_h)
    helpers.write(c, ".fwx/own.md", "not published ü\n")
    helpers.git(c, "fetch", "-q", "origin", "fwx-docs")
    with open(os.path.join(c, ".git", "info", "exclude"), "a") as f:
        f.write("/.fwx/\n")
    return bare_h, c


def finished(label, bare_h, c, before):
    r = docs_branch(c)
    s.eq("%s: rerun: exit code" % label, r.returncode, 0)
    s.ok("%s: rerun: no traceback" % label, "Traceback" not in r.stderr, r.stderr[-400:])
    set_up_ok(label, c, bare_h)
    now = {k: v for k, v in folder_files(os.path.join(c, ".fwx")).items() if k != ".git"}
    for k, v in before.items():
        s.eq("%s: %s byte-identical after the rerun" % (label, k), now.get(k, "file missing"), v)
    s.eq("%s: origin's documents in place" % label, {k: v for k, v in now.items() if k in PUB}, {k: v.encode() for k, v in PUB.items()})
    r = fwx(c, "docs", "commit", "-m", "the unpublished one")
    s.eq("%s: docs commit: exit code" % label, r.returncode, 0)
    s.eq("%s: docs commit published own.md" % label, tree_files(bare_h, "fwx-docs").get("own.md"), "not published ü\n".encode("utf-8"))


# stopped after `git worktree repair`, files written, lock not yet taken
bare_h, c = half_world("stop after repair")
helpers.git(c, "worktree", "add", "-q", "--no-checkout", "-B", "fwx-docs", ".fwx-new", "origin/fwx-docs")
os.replace(os.path.join(c, ".fwx-new", ".git"), os.path.join(c, ".fwx", ".git"))
os.rmdir(os.path.join(c, ".fwx-new"))
helpers.git(c, "worktree", "repair", ".fwx")
helpers.git(os.path.join(c, ".fwx"), "reset", "-q", "--hard")
s.eq("stop after repair: the worktree is registered, not locked", fwx_worktree(c), ("refs/heads/fwx-docs", None))
before = {k: v for k, v in folder_files(os.path.join(c, ".fwx")).items() if k != ".git"}
finished("stop after repair", bare_h, c, before)

# stopped between `git worktree add` and `git worktree repair`: the `.git` file moved in, `.fwx-new` removed, the registration still
# naming `.fwx-new`
bare_h, c = half_world("stop between add and repair")
helpers.git(c, "worktree", "add", "-q", "--no-checkout", "-B", "fwx-docs", ".fwx-new", "origin/fwx-docs")
os.replace(os.path.join(c, ".fwx-new", ".git"), os.path.join(c, ".fwx", ".git"))
os.rmdir(os.path.join(c, ".fwx-new"))
before = {k: v for k, v in folder_files(os.path.join(c, ".fwx")).items() if k != ".git"}
finished("stop between add and repair", bare_h, c, before)

# ---- the agent guide's two procedures, run as written -------------------------------------------------------------------------------
STUBS = helpers.mkdtemp("fwx-stubs-")
helpers.stub(STUBS, "fwx", "import subprocess, sys\nsys.exit(subprocess.call([%r, %r] + sys.argv[1:]))\n"
             % (sys.executable, os.path.join(helpers.ROOT, "bin", "fwx")))
# forge's sync, as far as this setting goes: .claude/fwx.json's project.docs_branch follows the shared file
helpers.stub(STUBS, "forge", """import json, sys
assert sys.argv[1:] == ["sync", "--apply"], sys.argv
shared = json.load(open(".claude/forge-project.json"))
d = json.load(open(".claude/fwx.json"))
if shared.get("docs_branch"):
    d["project"]["docs_branch"] = True
else:
    d["project"].pop("docs_branch", None)
open(".claude/fwx.json", "w").write(json.dumps(d))
""")


def readme_blocks(*path):
    """The fenced `sh` blocks, in order, of the agent guide's subsection `path` (headings, outermost first, under "Moving the documents")."""
    text = read(README).replace("\r\n", "\n")
    sec = re.search(r"^### Moving the documents\n(.*?)(?=^### |^## |\Z)", text, re.S | re.M)
    if not sec:
        s.ok("the agent guide has a section 'Moving the documents'", False)
        return []
    body = sec.group(1)
    for depth, name in enumerate(path, start=4):
        m = re.search(r"^%s %s\n(.*?)(?=^#{1,%d} |\Z)" % ("#" * depth, re.escape(name), depth), body, re.S | re.M)
        if not m:
            s.ok("agent guide: Moving the documents has '%s'" % name, False)
            return []
        body = m.group(1)
    return re.findall(r"^```sh\n(.*?)^```", body, re.S | re.M)


def procedure(repo, block, default="master"):
    """One block of the guide run in `repo` as written (`<default>` the default branch's name), with fwx and forge on PATH."""
    script = "set -e\n" + block.replace("<default>", default)
    r = subprocess.run([sysutil.posix_shell(), "-c", script], cwd=repo, capture_output=True, text=True, encoding="utf-8", errors="replace",
                       env=helpers.clean_env(PATH=STUBS + os.pathsep + os.environ.get("PATH", ""), **NO_SESSION))
    return r


def run_block(label, repo, block):
    r = procedure(repo, block)
    s.eq("%s: exit code" % label, r.returncode, 0)
    if r.returncode:
        print(r.stdout[-600:], r.stderr[-600:])
    return r


def team_clone(bare_t, email, name, on):
    """A clone with the generated .claude/fwx.json forge would write (untracked) and the shared file's setting."""
    c = clone(bare_t, email, name)
    helpers.write(c, ".claude/fwx.json", json.dumps({"schema": 1, "project": dict({"team": True}, **({"docs_branch": True} if on else {}))}))
    return c


def edit_shared(repo, on):
    helpers.write(repo, ".claude/forge-project.json", json.dumps(dict({"team": True}, **({"docs_branch": True} if on else {}))) + "\n")
    helpers.git(repo, "add", ".claude/forge-project.json")  # the guide says to stage it


def team_seed(on, docs_on_default=None, docs_on_origin=None):
    files = {".gitignore": ".claude/fwx.json\n", ".claude/forge-project.json": json.dumps(dict({"team": True}, **({"docs_branch": True} if on else {}))) + "\n"}
    files.update({".fwx/" + k: v for k, v in (docs_on_default or {}).items()})
    return seed_world(None, files=files, docs=docs_on_origin)


PHASES = {"project.md": "the team's project\n", "milestones/v1/phases/42-auth/plan.md": "plan\n", "milestones/v1/phases/42-auth/audit.tsv": "a\tb\n"}
PUBLISH = readme_blocks("Turning it on", "Everyone, first")
ON_MOVER = readme_blocks("Turning it on", "The person who moves")
ON_OTHERS = readme_blocks("Turning it on", "Everyone else")

bare_on = team_seed(False, docs_on_default=PHASES)
am, bm = team_clone(bare_on, A, "Ann Ay", False), team_clone(bare_on, B, "Bea Bee", False)
former = rev(bare_on, "master:.fwx")
s.eq("on: the guide has one publish block, three for the mover and two for the others", (len(PUBLISH), len(ON_MOVER), len(ON_OTHERS)), (1, 3, 2))
if (len(PUBLISH), len(ON_MOVER), len(ON_OTHERS)) == (1, 3, 2):
    for who_, c in (("A", am), ("B", bm)):
        r = run_block("on: %s publishes" % who_, c, PUBLISH[0])
        s.ok("on: %s publishes until it says nothing to commit" % who_, "nothing to commit" in r.stdout, r.stdout)
    run_block("on: mover pulls and takes .fwx out of the index", am, ON_MOVER[0])
    edit_shared(am, True)  # the guide's prose step: the setting goes in the shared file, in the same commit
    run_block("on: mover commits and pushes", am, ON_MOVER[1])
    s.eq("on: origin's fwx-docs tree is the former .fwx tree", rev(bare_on, "fwx-docs^{tree}"), former)
    s.eq("on: origin's default branch has no .fwx/", helpers.git(bare_on, "ls-tree", "--name-only", "master", "--", ".fwx"), "")
    run_block("on: mover syncs and sets up", am, ON_MOVER[2])
    set_up_ok("on: mover", am, bare_on)
    run_block("on: B pulls", bm, ON_OTHERS[0])
    run_block("on: B rebuilds", bm, ON_OTHERS[1])
    set_up_ok("on: B", bm, bare_on)
    s.eq("on: B's documents byte-identical to origin's", folder_files(os.path.join(bm, ".fwx")).keys() - {".git"}, set(PHASES))
    s.eq("on: B's documents byte-identical", {k: v for k, v in folder_files(os.path.join(bm, ".fwx")).items() if k != ".git"}, tree_files(bare_on, "fwx-docs"))

# off: a team set up on fwx-docs
OFF_MOVER = readme_blocks("Turning it off", "The person who moves")
OFF_OTHERS = readme_blocks("Turning it off", "Everyone else")
bare_off = team_seed(True)
ao, bo = team_clone(bare_off, A, "Ann Ay", True), team_clone(bare_off, B, "Bea Bee", True)
r = docs_branch(ao)
s.eq("off world: A set up", r.returncode, 0)
for rel, text in PHASES.items():
    helpers.write(ao, ".fwx/" + rel, text)
s.eq("off world: A publishes the phases", fwx(ao, "docs", "commit", "-m", "phases").returncode, 0)
s.eq("off world: B set up", docs_branch(bo).returncode, 0)
s.eq("off: the guide has two blocks for the mover and one for the others", (len(OFF_MOVER), len(OFF_OTHERS)), (2, 1))
if (len(OFF_MOVER), len(OFF_OTHERS)) == (2, 1):
    for who_, c in (("A", ao), ("B", bo)):
        r = run_block("off: %s publishes" % who_, c, PUBLISH[0] if PUBLISH else "fwx docs commit -m x")
    held = tree_files(bare_off, "fwx-docs")
    run_block("off: mover unlocks and takes .fwx/ out of its worktree", ao, OFF_MOVER[0])
    edit_shared(ao, False)  # the guide's prose step: the setting is cleared in the shared file
    run_block("off: mover commits and pushes", ao, OFF_MOVER[1])
    s.eq("off: origin's default branch holds every document of the former fwx-docs",
         {k[5:]: v for k, v in tree_files(bare_off, "master").items() if k.startswith(".fwx/")}, held)
    s.ok("off: origin has no fwx-docs", not has_ref(bare_off, "refs/heads/fwx-docs"))
    run_block("off: B rebuilds", bo, OFF_OTHERS[0])
    s.ok("off rebuild: git worktree list lists no .fwx", fwx_worktree(bo) is None, helpers.git(bo, "worktree", "list"))
    s.ok("off rebuild: no /.fwx/ line", "/.fwx/" not in exclude(bo).splitlines())
    s.ok("off rebuild: .fwx/ is a plain folder", not os.path.exists(os.path.join(bo, ".fwx", ".git")))
    s.eq("off rebuild: .fwx/ byte-identical to origin's default branch's", folder_files(os.path.join(bo, ".fwx")),
         {k[5:]: v for k, v in tree_files(bare_off, "master").items() if k.startswith(".fwx/")})
    s.eq("off rebuild: B's setting is off", json.loads(read(os.path.join(bo, ".claude", "fwx.json")))["project"].get("docs_branch"), None)

# ---- a document the main checkout's rules keep ignored is not published -------------------------------------------------------
# Seen red on a head that ran `git add` inside .fwx/, where those rules no longer apply: FAIL: ignored: origin's fwx-docs holds only the unignored documents: got ['project.md', 'subprojects/s/notes.md', 'subprojects/s/private/secret.md'], want ['project.md', 'subprojects/s/notes.md']
bare_i = seed_world(None, files={".claude/forge-project.json": json.dumps({"team": True, "docs_branch": True}) + "\n",
                                 ".gitignore": ".claude/fwx.json\n*.md\n!/.fwx/**/*.md\n/.fwx/subprojects/*/private/\n"})
ci = team_clone(bare_i, A, "Ann Ay", True)
s.eq("ignored: set up", docs_branch(ci).returncode, 0)
for rel, text in (("project.md", "project\n"), ("subprojects/s/notes.md", "notes\n"), ("subprojects/s/private/secret.md", "secret\n")):
    helpers.write(ci, ".fwx/" + rel, text)
r = fwx(ci, "docs", "commit", "-m", "docs")
s.eq("ignored: docs commit exit code", r.returncode, 0)
s.eq("ignored: origin's fwx-docs holds only the unignored documents", sorted(k for k in tree_files(bare_i, "fwx-docs") if k.endswith(".md")),
     ["project.md", "subprojects/s/notes.md"])

# Run from a subfolder, the anchored rule `/.fwx/subprojects/*/private/` matched nothing (check-ignore ran with the process folder), so a
# private document was published. The rule stands alone here: with `*.md` and its anchored `!` line beside it, `*.md` hides the file by itself.
# Seen red: FAIL: subfolder: origin's fwx-docs holds only the unignored documents: got ['project.md', 'subprojects/s/private/secret.md'], want ['project.md']
# Control: the same rule from the main folder leaves the private file out (the case above, and `main folder` below).
for where in ("main folder", "subfolder"):
    bare_c = seed_world(None, files={".claude/forge-project.json": json.dumps({"team": True, "docs_branch": True}) + "\n",
                                     ".gitignore": ".claude/fwx.json\n/.fwx/subprojects/*/private/\n"})
    cc = team_clone(bare_c, A, "Ann Ay", True)
    s.eq("%s: set up" % where, docs_branch(cc).returncode, 0)
    for rel, text in (("project.md", "project\n"), ("subprojects/s/private/secret.md", "secret\n")):
        helpers.write(cc, ".fwx/" + rel, text)
    helpers.write(cc, "sub/keep", "x\n")
    r = fwx(os.path.join(cc, "sub") if where == "subfolder" else cc, "docs", "commit", "-m", "docs")
    s.eq("%s: docs commit exit code" % where, r.returncode, 0)
    s.eq("%s: origin's fwx-docs holds only the unignored documents" % where, sorted(k for k in tree_files(bare_c, "fwx-docs") if k.endswith(".md")),
         ["project.md"])

# ---- one rule for which documents are published: tracked ones always, untracked ones unless the rules ignore them ---------------
# Seen red before the helper: FAIL: tracked: a published document that became ignored: publish exit code: got 1, want 0; FAIL: solo: an ignored untracked document does not fail the commit: exit code: got 1, want 0; FAIL: excludesFile: published documents: got [project.md, subprojects/s/mine.md], want [project.md]; the no-rule control passes
def md_in(bare, ref="fwx-docs"):
    return {k: v for k, v in tree_files(bare, ref).items() if k.endswith(".md")}


RULES = ".claude/fwx.json\n*.md\n!/.fwx/**/*.md\n"
bare_t = seed_world(None, files={".claude/forge-project.json": json.dumps({"team": True, "docs_branch": True}) + "\n", ".gitignore": RULES})
ct = team_clone(bare_t, A, "Ann Ay", True)
s.eq("tracked: set up", docs_branch(ct).returncode, 0)
helpers.write(ct, ".fwx/project.md", "project\n")
helpers.write(ct, ".fwx/subprojects/s/private/x.md", "v1\n")
s.eq("tracked: first publish", fwx(ct, "docs", "commit", "-m", "one").returncode, 0)
helpers.write(ct, ".gitignore", RULES + "/.fwx/subprojects/*/private/\n")  # the rule arrives after x.md was published
helpers.write(ct, ".fwx/subprojects/s/private/x.md", "v2\n")
r = fwx(ct, "docs", "commit", "-m", "two")
s.eq("tracked: a published document that became ignored: publish exit code", r.returncode, 0)
s.eq("tracked: it is published still", md_in(bare_t).get("subprojects/s/private/x.md"), b"v2\n")
helpers.write(ct, ".fwx/project.md", "project 2\n")
s.eq("tracked: the next publish exit code", fwx(ct, "docs", "commit", "-m", "three").returncode, 0)
s.eq("tracked: the next publish reached origin", md_in(bare_t).get("project.md"), b"project 2\n")
s.eq("tracked: nothing left modified in .fwx/", helpers.git(os.path.join(ct, ".fwx"), "status", "--porcelain"), "")

# solo, default branch: an untracked ignored document beside a normal one
bare_s = seed_world({}, files={".gitignore": RULES + "/.fwx/subprojects/*/private/\n"})
cs = clone(bare_s)
helpers.write(cs, ".fwx/project.md", "project\n")
helpers.write(cs, ".fwx/subprojects/s/private/x.md", "x\n")
r = fwx(cs, "docs", "commit", "-m", "docs")
s.eq("solo: an ignored untracked document does not fail the commit: exit code", r.returncode, 0)
s.eq("solo: the normal document is committed, the ignored one is not",
     sorted(k for k in helpers.git(cs, "ls-files", ".fwx").split("\n") if k), [".fwx/project.md"])

# a rule in the main checkout's own core.excludesFile
for label, rule in (("excludesFile", True), ("excludesFile control (no rule)", False)):
    bare_e = seed_world(None, files={".claude/forge-project.json": json.dumps({"team": True, "docs_branch": True}) + "\n", ".gitignore": ".claude/fwx.json\n"})  # no un-ignore line: it outranks core.excludesFile
    ce = team_clone(bare_e, A, "Ann Ay", True)
    s.eq("%s: set up" % label, docs_branch(ce).returncode, 0)
    ex = os.path.join(helpers.mkdtemp("fwx-excl-"), "excludes")
    helpers.write(os.path.dirname(ex), "excludes", "/.fwx/**/mine.md\n" if rule else "# no rule\n")
    helpers.git(ce, "config", "core.excludesFile", ex)
    helpers.write(ce, ".fwx/project.md", "project\n")
    helpers.write(ce, ".fwx/subprojects/s/mine.md", "mine\n")
    s.eq("%s: exit code" % label, fwx(ce, "docs", "commit", "-m", "docs").returncode, 0)
    s.eq("%s: published documents" % label, sorted(md_in(bare_e)), ["project.md"] if rule else ["project.md", "subprojects/s/mine.md"])

# ---- Windows: a file held open, then a working directory inside .fwx/ ---------------------------------------------------------
if not WINDOWS:
    helpers.not_run_case("a stale .fwx/ file held open and a working directory inside .fwx/", "Windows only: a held handle blocks git's unlink there")
else:
    bare_w = seed_world({"team": True, "docs_branch": True}, docs={"project.md": "published\n"})
    cw = clone(bare_w, B, "Bea Bee")
    helpers.write(cw, ".fwx/stale/held.md", "stale\n")
    held = os.path.join(cw, ".fwx", "stale", "held.md")
    holder = subprocess.Popen([sys.executable, "-c", "import sys\nf = open(sys.argv[1], 'rb')\nprint('ready', flush=True)\nsys.stdin.read()", held],
                              stdin=subprocess.PIPE, stdout=subprocess.PIPE, env=helpers.clean_env())
    holders = [holder]
    try:
        s.eq("held-open file: the holder is ready", holder.stdout.readline().strip(), b"ready")
        refused("held-open file refused, nothing changed", cw, bare_w, "held.md")
        cwd_holder = subprocess.Popen([sys.executable, "-c", "import sys\nprint('ready', flush=True)\nsys.stdin.read()"], cwd=os.path.join(cw, ".fwx", "stale"),
                                      stdin=subprocess.PIPE, stdout=subprocess.PIPE, env=helpers.clean_env())
        holders.append(cwd_holder)
        holder.stdin.close()
        holder.wait()
        s.eq("working directory: the holder is ready", cwd_holder.stdout.readline().strip(), b"ready")
        refused("working directory inside .fwx/ refused", cw, bare_w, "stale")
    finally:
        for p in holders:
            if p.stdin and not p.stdin.closed:
                p.stdin.close()
            p.wait()
    r = docs_branch(cw)
    s.eq("held-open file and working directory ended: exit code", r.returncode, 0)
    set_up_ok("released", cw, bare_w)

s.done()
