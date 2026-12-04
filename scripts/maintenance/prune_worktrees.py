#!/usr/bin/env python3
"""Remove the git worktrees whose pull request is merged, so no agent or bot has to.

Worktrees come from `orca worktree list --json`. One is removed only when ALL hold:
  - it is not the main worktree and its real path is under `<that repo's main worktree>/.claude/worktrees/`;
  - it has a branch (a detached HEAD or an empty branch is kept: `gh pr list --head "" --state merged` matches
    unrelated merged PRs, and 4 of 9 "merged" hits of one live scan were false for that reason);
  - `git status --porcelain --ignored --untracked-files=all --ignore-submodules=none` shows no change, and no ignored
    file outside a short allowlist (generated names such as node_modules/ and *.pyc at any depth, generic names such as
    build/ and dist/ at the top level or next to a package manifest, framework names such as .fwx-agent/ and .evidence/ only
    at the top level): `.env`, local databases
    and notes are ignored by git and would go with the folder;
  - it is not locked, unless the lock reason ends in `(pid P start T)` and P is not alive (then it is unlocked first,
    and locked again with the same reason when the removal fails);
  - no process has its cwd inside it (a CI runner can sit in a clean, merged worktree for days);
  - `gh pr list --head <branch> --state merged` returns a same-repository PR into the repo's default branch whose
    headRefName equals the branch exactly and whose head commit is HEAD or a descendant of it (a commit after the merge,
    or a reused branch name, keeps it), and `--state open` returns none (a squash merge leaves the branch no ancestor
    of the default branch, so git ancestry of the branch proves nothing).
A worktree with a .gitmodules file is kept. The status and process checks and HEAD run again right before each removal.

Dry-run by default: `remove <path> (<branch>, PR #N merged)` or `keep <path>: <reason>` per worktree, then
`looked at N worktree(s): R to remove, K kept`. With --apply each removal is `orca worktree rm --worktree id:<row id>
--delete-branch --json` (`path:<path>` when the row has no id; Orca keeps a branch it cannot prove merged) and its line
ends `: removed` or `: failed: <error>`. A process scan that read no cwd at all keeps the worktree. PRUNE_WORKTREES_PROC replaces /proc for that scan (tests),
only together with PRUNE_WORKTREES_TEST=1.

--apply runs only where lib.may_write() allows (rule 1). It refuses a linked worktree, a copy that is not the checkout
the SessionStart hook names, and a toy HOME whose world points outside itself (a project or a WRITE_ENV variable) or holds
the installed checkout: then it exits 1 with the refusal, before orca is called, and removes nothing. A self-contained copy
under a toy HOME passes, and since orca and gh act on the real machine it can remove the same clean merged worktrees the
timer removes.

Exit 0 done, 1 a removal failed, --apply was refused, or orca listed worktrees and none could be examined, 77 `NOT RUN, NOT ARMED` (orca or gh
missing, or orca's list failed)."""
import argparse
import fnmatch
import json
import os
import re
import shutil
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.realpath(__file__)))))
from forge import lib  # noqa: E402

NOT_RUN = 77
TIMEOUT = 120
PR_FIELDS = "number,headRefName,headRefOid,baseRefName,isCrossRepository"
LOCK_PID = re.compile(r"\(pid (\d+) start \d+\)\s*$")
# Ignored files that are rebuilt or thrown away; any other ignored file may be the only copy of something.
# Names that only a generator writes match at any depth; generic names (docs/build/, data/target/ may be real content)
# match at the top level and next to a package manifest; the framework's and agents' own files only at the top level.
ANY_DEPTH_DIRS = {"node_modules", "__pycache__", ".pytest_cache", ".mypy_cache", ".ruff_cache", ".turbo", ".next", ".venv"}
ANY_DEPTH_FILES = ("*.tsbuildinfo", "*.pyc")
# Generic names also match below the top level when their parent directory is a package (holds a manifest): plain build output.
GENERIC_DIRS = {"build", "dist", "target", "coverage", ".cache", "venv"}
MANIFESTS = ("package.json", "pyproject.toml", "setup.py", "setup.cfg", "Cargo.toml", "go.mod", "pom.xml", "build.gradle",
             "build.gradle.kts", "composer.json", "Gemfile")
FRAMEWORK_DIRS = {".scratch", ".fwx-agent", ".evidence", ".playwright-mcp"}
TOP_LEVEL_PATHS = (".claude/settings.local.json",)  # generated per worktree by the worktree guard
DEFAULT_BRANCH = {}  # repo main worktree -> its default branch, or '?<reason>'


def run(argv, cwd=None):
    """(returncode, stdout, stderr); a command that cannot start or times out is (127, '', reason)."""
    try:
        r = subprocess.run(argv, cwd=cwd, capture_output=True, text=True, timeout=TIMEOUT)
    except (OSError, subprocess.TimeoutExpired) as e:
        return 127, "", "%s: %s" % (argv[0], e)
    return r.returncode, r.stdout, r.stderr.strip()


def not_run(reason):
    print("NOT RUN, NOT ARMED: %s" % reason)
    sys.exit(NOT_RUN)


def list_worktrees():
    rc, out, err = run(["orca", "worktree", "list", "--json"])
    if rc:
        not_run("`orca worktree list --json` exited %d: %s" % (rc, (err or out.strip())[:200]))
    try:
        doc = json.loads(out)
    except ValueError:
        not_run("`orca worktree list --json` printed no JSON")
    if isinstance(doc, dict) and doc.get("ok") is False:
        not_run("`orca worktree list --json` answered not ok: %s" % json.dumps(doc.get("error"))[:200])
    res = doc.get("result") if isinstance(doc, dict) else doc
    rows = res.get("worktrees") if isinstance(res, dict) else res
    if not isinstance(rows, list):
        not_run("`orca worktree list --json` has no worktrees list")
    return rows


def git_worktrees(path):
    """[(realpath, lock reason or None)] of the repo `path` belongs to; the first is its main worktree."""
    rc, out, err = run(["git", "-C", path, "worktree", "list", "--porcelain"])
    if rc:
        raise LookupError("git worktree list failed: %s" % err[:200])
    found = []
    for block in out.split("\n\n"):
        lines = block.splitlines()
        if not lines or not lines[0].startswith("worktree "):
            continue
        lock = None
        for ln in lines[1:]:
            if ln == "locked" or ln.startswith("locked "):
                lock = ln[len("locked "):]
        found.append((os.path.realpath(lines[0][len("worktree "):]), lock))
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


def in_use(path):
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


def pid_alive(pid):
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except (PermissionError, OverflowError):
        return True
    return True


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


def decide(row):
    """('keep', reason) or ('remove', (branch, pr number, lock reason when stale else None, orca selector, HEAD))."""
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
    prefix = os.path.join(repo, ".claude", "worktrees") + os.sep
    if not real.startswith(prefix) or len(real) == len(prefix):
        return "keep", "not under %s" % prefix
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
    mine = [lock for p, lock in trees if p == real]
    if not mine:
        return "keep", "git does not list this path"
    stale = None
    if mine[0] is not None:
        m = LOCK_PID.search(mine[0])
        if not m or pid_alive(int(m.group(1))):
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
    return "remove", (branch, max(p["number"] for p in good), stale,
                      "id:" + rid if isinstance(rid, str) and rid else "path:" + path, head)


def changed_since(path, head):
    """The reason the worktree is no longer what decide() saw (a moved HEAD, changes, a process in it), or None."""
    rc, now, _ = run(["git", "-C", path, "rev-parse", "HEAD"])
    if rc or now.strip() != head:
        return "HEAD moved"
    return status_blocker(path) or in_use(path)


def remove(path, selector, stale):
    """None on success, else the error text. `stale` is the old lock reason of a dead agent: taken off first, put back on failure."""
    if stale is not None:
        rc, out, err = run(["git", "-C", path, "worktree", "unlock", path])
        if rc:
            return "git worktree unlock failed: %s" % err[:200]
    rc, out, err = run(["orca", "worktree", "rm", "--worktree", selector, "--delete-branch", "--json"])
    try:
        doc = json.loads(out)
    except ValueError:
        doc = None
    if rc == 0 and not (isinstance(doc, dict) and doc.get("ok") is False):
        return None
    e = doc.get("error") if isinstance(doc, dict) else None
    if isinstance(e, dict):
        e = e.get("message") or e.get("code")
    msg = str(e or err or out.strip() or "exit %d" % rc)[:300]
    if stale is not None:
        rc, out, err = run(["git", "-C", path, "worktree", "lock", "--reason", stale, path])
        msg += " (lock restored)" if rc == 0 else " (the lock could NOT be put back: %s)" % err[:200]
    return msg


def main():
    ap = argparse.ArgumentParser(description="Remove git worktrees whose pull request is merged (dry-run unless --apply).")
    ap.add_argument("--apply", action="store_true", help="remove them; without it only say what would go")
    args = ap.parse_args()
    for tool in ("orca", "gh"):
        if not shutil.which(tool):
            not_run("`%s` is not on PATH" % tool)
    if args.apply:
        lib.require_write()  # refuses a linked worktree, another copy, a toy world reaching outside itself: exit 1 naming why
    rows = list_worktrees()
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
        branch, number, stale, selector, head = info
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
        err = remove(path, selector, stale)
        if err is None:
            removed += 1
            print("%s: removed" % line)
        else:
            failed += 1
            print("%s: failed: %s" % (line, err))
    kept = looked - to_remove
    if args.apply:
        print("looked at %d worktree(s): %d removed, %d failed, %d kept" % (looked, removed, failed, kept))
    else:
        print("looked at %d worktree(s): %d to remove, %d kept" % (looked, to_remove, kept))
    if rows and not looked:
        print("orca listed %d entr(ies) and none was a worktree record" % len(rows), file=sys.stderr)
        return 1
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
