#!/usr/bin/env python3
"""Remove the git worktrees whose pull request is merged, so no agent or bot has to.

Rows come from `orca worktree list --json` and from `git worktree list` of every repository `orca repo list --json` names, joined
by real path: a worktree only git lists (Orca hides one outside its own folders) is a row too. One is removed only when ALL hold:
  - it is not the main worktree and its real path is under `<that repo's main worktree>/.claude/worktrees/` or under
    `<home>/orca/workspaces/<the main worktree's folder name>/` (where Orca puts the folders it makes);
  - it has a branch (a detached HEAD or an empty branch is kept: `gh pr list --head "" --state merged` matches
    unrelated merged PRs, and 4 of 9 "merged" hits of one live scan were false for that reason);
  - `git status --porcelain --ignored --untracked-files=all --ignore-submodules=none` shows no change, and no ignored
    file outside a short allowlist (generated names such as node_modules/ and *.pyc at any depth, generic names such as
    build/ and dist/ at the top level or next to a package manifest, framework names such as .apex-agent/ and .evidence/ only
    at the top level): `.env`, local databases
    and notes are ignored by git and would go with the folder;
  - it is not locked, unless the lock reason ends in `(pid P start T)` and P is not alive (plasma.sysutil.pid_alive; then it is
    unlocked first, and locked again with the same reason when the removal fails);
  - nothing is using it. On Linux no process has its cwd inside it (a CI runner can sit in a clean, merged worktree for days). On
    Windows and macOS, which have no /proc, `orca terminal list --json` shows no live terminal on it (its PTY connected) and
    `orca orchestration worker-list --json` no live worker of any run (a list scoped to the bound run is repeated per run of
    `run-list`); when either question fails every worktree is kept;
  - `gh pr list --head <branch> --state merged` returns a same-repository PR into the repo's default branch whose
    headRefName equals the branch exactly and whose head commit is HEAD or a descendant of it (a commit after the merge,
    or a reused branch name, keeps it), and `--state open` returns none (a squash merge leaves the branch no ancestor
    of the default branch, so git ancestry of the branch proves nothing).
A worktree with a .gitmodules file is kept. The status and use checks and HEAD run again right before each removal.

Hidden throwaway rows: a project setup Orca still lists after its folder went (a review clone, a live test's toy repository) is
deleted with `orca project setup-delete --setup <id> --force --json`, the one --force of this script (Orca keeps a one-workspace
record after the folder is gone and refuses without it), only when ALL hold: its setup method is legacy-repo and its repo row is
hidden; its path is a direct child of `plasma-review-clones/` or `apex-live-*/toy-repo` or `agy-live-*/toy-repo`; its project id is
its own (`repo:<setup id>`, one source repo, no other setup on that project id: a row that shares one, such as the toy row git
attached to a real project, is kept naming both setups and never deleted); its folder is gone or empty; no Orca terminal or worker
is on it (asked of Orca on every system). Each row says `remove row <id> (<path>, hidden throwaway)` or `keep row <id> (<path>): <why>`,
then `looked at N hidden row(s): R to remove, K kept` (`R removed, F failed, K kept` with --apply) before the worktree summary. A failed Orca question prints `NOT RUN, NOT
ARMED: hidden rows: <why>` and keeps every row. The rows are re-checked right before each deletion.

Dry-run by default: `remove <path> (<branch>, PR #N merged)` or `keep <path>: <reason>` per worktree, then
`looked at N worktree(s): R to remove, K kept`. With --apply a row Orca lists is removed with `orca worktree rm --worktree
id:<row id> --delete-branch --json` (`path:<path>` when the row has no id; Orca keeps a branch it cannot prove merged), a git-only
one with `git worktree remove` (never --force) and `git branch -d` (a branch git will not delete is kept and said so); the line
ends `: removed` or `: failed: <error>`. A process scan that read no cwd at all keeps the worktree. PRUNE_WORKTREES_PROC replaces
/proc for that scan and PRUNE_WORKTREES_PLATFORM names the system whose way of asking applies (tests), each only together with
PRUNE_WORKTREES_TEST=1.

--apply runs only where lib.may_write() allows (rule 1). It refuses a linked worktree, a copy that is not the checkout
the SessionStart hook names, and a toy HOME whose world points outside itself (a project or a WRITE_ENV variable) or holds
the installed checkout: then it exits 1 with the refusal, before orca is called, and removes nothing. A self-contained copy
under a toy HOME passes, and since orca and gh act on the real machine it can remove the same clean merged worktrees the
timer removes.

Exit 0 done, 1 a removal or a row deletion failed, --apply was refused, or orca listed worktrees and none could be examined, 77 `NOT RUN, NOT ARMED` (orca or gh
missing, or orca's worktree or repo list failed)."""
import os, sys
# Run as `python <this file>` the script's own folder is first on sys.path, so a stdlib-named file beside it would run in place of the stdlib's.
# `plasma` is loaded by path from ROOT: neither ROOT nor a `plasma` elsewhere on sys.path is ever imported.
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.realpath(__file__))))
if __name__ == "__main__":
    sys.path[:] = [p for p in sys.path if not (p and os.path.realpath(p) == os.path.dirname(os.path.realpath(__file__)))]
if "plasma" not in sys.modules:
    import importlib.util
    _spec = importlib.util.spec_from_file_location("plasma", os.path.join(ROOT, "plasma", "__init__.py"), submodule_search_locations=[os.path.join(ROOT, "plasma")])
    sys.modules["plasma"] = importlib.util.module_from_spec(_spec)
    _spec.loader.exec_module(sys.modules["plasma"])
import argparse  # noqa: E402
import fnmatch  # noqa: E402
import json  # noqa: E402
import re  # noqa: E402
import subprocess  # noqa: E402
from plasma import lib, sysutil  # noqa: E402

NOT_RUN = 77
TIMEOUT = 120
WORKER_PAGES = 50  # worker-list pages followed before the list counts as cut short (100 dispatches a page, newest first)
PR_FIELDS = "number,headRefName,headRefOid,baseRefName,isCrossRepository"
LOCK_PID = re.compile(r"\(pid (\d+) start \d+\)\s*$")
PID_MAX = 0x7FFFFFFF  # a lock naming more names no process the script could know is dead
# Ignored files that are rebuilt or thrown away; any other ignored file may be the only copy of something.
# Names that only a generator writes match at any depth; generic names (docs/build/, data/target/ may be real content)
# match at the top level and next to a package manifest; the framework's and agents' own files only at the top level.
ANY_DEPTH_DIRS = {"node_modules", "__pycache__", ".pytest_cache", ".mypy_cache", ".ruff_cache", ".turbo", ".next", ".venv"}
ANY_DEPTH_FILES = ("*.tsbuildinfo", "*.pyc")
# Generic names also match below the top level when their parent directory is a package (holds a manifest): plain build output.
GENERIC_DIRS = {"build", "dist", "target", "coverage", ".cache", "venv"}
MANIFESTS = ("package.json", "pyproject.toml", "setup.py", "setup.cfg", "Cargo.toml", "go.mod", "pom.xml", "build.gradle",
             "build.gradle.kts", "composer.json", "Gemfile")
FRAMEWORK_DIRS = {".scratch", ".apex-agent", ".evidence", ".playwright-mcp"}
TOP_LEVEL_PATHS = (".claude/settings.local.json",)  # generated per worktree by the worktree guard
# A throwaway project row's path: a direct child of plasma-review-clones/, or the toy repository of a live test.
THROWAWAY = (re.compile(r"(?:^|/)plasma-review-clones/[^/]+$"), re.compile(r"(?:^|/)(?:apex|agy)-live-[^/]+/toy-repo$"))
DEFAULT_BRANCH = {}  # repo main worktree -> its default branch, or '?<reason>'


def run(argv, cwd=None):
    """(returncode, stdout, stderr); a command that cannot start or times out is (127, '', reason)."""
    exe = sysutil.which(argv[0])  # Windows starts a program by its extension: orca is an orca.cmd or orca.exe
    if not exe:
        return 127, "", "%s: not on PATH" % argv[0]
    try:
        r = subprocess.run([exe] + list(argv[1:]), cwd=cwd, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=TIMEOUT)
    except (OSError, subprocess.TimeoutExpired) as e:
        return 127, "", "%s: %s" % (exe, e)
    return r.returncode, r.stdout, r.stderr.strip()


def not_run(reason):
    print("NOT RUN, NOT ARMED: %s" % reason)
    sys.exit(NOT_RUN)


def orca_result(argv, what):
    """The `result` of an orca --json call. LookupError with the reason when it failed, answered not ok or has no JSON object."""
    rc, out, err = run(["orca"] + argv)
    if rc:
        raise LookupError("`%s` exited %d: %s" % (what, rc, (err or out.strip())[:200]))
    try:
        doc = json.loads(out)
    except ValueError:
        raise LookupError("`%s` printed no JSON" % what)
    if isinstance(doc, dict) and doc.get("ok") is False:
        raise LookupError("`%s` answered not ok: %s" % (what, json.dumps(doc.get("error"))[:200]))
    return doc.get("result") if isinstance(doc, dict) else doc


def orca_list(argv, key, what):
    """The list under `key` of an orca call's result (the result itself when orca answers a bare list); not_run when it failed."""
    try:
        res = orca_result(argv, what)
    except LookupError as e:
        not_run(str(e))
    rows = res.get(key) if isinstance(res, dict) else res
    if not isinstance(rows, list):
        not_run("`%s` has no %s list" % (what, key))
    return rows


def list_worktrees():
    return orca_list(["worktree", "list", "--json"], "worktrees", "orca worktree list --json")


def git_only_rows(orca_rows):
    """Rows for the worktrees git lists in each repository Orca lists and Orca's own list lacks (Orca hides those outside its folders)."""
    repos = orca_list(["repo", "list", "--json"], "repos", "orca repo list --json")
    seen = {os.path.normcase(os.path.realpath(r["path"])) for r in orca_rows if isinstance(r, dict) and isinstance(r.get("path"), str)}
    rows = []
    for repo in repos:
        if not isinstance(repo, dict) or not isinstance(repo.get("path"), str) or not os.path.isdir(repo["path"]):
            continue
        try:
            trees = git_worktrees(repo["path"])
        except LookupError:
            continue  # a folder that is no git repository
        for real, _, branch in trees[1:]:
            if os.path.normcase(real) not in seen:
                seen.add(os.path.normcase(real))
                rows.append({"path": real, "branch": "refs/heads/" + branch if branch else "", "gitOnly": True})
    return rows


def git_worktrees(path):
    """[(realpath, lock reason or None, branch or '')] of the repo `path` belongs to; the first is its main worktree."""
    rc, out, err = run(["git", "-C", path, "worktree", "list", "--porcelain"])
    if rc:
        raise LookupError("git worktree list failed: %s" % err[:200])
    found = []
    for block in out.split("\n\n"):
        lines = block.splitlines()
        if not lines or not lines[0].startswith("worktree "):
            continue
        lock, branch = None, ""
        for ln in lines[1:]:
            if ln == "locked" or ln.startswith("locked "):
                lock = ln[len("locked "):]
            elif ln.startswith("branch refs/heads/"):
                branch = ln[len("branch refs/heads/"):]
        found.append((os.path.realpath(lines[0][len("worktree "):]), lock, branch))
    if not found:
        raise LookupError("git lists no worktree")
    return found


def ignored_ok(p, root):
    comps = [c for c in p.split("/") if c]
    dirs = comps if p.endswith("/") else comps[:-1]
    if any(c in ANY_DEPTH_DIRS for c in dirs):
        return True
    if any(dirs[i] == ".husky" and dirs[i + 1] == "_" for i in range(len(dirs) - 1)):
        return True
    if dirs and dirs[0] in FRAMEWORK_DIRS | GENERIC_DIRS:
        return True
    for i in range(1, len(dirs)):
        if dirs[i] in GENERIC_DIRS and any(os.path.isfile(os.path.join(root, *dirs[:i], m)) for m in MANIFESTS):
            return True
    if p in TOP_LEVEL_PATHS:
        return True
    return not p.endswith("/") and any(fnmatch.fnmatch(comps[-1], pat) for pat in ANY_DEPTH_FILES)


def status_blocker(path):
    """None when the worktree holds nothing a removal would lose, else the reason."""
    rc, out, err = run(["git", "-C", path, "status", "--porcelain", "-z", "--ignored", "--untracked-files=all",
                        "--ignore-submodules=none"])
    if rc:
        return "git status failed: %s" % err[:200]
    recs = out.split("\0")
    offenders, i = [], 0
    while i < len(recs):
        rec = recs[i]
        i += 1
        if len(rec) < 4:
            continue
        if rec[0] in "RC" or rec[1] in "RC":
            i += 1  # the original path of a rename or copy
        if rec.startswith("!! "):
            if not ignored_ok(rec[3:], path):
                offenders.append(rec[3:])
        else:
            return "uncommitted changes"
    if offenders:
        more = " (+%d more)" % (len(offenders) - 3) if len(offenders) > 3 else ""
        return "ignored files outside the allowlist: %s%s" % (", ".join(offenders[:3]), more)
    return None


def use_mode():
    """'proc' where /proc says what runs (Linux), 'orca' elsewhere; PRUNE_WORKTREES_PLATFORM names another system, in tests."""
    plat = os.environ.get("PRUNE_WORKTREES_PLATFORM") if os.environ.get("PRUNE_WORKTREES_TEST") == "1" else None
    return "proc" if (plat or sys.platform).startswith("linux") else "orca"


def in_use(path, fresh=False):
    """None, or why the worktree is in use (or why that cannot be told): the first process whose cwd is inside it on Linux, an Orca
    terminal or worker on it elsewhere. `fresh` asks Orca again instead of reusing its last answer."""
    return in_use_proc(path) if use_mode() == "proc" else in_use_orca(path, fresh)


ORCA_USE = None  # the last answer of orca: [(path, 'Orca terminal T' or 'Orca worker D')], or the reason it could not be had


def orca_users():
    """The places Orca has a live terminal or a live worker, as [(path, who)]; LookupError when it cannot say. A terminal is live as in
    apex's `terminal_alive`: `connected` says so when it is there (a background terminal not adopted by a UI pane is
    `orphaned` with its PTY still connected), else it is live unless orphaned."""
    users = []
    res = orca_result(["terminal", "list", "--json"], "orca terminal list --json")
    terminals = res.get("terminals") if isinstance(res, dict) else None
    if not isinstance(terminals, list):
        raise LookupError("`orca terminal list --json` has no terminals list")
    if res.get("truncated"):
        raise LookupError("`orca terminal list --json` is cut short (%s of %s terminals)" % (len(terminals), res.get("totalCount")))
    for t in terminals:
        if isinstance(t, dict) and isinstance(t.get("worktreePath"), str) and not t.get("exitCause") and (
                t["connected"] is True if "connected" in t else t.get("orphaned") is not True):
            users.append((t["worktreePath"], "Orca terminal %s" % t.get("handle")))
    live, source = worker_users()
    users += live
    if source != "all":  # a list without --run covers only the run bound to the calling terminal: every run is asked for itself
        for run_id in run_ids():
            users += worker_users(run_id)[0]
    return users


def worker_users(run_id=None):
    """([(path, who)] of the live workers, scope source) of `orca orchestration worker-list` for one run or, with none, Orca's default scope."""
    users, source, cursor = [], None, None
    for _ in range(WORKER_PAGES):
        res = orca_result(["orchestration", "worker-list", "--terminal-state", "active", "--json"] + (["--run", run_id] if run_id else [])
                          + (["--cursor", cursor] if cursor else []), "orca orchestration worker-list --json")
        workers = res.get("workers") if isinstance(res, dict) else None
        if not isinstance(workers, list):
            raise LookupError("`orca orchestration worker-list --json` has no workers list")
        if source is None:
            scope = res.get("scope")
            source = scope.get("source") if isinstance(scope, dict) else "unknown"
        for wk in workers:
            if isinstance(wk, dict) and wk.get("liveness") == "live" and isinstance(wk.get("workspace"), str) and "::" in wk["workspace"]:
                users.append((wk["workspace"].split("::", 1)[1], "Orca worker %s" % wk.get("dispatchId")))  # the id is <repo id>::<path>
        cursor = res.get("nextCursor")
        if not cursor:
            return users, source
    raise LookupError("`orca orchestration worker-list --json` still has pages after %d" % WORKER_PAGES)


def run_ids():
    """The ids of every orchestration run Orca lists, following the cursor; LookupError when it cannot say."""
    ids, cursor = [], None
    for _ in range(WORKER_PAGES):
        res = orca_result(["orchestration", "run-list", "--json"] + (["--cursor", cursor] if cursor else []), "orca orchestration run-list --json")
        runs = res.get("runs") if isinstance(res, dict) else None
        if not isinstance(runs, list):
            raise LookupError("`orca orchestration run-list --json` has no runs list")
        ids += [r["id"] for r in runs if isinstance(r, dict) and isinstance(r.get("id"), str)]
        cursor = res.get("nextCursor")
        if not cursor:
            return ids
    raise LookupError("`orca orchestration run-list --json` still has pages after %d" % WORKER_PAGES)


def in_use_orca(path, fresh):
    global ORCA_USE
    if ORCA_USE is None or fresh:
        try:
            ORCA_USE = orca_users()
        except LookupError as e:
            ORCA_USE = str(e)
    if isinstance(ORCA_USE, str):
        return "cannot ask Orca who is using it: %s" % ORCA_USE
    for where, who in ORCA_USE:
        try:
            inside = sysutil.is_inside(where, path)
        except ValueError:
            inside = True  # a path no comparison can be trusted for keeps the worktree
        if inside:
            return "in use by %s" % who
    return None


def in_use_proc(path):
    """None, or `in use by pid P (comm)` for the first process whose cwd is inside the worktree."""
    # The override stands in for /proc only together with the test marker: an empty dir must not switch the check off.
    root = os.environ.get("PRUNE_WORKTREES_PROC", "/proc") if os.environ.get("PRUNE_WORKTREES_TEST") == "1" else "/proc"
    try:
        names = os.listdir(root)
    except OSError as e:
        return "cannot scan processes in %s: %s" % (root, e)
    real, me = os.path.realpath(path), str(os.getpid())
    found, read = None, 0
    for n in sorted((n for n in names if n.isdigit() and n != me), key=int):  # our own cwd is always readable: not a read
        try:
            cwd = os.path.realpath(os.readlink(os.path.join(root, n, "cwd")))
        except OSError:
            continue  # another user's process, or one that just ended
        read += 1
        if found is None and (cwd == real or cwd.startswith(real + os.sep)):
            try:
                with open(os.path.join(root, n, "comm"), encoding="utf-8", errors="replace") as fh:
                    comm = fh.read().strip()
            except OSError:
                comm = "?"
            found = "in use by pid %s (%s)" % (n, comm)
    if found:
        return found
    if not read:
        return "cannot scan processes in %s: no process cwd could be read" % root  # looking at zero is a failure
    return None


def stale_lock(reason):
    """Whether a lock reason ends in `(pid P start T)` of a process that is gone. One naming no pid, or one no process could have, is not."""
    m = LOCK_PID.search(reason or "")
    return bool(m) and 0 < int(m.group(1)) <= PID_MAX and not sysutil.pid_alive(int(m.group(1)))


def pr_list(path, branch, state):
    """The PRs gh returns for the head and state, or a string reason when gh failed."""
    rc, out, err = run(["gh", "pr", "list", "--head", branch, "--state", state, "--json", PR_FIELDS], cwd=path)
    if rc:
        return "gh pr list --state %s failed: %s" % (state, (err or out.strip())[:200])
    try:
        prs = json.loads(out)
    except ValueError:
        return "gh pr list --state %s printed no JSON" % state
    return prs if isinstance(prs, list) else "gh pr list --state %s did not print a list" % state


def default_branch(path, repo):
    """The repo's default branch, asked of gh once per repo; a string starting with '?' is the reason it is unknown."""
    if repo not in DEFAULT_BRANCH:
        rc, out, err = run(["gh", "repo", "view", "--json", "defaultBranchRef", "-q", ".defaultBranchRef.name"], cwd=path)
        DEFAULT_BRANCH[repo] = out.strip() if rc == 0 and out.strip() else \
            "?gh repo view failed: %s" % (err or out.strip() or "no default branch")[:200]
    return DEFAULT_BRANCH[repo]


def head_vs_pr(path, oid):
    """'same', 'behind' (HEAD is an ancestor of the PR head), 'after' (it is not), 'unknown' (git lacks the commit) or
    'invalid' (not a commit id: it never reaches git's argv)."""
    if not re.fullmatch(r"[0-9a-f]{40,64}", oid):
        return "invalid"
    rc, _, _ = run(["git", "-C", path, "cat-file", "-e", oid + "^{commit}"])
    if rc:
        return "unknown"
    rc, head, _ = run(["git", "-C", path, "rev-parse", "HEAD"])
    if rc:
        return "unknown"
    if head.strip() == oid:
        return "same"
    rc, _, _ = run(["git", "-C", path, "merge-base", "--is-ancestor", "HEAD", oid])
    return {0: "behind", 1: "after"}.get(rc, "unknown")


def under(real, root):
    """Whether `real` is below `root`, not `root` itself."""
    return sysutil.canonical(real) != sysutil.canonical(root) and sysutil.is_inside(real, root)


def decide(row):
    """('keep', reason) or ('remove', (branch, pr number, lock reason when stale else None, orca selector or None for a git-only
    row, HEAD, the repo's main worktree))."""
    path = row.get("path")
    if not isinstance(path, str) or not path:
        return "keep", "the entry has no path"
    if row.get("isMainWorktree"):
        return "keep", "main worktree"
    if not os.path.isdir(path):
        return "keep", "the folder is gone"
    try:
        trees = git_worktrees(path)
    except LookupError as e:
        return "keep", str(e)
    repo, real = trees[0][0], os.path.realpath(path)
    roots = (os.path.join(repo, ".claude", "worktrees"),
             os.path.join(os.path.expanduser("~"), "orca", "workspaces", os.path.basename(repo)))
    if not any(under(real, root) for root in roots):
        return "keep", "not under %s or %s" % tuple(r + os.sep for r in roots)
    ref = row.get("branch")
    branch = ref[len("refs/heads/"):] if isinstance(ref, str) and ref.startswith("refs/heads/") else (ref if isinstance(ref, str) else "")
    if not branch:
        return "keep", "no branch (detached HEAD)"
    rc, cur, _ = run(["git", "-C", path, "symbolic-ref", "--short", "HEAD"])
    if rc or cur.strip() != branch:
        return "keep", "branch differs from Orca's"
    why = in_use(path)
    if why:
        return "keep", why
    if os.path.exists(os.path.join(path, ".gitmodules")):
        return "keep", "has submodules"
    why = status_blocker(path)
    if why:
        return "keep", why
    rc, head, err = run(["git", "-C", path, "rev-parse", "HEAD"])
    if rc:
        return "keep", "git rev-parse HEAD failed: %s" % err[:200]
    head = head.strip()
    mine = [lock for p, lock, _ in trees if p == real]
    if not mine:
        return "keep", "git does not list this path"
    stale = None
    if mine[0] is not None:
        if not stale_lock(mine[0]):
            return "keep", "locked%s" % (": " + mine[0] if mine[0] else "")
        stale = mine[0]
    merged = pr_list(path, branch, "merged")
    if isinstance(merged, str):
        return "keep", merged
    exact = [p for p in merged if isinstance(p, dict) and p.get("headRefName") == branch and isinstance(p.get("number"), int)
             and p.get("isCrossRepository") is False]
    if exact:
        base = default_branch(path, repo)
        if base.startswith("?"):
            return "keep", base[1:]
        exact = [p for p in exact if p.get("baseRefName") == base]
    if not exact:
        seen = ", ".join(str(p.get("headRefName")) for p in merged if isinstance(p, dict))
        return "keep", "no merged same-repository PR into the default branch with head %s%s" % (branch, " (gh returned: %s)" % seen if seen else "")
    good, states = [], set()
    for p in exact:
        st = head_vs_pr(path, p["headRefOid"] if isinstance(p.get("headRefOid"), str) else "")
        states.add(st)
        if st in ("same", "behind"):
            good.append(p)
    if not good:
        return "keep", ("PR head not a commit id" if "invalid" in states else
                        "the merged PR's head commit is not known locally" if states == {"unknown"} else "commits after the merged PR")
    open_ = pr_list(path, branch, "open")
    if isinstance(open_, str):
        return "keep", open_
    if open_:
        return "keep", "open PR %s on the branch" % ", ".join("#%s" % p.get("number") for p in open_ if isinstance(p, dict))
    rid = row.get("id")
    selector = None if row.get("gitOnly") else "id:" + rid if isinstance(rid, str) and rid else "path:" + path
    return "remove", (branch, max(p["number"] for p in good), stale, selector, head, repo)


def row_world():
    """(setups, hidden repo ids, projects by id) from Orca's `project setups`, `repo list` and `project list`; LookupError when one fails."""
    setups = orca_result(["project", "setups", "--json"], "orca project setups --json")
    setups = setups.get("setups") if isinstance(setups, dict) else setups
    projects = orca_result(["project", "list", "--json"], "orca project list --json")
    projects = projects.get("projects") if isinstance(projects, dict) else projects
    repos = orca_result(["repo", "list", "--json"], "orca repo list --json")
    repos = repos.get("repos") if isinstance(repos, dict) else repos
    if not all(isinstance(x, list) for x in (setups, projects, repos)):
        raise LookupError("orca's project setups, project list or repo list is not a list")
    hidden = {r.get("id") for r in repos if isinstance(r, dict) and r.get("hiddenAt")}
    return [x for x in setups if isinstance(x, dict) and isinstance(x.get("id"), str)], hidden, \
        {x.get("id"): x for x in projects if isinstance(x, dict)}


def folder_blocker(path):
    """None when the folder is gone or empty, else why not."""
    if not os.path.lexists(path):
        return None
    if not os.path.isdir(path):
        return "its path is a file"
    return "its folder is not empty" if os.listdir(path) else None


def decide_row(setup, setups, hidden, projects, worktrees):
    """('keep', reason) or ('remove', None) for one Orca project setup: a hidden throwaway row whose project id is its own and whose repo Orca lists
    no worktree of but its main one (`worktrees`: Orca's worktree rows)."""
    sid, path, pid = setup["id"], setup.get("path"), setup.get("projectId")
    if setup.get("setupMethod") != "legacy-repo":
        return "keep", "setup method %s is not legacy-repo" % setup.get("setupMethod")
    if setup.get("repoId") not in hidden:
        return "keep", "not hidden"
    if not isinstance(path, str) or not any(pat.search(path.replace("\\", "/").rstrip("/")) for pat in THROWAWAY):
        return "keep", "path matches no throwaway pattern"
    others = [o for o in setups if o is not setup and o.get("projectId") == pid]
    if others:
        return "keep", "shares project id %s with setup %s" % (pid, ", ".join("%s (%s)" % (o["id"], o.get("path")) for o in others))
    if pid != "repo:" + sid:
        return "keep", "project id %s is not its own (repo:%s)" % (pid, sid)
    sources = (projects.get(pid) or {}).get("sourceRepoIds")
    if sources != [setup.get("repoId")]:
        return "keep", "its project has %s source repos, want exactly itself" % (len(sources) if isinstance(sources, list) else "no list of")
    linked = [r.get("path") for r in worktrees if isinstance(r, dict) and r.get("repoId") == setup.get("repoId") and r.get("isMainWorktree") is not True]
    if linked:
        return "keep", "Orca still lists %s of its repo (%s)" % ("a worktree" if len(linked) == 1 else "%d worktrees" % len(linked), ", ".join(map(str, linked[:3])))
    why = folder_blocker(path) or in_use_orca(path, False)
    return ("keep", why) if why else ("remove", None)


def delete_row(sid):
    """The error text, or None when `orca project setup-delete --setup <id> --force --json` removed the row. The one --force of this script:
    Orca keeps a one-workspace record after its folder is gone and refuses without it."""
    try:
        orca_result(["project", "setup-delete", "--setup", sid, "--force", "--json"], "orca project setup-delete")
    except LookupError as e:
        return str(e)
    return None


def changed_since(path, head):
    """The reason the worktree is no longer what decide() saw (a moved HEAD, changes, a process in it), or None."""
    rc, now, _ = run(["git", "-C", path, "rev-parse", "HEAD"])
    if rc or now.strip() != head:
        return "HEAD moved"
    return status_blocker(path) or in_use(path, fresh=True)


def remove(path, selector, stale, repo, branch):
    """(error text or None, note). `stale` is the old lock reason of a dead agent: taken off first, put back on failure. A row Orca
    lists goes through `orca worktree rm`; a git-only one (selector None) through `git worktree remove` and `git branch -d`, never forced."""
    if stale is not None:
        rc, out, err = run(["git", "-C", path, "worktree", "unlock", path])
        if rc:
            return "git worktree unlock failed: %s" % err[:200], ""
    note = ""
    if selector is None:
        rc, out, err = run(["git", "-C", repo, "worktree", "remove", path])
        msg = "git worktree remove failed: %s" % err[:300] if rc else None
        if rc == 0:
            rc, out, err = run(["git", "-C", repo, "branch", "-d", branch])
            note = " (branch %s kept: %s)" % (branch, err[:200]) if rc else ""
    else:
        rc, out, err = run(["orca", "worktree", "rm", "--worktree", selector, "--delete-branch", "--json"])
        try:
            doc = json.loads(out)
        except ValueError:
            doc = None
        if rc == 0 and not (isinstance(doc, dict) and doc.get("ok") is False):
            msg = None
            kept = (doc.get("result") or {}).get("preservedBranch") if isinstance(doc, dict) and isinstance(doc.get("result"), dict) else None
            note = " (branch %s kept)" % kept.get("branchName") if isinstance(kept, dict) else ""
        else:
            e = doc.get("error") if isinstance(doc, dict) else None
            if isinstance(e, dict):
                e = e.get("message") or e.get("code")
            msg = str(e or err or out.strip() or "exit %d" % rc)[:300]
    if msg is not None and stale is not None:
        rc, out, err = run(["git", "-C", path, "worktree", "lock", "--reason", stale, path])
        msg += " (lock restored)" if rc == 0 else " (the lock could NOT be put back: %s)" % err[:200]
    return msg, note


def main():
    ap = argparse.ArgumentParser(description="Remove git worktrees whose pull request is merged (dry-run unless --apply).")
    ap.add_argument("--apply", action="store_true", help="remove them; without it only say what would go")
    args = ap.parse_args()
    for tool in ("orca", "gh"):
        if not sysutil.which(tool):
            not_run("`%s` is not on PATH" % tool)
    if args.apply:
        lib.require_write()  # refuses a linked worktree, another copy, a toy world reaching outside itself: exit 1 naming why
    orca_rows = list_worktrees()
    rows = orca_rows + git_only_rows(orca_rows)
    looked = to_remove = removed = failed = 0
    for row in rows:
        if not isinstance(row, dict):
            continue
        looked += 1
        verdict, info = decide(row)
        path = row.get("path")
        if verdict == "keep":
            print("keep %s: %s" % (path, info))
            continue
        branch, number, stale, selector, head, repo = info
        line = "remove %s (%s, PR #%d merged)" % (path, branch, number)
        if not args.apply:
            to_remove += 1
            print(line)
            continue
        why = changed_since(path, head)
        if why:
            print("keep %s: changed since the check: %s" % (path, why))
            continue
        to_remove += 1
        err, note = remove(path, selector, stale, repo, branch)
        if err is None:
            removed += 1
            print("%s: removed%s" % (line, note))
        else:
            failed += 1
            print("%s: failed: %s" % (line, err))
    row_looked = row_remove = row_failed = 0
    try:
        setups, hidden, projects = row_world()
    except LookupError as e:
        print("NOT RUN, NOT ARMED: hidden rows: %s" % e)
        setups = []
    for setup in setups:
        row_looked += 1
        verdict, why = decide_row(setup, setups, hidden, projects, orca_rows)
        line = "%s row %s (%s%s)" % (verdict, setup["id"], setup.get("path"), ", hidden throwaway" if verdict == "remove" else "")
        if verdict == "keep":
            print("%s: %s" % (line, why))
            continue
        if not args.apply:
            row_remove += 1
            print(line)
            continue
        why = folder_blocker(setup["path"]) or in_use_orca(setup["path"], True)
        if why:
            print("keep row %s (%s): changed since the check: %s" % (setup["id"], setup["path"], why))
            continue
        row_remove += 1
        err = delete_row(setup["id"])
        if err is None:
            print("%s: removed" % line)
        else:
            row_failed += 1
            print("%s: failed: %s" % (line, err))
    if args.apply:
        print("looked at %d hidden row(s): %d removed, %d failed, %d kept" % (row_looked, row_remove - row_failed, row_failed, row_looked - row_remove))
    else:
        print("looked at %d hidden row(s): %d to remove, %d kept" % (row_looked, row_remove, row_looked - row_remove))
    kept = looked - to_remove
    if args.apply:
        print("looked at %d worktree(s): %d removed, %d failed, %d kept" % (looked, removed, failed, kept))
    else:
        print("looked at %d worktree(s): %d to remove, %d kept" % (looked, to_remove, kept))
    if orca_rows and not any(isinstance(r, dict) for r in orca_rows):
        print("orca listed %d entr(ies) and none was a worktree record" % len(orca_rows), file=sys.stderr)
        return 1
    return 1 if failed or row_failed else 0


if __name__ == "__main__":
    sys.exit(main())
