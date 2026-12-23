#!/usr/bin/env python3
"""scripts/maintenance/prune_worktrees.py removes the git worktrees whose pull request is merged, so no agent has to.

The world is a toy git repo in a temp dir with worktrees under its .claude/worktrees/, a fake `orca` and a fake `gh`
first on PATH (each answers from a JSON fixture and logs the argv, and gh the cwd, it was given) and a fake /proc
(PRUNE_WORKTREES_PROC). Nothing of this machine's orca, gh, HOME, processes or repos is read. Every count a test expects is
a count of worktrees the fixture built, so a run that looked at nothing cannot match.

Worktrees of the toy repo, by name. Removed: merged (its PR head is a descendant of HEAD), stale (locked by a dead pid:
unlocked first), rmfail (merged, but orca's rm fails), ignok (only rebuildable ignored files; its orca row has no id),
deepgen (ignored files named like generated folders but below the top level: docs/build/, data/target/, sub/.evidence/),
submod (a .gitmodules file), monorepo (only apps/x/dist/ next to apps/x/package.json), apexdisp (ignored .apex-agent/, .evidence/, .claude/settings.local.json and .playwright-mcp/ only).
Kept: main, dirty (an untracked file, in a repo whose config hides untracked files), ignbad (ignored .env and other
files outside the allowlist), inuse (a process has its cwd inside), after (a commit after the merged PR's head),
unknownoid (the PR head is not in the repo), fork (a cross-repository PR), basebase (a PR into another base),
detached and nokey (no branch; the fake gh answers a merged PR for an empty --head, the live false positive), nomerge,
openpr (merged PR and an open one), mismatch (gh answers a merged PR of another head), live (locked by a live pid),
plain (locked, no reason), outside (not under .claude/worktrees), elsewhere (a .claude/worktrees folder that is not the
repo's own). A second kind of world adds latedirty, lateproc and latecommit (a new commit), which change between the check and the rm.

Seen failing first for the widened prune (both roots, git's own list, every platform; against the script of 09aae797 on Linux, 27 FAIL lines):
  FAIL dry-run: line for orcaws = ['keep <path>: not under <repo>/.claude/worktrees/'], want ['remove <path> (feat/orcaws, PR #34 merged)']
  FAIL dry-run: no line for hidden (git lists it, orca does not)
  FAIL apply: its branch went with git branch -d = '+ feat/hidden', want ''
  FAIL orca mode: line for inuse is a keep naming 'in use by Orca terminal term_inuse' -- got ['remove <path> (feat/inuse, PR #21 merged)']
  FAIL orca mode: a live worker keeps the worktree, naming it -- got ['remove <path> (feat/merged, PR #11 merged)']
  FAIL orca mode, terminal list fails: every worktree is a keep naming the failed question -- got ['remove <path> (feat/merged, PR #11 merged): removed']
  FAIL orca repo list fails: exit code = 0, want 77
  FAIL stale_lock answers -- raised AttributeError: module 'prune_worktrees' has no attribute 'stale_lock'
  Off Linux that script cannot start the fake orca at all (it never resolves `orca.cmd`), so each worktree is `no line for ...`; the suite's
  own `NOT RUN, NOT ARMED: the worktree prune timer is Linux-only` is what the old file printed there.
The suite runs on every system: the /proc cases (a faked /proc) only on Linux, the rest on each; on Linux `PRUNE_WORKTREES_PLATFORM=win32`
(honoured only with PRUNE_WORKTREES_TEST=1) makes the script ask Orca instead of /proc, which is what Windows and macOS do natively.

Seen failing first for build output next to a package manifest, 7 FAIL lines (the monorepo worktree was kept):
  FAIL dry-run: line for monorepo = ['keep <path>: ignored files outside the allowlist: apps/x/dist/a.js'], want ['remove <path> (feat/monorepo, PR #33 merged)']
Seen failing first for the last round (generic names only at the top level, HEAD re-checked, .gitmodules), 10 FAIL lines:
  FAIL dry-run: line for deepgen is a keep naming 'ignored files outside the allowlist: data/target/x, docs/build/notes.md,
    sub/.evidence/e.json' -- got ['remove <path> (feat/deepgen, PR #30 merged)']
  FAIL dry-run: line for submod is a keep naming 'has submodules' -- got ['remove <path> (feat/submod, PR #31 merged)']
  FAIL late change: latecommit is kept, naming 'HEAD moved' -- got []
Seen failing first for the framework's disposable files (allowlist extension), 7 FAIL lines:
  FAIL dry-run: line for apexdisp = ['keep <path>: ignored files outside the allowlist: .claude/settings.local.json, .evidence/commit/shot.png,
    .apex-agent/run/report.json (+1 more)'], want ['remove <path> (feat/apexdisp, PR #29 merged)']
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

LINUX = sys.platform.startswith("linux")
NATIVE = "proc" if LINUX else "orca"  # how the script asks whether a worktree is in use here: /proc on Linux, Orca elsewhere
ROOT = sandbox.PLASMA
SCRIPT = os.environ.get("PRUNE_WORKTREES_SCRIPT") or os.path.join(ROOT, "scripts", "maintenance", "prune_worktrees.py")
REL = os.path.join("scripts", "maintenance", "prune_worktrees.py")
WRITE_ENV = ("MISE_CONFIG_DIR", "XDG_CONFIG_HOME", "MISE_PYTHON_DEFAULT_PACKAGES_FILE", "CODEX_HOME")  # plasma.lib's WRITE_ENV


def toy_root(top):
    """A toy checkout at top/plasma (plasma/lib.py, the guard, and SCRIPT at its own path), never a worktree: --apply
    asks lib.may_write(), which refuses this checkout when the suite runs from a linked worktree."""
    root = sandbox.mini_root(os.path.join(top, "plasma"))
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
if args[:2] == ["repo", "list"]:
    if fx.get("repo_fail"):
        sys.stderr.write("orca: repo list failed\\n")
        sys.exit(1)
    print(json.dumps({"id": "x", "ok": True, "result": {"repos": fx["repos"]}}))
    sys.exit(0)
if args[:2] in (["project", "setups"], ["project", "list"]):
    if fx.get("rows_fail"):
        sys.stderr.write("orca: project list failed\\n")
        sys.exit(1)
    key = "setups" if args[1] == "setups" else "projects"
    print(json.dumps({"id": "x", "ok": True, "result": {key: fx.get(key, [])}}))
    sys.exit(0)
if args[:2] == ["project", "setup-delete"]:
    sid = args[args.index("--setup") + 1] if "--setup" in args else None
    if sid is None or sid not in [s["id"] for s in fx.get("setups", [])]:
        print(json.dumps({"id": "x", "ok": False, "error": {"code": "setup_not_found", "message": "no such setup"}}))
        sys.exit(1)
    if "--force" not in args or sid in fx.get("delete_fail", []):
        print(json.dumps({"id": "x", "ok": False, "error": {"code": "setup_has_details", "message": "Re-run with --force"}}))
        sys.exit(1)
    fx["setups"] = [s for s in fx["setups"] if s["id"] != sid]
    with open(os.path.join(d, "fixture.json"), "w") as f:
        json.dump(fx, f)
    print(json.dumps({"id": "x", "ok": True, "result": {"removed": True}}))
    sys.exit(0)
if args[:2] == ["terminal", "list"]:
    if fx.get("terminal_fail"):
        sys.stderr.write("orca: terminal list failed\\n")
        sys.exit(1)
    res = {"terminals": fx.get("terminals", []), "totalCount": len(fx.get("terminals", [])), "truncated": bool(fx.get("terminals_truncated"))}
    print(json.dumps({"id": "x", "ok": True, "result": res}))
    sys.exit(0)
if args[:2] == ["orchestration", "worker-list"]:
    if fx.get("worker_fail"):
        print(json.dumps({"id": "x", "ok": False, "error": {"code": "runtime_unavailable", "message": "no runtime"}}))
        sys.exit(1)
    pages = fx.get("worker_pages") or [fx.get("workers", [])]
    if "--run" in args:  # the list of one run, as Orca's --run gives it
        pages = [fx.get("workers_by_run", {}).get(args[args.index("--run") + 1], [])]
    n = int(args[args.index("--cursor") + 1][len("page"):]) if "--cursor" in args else 0
    source = "flag" if "--run" in args else fx.get("worker_scope", "all")  # without --run: the run bound to the terminal ("bound") or every run ("all")
    res = {"workers": pages[n], "scope": {"run": None, "source": source}, "nextCursor": "page%%d" %% (n + 1) if n + 1 < len(pages) or fx.get("worker_endless") else False}
    print(json.dumps({"id": "x", "ok": True, "result": res}))
    sys.exit(0)
if args[:2] == ["orchestration", "run-list"]:
    print(json.dumps({"id": "x", "ok": True, "result": {"runs": fx.get("runs", [])}}))
    sys.exit(0)
if args[:2] == ["worktree", "rm"]:
    sel = args[args.index("--worktree") + 1]
    if sel in fx.get("rm_fail", []):
        print(json.dumps({"id": "x", "ok": False, "error": {"code": "worktree_archive_hook_failed", "message": "archive hook failed"}}))
        sys.exit(1)
    print(json.dumps({"id": "x", "ok": True, "result": {"removed": True}}))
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
    if head in fx.get("late_terminal", {}):
        fx.setdefault("terminals", []).append(fx["late_terminal"][head])
        with open(os.path.join(d, "fixture.json"), "w") as f:
            json.dump(fx, f)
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
GITIGNORE = "node_modules/\n__pycache__/\n*.pyc\n*.tsbuildinfo\ndist/\n.scratch/\n.env\nlocal.db\nextra.log\nnotes.md\n.husky/_/\n.apex-agent/\n.evidence/\n.claude/settings.local.json\n.playwright-mcp/\nbuild/\ntarget/\n"
PR_FIELDS = "number,headRefName,headRefOid,baseRefName,isCrossRepository"


def git(cwd, *args):
    r = subprocess.run(["git", "-C", cwd] + list(args), env=dict(os.environ, **GIT_ENV), capture_output=True, text=True)
    if r.returncode:
        raise RuntimeError("git %s: %s" % (" ".join(args), r.stderr))
    return r.stdout.strip()


def write_exe(path, text):
    """An executable `path` that shutil.which finds: the script with mode 755, and on Windows a `.cmd` beside it that runs it."""
    if sys.platform == "win32":
        put(path + ".py", text)
        put(path + ".cmd", '@"%s" "%%~dp0%s.py" %%*\r\n' % (sys.executable, os.path.basename(path)))
        return
    put(path, text)
    os.chmod(path, 0o755)


def remove_tool(w, name):
    for ext in ("", ".py", ".cmd"):
        if os.path.exists(os.path.join(w["fake"], name + ext)):
            os.remove(os.path.join(w["fake"], name + ext))


def put(path, text):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(text)


def dead_pid():
    p = subprocess.Popen([sys.executable, "-c", "pass"])
    p.wait()
    return p.pid


def fake_process(proc, pid, cwd, comm):
    os.makedirs(os.path.join(proc, str(pid)), exist_ok=True)
    os.symlink(cwd, os.path.join(proc, str(pid), "cwd"))
    put(os.path.join(proc, str(pid), "comm"), comm + "\n")


NUMBERS = {"orcaws": 34, "hidden": 35, "wrongdir": 36, "merged": 11, "stale": 12, "rmfail": 13, "dirty": 14, "openpr": 15, "live": 16, "plain": 17, "outside": 18,
           "ignok": 19, "ignbad": 20, "inuse": 21, "after": 22, "unknownoid": 23, "fork": 24, "basebase": 25, "elsewhere": 26,
           "latedirty": 27, "lateproc": 28, "apexdisp": 29, "deepgen": 30, "submod": 31, "latecommit": 32, "monorepo": 33}
BRANCHED = ["merged", "stale", "rmfail", "dirty", "nomerge", "openpr", "mismatch", "live", "plain", "ignok", "ignbad", "inuse",
            "apexdisp", "deepgen", "submod", "monorepo", "after", "unknownoid", "fork", "basebase"]
NO_ID = ("ignok",)
ORCA_ROOT = "orca"  # <home>/orca/workspaces/<repo dir>/<name>: where Orca puts the folders it makes
HIDDEN = ("hidden",)  # in git's worktree list, not in Orca's (Orca hides a worktree outside its own folders)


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
    ws = os.path.join(top, ORCA_ROOT, "workspaces")
    for name in BRANCHED + ["orcaws", "hidden"] + (["latedirty", "lateproc", "latecommit"] if late else []):
        wt[name] = os.path.join(ws, "repo", name) if name == "orcaws" else os.path.join(base, name)
        branches[name] = "feat/" + name
        git(repo, "worktree", "add", "-q", "-b", "feat/" + name, wt[name])
    wt["wrongdir"] = os.path.join(ws, "other", "wrongdir")  # under Orca's root, but not in the folder of this repository
    branches["wrongdir"] = "feat/wrongdir"
    git(repo, "worktree", "add", "-q", "-b", "feat/wrongdir", wt["wrongdir"])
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
    for f in (".apex-agent/run/report.json", ".evidence/commit/shot.png", ".claude/settings.local.json", ".playwright-mcp/console.log"):
        put(os.path.join(wt["apexdisp"], f), "x\n")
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
        if name in HIDDEN:
            continue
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
                                          "ignbad", "inuse", "apexdisp", "deepgen", "submod", "monorepo", "after", "unknownoid", "elsewhere", "orcaws", "hidden", "wrongdir") + (("latedirty", "lateproc", "latecommit") if late else ())}
    merged["feat/fork"] = pr("fork", isCrossRepository=True)
    merged["feat/basebase"] = pr("basebase", baseRefName="release")
    merged["main"] = [{"number": 50, "headRefName": "main", "headRefOid": oid["main"], "baseRefName": "main", "isCrossRepository": False}]
    merged["feat/mismatch"] = [{"number": 60, "headRefName": "feat/mismatch-2", "headRefOid": oid["mismatch"], "baseRefName": "main",
                                "isCrossRepository": False}]
    merged[""] = [{"number": 99, "headRefName": "unrelated", "headRefOid": "1" * 40, "baseRefName": "main", "isCrossRepository": False}]
    terminals = [{"handle": "term_inuse", "title": "Terminal 1", "worktreePath": wt["inuse"].replace(os.sep, "/"), "orphaned": False, "connected": True},
                 {"handle": "term_main", "title": "Terminal 1", "worktreePath": repo.replace(os.sep, "/"), "orphaned": False, "connected": True}]
    fixture = {"orca_list": rows if bare else {"worktrees": rows}, "default_branch": "main", "terminals": terminals, "workers": [],
               "repos": [{"id": "r1", "path": repo, "displayName": "repo", "kind": "git"},
                         {"id": "r2", "path": top, "displayName": "plain", "kind": "folder"}],
               "gh": {"merged": merged, "open": {"feat/openpr": [{"number": 70, "headRefName": "feat/openpr"}]}}}
    w = {"top": top, "fake": fake, "wt": wt, "ids": ids, "proc": proc, "fixture": fixture, "stale_reason": stale_reason}
    fixture["rm_fail"] = [selector(w, n) for n in rm_fail]
    if late:
        fixture["late_dirty"] = {"feat/latedirty": wt["latedirty"]}
        fixture["late_commit"] = {"feat/latecommit": wt["latecommit"]}
        fixture["late_proc"] = {"feat/lateproc": {"proc": proc, "pid": 5151, "target": wt["lateproc"]}}
        fixture["late_terminal"] = {"feat/lateproc": {"handle": "term_late", "title": "late", "worktreePath": wt["lateproc"].replace(os.sep, "/"),
                                                      "orphaned": False, "connected": True}}
    w["base_fixture"] = json.loads(json.dumps(fixture))
    set_fixture(w)
    return w


MINI_REMOVED = ("merged", "hidden")


def mini_build():
    """Minimal toy world (main + 1 Orca-listed merged worktree + 1 git-only merged worktree) for cases that test
    row deletion, branch mismatch, failed Orca questions, or tool errors without needing the 26-worktree matrix."""
    top = sandbox.mkdtemp("prune-wt-mini-")
    repo = os.path.join(top, "repo")
    os.makedirs(repo)
    git(repo, "init", "-q", "-b", "main")
    put(os.path.join(repo, ".gitignore"), GITIGNORE)
    git(repo, "add", ".gitignore")
    git(repo, "commit", "-q", "-m", "root")
    fake, proc = os.path.join(top, "fake"), os.path.join(top, "proc")
    os.makedirs(fake)
    os.makedirs(proc)
    write_exe(os.path.join(fake, "orca"), FAKE_ORCA % {"py": sys.executable})
    write_exe(os.path.join(fake, "gh"), FAKE_GH % {"py": sys.executable})
    wt = {"main": repo, "merged": os.path.join(repo, ".claude", "worktrees", "merged"),
          "hidden": os.path.join(repo, ".claude", "worktrees", "hidden")}
    git(repo, "worktree", "add", "-q", "-b", "feat/merged", wt["merged"])
    git(repo, "worktree", "add", "-q", "-b", "feat/hidden", wt["hidden"])
    oid = git(wt["merged"], "rev-parse", "HEAD")
    fake_process(proc, 4243, top, "elsewhere-proc")
    ids = {n: "toy::" + p for n, p in wt.items() if n != "hidden"}
    rows = [{"id": ids["main"], "path": repo, "isMainWorktree": True, "head": "0" * 40, "branch": "refs/heads/main"},
            {"id": ids["merged"], "path": wt["merged"], "isMainWorktree": False, "head": "0" * 40, "branch": "refs/heads/feat/merged"}]
    merged = {"feat/merged": [{"number": NUMBERS["merged"], "headRefName": "feat/merged", "headRefOid": oid,
                               "baseRefName": "main", "isCrossRepository": False}],
              "feat/hidden": [{"number": NUMBERS["hidden"], "headRefName": "feat/hidden", "headRefOid": oid,
                               "baseRefName": "main", "isCrossRepository": False}]}
    fixture = {"orca_list": {"worktrees": rows}, "default_branch": "main", "terminals": [], "workers": [], "rm_fail": [],
               "repos": [{"id": "r1", "path": repo, "displayName": "repo", "kind": "git"}],
               "gh": {"merged": merged, "open": {}}}
    w = {"top": top, "fake": fake, "wt": wt, "ids": ids, "proc": proc, "fixture": fixture,
         "base_fixture": json.loads(json.dumps(fixture))}
    set_fixture(w)
    return w


def reset_world(w, **kw):
    """Restore w's fixture to its initial snapshot and clear fake logs so a read-only world can be reused across cases."""
    w["fixture"] = json.loads(json.dumps(w["base_fixture"]))
    for name in ("orca.log", "gh.log"):
        p = os.path.join(w["fake"], name)
        if os.path.exists(p):
            os.remove(p)
    set_fixture(w, **kw)
    return w


def set_fixture(w, **kw):
    w["fixture"].update(kw)
    with open(os.path.join(w["fake"], "fixture.json"), "w") as fh:
        json.dump(w["fixture"], fh)


def run(w, *args, path=None, proc=None, marker=True, script=None, extra=None, mode=None):
    """mode "orca" on Linux makes the script ask Orca who is in use instead of reading /proc (the test-only platform switch)."""
    env = dict(os.environ, **GIT_ENV)
    for var in WRITE_ENV:
        env.pop(var, None)  # a toy HOME writes only while these point inside its world
    env.update(extra or {})
    env["HOME"] = env["USERPROFILE"] = w["top"]
    if (mode or NATIVE) == "orca" and LINUX:
        env["PRUNE_WORKTREES_PLATFORM"] = "win32"
    else:
        env.pop("PRUNE_WORKTREES_PLATFORM", None)
    env["FAKE_DIR"] = w["fake"]
    if (mode or NATIVE) == "orca":
        env.pop("PRUNE_WORKTREES_PROC", None)  # no /proc to read: Orca answers
    else:
        env["PRUNE_WORKTREES_PROC"] = proc or w["proc"]
    if marker:
        env["PRUNE_WORKTREES_TEST"] = "1"  # the override of /proc is honoured only together with this marker
    else:
        env.pop("PRUNE_WORKTREES_TEST", None)
    env["PATH"] = path if path is not None else w["fake"] + os.pathsep + os.environ.get("PATH", "")
    r = subprocess.run([sys.executable, script or world_script(w)] + list(args), env=env, capture_output=True, text=True, cwd=w["top"], timeout=120)
    return r.returncode, r.stdout, r.stderr


def world_script(w):
    """The script a run starts. On Windows a toy HOME must lie inside the world of the checkout that runs (lib.may_write), so each world
    gets its own toy checkout at <top>/plasma; elsewhere one shared toy checkout serves every world."""
    if sys.platform != "win32":
        return RUN_SCRIPT
    if "script" not in w:
        w["script"] = os.path.join(toy_root(w["top"]), REL)
    return w["script"]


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
    want_path = os.path.normcase(os.path.realpath(w["wt"][name]))
    for block in out.split("\n\n"):
        first = block.splitlines()[0] if block.strip() else ""
        if first.startswith("worktree ") and os.path.normcase(os.path.realpath(first[len("worktree "):])) == want_path:
            return [ln for ln in block.splitlines() if ln.startswith("locked")]
    return None


REMOVED = ("merged", "stale", "rmfail", "ignok", "apexdisp", "monorepo", "orcaws", "hidden")
GIT_ONLY = ("hidden",)  # removed by git, not by orca rm
KEPT_WHY = {"main": "main worktree", "outside": "not under", "elsewhere": "not under", "dirty": "uncommitted",
            "detached": "no branch", "nokey": "no branch", "nomerge": "no merged", "openpr": "open PR", "mismatch": "no merged",
            "live": "locked", "plain": "locked", "after": "commits after the merged PR", "unknownoid": "not known locally",
            "fork": "no merged", "basebase": "no merged", "wrongdir": "not under", "ignbad": "ignored", "deepgen": "ignored files outside the allowlist: data/target/x, docs/build/notes.md, sub/.evidence/e.json",
            "submod": "has submodules"}
INUSE_WHY = {"proc": "in use by pid 4242 (fakerunner)", "orca": "in use by Orca terminal term_inuse"}
ALL_BUT_LATE = len(KEPT_WHY) + len(REMOVED) + 1  # + inuse


def summary(out):
    ls = out.splitlines()
    return ls[-1] if ls else None


def expect_lines(label, w, out, applied, failing=(), mode=None):
    ls = out.splitlines()
    kept_why = dict(KEPT_WHY, inuse=INUSE_WHY[mode or NATIVE])
    for name, path in w["wt"].items():
        mine = [ln for ln in ls if ln.startswith(("remove " + path + " ", "keep " + path + ":"))]
        if not mine:
            failures.append("%s: no line for %s%s" % (label, name, " (git lists it, orca does not)" if name in HIDDEN else ""))
            continue
        if name in REMOVED:
            suffix = ""
            if applied:
                suffix = ": failed: archive hook failed" if name in failing else ": removed"
                if name == "stale" and name in failing:
                    suffix += " (lock restored)"
            want("%s: line for %s" % (label, name), mine,
                 ["remove %s (feat/%s, PR #%d merged)%s" % (path, name, NUMBERS[name], suffix)])
        else:
            check("%s: line for %s is a keep naming %r" % (label, name, kept_why[name]),
                  len(mine) == 1 and mine[0].startswith("keep ") and kept_why[name] in mine[0], "got %r" % mine)


# -- dry run (default): everything decided, nothing touched ------------------------------------------------------
w_ro = build(rm_fail=["rmfail"])
w = w_ro
T = len(w["wt"])
want("the world", T, ALL_BUT_LATE)
rc, out, err = run(w)
want("dry-run: exit code", rc, 0)
want("dry-run: the summary line", summary(out), "looked at %d worktree(s): %d to remove, %d kept" % (T, len(REMOVED), T - len(REMOVED)))
expect_lines("dry-run", w, out, applied=False)
check("dry-run: the hidden worktree is still there", os.path.isdir(w["wt"]["hidden"]))
check("dry-run: its branch is still there", bool(git(w["wt"]["main"], "branch", "--list", "feat/hidden")))
check("dry-run: the ignored-files reason names the first three offenders only",
      any(".env" in ln and "extra.log" in ln and "local.db" in ln and "notes.md" not in ln
          for ln in out.splitlines() if ln.startswith("keep " + w["wt"]["ignbad"] + ":")),
      "line: %r" % [ln for ln in out.splitlines() if w["wt"]["ignbad"] in ln])
READS = (["worktree", "list"], ["repo", "list"], ["terminal", "list"], ["orchestration", "worker-list"], ["orchestration", "run-list"], ["project", "setups"], ["project", "list"])
want("dry-run: orca calls other than the lists", [a for a in log(w, "orca.log") if a[:2] not in READS], [])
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
     sorted([["worktree", "rm", "--worktree", selector(w, n), "--delete-branch", "--json"] for n in REMOVED if n not in GIT_ONLY]))
want("apply: the stale lock is put back with its reason after the failed rm", lock_reason(w, "stale"), ["locked " + w["stale_reason"]])
want("apply: the live pid's lock is untouched", len(lock_reason(w, "live") or []), 1)
want("apply: the lock without a reason is untouched", len(lock_reason(w, "plain") or []), 1)

w = build()
rc, out, err = run(w, "--apply")
want("apply (all removals succeed): exit code", rc, 0)
want("apply (all succeed): the summary line", summary(out), "looked at %d worktree(s): %d removed, 0 failed, %d kept" % (T, len(REMOVED), T - len(REMOVED)))
want("apply: the stale pid's lock was taken off before the rm", lock_reason(w, "stale"), [])
check("apply: the hidden worktree is gone from disk", not os.path.exists(w["wt"]["hidden"]))
check("apply: git no longer lists it", w["wt"]["hidden"] not in git(w["wt"]["main"], "worktree", "list", "--porcelain").replace("/", os.sep))
want("apply: its branch went with git branch -d", git(w["wt"]["main"], "branch", "--list", "feat/hidden"), "")
check("apply: orca rm is not asked for the hidden worktree", not any(a[3] == "path:" + w["wt"]["hidden"] or w["wt"]["hidden"] in a[3] for a in rm_calls(w)))
check("apply: the worktree under Orca's own root went through orca rm", any(a[3] == selector(w, "orcaws") for a in rm_calls(w)))
check("apply: a worktree under neither root is untouched", os.path.isdir(w["wt"]["wrongdir"]) and os.path.isdir(w["wt"]["outside"]))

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
w_mini = mini_build()
w = reset_world(w_mini)
rc, out, err = run(w, "--apply", script=os.path.join(_lt, "linked", REL))
check("apply from a linked worktree: no orca rm", not rm_calls(w), "got %d rm call(s)" % len(rm_calls(w)))
want("apply from a linked worktree: exit code", rc, 1)
check("apply from a linked worktree: names the refusal 'linked worktree'", "linked worktree" in err, "stdout=%r stderr=%r" % (out[-300:], err))
w = reset_world(w_mini)
rc, out, err = run(w, "--apply", extra={"XDG_CONFIG_HOME": os.path.join(os.sep, "nonexistent-plasma-test-xdg")})
check("apply under a toy HOME whose XDG_CONFIG_HOME points outside it: no orca rm", not rm_calls(w), "got %d rm call(s)" % len(rm_calls(w)))
want("apply under a toy HOME whose XDG_CONFIG_HOME points outside it: exit code", rc, 1)
check("apply under a toy HOME whose XDG_CONFIG_HOME points outside it: names the refusal 'XDG_CONFIG_HOME points outside it'",
      "XDG_CONFIG_HOME points outside it" in err, "stdout=%r stderr=%r" % (out[-300:], err))
w = reset_world(w_mini)
rc, out, err = run(w, script=os.path.join(_lt, "linked", REL))
want("dry-run from a linked worktree still reports: exit code", rc, 0)
want("dry-run from a linked worktree: the summary line", summary(out), "looked at %d worktree(s): %d to remove, 1 kept" % (len(w["wt"]), len(MINI_REMOVED)))

# -- something changes between the check and the rm: kept, not removed -------------------------------------------
w = build(late=True)
rc, out, err = run(w, "--apply")
want("late change: exit code", rc, 0)
for name, why in (("latedirty", "uncommitted"), ("lateproc", {"proc": "in use by pid 5151 (latecomer)", "orca": "in use by Orca terminal term_late"}[NATIVE]),
                  ("latecommit", "HEAD moved")):
    mine = [ln for ln in out.splitlines() if ln.startswith("keep " + w["wt"][name] + ":")]
    check("late change: %s is kept, naming %r" % (name, why), len(mine) == 1 and why in mine[0], "got %r" % (mine,))
    check("late change: %s never reaches orca rm" % name, not any(a[3] == selector(w, name) for a in rm_calls(w)))
want("late change: the other removals still happen", len(rm_calls(w)), len(REMOVED) - len(GIT_ONLY))

# -- the list as a bare array, the other shape orca has answered --------------------------------------------------
w = reset_world(w_ro, rm_fail=[], orca_list=w_ro["base_fixture"]["orca_list"]["worktrees"])
rc, out, err = run(w)
want("bare list: exit code", rc, 0)
want("bare list: the summary line", summary(out), "looked at %d worktree(s): %d to remove, %d kept" % (T, len(REMOVED), T - len(REMOVED)))

# -- gh failing is a keep, never a removal -----------------------------------------------------------------------
w = reset_world(w_mini, gh_fail=True)
rc, out, err = run(w, "--apply")
want("gh failing: no rm", rm_calls(w), [])
check("gh failing: the merged candidates are kept with the reason", "keep %s: " % w["wt"]["merged"] in out, out)

# -- a process scan that read nothing is not "not in use" ---------------------------------------------------------
# Seen failing first (the script skipped every unreadable entry, so an empty /proc said "not in use"):
#   FAIL empty process dir: line for merged is a keep naming 'cannot scan processes' -- got ['remove <path> (feat/merged, PR #11 merged)']
#   FAIL override without the test marker is ignored: the output names 'cannot scan processes' -- ... 'cannot scan processes in <dir>: ...'
if LINUX:  # the /proc cases: no other system has a /proc to fake
    w = reset_world(w_mini)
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
w = reset_world(w_mini)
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
w = mini_build()
for r in w["fixture"]["orca_list"]["worktrees"]:
    if r["path"] == w["wt"]["merged"]:
        r["branch"] = "refs/heads/feat/renamed"
w["fixture"]["gh"]["merged"]["feat/renamed"] = [dict(w["fixture"]["gh"]["merged"]["feat/merged"][0], headRefName="feat/renamed")]
set_fixture(w)
rc, out, err = run(w, "--apply")
mine = [ln for ln in out.splitlines() if ln.startswith(("keep " + w["wt"]["merged"] + ":", "remove " + w["wt"]["merged"] + " "))]
check("branch differs: line for merged is a keep naming \"branch differs from Orca's\"", len(mine) == 1 and mine[0].startswith("keep ") and "branch differs from Orca's" in mine[0], "got %r" % mine)
check("branch differs: merged never reaches orca rm", not any(a[3] == selector(w, "merged") for a in rm_calls(w)))

# -- off Linux Orca says what is in use: a terminal that is not orphaned, a worker that is live; a failed question keeps all ----
# `mode="orca"` is native on Windows and macOS; on Linux it is the script's test-only platform switch.
if LINUX:
    w = reset_world(w_ro, rm_fail=[])
    rc, out, err = run(w, mode="orca")
    want("orca mode: exit code", rc, 0)
    want("orca mode: the summary line", summary(out), "looked at %d worktree(s): %d to remove, %d kept" % (T, len(REMOVED), T - len(REMOVED)))
    expect_lines("orca mode", w, out, applied=False, mode="orca")


def verdict_of(w, out, name):
    return [ln for ln in out.splitlines() if ln.startswith(("keep " + w["wt"][name] + ":", "remove " + w["wt"][name] + " "))]


w = reset_world(w_mini)
term = {"handle": "term_m", "title": "Terminal 1", "worktreePath": w["wt"]["merged"].replace(os.sep, "/"), "connected": True}
# a background terminal not adopted by a UI pane reports orphaned: true while its PTY is live (connected: true), as `apex wave run`'s own sender does;
# only a closed PTY (connected: false) or, with no `connected`, an orphaned one frees the worktree (plugins/apex/lib/apex/execute/orca.py terminal_alive)
# Seen red before the fix: FAIL orca mode: an orphaned terminal whose PTY is connected keeps the worktree: got ['remove ... merged ...']
base_terms = w["fixture"]["terminals"]
set_fixture(w, terminals=base_terms + [dict(term, orphaned=True)])
rc, out, err = run(w, mode="orca")
check("orca mode: an orphaned terminal whose PTY is connected keeps the worktree, naming it",
      len(verdict_of(w, out, "merged")) == 1 and verdict_of(w, out, "merged")[0].startswith("keep ") and "in use by Orca terminal term_m" in verdict_of(w, out, "merged")[0],
      "got %r" % verdict_of(w, out, "merged"))
for label, row in (("an orphaned terminal whose PTY is not connected", dict(term, orphaned=True, connected=False)),
                   ("a terminal that is not connected", dict(term, orphaned=False, connected=False)),
                   ("an orphaned terminal that says nothing of a connection", {k: v for k, v in dict(term, orphaned=True).items() if k != "connected"})):
    set_fixture(w, terminals=base_terms + [row])
    rc, out, err = run(w, mode="orca")
    check("orca mode: %s does not keep a worktree" % label, len(verdict_of(w, out, "merged")) == 1 and verdict_of(w, out, "merged")[0].startswith("remove "),
          "got %r" % verdict_of(w, out, "merged"))
set_fixture(w, terminals=base_terms + [dict(term, orphaned=False)])
rc, out, err = run(w, mode="orca")
check("orca mode: a terminal that is not orphaned keeps the worktree, naming it",
      len(verdict_of(w, out, "merged")) == 1 and verdict_of(w, out, "merged")[0].startswith("keep ") and "in use by Orca terminal term_m" in verdict_of(w, out, "merged")[0],
      "got %r" % verdict_of(w, out, "merged"))
set_fixture(w, terminals=base_terms, workers=[{"dispatchId": "ctx_gone", "workspace": w["ids"]["merged"], "liveness": "exited", "state": "succeeded"},
                                                              {"dispatchId": "ctx_none", "state": "succeeded", "liveness": "live"}])
rc, out, err = run(w, mode="orca")
check("orca mode: an exited worker, and one with no workspace, do not keep a worktree",
      len(verdict_of(w, out, "merged")) == 1 and verdict_of(w, out, "merged")[0].startswith("remove "), "got %r" % verdict_of(w, out, "merged"))
set_fixture(w, workers=[{"dispatchId": "ctx_live", "workspace": w["ids"]["merged"], "liveness": "live", "state": "ready"}])
rc, out, err = run(w, mode="orca")
check("orca mode: a live worker keeps the worktree, naming it",
      len(verdict_of(w, out, "merged")) == 1 and verdict_of(w, out, "merged")[0].startswith("keep ") and "in use by Orca worker ctx_live" in verdict_of(w, out, "merged")[0],
      "got %r" % verdict_of(w, out, "merged"))
for label, bad in (("terminal list fails", {"terminal_fail": True}), ("worker list fails", {"worker_fail": True})):
    w = reset_world(w_mini, **bad)
    rc, out, err = run(w, "--apply", mode="orca")
    want("orca mode, %s: exit code" % label, rc, 0)
    check("orca mode, %s: not one worktree is removed or sent to orca rm" % label, not rm_calls(w) and not any(ln.startswith("remove ") for ln in out.splitlines()), out[-400:])
    check("orca mode, %s: every worktree is a keep naming the failed question" % label,
          all(len(verdict_of(w, out, n)) == 1 and verdict_of(w, out, n)[0].startswith("keep ")
              and "cannot ask Orca" in verdict_of(w, out, n)[0] for n in MINI_REMOVED),
          "got %r" % {n: verdict_of(w, out, n) for n in MINI_REMOVED})
    check("orca mode, %s: nothing left disk" % label, all(os.path.isdir(p) for p in w["wt"].values()))

# -- Orca pages its answers: a live worker on page 2 keeps the worktree; a list that is cut short keeps every worktree -------
# Seen failing first (orca_users read page 1 only and ignored `truncated`; live Orca: 100 of 614 dispatches, nextCursor set):
#   FAIL worker on page 2 of worker-list: line for merged is a keep naming 'in use by Orca worker ctx_page2' -- got ['remove <path> (feat/merged, PR #11 merged)']
#   FAIL terminal list truncated: every worktree is a keep naming 'cannot ask Orca' -- got ['remove <path> ...']
#   FAIL worker list never ends: ... -- got ['remove <path> ...']
w = reset_world(w_mini)
live = {"dispatchId": "ctx_page2", "workspace": w["ids"]["merged"], "liveness": "live", "state": "ready"}
set_fixture(w, worker_pages=[[{"dispatchId": "ctx_old", "workspace": w["ids"]["merged"], "liveness": "exited"}], [live]])
rc, out, err = run(w, mode="orca")
check("worker on page 2 of worker-list: line for merged is a keep naming 'in use by Orca worker ctx_page2'",
      len(verdict_of(w, out, "merged")) == 1 and "in use by Orca worker ctx_page2" in verdict_of(w, out, "merged")[0], "got %r" % verdict_of(w, out, "merged"))
asks = log(w, "orca.log")
asked = [a for a in asks if a[:2] == ["orchestration", "worker-list"]]
check("worker-list asks only for active terminals and follows the cursor", len(asked) == 2 and all("--terminal-state" in a and a[a.index("--terminal-state") + 1] == "active" for a in asked)
      and asked[1][asked[1].index("--cursor") + 1] == "page1", "calls %r" % asked)
# -- a worker-list without --run covers only the run bound to the terminal: every run is asked for itself ---------------------
# Seen failing first (orca_users asked once with no --run, and a live worker of another run left its worktree free):
#   FAIL worker list scoped to a bound run: line for merged is a keep naming 'in use by Orca worker ctx_other' -- got ['remove <path> (feat/merged, PR #11 merged)']
# Negative control: the same live worker with a list that covers every run (scope all) is found by the one call, so no run is listed.
w = reset_world(w_mini)
other = {"dispatchId": "ctx_other", "workspace": w["ids"]["merged"], "liveness": "live", "state": "ready"}
set_fixture(w, worker_scope="bound", workers=[], runs=[{"id": "run_mine"}, {"id": "run_other"}], workers_by_run={"run_other": [other]})
rc, out, err = run(w, mode="orca")
check("worker list scoped to a bound run: line for merged is a keep naming 'in use by Orca worker ctx_other'",
      len(verdict_of(w, out, "merged")) == 1 and "in use by Orca worker ctx_other" in verdict_of(w, out, "merged")[0], "got %r" % verdict_of(w, out, "merged"))
check("worker list scoped to a bound run: every listed run is asked with --run", sorted(a[a.index("--run") + 1] for a in log(w, "orca.log") if a[:2] == ["orchestration", "worker-list"] and "--run" in a) == ["run_mine", "run_other"])
w = reset_world(w_mini)
other = dict(other, workspace=w["ids"]["merged"])
set_fixture(w, worker_scope="all", workers=[other], runs=[{"id": "run_other"}])
rc, out, err = run(w, mode="orca")
check("worker list over every run: the live worker keeps the worktree with no run listed",
      "in use by Orca worker ctx_other" in " ".join(verdict_of(w, out, "merged")) and not [a for a in log(w, "orca.log") if a[:2] == ["orchestration", "run-list"]])
w = reset_world(w_mini)
set_fixture(w, worker_scope="bound", workers=[], runs=[], workers_by_run={})
rc, out, err = run(w, mode="orca")
check("worker list scoped to a bound run, no other run: not kept for it", len(verdict_of(w, out, "merged")) == 1 and verdict_of(w, out, "merged")[0].startswith("remove "), "got %r" % verdict_of(w, out, "merged"))
for label, bad in (("terminal list truncated", {"terminals_truncated": True}), ("worker list never ends", {"worker_endless": True})):
    w = reset_world(w_mini, **bad)
    rc, out, err = run(w, "--apply", mode="orca")
    check("%s: not one worktree is removed" % label, not rm_calls(w) and not any(ln.startswith("remove ") for ln in out.splitlines()), out[-400:])
    check("%s: every worktree is a keep naming 'cannot ask Orca'" % label,
          all(len(verdict_of(w, out, n)) == 1 and verdict_of(w, out, n)[0].startswith("keep ")
              and "cannot ask Orca" in verdict_of(w, out, n)[0] for n in MINI_REMOVED),
          "got %r" % {n: verdict_of(w, out, n) for n in MINI_REMOVED})
    check("%s: nothing left disk" % label, all(os.path.isdir(p) for p in w["wt"].values()))

# -- hidden throwaway rows: a review clone or a live test's toy repo that Orca still lists after its folder went -------------
# Rows are Orca's `project setups` joined to its `repo list` (hiddenAt) and `project list` (sourceRepoIds). One is deleted with
# `project setup-delete --setup <id> --force --json` only when it is hidden, a legacy-repo, its path is a direct child of
# plasma-review-clones/ or apex-live-*/toy-repo or agy-live-*/toy-repo, its project id is its own (repo:<id>, one source repo, no
# other setup on it), its folder is gone or empty and no Orca terminal or worker is on it.
# Seen failing first (against the script of T1, which never asked for project setups; 12 FAIL lines):
#   FAIL rows: no 'project setups' call and no line for setup clone-a, want 'remove row clone-a (<path>, hidden throwaway)'
# Negative controls, mutants of the finished script (PRUNE_WORKTREES_SCRIPT), each seen to fail this suite and put back:
#   without the project-id check:   FAIL shared project id: setup-delete was called for toy-shared, want no call and a keep naming plasma-setup
#                                   (and: FAIL rows: line for toy-multi is a keep naming 'source repos')
#   without the folder check:       FAIL rows: line for clone-file is a keep naming 'not empty' -- got ['remove row clone-file ...']
#   without the pattern check:      FAIL rows: line for stray is a keep naming 'throwaway pattern' -- got ['remove row stray ...']
#   without the hidden check:       FAIL rows: line for visible is a keep naming 'not hidden' -- got ['remove row visible ...']
#   without the in-use check:       FAIL rows: line for toy-busy is a keep naming 'in use by Orca terminal term_busy' -- got ['remove row toy-busy ...']
ROW_REMOVED = ("clone-a", "toy-gone", "toy-empty")
ROW_KEPT = {"visible": "not hidden", "clone-file": "not empty", "stray": "throwaway pattern", "nested": "throwaway pattern",
            "toy-shared": "plasma-setup", "plasma-setup": "not hidden", "toy-multi": "source repos", "toy-busy": "in use by Orca terminal term_busy",
            "toy-clone": "setup method"}


def rows_world(mini=False):
    w = mini_build() if mini else build()
    tmp = os.path.join(w["top"], "Temp")
    paths = {"clone-a": os.path.join(tmp, "plasma-review-clones", "plasma-aaa111-bbbbbb"),
             "toy-gone": os.path.join(tmp, "apex-live-abc", "toy-repo"),
             "toy-empty": os.path.join(tmp, "agy-live-xyz", "toy-repo"),
             "visible": os.path.join(tmp, "plasma-review-clones", "plasma-visible-cccccc"),
             "clone-file": os.path.join(tmp, "plasma-review-clones", "plasma-file-dddddd"),
             "stray": os.path.join(tmp, "somewhere", "plasma-aaa111-bbbbbb"),
             "nested": os.path.join(tmp, "plasma-review-clones", "a", "b"),
             "toy-shared": os.path.join(tmp, "apex-live-shared", "toy-repo"),
             "plasma-setup": w["wt"]["main"],
             "toy-multi": os.path.join(tmp, "apex-live-multi", "toy-repo"),
             "toy-busy": os.path.join(tmp, "apex-live-busy", "toy-repo"),
             "toy-clone": os.path.join(tmp, "apex-live-clone", "toy-repo")}
    os.makedirs(paths["toy-empty"])
    put(os.path.join(paths["clone-file"], "keep.txt"), "x\n")
    setups, repos, projects = [], [], []
    for sid, path in paths.items():
        hidden = sid not in ("visible", "plasma-setup")
        pid = "github:example/plasma" if sid in ("toy-shared", "plasma-setup") else "repo:" + sid
        setups.append({"id": sid, "projectId": pid, "hostId": "local", "repoId": sid, "path": path, "displayName": "toy-repo",
                       "kind": "git", "setupState": "ready", "setupMethod": "setup-clone" if sid == "toy-clone" else "legacy-repo"})
        repos.append(dict({"id": sid, "path": path, "displayName": "toy-repo", "kind": "git"}, **({"hiddenAt": 1} if hidden else {})))
    for sid in paths:
        if sid not in ("toy-shared", "plasma-setup"):
            projects.append({"id": "repo:" + sid, "displayName": "toy-repo", "kind": "git",
                             "sourceRepoIds": [sid, "other"] if sid == "toy-multi" else [sid]})
    projects.append({"id": "github:example/plasma", "displayName": "plasma", "kind": "git", "sourceRepoIds": ["plasma-setup", "toy-shared"]})
    term = {"handle": "term_busy", "title": "t", "worktreePath": paths["toy-busy"].replace(os.sep, "/"), "orphaned": False, "connected": True}
    set_fixture(w, setups=setups, projects=projects, repos=w["fixture"]["repos"] + repos, terminals=w["fixture"]["terminals"] + [term])
    w["rows"] = paths
    return w


def row_lines(out, sid):
    return [ln for ln in out.splitlines() if ln.startswith(("remove row %s " % sid, "keep row %s " % sid))]


def deletes(w):
    return [a for a in log(w, "orca.log") if a[:2] == ["project", "setup-delete"]]


w = rows_world()
rc, out, err = run(w)
want("rows dry-run: exit code", rc, 0)
check("rows: a 'project setups' call was made", any(a[:2] == ["project", "setups"] for a in log(w, "orca.log")), "orca calls: %r" % log(w, "orca.log"))
for sid in ROW_REMOVED:
    want("rows: line for %s" % sid, row_lines(out, sid), ["remove row %s (%s, hidden throwaway)" % (sid, w["rows"][sid])])
for sid, why in ROW_KEPT.items():
    ls = row_lines(out, sid)
    check("rows: line for %s is a keep naming %r" % (sid, why), len(ls) == 1 and ls[0].startswith("keep row ") and why in ls[0], "got %r" % ls)
check("shared project id: the keep names both setups", any("plasma-setup" in ln and "toy-shared" in ln for ln in row_lines(out, "toy-shared")),
      "got %r" % row_lines(out, "toy-shared"))
check("rows: it says how many it looked at", "looked at %d hidden row(s): %d to remove, %d kept" % (len(w["rows"]), len(ROW_REMOVED), len(w["rows"]) - len(ROW_REMOVED)) in out, out[-600:])
want("rows dry-run: the last line is still the worktree summary", summary(out)[:len("looked at %d worktree(s)" % T)], "looked at %d worktree(s)" % T)
want("rows dry-run: setup-delete never called", deletes(w), [])

rc, out, err = run(w, "--apply")
want("rows apply: exit code", rc, 0)
check("rows apply, none refused: the summary says 0 failed",
      "looked at %d hidden row(s): %d removed, 0 failed, %d kept" % (len(w["rows"]), len(ROW_REMOVED), len(w["rows"]) - len(ROW_REMOVED)) in out, out[-700:])
check("shared project id: setup-delete was called for toy-shared, want no call and a keep naming plasma-setup", not any(a[3] == "toy-shared" for a in deletes(w)))
want("rows apply: setup-delete calls are exactly the removable rows", sorted(a[3] for a in deletes(w)), sorted(ROW_REMOVED))
want("rows apply: each call is `project setup-delete --setup <id> --force --json`", sorted(deletes(w)),
     sorted([["project", "setup-delete", "--setup", sid, "--force", "--json"] for sid in ROW_REMOVED]))
for sid in ROW_REMOVED:
    want("rows apply: line for %s" % sid, row_lines(out, sid), ["remove row %s (%s, hidden throwaway): removed" % (sid, w["rows"][sid])])
check("rows apply: the clone folder with a file is untouched", os.path.isfile(os.path.join(w["rows"]["clone-file"], "keep.txt")))
check("rows apply: the empty folder is not deleted by the script", os.path.isdir(w["rows"]["toy-empty"]))
rc, out, err = run(w)
check("rows: a second run has nothing to remove", all(not ln.startswith("remove row") for ln in out.splitlines()), out[-600:])

w = rows_world(mini=True)
set_fixture(w, delete_fail=["clone-a"])
rc, out, err = run(w, "--apply")
want("rows apply, one delete refused: exit code", rc, 1)
check("rows apply, one delete refused: its line says failed and why", len(row_lines(out, "clone-a")) == 1 and ": failed: " in row_lines(out, "clone-a")[0]
      and "no such setup" not in row_lines(out, "clone-a")[0] and "Re-run with --force" in row_lines(out, "clone-a")[0], "got %r" % row_lines(out, "clone-a"))
# Seen failing first (the failed row was left out of the summary, so removed + kept != looked at):
#   FAIL rows apply, one delete refused: the summary counts removed, failed and kept -- (tail of the output; its line read 'looked at 12 hidden row(s): 2 removed, 9 kept')
check("rows apply, one delete refused: the summary counts removed, failed and kept",
      "looked at %d hidden row(s): %d removed, 1 failed, %d kept" % (len(w["rows"]), len(ROW_REMOVED) - 1, len(w["rows"]) - len(ROW_REMOVED)) in out, out[-700:])
want("rows apply, one delete refused: the others still go", sorted(a[3] for a in deletes(w)), sorted(ROW_REMOVED))

# a row whose repo Orca still lists a worktree of is kept: setup-delete --force would take that worktree's record with it
# Seen failing first (decide_row asked only the setup's own folder):
#   FAIL rows with a listed worktree: line for clone-a is a keep naming 'still lists' -- got ['remove row clone-a (<path>, hidden throwaway)']
# Negative control: the repo's own main worktree row, which Orca lists for every repo (hidden ones too, seen live), keeps nothing.
w = rows_world(mini=True)
lst = w["fixture"]["orca_list"]["worktrees"]
lst.append({"id": "clone-a::x", "path": os.path.join(w["top"], "Temp", "x"), "isMainWorktree": False, "repoId": "clone-a", "branch": "refs/heads/feat/x"})
lst.append({"id": "toy-gone::main", "path": w["rows"]["toy-gone"], "isMainWorktree": True, "repoId": "toy-gone", "branch": "refs/heads/main"})
set_fixture(w, orca_list={"worktrees": lst})
rc, out, err = run(w, "--apply")
check("rows with a listed worktree: line for clone-a is a keep naming 'still lists'",
      len(row_lines(out, "clone-a")) == 1 and row_lines(out, "clone-a")[0].startswith("keep row ") and "still lists" in row_lines(out, "clone-a")[0], "got %r" % row_lines(out, "clone-a"))
want("rows with a listed worktree: setup-delete is not called for it, the main-worktree-only row still goes", sorted(a[3] for a in deletes(w)), sorted(set(ROW_REMOVED) - {"clone-a"}))

# a failed question keeps every row, and says it did not look
w = rows_world(mini=True)
set_fixture(w, rows_fail=True)
rc, out, err = run(w, "--apply")
check("rows, project list fails: no setup-delete", not deletes(w))
check("rows, project list fails: says NOT RUN, NOT ARMED for the rows", any(ln.startswith("NOT RUN, NOT ARMED") and "hidden" in ln for ln in out.splitlines()), out[-600:])
want("rows, project list fails: the worktrees are still looked at", summary(out)[:len("looked at %d worktree(s)" % len(w["wt"]))], "looked at %d worktree(s)" % len(w["wt"]))

# the terminal question failing keeps the rows (Orca cannot say who is on them)
w = rows_world(mini=True)
set_fixture(w, terminal_fail=True)
rc, out, err = run(w, "--apply")
check("rows, terminal list fails: no setup-delete", not deletes(w), "calls %r" % deletes(w))

# -- looking at nothing ------------------------------------------------------------------------------------------
w = reset_world(w_mini, orca_list={"worktrees": [None, 3]}, repos=[])
rc, out, err = run(w)
want("non-empty list, nothing examined: exit code", rc, 1)
w = reset_world(w_mini, orca_list={"worktrees": []}, repos=[])
rc, out, err = run(w)
want("empty list: exit code", rc, 0)
check("empty list: says it looked at 0", "looked at 0 worktree(s)" in out, out)
w = reset_world(w_ro, rm_fail=[], orca_list={"worktrees": []})
rc, out, err = run(w)
want("empty Orca list but a repository: git's own worktrees are still looked at (all but the main one)", summary(out)[:len("looked at %d worktree(s)" % (T - 1))],
     "looked at %d worktree(s)" % (T - 1))

# -- a tool that is missing or broken: NOT RUN, NOT ARMED, 77 -----------------------------------------------------
for label, setup in (
    ("orca missing", lambda w: remove_tool(w, "orca")),
    ("gh missing", lambda w: remove_tool(w, "gh")),
    ("orca list fails", lambda w: set_fixture(w, list_fail=True)),
    ("orca repo list fails", lambda w: set_fixture(w, repo_fail=True)),
    ("orca list is not json", lambda w: set_fixture(w, list_garbage=True)),
):
    w = mini_build()
    setup(w)
    rc, out, err = run(w, "--apply", path=w["fake"])
    want("%s: exit code" % label, rc, 77)
    check("%s: stdout holds 'NOT RUN, NOT ARMED'" % label, "NOT RUN, NOT ARMED" in out, "stdout=%r stderr=%r" % (out, err))
    check("%s: nothing removed" % label, not rm_calls(w))

# -- a lock reason naming a pid out of pid_t's range: the worktree stays locked, and the run does not crash ----------
# CodeRabbit on PR 291: os.kill raised OverflowError, which pid_alive did not catch. Seen red before the fix:
#   FAIL pid_alive(10**20) treats an out-of-range pid as alive -- raised OverflowError: Python int too large to convert to C int
# The liveness question is plasma.sysutil.pid_alive's now, which says an out-of-range pid is not alive: the script must still keep such
# a lock (it names no process it could know is dead), so it never unlocks and removes on that answer.
import importlib.util  # noqa: E402
_spec = importlib.util.spec_from_file_location("prune_worktrees", RUN_SCRIPT)
_mod = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(_mod)
try:
    check("a lock naming pid 10**20 is not stale", _mod.stale_lock("agent (pid %d start 1)" % 10 ** 20) is False)
    check("a lock naming this live process is not stale", _mod.stale_lock("agent (pid %d start 1)" % os.getpid()) is False)
    check("a lock naming a dead process is stale", _mod.stale_lock("agent (pid %d start 1)" % dead_pid()) is True)
    check("a lock with no pid is not stale", _mod.stale_lock("by hand") is False)
except Exception as e:  # noqa: BLE001
    check("stale_lock answers", False, "raised %s: %s" % (type(e).__name__, e))

if LINUX:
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

# -- a program's UTF-8 output is read as UTF-8 whatever the system's default encoding (Windows: cp1252) -------------------
# Seen failing first (run() decoded with the locale: under cp1252 byte 0x8f of U+23F1 is undefined, the reader thread died and stdout was None):
#   FAIL run() under a cp1252 default decodes UTF-8 output: got 'child exited 1: ... TypeError / AttributeError on None stdout'
_child = ("import importlib.util, sys\n"
          "spec = importlib.util.spec_from_file_location('pw', sys.argv[1]); m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)\n"
          "rc, out, err = m.run([sys.executable, '-c', 'import sys; sys.stdout.buffer.write(b\"a\\\\xe2\\\\x8f\\\\xb1b\")'])\n"
          "sys.stdout.buffer.write(('%d|' % rc).encode() + out.encode('utf-8'))\n")
_env = dict(os.environ, PYTHONUTF8="0", PYTHONCOERCECLOCALE="0", LC_ALL="C", PYTHONIOENCODING="utf-8")
_r = subprocess.run([sys.executable, "-X", "utf8=0", "-c", _child, SCRIPT], capture_output=True, env=_env)
check("run() under a cp1252/ascii default decodes UTF-8 output", _r.returncode == 0 and _r.stdout.decode("utf-8") == "0|a\u23f1b",
      "child exited %d: %r %r" % (_r.returncode, _r.stdout[-200:], _r.stderr[-300:]))

if failures:
    for f in failures:
        print("FAIL " + f)
    sys.exit(1)
print("OK: dry-run, apply, late change, bare list, gh failing, zero looked at and 5 NOT RUN cases")
