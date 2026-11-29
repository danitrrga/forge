#!/usr/bin/env python3
"""Remove the git worktrees whose pull request is merged, so no agent or bot has to.

Worktrees come from `orca worktree list --json`. One is removed only when ALL hold:
  - it is not the main worktree and its path is inside `<some repo>/.claude/worktrees/`;
  - it has a branch (a detached HEAD or an empty branch is kept: `gh pr list --head "" --state merged` matches
    unrelated merged PRs, and 4 of 9 "merged" hits of one live scan were false for that reason);
  - `git status --porcelain` prints nothing;
  - it is not locked, unless the lock reason ends in `(pid P start T)` and P is not alive (then it is unlocked first);
  - `gh pr list --head <branch> --state merged` returns a PR whose headRefName equals the branch exactly, and
    `gh pr list --head <branch> --state open` returns none (a squash merge leaves the branch no ancestor of the
    default branch, so git ancestry proves nothing).

Dry-run by default: `remove <path> (<branch>, PR #N merged)` or `keep <path>: <reason>` per worktree, then
`looked at N worktree(s): R to remove, K kept`. With --apply each removal is `orca worktree rm --worktree path:<path>
--delete-branch --json` (Orca keeps a branch it cannot prove merged) and its line ends `: removed` or `: failed: <error>`.

Exit 0 done, 1 a removal failed or orca listed worktrees and none could be examined, 77 `NOT RUN, NOT ARMED` (orca or gh
missing, or orca's list failed)."""
import argparse
import json
import os
import re
import shutil
import subprocess
import sys

NOT_RUN = 77
TIMEOUT = 120
LOCK_PID = re.compile(r"\(pid (\d+) start \d+\)\s*$")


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


def under_claude_worktrees(path):
    parts = path.split(os.sep)
    return any(parts[i] == ".claude" and parts[i + 1] == "worktrees" and i + 2 < len(parts) for i in range(len(parts) - 1))


def lock_of(path):
    """None when not locked, else the lock reason ('' for none); raises LookupError when git does not list the path."""
    rc, out, err = run(["git", "-C", path, "worktree", "list", "--porcelain"])
    if rc:
        raise LookupError("git worktree list failed: %s" % err[:200])
    real = os.path.realpath(path)
    for block in out.split("\n\n"):
        lines = block.splitlines()
        if lines and lines[0].startswith("worktree ") and os.path.realpath(lines[0][len("worktree "):]) == real:
            for ln in lines[1:]:
                if ln == "locked" or ln.startswith("locked "):
                    return ln[len("locked "):]
            return None
    raise LookupError("git does not list this path")


def pid_alive(pid):
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    return True


def pr_list(path, branch, state):
    """The PRs gh returns for the head and state, or a string reason when gh failed."""
    rc, out, err = run(["gh", "pr", "list", "--head", branch, "--state", state, "--json", "number,headRefName"], cwd=path)
    if rc:
        return "gh pr list --state %s failed: %s" % (state, (err or out.strip())[:200])
    try:
        prs = json.loads(out)
    except ValueError:
        return "gh pr list --state %s printed no JSON" % state
    return prs if isinstance(prs, list) else "gh pr list --state %s did not print a list" % state


def decide(row):
    """('keep', reason) or ('remove', (branch, pr number, stale_lock))."""
    path = row.get("path")
    if not isinstance(path, str) or not path:
        return "keep", "the entry has no path"
    if row.get("isMainWorktree"):
        return "keep", "main worktree"
    if not under_claude_worktrees(path):
        return "keep", "not under a .claude/worktrees/ folder"
    ref = row.get("branch")
    branch = ref[len("refs/heads/"):] if isinstance(ref, str) and ref.startswith("refs/heads/") else (ref if isinstance(ref, str) else "")
    if not branch:
        return "keep", "no branch (detached HEAD)"
    if not os.path.isdir(path):
        return "keep", "the folder is gone"
    rc, out, err = run(["git", "-C", path, "status", "--porcelain"])
    if rc:
        return "keep", "git status failed: %s" % err[:200]
    if out.strip():
        return "keep", "uncommitted changes"
    stale = False
    try:
        reason = lock_of(path)
    except LookupError as e:
        return "keep", str(e)
    if reason is not None:
        m = LOCK_PID.search(reason)
        if not m or pid_alive(int(m.group(1))):
            return "keep", "locked%s" % (": " + reason if reason else "")
        stale = True
    merged = pr_list(path, branch, "merged")
    if isinstance(merged, str):
        return "keep", merged
    exact = [p for p in merged if isinstance(p, dict) and p.get("headRefName") == branch and isinstance(p.get("number"), int)]
    if not exact:
        seen = ", ".join(str(p.get("headRefName")) for p in merged if isinstance(p, dict))
        return "keep", "no merged PR with head %s%s" % (branch, " (gh returned: %s)" % seen if seen else "")
    open_ = pr_list(path, branch, "open")
    if isinstance(open_, str):
        return "keep", open_
    if open_:
        nums = ", ".join("#%s" % p.get("number") for p in open_ if isinstance(p, dict))
        return "keep", "open PR %s on the branch" % nums
    return "remove", (branch, max(p["number"] for p in exact), stale)


def remove(path, stale):
    """None on success, else the error text."""
    if stale:
        rc, out, err = run(["git", "-C", path, "worktree", "unlock", path])
        if rc:
            return "git worktree unlock failed: %s" % err[:200]
    rc, out, err = run(["orca", "worktree", "rm", "--worktree", "path:" + path, "--delete-branch", "--json"])
    try:
        doc = json.loads(out)
    except ValueError:
        doc = None
    if rc == 0 and not (isinstance(doc, dict) and doc.get("ok") is False):
        return None
    e = doc.get("error") if isinstance(doc, dict) else None
    if isinstance(e, dict):
        e = e.get("message") or e.get("code")
    return str(e or err or out.strip() or "exit %d" % rc)[:300]


def main():
    ap = argparse.ArgumentParser(description="Remove git worktrees whose pull request is merged (dry-run unless --apply).")
    ap.add_argument("--apply", action="store_true", help="remove them; without it only say what would go")
    args = ap.parse_args()
    for tool in ("orca", "gh"):
        if not shutil.which(tool):
            not_run("`%s` is not on PATH" % tool)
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
        branch, number, stale = info
        line = "remove %s (%s, PR #%d merged)" % (path, branch, number)
        to_remove += 1
        if not args.apply:
            print(line)
            continue
        err = remove(path, stale)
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
