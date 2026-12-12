#!/usr/bin/env python3
"""The team flow of fwx end to end in a toy world: a bare remote in a temp folder (no network) and four clones, A and B who
open phases and push them, C who never commits, D with no `user.email`. Each clone runs the real `bin/fwx` as its own process,
and asks only about its own phases. Part 2 of the team phase is proved by this file (D19).

Seen red first, run on 0e924dc (a worktree at that commit with this file copied in; the gate and the documents-only guard were not
there yet), the first FAIL lines:
  FAIL: B: find A's phase by path: exit code: got 0, want 1
  FAIL: A: bound phase taken by B: exit code: got 0, want 1
  FAIL: A: discuss bound after B's take: bound.phase_dir: got '<root>/.fwx/milestones/v1/phases/42-auth', want None
  FAIL: A: @@x on the default branch: exit code: got 0, want 1
  FAIL: A: docs commit after a pull merge: exit code: got 1, want 0   (src/app.py is changed by commit <merge> on the local master outside .fwx/ ...)
  FAIL: A: docs commit after removing pushed 45: exit code: got 1, want 0   (on 0e924dc the 45 push itself also failed behind the earlier unpushed merge; the rebase onto origin/master stopped, nothing was pushed ... Please commit or stash them.)
The flow is one function run in two worlds (09.6): the default world keeps its documents on the default branch, as part 2 wrote it; the
docs world sets `docs_branch` in each clone's `.claude/fwx.json` from the start and runs `fwx docs branch` in A (which creates `fwx-docs`),
B, C and D, then runs the shared steps with origin read on `fwx-docs:milestones/v1/phases`. In place of the default world's guard and
pull-merge steps the docs world checks that A's code commit on its default branch is left alone by `docs commit`. A FAIL of the docs
world starts with `docs world: `. Seen red first, on part 2's head with this file copied in: the default world passed and the docs world
failed:
  FAIL: docs world: A: docs branch: exit code: got 2, want 0   (`fwx docs: unknown verb: branch`)
Negative control: the @@x steps above are the control of the guard, seen exiting 0 with origin moved on 0e924dc (FAIL: A: @@x on the
default branch: origin unchanged).
"""
import json
import os
import subprocess
import sys
import types

sys.path.insert(0, os.path.dirname(os.path.realpath(__file__)))
import helpers  # noqa: E402

suite = helpers.Suite()


class Labelled:
    """The suite with a prefix on each label: the same checks run in two worlds and a FAIL names its world."""
    prefix = ""

    def ok(self, label, cond, detail=""):
        suite.ok(self.prefix + label, cond, detail)

    def eq(self, label, got, want):
        suite.eq(self.prefix + label, got, want)


s = Labelled()
W = types.SimpleNamespace(docs=False, ref="master", sub=".fwx/milestones/v1/phases")  # where the world keeps the documents on origin
A, B, C = "a@example.test", "b@example.test", "c@example.test"
PHASES = ".fwx/milestones/v1/phases"


def env_of(session):
    e = {k: "" for k in helpers.SESSION_VARS}
    e["CLAUDE_CODE_SESSION_ID"] = session
    # git's own `maintenance run --auto --detach` would outlive a command and keep its pipes open
    e.update(GIT_CONFIG_COUNT="2", GIT_CONFIG_KEY_0="maintenance.auto", GIT_CONFIG_VALUE_0="false", GIT_CONFIG_KEY_1="gc.auto", GIT_CONFIG_VALUE_1="0")
    return e


def run(repo, session, *args):
    return helpers.fwx(repo, *args, env=env_of(session))


def spawn(repo, session, *args):
    """The command as a process that runs beside the others; wait() gives its CompletedProcess."""
    return subprocess.Popen([sys.executable, os.path.join(helpers.ROOT, "bin", "fwx")] + list(args), cwd=repo,
                            env=helpers.clean_env(**env_of(session)), stdout=subprocess.PIPE, stderr=subprocess.PIPE)


def wait(p):
    out, err = p.communicate()
    text = lambda b: b.decode("utf-8", "replace").replace("\r\n", "\n")
    return subprocess.CompletedProcess(p.args, p.returncode, text(out), text(err))


def exits(label, r, code, names=()):
    """The exit code, no traceback, and a refusal is one line that holds every text of `names`."""
    s.eq("%s: exit code" % label, r.returncode, code)
    s.ok("%s: no traceback" % label, "Traceback" not in r.stderr, r.stderr[-300:])
    if code:
        s.ok("%s: one line on stderr" % label, len(r.stderr.strip().splitlines()) == 1, repr(r.stderr[-300:]))
    for n in names:
        s.ok("%s: the line names %s" % (label, n), n in r.stderr, r.stderr)
    return r.returncode == code


def js(text):
    try:
        got = json.loads(text)
    except ValueError:
        return {}
    return got if isinstance(got, dict) else {}


def rev(repo, ref="HEAD"):
    return helpers.git(repo, "rev-parse", ref).strip()


def who(repo, email, name=None):
    if email is None:
        for k in ("user.email", "user.name"):
            subprocess.run(["git", "-C", repo, "config", "--unset", k], capture_output=True, env=helpers.clean_env())
        return
    helpers.git(repo, "config", "user.email", email)
    helpers.git(repo, "config", "user.name", name or "Person " + email[0].upper())


def clone(bare, email, name=None):
    d = os.path.join(helpers.mkdtemp("fwx-clone-"), "c")
    helpers.git(os.path.dirname(d), "clone", "-q", bare, d)
    who(d, email, name)
    return d


def tip(repo):
    """The head of the branch that holds the documents: the default branch, or fwx-docs in the docs world."""
    return rev(repo, W.ref)


def origin_names(bare, sub=None):
    try:
        return sorted(helpers.git(bare, "ls-tree", "--name-only", "%s:%s" % (W.ref, sub or W.sub)).split())
    except RuntimeError:  # nothing there on origin
        return []


def listed(repo, session):
    """(folder name, author's email) of each phase `phase list` shows; the list pulls first."""
    r = run(repo, session, "phase", "list", "--json")
    s.eq("phase list in %s: exit code" % os.path.basename(os.path.dirname(repo)), r.returncode, 0)
    return [(p["name"], (p["author"] or "").split(" ")[0]) for m in js(r.stdout).get("milestones", []) for p in m["phases"]]


def candidates(repo, session):
    return [os.path.basename(c) for c in js(run(repo, session, "session", "--json").stdout).get("candidates", [])]


def flow(docs):
    W.docs, W.ref, W.sub = docs, "fwx-docs" if docs else "master", "milestones/v1/phases" if docs else PHASES
    s.prefix = "docs world: " if docs else ""
    # ---- the world: origin with the team switch (and docs_branch in the docs world), A, B, C, D --------------------------------
    seed = helpers.toy_repo({"README": "toy\n", ".claude/fwx.json": json.dumps({"schema": 1, "project": dict({"team": True}, **({"docs_branch": True} if docs else {}))}) + "\n"})
    bare = helpers.mkdtemp("fwx-bare-")
    helpers.git(bare, "init", "-q", "--bare", "-b", "master")
    helpers.git(seed, "push", "-q", bare, "master")
    ca, cb, cc, cd = clone(bare, A, "Ann Ay"), clone(bare, B, "Bea Bee"), clone(bare, C, "Cy Cee"), clone(bare, None)
    if docs:  # A's run creates fwx-docs on origin; the others set up from it (D has no identity and creates nothing)
        for label, c in (("A", ca), ("B", cb), ("C", cc), ("D", cd)):
            exits("%s: docs branch" % label, run(c, "s-" + label.lower(), "docs", "branch"), 0)

    # ---- A and B open phases from their issues at the same moment, then push at the same moment ----------------------------------
    pa, pb = spawn(ca, "s-a", "phase", "new", "auth", "--issue", "VIT-42"), spawn(cb, "s-b", "phase", "new", "db", "--issue", "VIT-43")
    ra, rb = wait(pa), wait(pb)
    exits("A: phase new VIT-42", ra, 0)
    exits("B: phase new VIT-43", rb, 0)
    a42 = ra.stdout.strip()
    b43 = rb.stdout.strip()
    s.eq("A's phase takes the issue's number", os.path.basename(a42), "42-auth")
    s.eq("B's phase takes the issue's number", os.path.basename(b43), "43-db")

    pa = spawn(ca, "s-a", "docs", "commit", "-m", "A's phase")
    pb = spawn(cb, "s-b", "docs", "commit", "-m", "B's phase")
    ra, rb = wait(pa), wait(pb)
    exits("A: docs commit", ra, 0)
    exits("B: docs commit", rb, 0)
    s.eq("origin holds both phases", origin_names(bare), ["42-auth", "43-db"])
    s.ok("one of the two pushes landed on its retry, so origin's head is the head of whoever pushed last",
         tip(bare) in (tip(ca), tip(cb)), "origin %s, A %s, B %s" % (tip(bare), tip(ca), tip(cb)))
    s.ok("neither push was forced: both documents commits are in origin's history",
         all(helpers.git(bare, "merge-base", "--is-ancestor", c, W.ref) == "" for c in (tip(ca), tip(cb)) if c != tip(bare)))

    # the two phases never share a branch: the branch of a phase is `fwx/<milestone>-<folder>`
    branch_a, branch_b = "fwx/v1-" + os.path.basename(a42), "fwx/v1-" + os.path.basename(b43)
    s.ok("the phase branches differ and carry their issue numbers", branch_a != branch_b and branch_a.startswith("fwx/v1-42-")
         and branch_b.startswith("fwx/v1-43-"), "%s, %s" % (branch_a, branch_b))

    # ---- C never commits and sees both phases with their authors ------------------------------------------------------------
    s.eq("C lists 42 and 43 with their authors", listed(cc, "s-c"), [("42-auth", A), ("43-db", B)])
    s.eq("C is at origin's head", tip(cc), tip(bare))

    # ---- B is refused A's phase at every entry point ------------------------------------------------------------------------
    r = run(cb, "s-b", "phase", "new", "again", "--issue", "VIT-42")  # pulls first (one note line), then refuses
    s.eq("B: phase new --issue VIT-42: exit code", r.returncode, 1)
    s.ok("B: phase new --issue VIT-42: the last line says the number is taken", "VIT-42 is taken" in r.stderr.strip().splitlines()[-1], r.stderr)
    s.ok("B: phase new --issue VIT-42: no traceback", "Traceback" not in r.stderr, r.stderr[-300:])
    s.eq("B: no second 42", [n for n in os.listdir(os.path.join(cb, PHASES)) if n.startswith("42-")], ["42-auth"])
    a42_in_b = os.path.join(cb, PHASES, "42-auth")
    exits("B: find A's phase by number", run(cb, "s-b", "phase", "find", "v1", "--phase", "42"), 1, (A,))
    exits("B: find A's phase by path", run(cb, "s-b", "phase", "find", a42_in_b), 1, (A,))
    exits("B: attach A's phase by path", run(cb, "s-b", "session", "attach", a42_in_b), 1, (A,))
    # Seen failing before the fix: "B: subphase new in A's phase: exit code: got 0, want 1" (it printed .../42.1-sneak).
    exits("B: subphase new in A's phase", run(cb, "s-b", "subphase", "new", a42_in_b, "sneak"), 1, (A,))
    s.eq("B: no subphase made in 42", [n for n in os.listdir(a42_in_b) if n.startswith("42.")], [])
    bound = os.path.join(cb, ".git", "fwx", "sessions", "s-b.json")
    with open(bound) as f:
        s.eq("B: the refusals left its session on 43", json.load(f).get("phase_dir"), PHASES + "/43-db")
    s.eq("B: session --json offers only 43", candidates(cb, "s-b2"), ["43-db"])
    r = run(cb, "s-b2", "discuss", "--json")
    s.eq("B: discuss --json: exit code", r.returncode, 0)
    s.eq("B: discuss --json offers only 43", [os.path.basename(p["dir"]) for p in js(r.stdout).get("open_phases", [])], ["43-db"])

    # ---- A binds 42, then B takes it on purpose and the take reaches origin -------------------------------------------------
    exits("A: attach 42", run(ca, "s-a", "session", "attach", os.path.join(ca, PHASES, "42-auth")), 0)
    s.eq("A: discuss bound to 42", os.path.basename(js(run(ca, "s-a", "discuss", "--json").stdout).get("bound", {}).get("phase_dir") or ""), "42-auth")
    exits("B: attach --take 42", run(cb, "s-b", "session", "attach", "--take", a42_in_b), 0)
    authors = [l.split("\t")[3] for l in run(cb, "s-b", "audit", a42_in_b, "--kind", "author").stdout.splitlines()[1:]]
    s.ok("B's take: the last author row is B", bool(authors) and authors[-1].startswith(B + " "), str(authors))
    s.eq("B's take: A's row is kept before it", [a.split(" ")[0] for a in authors], [A, B])
    exits("B: docs commit of the take", run(cb, "s-b", "docs", "commit", "-m", "B takes 42"), 0)
    origin_authors = helpers.git(bare, "show", "%s:%s/42-auth/audit.tsv" % (W.ref, W.sub))
    s.ok("B's author row reached origin", B in origin_authors, origin_authors[-300:])

    run(ca, "s-a", "phase", "list")  # A pulls what B pushed
    exits("A: bound phase taken by B", run(ca, "s-a", "phase", "find"), 1, (B,))
    r = run(ca, "s-a", "discuss", "--json")
    s.eq("A: discuss after B's take: exit code", r.returncode, 0)
    s.eq("A: discuss bound after B's take: bound.phase_dir", js(r.stdout).get("bound", {}).get("phase_dir", "missing"), None)
    s.eq("A's candidates no longer hold 42", candidates(ca, "s-a"), [])

    # ---- D has no git identity: it lists, it makes and takes nothing --------------------------------------------------------
    s.eq("D lists both phases", [n for n, _ in listed(cd, "s-d")], ["42-auth", "43-db"])
    for label, args in (("phase new --issue VIT-44", ("phase", "new", "x", "--issue", "VIT-44")),
                        ("session attach --take", ("session", "attach", "--take", os.path.join(cd, PHASES, "43-db")))):
        r = run(cd, "s-d", *args)
        exits("D: " + label, r, 1, ("git config user.email",))
    s.eq("D: no phase 44 made", [n for n in os.listdir(os.path.join(cd, PHASES)) if n.startswith("44-")], [])

    if not docs:
        # ---- the documents-only guard: code on the default branch is never pushed -----------------------------------------------
        for label, path in (("src/x", "src/x"), ("@@x", "@@x")):
            origin_before = rev(bare, "master")
            helpers.write(ca, path, "x\n")
            helpers.git(ca, "add", "--", path)
            helpers.git(ca, "commit", "-q", "-m", "code " + path)
            helpers.write(ca, PHASES + "/42-auth/notes.md", "notes\n")
            exits("A: %s on the default branch" % label, run(ca, "s-a", "docs", "commit", "-m", "docs"), 1, (path,))
            s.eq("A: %s on the default branch: origin unchanged" % label, rev(bare, "master"), origin_before)
            helpers.git(ca, "reset", "-q", "--hard", "origin/master")

        # ---- a merged code pull request, then a plain `git pull` merge, then documents ---------------------------------------------
        helpers.git(cc, "pull", "-q", "--rebase", "origin", "master")
        helpers.write(cc, "src/app.py", "1\n")
        helpers.git(cc, "add", "--", "src/app.py")
        helpers.git(cc, "commit", "-q", "-m", "a merged pull request")
        helpers.git(cc, "push", "-q", "origin", "master")
        helpers.write(ca, PHASES + "/42-auth/merge-notes.md", "notes\n")
        helpers.git(ca, "add", "--", ".fwx")
        helpers.git(ca, "commit", "-q", "-m", "A's document")
        helpers.git(ca, "-c", "pull.rebase=false", "pull", "-q", "--no-edit", "origin", "master")
        s.eq("A: the pull made a merge commit", len(helpers.git(ca, "rev-list", "--parents", "-n", "1", "HEAD").split()), 3)
        origin_before = rev(bare, "master")
        exits("A: docs commit after a pull merge", run(ca, "s-a", "docs", "commit", "-m", "docs"), 0)
        changed = helpers.git(bare, "diff", "--name-only", origin_before + "..master").split()
        s.ok("A: origin gained paths, all under .fwx/", bool(changed) and all(p.startswith(".fwx/") for p in changed), str(changed))
        s.eq("A: origin keeps C's code", helpers.git(bare, "show", "master:src/app.py").strip(), "1")
    else:
        # ---- the docs world: a code commit on the default branch is left alone by docs commit ----------------------------------
        origin_master = rev(bare, "master")
        helpers.write(ca, "src/x", "x\n")
        helpers.git(ca, "add", "--", "src/x")
        helpers.git(ca, "commit", "-q", "-m", "code src/x")
        helpers.write(ca, PHASES + "/42-auth/notes.md", "notes\n")
        exits("A: docs commit beside a code commit on the default branch", run(ca, "s-a", "docs", "commit", "-m", "docs"), 0)
        s.eq("A: origin's default branch is unchanged", rev(bare, "master"), origin_master)
        s.eq("A: the code commit stays local", helpers.git(ca, "log", "-1", "--format=%s", "master").strip(), "code src/x")
        s.ok("A: the notes reached fwx-docs", "notes.md" in helpers.git(bare, "ls-tree", "--name-only", "fwx-docs:milestones/v1/phases/42-auth").split())
        helpers.git(ca, "reset", "-q", "--hard", "origin/master")

    # ---- a phase pushed and then cancelled leaves origin on the next docs commit -------------------------------------------------
    exits("A: phase new VIT-45", run(ca, "s-a", "phase", "new", "gone", "--issue", "VIT-45"), 0)
    exits("A: docs commit of 45", run(ca, "s-a", "docs", "commit", "-m", "A opens 45"), 0)
    s.ok("45 is on origin", any(n.startswith("45-") for n in origin_names(bare)), str(origin_names(bare)))
    gone = ([n for n in origin_names(bare) if n.startswith("45-")] or ["45-gone"])[0]
    exits("A: phase remove 45", run(ca, "s-a", "phase", "remove", os.path.join(ca, PHASES, gone)), 0)
    exits("A: docs commit after removing pushed 45", run(ca, "s-a", "docs", "commit", "-m", "A cancels 45"), 0)
    s.eq("45 is gone from origin's tree", [n for n in origin_names(bare) if n.startswith("45-")], [])
    s.eq("42 and 43 are still on origin", origin_names(bare), ["42-auth", "43-db"])

flow(False)
flow(True)
suite.done()
