#!/usr/bin/env python3
"""scripts/maintenance/prune_worktrees.py removes the git worktrees whose pull request is merged, so no agent has to.

The world is a toy git repo in a temp dir with worktrees under its .claude/worktrees/, a fake `orca` and a fake `gh`
first on PATH (each answers from a JSON fixture and logs the argv, and gh the cwd, it was given) and a fake /proc
(PRUNE_WORKTREES_PROC). Nothing of this machine's orca, gh, HOME, processes or repos is read. Every count a test expects is
a count of worktrees the fixture built, so a run that looked at nothing cannot match.

Worktrees of the toy repo, by name. Removed: merged (its PR head is a descendant of HEAD), stale (locked by a dead pid:
unlocked first), rmfail (merged, but orca's rm fails), ignok (only rebuildable ignored files; its orca row has no id),
deepgen (ignored files named like generated folders but below the top level: docs/build/, data/target/, sub/.evidence/),
submod (a .gitmodules file), monorepo (only apps/x/dist/ next to apps/x/package.json), fwxdisp (ignored .fwx-agent/, .evidence/, .claude/settings.local.json and .playwright-mcp/ only).
Kept: main, dirty (an untracked file, in a repo whose config hides untracked files), ignbad (ignored .env and other
files outside the allowlist), inuse (a process has its cwd inside), after (a commit after the merged PR's head),
unknownoid (the PR head is not in the repo), fork (a cross-repository PR), basebase (a PR into another base),
detached and nokey (no branch; the fake gh answers a merged PR for an empty --head, the live false positive), nomerge,
openpr (merged PR and an open one), mismatch (gh answers a merged PR of another head), live (locked by a live pid),
plain (locked, no reason), outside (not under .claude/worktrees), elsewhere (a .claude/worktrees folder that is not the
repo's own). A second kind of world adds latedirty, lateproc and latecommit (a new commit), which change between the check and the rm.

Seen failing first for build output next to a package manifest, 7 FAIL lines (the monorepo worktree was kept):
  FAIL dry-run: line for monorepo = ['keep <path>: ignored files outside the allowlist: apps/x/dist/a.js'], want ['remove <path> (feat/monorepo, PR #33 merged)']
Seen failing first for the last round (generic names only at the top level, HEAD re-checked, .gitmodules), 10 FAIL lines:
  FAIL dry-run: line for deepgen is a keep naming 'ignored files outside the allowlist: data/target/x, docs/build/notes.md,
    sub/.evidence/e.json' -- got ['remove <path> (feat/deepgen, PR #30 merged)']
  FAIL dry-run: line for submod is a keep naming 'has submodules' -- got ['remove <path> (feat/submod, PR #31 merged)']
  FAIL late change: latecommit is kept, naming 'HEAD moved' -- got []
Seen failing first for the framework's disposable files (allowlist extension), 7 FAIL lines:
  FAIL dry-run: line for fwxdisp = ['keep <path>: ignored files outside the allowlist: .claude/settings.local.json, .evidence/commit/shot.png,
    .fwx-agent/run/report.json (+1 more)'], want ['remove <path> (feat/fwxdisp, PR #29 merged)']
Seen failing first (fix round: against the script of the first commit, 494be73), FAIL lines of the new cases:
  (32 FAIL lines; the toy repo's config hides untracked files, and the 8 new worktrees were all "remove")
  FAIL dry-run: the summary line = 'looked at 21 worktree(s): 12 to remove, 9 kept', want '... 4 to remove, 17 kept'
  FAIL dry-run: line for dirty is a keep naming 'uncommitted' -- got ['remove <path> (feat/dirty, PR #14 merged)']
  FAIL dry-run: line for ignbad is a keep naming 'ignored' -- got ['remove <path> (feat/ignbad, PR #20 merged)']
  FAIL dry-run: line for inuse is a keep naming 'in use by pid 4242 (fakerunner)' -- got ['remove <path> (feat/inuse, PR #21 merged)']
  FAIL dry-run: line for after is a keep naming 'commits after the merged PR' -- got ['remove <path> (feat/after, PR #22 merged)']
  FAIL dry-run: line for unknownoid is a keep naming 'not known locally' / fork / basebase ('no merged') / elsewhere ('not under')
  FAIL gh asked for merged with all the json fields
  FAIL gh repo view (the default branch) calls, one repo = 0, want 1
  FAIL apply: the stale lock is put back with its reason after the failed rm = [], want ['locked claude agent a (pid N start 1)']
  FAIL apply: orca rm calls (id: from the row, path: when the row has none) = [... 'path:<merged>' ...]
  FAIL late change: latedirty is kept, naming 'uncommitted' -- got []   (and the same for lateproc, 'in use by pid 5151 (latecomer)')
Seen failing first for the first commit, against a stub that printed nothing and exited 0, 45 FAIL lines:
  FAIL dry-run: the summary line = None, want 'looked at 13 worktree(s): 3 to remove, 10 kept'
  FAIL non-empty list, nothing examined: exit code = 0, want 1
  FAIL orca missing: exit code = 0, want 77  /  FAIL orca missing: stdout holds 'NOT RUN, NOT ARMED' -- stdout='' stderr=''
Controls on the finished script are mutants of it (PRUNE_WORKTREES_SCRIPT points the suite at one), each put back
afterwards; they are listed in the commit messages."""
import json
import os
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.realpath(__file__)))
import sandbox  # noqa: E402
if sys.platform != "linux":
    sandbox.not_run("the worktree prune timer is Linux-only: a user systemd timer, and the suite fakes /proc")

ROOT = sandbox.FORGE
SCRIPT = os.environ.get("PRUNE_WORKTREES_SCRIPT") or os.path.join(ROOT, "scripts", "maintenance", "prune_worktrees.py")
REL = os.path.join("scripts", "maintenance", "prune_worktrees.py")
WRITE_ENV = ("MISE_CONFIG_DIR", "XDG_CONFIG_HOME", "MISE_PYTHON_DEFAULT_PACKAGES_FILE", "CODEX_HOME")  # forge.lib's WRITE_ENV


def toy_root(top):
    """A toy checkout at top/forge (forge/lib.py, the guard, and SCRIPT at its own path), never a worktree: --apply
    asks lib.may_write(), which refuses this checkout when the suite runs from a linked worktree."""
    root = sandbox.mini_root(os.path.join(top, "forge"))
    os.makedirs(os.path.dirname(os.path.join(root, REL)), exist_ok=True)
    with open(SCRIPT, encoding="utf-8") as src, open(os.path.join(root, REL), "w", encoding="utf-8") as dst:
        dst.write(src.read())
    return root


RUN_SCRIPT = os.path.join(toy_root(sandbox.mkdtemp("prune-wt-root-")), REL)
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
if args[:2] == ["repo", "view"]:
    print(fx.get("default_branch", "main"))
    sys.exit(0)
if args[:2] != ["pr", "list"]:
    sys.exit(2)
head = args[args.index("--head") + 1]
state = args[args.index("--state") + 1]
if state == "open":
    # what changes on the machine between the script's check and its rm
    if head in fx.get("late_dirty", {}):
        with open(os.path.join(fx["late_dirty"][head], "late.txt"), "w") as f:
            f.write("work\\n")
    if head in fx.get("late_commit", {}):
        import subprocess
        subprocess.run(["git", "-C", fx["late_commit"][head], "commit", "-q", "--allow-empty", "-m", "late"], check=True)
    if head in fx.get("late_proc", {}):
        spec = fx["late_proc"][head]
        os.makedirs(os.path.join(spec["proc"], str(spec["pid"])))
        os.symlink(spec["target"], os.path.join(spec["proc"], str(spec["pid"]), "cwd"))
        with open(os.path.join(spec["proc"], str(spec["pid"]), "comm"), "w") as f:
            f.write("latecomer\\n")
print(json.dumps(fx["gh"].get(state, {}).get(head, [])))
"""

GIT_ENV = dict(sandbox.GIT_ENV, GIT_AUTHOR_NAME="t", GIT_AUTHOR_EMAIL="t@example.test",
               GIT_COMMITTER_NAME="t", GIT_COMMITTER_EMAIL="t@example.test")
GITIGNORE = "node_modules/\n__pycache__/\n*.pyc\n*.tsbuildinfo\ndist/\n.scratch/\n.env\nlocal.db\nextra.log\nnotes.md\n.husky/_/\n.fwx-agent/\n.evidence/\n.claude/settings.local.json\n.playwright-mcp/\nbuild/\ntarget/\n"
PR_FIELDS = "number,headRefName,headRefOid,baseRefName,isCrossRepository"


def git(cwd, *args):
    r = subprocess.run(["git", "-C", cwd] + list(args), env=dict(os.environ, **GIT_ENV), capture_output=True, text=True)
    if r.returncode:
        raise RuntimeError("git %s: %s" % (" ".join(args), r.stderr))
    return r.stdout.strip()


def write_exe(path, text):
    put(path, text)
    os.chmod(path, 0o755)


def put(path, text):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(text)


def dead_pid():
    p = subprocess.Popen([sys.executable, "-c", "pass"])
    p.wait()
    return p.pid


def fake_process(proc, pid, cwd, comm):
    os.makedirs(os.path.join(proc, str(pid)), exist_ok=True)
    os.symlink(cwd, os.path.join(proc, str(pid), "cwd"))
    put(os.path.join(proc, str(pid), "comm"), comm + "\n")


NUMBERS = {"merged": 11, "stale": 12, "rmfail": 13, "dirty": 14, "openpr": 15, "live": 16, "plain": 17, "outside": 18,
           "ignok": 19, "ignbad": 20, "inuse": 21, "after": 22, "unknownoid": 23, "fork": 24, "basebase": 25, "elsewhere": 26,
           "latedirty": 27, "lateproc": 28, "fwxdisp": 29, "deepgen": 30, "submod": 31, "latecommit": 32, "monorepo": 33}
BRANCHED = ["merged", "stale", "rmfail", "dirty", "nomerge", "openpr", "mismatch", "live", "plain", "ignok", "ignbad", "inuse",
            "fwxdisp", "deepgen", "submod", "monorepo", "after", "unknownoid", "fork", "basebase"]
NO_ID = ("ignok",)


def selector(w, name):
    return ("path:" + w["wt"][name]) if name in NO_ID else ("id:" + w["ids"][name])


def build(rm_fail=(), bare=False, late=False):
    """A fresh toy world. Returns a dict: top, fake (dir of the fakes), wt (name -> path), ids, proc, fixture."""
    top = sandbox.mkdtemp("prune-wt-")
    repo = os.path.join(top, "repo")
    os.makedirs(repo)
    git(repo, "init", "-q", "-b", "main")
    put(os.path.join(repo, ".gitignore"), GITIGNORE)
    git(repo, "add", ".gitignore")
    git(repo, "commit", "-q", "-m", "root")
    git(repo, "config", "status.showUntrackedFiles", "no")  # a config that hides untracked files from a plain `git status`
    fake, proc = os.path.join(top, "fake"), os.path.join(top, "proc")
    os.makedirs(fake)
    os.makedirs(proc)
    write_exe(os.path.join(fake, "orca"), FAKE_ORCA % {"py": sys.executable})
    write_exe(os.path.join(fake, "gh"), FAKE_GH % {"py": sys.executable})
    base = os.path.join(repo, ".claude", "worktrees")
    wt = {"main": repo}
    branches = {"main": "main", "outside": "feat/outside", "elsewhere": "feat/elsewhere"}
    for name in BRANCHED + (["latedirty", "lateproc", "latecommit"] if late else []):
        wt[name] = os.path.join(base, name)
        branches[name] = "feat/" + name
        git(repo, "worktree", "add", "-q", "-b", "feat/" + name, wt[name])
    for name in ("detached", "nokey"):
        wt[name] = os.path.join(base, name)
        git(repo, "worktree", "add", "-q", "--detach", wt[name])
    wt["outside"] = os.path.join(top, "outside")
    git(repo, "worktree", "add", "-q", "-b", "feat/outside", wt["outside"])
    wt["elsewhere"] = os.path.join(top, "other", ".claude", "worktrees", "elsewhere")
    git(repo, "worktree", "add", "-q", "-b", "feat/elsewhere", wt["elsewhere"])
    put(os.path.join(wt["submod"], ".gitmodules"), "")
    git(wt["submod"], "add", ".gitmodules")
    git(wt["submod"], "commit", "-q", "-m", "gitmodules")
    put(os.path.join(wt["monorepo"], "apps", "x", "package.json"), "{}\n")
    git(wt["monorepo"], "add", "apps/x/package.json")
    git(wt["monorepo"], "commit", "-q", "-m", "a package")
    oid = {n: git(p, "rev-parse", "HEAD") for n, p in wt.items()}

    put(os.path.join(wt["dirty"], "untracked.txt"), "work\n")
    for f in (".env", "local.db", "extra.log", "notes.md", "node_modules/x/y.js"):
        put(os.path.join(wt["ignbad"], f), "x\n")
    for f in (".fwx-agent/run/report.json", ".evidence/commit/shot.png", ".claude/settings.local.json", ".playwright-mcp/console.log"):
        put(os.path.join(wt["fwxdisp"], f), "x\n")
    put(os.path.join(wt["monorepo"], "apps", "x", "dist", "a.js"), "x\n")  # build output next to a package manifest
    for f in ("docs/build/notes.md", "data/target/x", "sub/.evidence/e.json"):  # generic and framework names, but not at the top level
        put(os.path.join(wt["deepgen"], f), "x\n")
    for f in ("node_modules/a.js", "dist/b.js", "pkg/__pycache__/m.pyc", ".scratch/s.txt", "tsconfig.tsbuildinfo", ".husky/_/h"):
        put(os.path.join(wt["ignok"], f), "x\n")
    os.makedirs(os.path.join(wt["inuse"], "sub"))
    fake_process(proc, 4242, os.path.join(wt["inuse"], "sub"), "fakerunner")
    fake_process(proc, 4243, top, "elsewhere-proc")
    os.makedirs(os.path.join(proc, "4244"))  # a process whose cwd cannot be read
    os.makedirs(os.path.join(proc, "self"))
    put(os.path.join(wt["after"], "later.txt"), "x\n")
    git(wt["after"], "add", "later.txt")
    git(wt["after"], "commit", "-q", "-m", "after the merge")
    git(repo, "commit", "-q", "--allow-empty", "-m", "later on main")
    oid["merged"] = git(repo, "rev-parse", "HEAD")  # the PR's head is a descendant of the worktree's HEAD
    oid["unknownoid"] = "f" * 40
    stale_reason = "claude agent a (pid %d start 1)" % dead_pid()
    git(repo, "worktree", "lock", "--reason", stale_reason, wt["stale"])
    git(repo, "worktree", "lock", "--reason", "claude agent b (pid %d start 1)" % os.getpid(), wt["live"])
    git(repo, "worktree", "lock", wt["plain"])

    ids = {n: "toy::" + p for n, p in wt.items()}
    rows = []
    for name, path in wt.items():
        row = {"id": ids[name], "path": path, "isMainWorktree": name == "main", "head": "0" * 40}
        if name in NO_ID:
            del row["id"]
        if name == "detached":
            row["branch"] = ""
        elif name != "nokey":
            row["branch"] = "refs/heads/" + branches[name]
        rows.append(row)

    def pr(name, **kw):
        d = {"number": NUMBERS[name], "headRefName": "feat/" + name, "headRefOid": oid[name], "baseRefName": "main",
             "isCrossRepository": False}
        d.update(kw)
        return [d]
    merged = {"feat/" + n: pr(n) for n in ("merged", "stale", "rmfail", "dirty", "openpr", "live", "plain", "outside", "ignok",
                                          "ignbad", "inuse", "fwxdisp", "deepgen", "submod", "monorepo", "after", "unknownoid", "elsewhere") + (("latedirty", "lateproc", "latecommit") if late else ())}
    merged["feat/fork"] = pr("fork", isCrossRepository=True)
    merged["feat/basebase"] = pr("basebase", baseRefName="release")
    merged["main"] = [{"number": 50, "headRefName": "main", "headRefOid": oid["main"], "baseRefName": "main", "isCrossRepository": False}]
    merged["feat/mismatch"] = [{"number": 60, "headRefName": "feat/mismatch-2", "headRefOid": oid["mismatch"], "baseRefName": "main",
                                "isCrossRepository": False}]
    merged[""] = [{"number": 99, "headRefName": "unrelated", "headRefOid": "1" * 40, "baseRefName": "main", "isCrossRepository": False}]
    fixture = {"orca_list": rows if bare else {"worktrees": rows}, "default_branch": "main",
               "gh": {"merged": merged, "open": {"feat/openpr": [{"number": 70, "headRefName": "feat/openpr"}]}}}
    w = {"top": top, "fake": fake, "wt": wt, "ids": ids, "proc": proc, "fixture": fixture, "stale_reason": stale_reason}
    fixture["rm_fail"] = [selector(w, n) for n in rm_fail]
    if late:
        fixture["late_dirty"] = {"feat/latedirty": wt["latedirty"]}
        fixture["late_commit"] = {"feat/latecommit": wt["latecommit"]}
        fixture["late_proc"] = {"feat/lateproc": {"proc": proc, "pid": 5151, "target": wt["lateproc"]}}
    set_fixture(w)
    return w


def set_fixture(w, **kw):
    w["fixture"].update(kw)
    with open(os.path.join(w["fake"], "fixture.json"), "w") as fh:
        json.dump(w["fixture"], fh)


def run(w, *args, path=None, proc=None, marker=True, script=None, extra=None):
    env = dict(os.environ, **GIT_ENV)
    for var in WRITE_ENV:
        env.pop(var, None)  # a toy HOME writes only while these point inside its world
    env.update(extra or {})
    env["HOME"] = w["top"]
    env["FAKE_DIR"] = w["fake"]
    env["PRUNE_WORKTREES_PROC"] = proc or w["proc"]
    if marker:
        env["PRUNE_WORKTREES_TEST"] = "1"  # the override of /proc is honoured only together with this marker
    else:
        env.pop("PRUNE_WORKTREES_TEST", None)
    env["PATH"] = path if path is not None else w["fake"] + os.pathsep + os.environ.get("PATH", "")
    r = subprocess.run([sys.executable, script or RUN_SCRIPT] + list(args), env=env, capture_output=True, text=True, cwd=w["top"], timeout=120)
    return r.returncode, r.stdout, r.stderr


def log(w, name):
    p = os.path.join(w["fake"], name)
    if not os.path.exists(p):
        return []
    with open(p) as fh:
        return [json.loads(line) for line in fh if line.strip()]


def rm_calls(w):
    return [a for a in log(w, "orca.log") if a[:2] == ["worktree", "rm"]]


def lock_reason(w, name):
    out = git(w["wt"]["main"], "worktree", "list", "--porcelain")
    for block in out.split("\n\n"):
        if ("worktree " + w["wt"][name]) in block.splitlines():
            return [ln for ln in block.splitlines() if ln.startswith("locked")]
    return None


REMOVED = ("merged", "stale", "rmfail", "ignok", "fwxdisp", "monorepo")
KEPT_WHY = {"main": "main worktree", "outside": "not under", "elsewhere": "not under", "dirty": "uncommitted",
            "detached": "no branch", "nokey": "no branch", "nomerge": "no merged", "openpr": "open PR", "mismatch": "no merged",
            "live": "locked", "plain": "locked", "after": "commits after the merged PR", "unknownoid": "not known locally",
            "fork": "no merged", "basebase": "no merged", "inuse": "in use by pid 4242 (fakerunner)", "ignbad": "ignored", "deepgen": "ignored files outside the allowlist: data/target/x, docs/build/notes.md, sub/.evidence/e.json",
            "submod": "has submodules"}
ALL_BUT_LATE = len(KEPT_WHY) + len(REMOVED)


def summary(out):
    ls = out.splitlines()
    return ls[-1] if ls else None


def expect_lines(label, w, out, applied, failing=()):
    ls = out.splitlines()
    for name, path in w["wt"].items():
        mine = [ln for ln in ls if ln.startswith(("remove " + path + " ", "keep " + path + ":"))]
        if name in REMOVED:
            suffix = ""
            if applied:
                suffix = ": failed: archive hook failed" if name in failing else ": removed"
                if name == "stale" and name in failing:
                    suffix += " (lock restored)"
            want("%s: line for %s" % (label, name), mine,
                 ["remove %s (feat/%s, PR #%d merged)%s" % (path, name, NUMBERS[name], suffix)])
        else:
            check("%s: line for %s is a keep naming %r" % (label, name, KEPT_WHY[name]),
                  len(mine) == 1 and mine[0].startswith("keep ") and KEPT_WHY[name] in mine[0], "got %r" % mine)


# -- dry run (default): everything decided, nothing touched ------------------------------------------------------
w = build(rm_fail=["rmfail"])
T = len(w["wt"])
want("the world", T, ALL_BUT_LATE)
rc, out, err = run(w)
want("dry-run: exit code", rc, 0)
want("dry-run: the summary line", summary(out), "looked at %d worktree(s): %d to remove, %d kept" % (T, len(REMOVED), T - len(REMOVED)))
expect_lines("dry-run", w, out, applied=False)
check("dry-run: the ignored-files reason names the first three offenders only",
      any(".env" in ln and "extra.log" in ln and "local.db" in ln and "notes.md" not in ln
          for ln in out.splitlines() if ln.startswith("keep " + w["wt"]["ignbad"] + ":")),
      "line: %r" % [ln for ln in out.splitlines() if w["wt"]["ignbad"] in ln])
want("dry-run: orca calls", [a for a in log(w, "orca.log") if a[:2] != ["worktree", "list"]], [])
check("dry-run: orca rm never called", not rm_calls(w))
want("dry-run: the stale lock is still there", bool(lock_reason(w, "stale")), True)
for name in w["wt"]:
    check("dry-run: %s still on disk" % name, os.path.isdir(w["wt"][name]))
gh = log(w, "gh.log")
heads = [c["args"][c["args"].index("--head") + 1] for c in gh if c["args"][:2] == ["pr", "list"]]
check("gh is never asked about an empty --head (the false positive)", "" not in heads, "calls: %r" % heads)
check("gh is never asked about a worktree that is kept before its PR matters (main, outside, elsewhere)",
      not any(h in ("main", "feat/outside", "feat/elsewhere") for h in heads), "heads: %r" % heads)
bad_cwd = [c for c in gh if c["cwd"] not in w["wt"].values()]
check("gh runs in the worktree it asks about", not bad_cwd, "cwds: %r" % [c["cwd"] for c in bad_cwd])
check("gh asked for merged with all the json fields",
      any(c["args"][:2] == ["pr", "list"] and "merged" in c["args"] and PR_FIELDS in c["args"] for c in gh))
want("gh repo view (the default branch) calls, one repo", len([c for c in gh if c["args"][:2] == ["repo", "view"]]), 1)

# -- --apply: removes what can go, reports what orca refused, puts a stale lock back ------------------------------
w = build(rm_fail=["rmfail", "stale"])
rc, out, err = run(w, "--apply")
want("apply (two rm fail): exit code", rc, 1)
want("apply: the summary line", summary(out), "looked at %d worktree(s): %d removed, 2 failed, %d kept" % (T, len(REMOVED) - 2, T - len(REMOVED)))
expect_lines("apply", w, out, applied=True, failing=("rmfail", "stale"))
want("apply: orca rm calls (id: from the row, path: when the row has none)", sorted(rm_calls(w)),
     sorted([["worktree", "rm", "--worktree", selector(w, n), "--delete-branch", "--json"] for n in REMOVED]))
want("apply: the stale lock is put back with its reason after the failed rm", lock_reason(w, "stale"), ["locked " + w["stale_reason"]])
want("apply: the live pid's lock is untouched", len(lock_reason(w, "live") or []), 1)
want("apply: the lock without a reason is untouched", len(lock_reason(w, "plain") or []), 1)

w = build()
rc, out, err = run(w, "--apply")
want("apply (all removals succeed): exit code", rc, 0)
want("apply (all succeed): the summary line", summary(out), "looked at %d worktree(s): %d removed, 0 failed, %d kept" % (T, len(REMOVED), T - len(REMOVED)))
want("apply: the stale pid's lock was taken off before the rm", lock_reason(w, "stale"), [])

# -- rule 1: --apply removes only from the checkout this machine runs, never from a worktree or under a toy HOME ----------
# Seen failing first (the script never asked lib.may_write(), so a copy in a linked worktree removed real worktrees):
#   FAIL apply from a linked worktree: no orca rm -- got 6 rm call(s)
#   FAIL apply from a linked worktree: exit code = 0, want 1
#   FAIL apply from a linked worktree: names the refusal 'linked worktree' -- stdout='... looked at 25 worktree(s): 6 removed,
#     0 failed, 19 kept\n' stderr=''
#   FAIL apply under a toy HOME whose XDG_CONFIG_HOME points outside it: no orca rm -- got 6 rm call(s)
#   FAIL apply under a toy HOME whose XDG_CONFIG_HOME points outside it: exit code = 0, want 1
#   FAIL apply under a toy HOME whose XDG_CONFIG_HOME points outside it: names the refusal 'XDG_CONFIG_HOME points outside it'
#     -- stdout='... looked at 25 worktree(s): 6 removed, 0 failed, 19 kept\n' stderr=''
_lt = sandbox.mkdtemp("prune-wt-linked-")
_main = toy_root(_lt)
git(_main, "init", "-q", "-b", "main")
git(_main, "add", "-A")
git(_main, "-c", "user.name=t", "-c", "user.email=t@example.com", "commit", "-q", "-m", "toy")
git(_main, "worktree", "add", "-q", os.path.join(_lt, "linked"))
w = build()
rc, out, err = run(w, "--apply", script=os.path.join(_lt, "linked", REL))
check("apply from a linked worktree: no orca rm", not rm_calls(w), "got %d rm call(s)" % len(rm_calls(w)))
want("apply from a linked worktree: exit code", rc, 1)
check("apply from a linked worktree: names the refusal 'linked worktree'", "linked worktree" in err, "stdout=%r stderr=%r" % (out[-300:], err))
w = build()
rc, out, err = run(w, "--apply", extra={"XDG_CONFIG_HOME": os.path.join(os.sep, "nonexistent-forge-test-xdg")})
check("apply under a toy HOME whose XDG_CONFIG_HOME points outside it: no orca rm", not rm_calls(w), "got %d rm call(s)" % len(rm_calls(w)))
want("apply under a toy HOME whose XDG_CONFIG_HOME points outside it: exit code", rc, 1)
check("apply under a toy HOME whose XDG_CONFIG_HOME points outside it: names the refusal 'XDG_CONFIG_HOME points outside it'",
      "XDG_CONFIG_HOME points outside it" in err, "stdout=%r stderr=%r" % (out[-300:], err))
w = build()
rc, out, err = run(w, script=os.path.join(_lt, "linked", REL))
want("dry-run from a linked worktree still reports: exit code", rc, 0)
want("dry-run from a linked worktree: the summary line", summary(out), "looked at %d worktree(s): %d to remove, %d kept" % (T, len(REMOVED), T - len(REMOVED)))

# -- something changes between the check and the rm: kept, not removed -------------------------------------------
w = build(late=True)
rc, out, err = run(w, "--apply")
want("late change: exit code", rc, 0)
for name, why in (("latedirty", "uncommitted"), ("lateproc", "in use by pid 5151 (latecomer)"), ("latecommit", "HEAD moved")):
    mine = [ln for ln in out.splitlines() if ln.startswith("keep " + w["wt"][name] + ":")]
    check("late change: %s is kept, naming %r" % (name, why), len(mine) == 1 and why in mine[0], "got %r" % (mine,))
    check("late change: %s never reaches orca rm" % name, not any(a[3] == selector(w, name) for a in rm_calls(w)))
want("late change: the other removals still happen", len(rm_calls(w)), len(REMOVED))

# -- the list as a bare array, the other shape orca has answered --------------------------------------------------
w = build(bare=True)
rc, out, err = run(w)
want("bare list: exit code", rc, 0)
want("bare list: the summary line", summary(out), "looked at %d worktree(s): %d to remove, %d kept" % (T, len(REMOVED), T - len(REMOVED)))

# -- gh failing is a keep, never a removal -----------------------------------------------------------------------
w = build()
set_fixture(w, gh_fail=True)
rc, out, err = run(w, "--apply")
want("gh failing: no rm", rm_calls(w), [])
check("gh failing: the merged candidates are kept with the reason", "keep %s: " % w["wt"]["merged"] in out, out)

# -- a process scan that read nothing is not "not in use" ---------------------------------------------------------
# Seen failing first (the script skipped every unreadable entry, so an empty /proc said "not in use"):
#   FAIL empty process dir: line for merged is a keep naming 'cannot scan processes' -- got ['remove <path> (feat/merged, PR #11 merged)']
#   FAIL override without the test marker is ignored: the output names 'cannot scan processes' -- ... 'cannot scan processes in <dir>: ...'
w = build()
empty = os.path.join(w["top"], "empty-proc")
os.makedirs(empty)
rc, out, err = run(w, proc=empty)
mine = [ln for ln in out.splitlines() if ln.startswith("keep " + w["wt"]["merged"] + ":")]
check("empty process dir: line for merged is a keep naming 'cannot scan processes'", len(mine) == 1 and "cannot scan processes" in mine[0], "got %r" % (out,))
check("empty process dir: nothing is removed", not any(ln.startswith("remove ") for ln in out.splitlines()), out)
os.makedirs(os.path.join(empty, "4244"))  # an entry whose cwd cannot be read is not a read either
rc, out, err = run(w, proc=empty)
check("only unreadable entries: still a keep naming 'cannot scan processes'", "cannot scan processes" in out and "remove " not in out, out)
rc, out, err = run(w, proc=os.path.join(w["top"], "no-such-dir"), marker=False)
check("override without the test marker is ignored: the real /proc is read", "cannot scan processes" not in out, out)

# -- gh's headRefOid goes into git argv only when it is a commit id ------------------------------------------------
# Seen failing first (the value reached `git cat-file -e` and the run said the head was "not known locally"):
#   FAIL bad head oid '--output=x': line for merged is a keep naming 'PR head not a commit id' -- got ['keep <path>: the merged PR's head commit is not known locally']
w = build()
for bad in ("--output=x", "abc", "G" * 40, "a" * 65):
    w["fixture"]["gh"]["merged"]["feat/merged"][0]["headRefOid"] = bad
    set_fixture(w)
    rc, out, err = run(w)
    mine = [ln for ln in out.splitlines() if ln.startswith("keep " + w["wt"]["merged"] + ":")]
    check("bad head oid %r: line for merged is a keep naming 'PR head not a commit id'" % bad,
          len(mine) == 1 and "PR head not a commit id" in mine[0], "got %r" % mine)

# -- the branch git has checked out must be the branch Orca's row names --------------------------------------------
# Seen failing first (the row alone decided which PR to look up):
#   FAIL branch differs: line for merged is a keep naming "branch differs from Orca's" -- got ['remove <path> (feat/renamed, PR #11 merged)']
w = build()
for r in w["fixture"]["orca_list"]["worktrees"]:
    if r["path"] == w["wt"]["merged"]:
        r["branch"] = "refs/heads/feat/renamed"
w["fixture"]["gh"]["merged"]["feat/renamed"] = [dict(w["fixture"]["gh"]["merged"]["feat/merged"][0], headRefName="feat/renamed")]
set_fixture(w)
rc, out, err = run(w, "--apply")
mine = [ln for ln in out.splitlines() if ln.startswith(("keep " + w["wt"]["merged"] + ":", "remove " + w["wt"]["merged"] + " "))]
check("branch differs: line for merged is a keep naming \"branch differs from Orca's\"", len(mine) == 1 and mine[0].startswith("keep ") and "branch differs from Orca's" in mine[0], "got %r" % mine)
check("branch differs: merged never reaches orca rm", not any(a[3] == selector(w, "merged") for a in rm_calls(w)))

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
    check("%s: nothing removed" % label, not rm_calls(w))

# -- a lock reason naming a pid out of pid_t's range: the worktree stays locked, and the run does not crash ----------
# CodeRabbit on PR 291: os.kill raised OverflowError, which pid_alive did not catch. Seen red before the fix:
#   FAIL pid_alive(10**20) treats an out-of-range pid as alive -- raised OverflowError: Python int too large to convert to C int
import importlib.util  # noqa: E402
_spec = importlib.util.spec_from_file_location("prune_worktrees", RUN_SCRIPT)
_mod = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(_mod)
try:
    check("pid_alive(10**20) treats an out-of-range pid as alive", _mod.pid_alive(10 ** 20) is True)
except Exception as e:  # noqa: BLE001
    check("pid_alive(10**20) treats an out-of-range pid as alive", False, "raised %s: %s" % (type(e).__name__, e))

# -- the script's own cwd is always readable, so it is not a read of the process list ------------------------------------
# Seen failing first (in_use counted its own pid as a read, so on a real /proc "read nothing" could never fire):
#   FAIL a /proc with only the script's own pid readable: in_use keeps the worktree naming 'cannot scan processes' -- got None
_top = sandbox.mkdtemp("prune-wt-own-")
_proc = os.path.join(_top, "proc")
os.makedirs(os.path.join(_proc, str(os.getpid())))
os.symlink(_top, os.path.join(_proc, str(os.getpid()), "cwd"))
os.makedirs(os.path.join(_proc, "4244"))  # unreadable
os.environ["PRUNE_WORKTREES_PROC"], os.environ["PRUNE_WORKTREES_TEST"] = _proc, "1"
_got = _mod.in_use(os.path.join(_top, "elsewhere"))
check("a /proc with only the script's own pid readable: in_use keeps the worktree naming 'cannot scan processes'",
      isinstance(_got, str) and "cannot scan processes" in _got, "got %r" % (_got,))

if failures:
    for f in failures:
        print("FAIL " + f)
    sys.exit(1)
print("OK: dry-run, apply, late change, bare list, gh failing, zero looked at and 4 NOT RUN cases")
