"""Where a team project keeps its `.fwx/` documents: on the default branch (part 2) or on origin's `fwx-docs` (`project.docs_branch`).

Three facts, each read in one place:
  - what the team chose: `config.docs_branch()`;
  - where origin keeps the documents: `place()`, origin's refs after a fetch (`fwx-docs` when origin has that branch and the default
    branch holds no `.fwx/`, `default` when it has no `fwx-docs`, `both` when it has the branch and the default branch still holds `.fwx/`);
  - whether this clone is set up: `set_up()`, `.fwx/` a worktree on `fwx-docs` locked with the reason `fwx documents` (the lock is the
    setup's last step, so a half-done clone is not set up).
`disagreement()` is the one line that says they do not fit, or nothing.
"""
import os
import subprocess

from fwx import config, state

BRANCH = "fwx-docs"
LOCK_REASON = "fwx documents"
NET_TIMEOUT_S = 60
SECTION = 'the "Moving the documents" section of docs/agent-guide.md'


class FetchError(state.StateError):
    """origin could not be read; the message is the first line git said."""


def remote(main, *args):
    """git against origin, bounded and never asking for a password; (returncode, the first line it said)."""
    env = dict(os.environ, GIT_TERMINAL_PROMPT="0")
    try:
        r = subprocess.run(["git", "-C", main] + list(args), capture_output=True, text=True, encoding="utf-8", errors="replace",
                           env=env, timeout=NET_TIMEOUT_S)
    except subprocess.TimeoutExpired:
        return 1, "git %s took longer than %d s" % (args[0], NET_TIMEOUT_S)
    lines = (r.stderr.strip() or r.stdout.strip()).splitlines()
    return r.returncode, (lines[-1] if lines else "")


def worktree(main):
    """The `git worktree list --porcelain` record of `.fwx/` ({'branch', 'locked': reason or None}), or None when it is no worktree."""
    here = os.path.normcase(os.path.realpath(os.path.join(main, state.PLAN_DIR)))
    out = state._git(main, "worktree", "list", "--porcelain").stdout
    for block in out.split("\n\n"):
        rec = {}
        for line in block.splitlines():
            key, _, value = line.partition(" ")
            rec[key] = value
        if "worktree" in rec and os.path.normcase(os.path.realpath(rec["worktree"])) == here:
            return {"branch": rec.get("branch", ""), "locked": rec["locked"] if "locked" in rec else None}
    return None


def set_up(main):
    w = worktree(main)
    return bool(w) and w["branch"] == "refs/heads/" + BRANCH and w["locked"] == LOCK_REASON


def place(main, default):
    """After a fetch of origin's default branch (and of `fwx-docs` when origin has it): `fwx-docs`, `default` or `both`."""
    rc, line = remote(main, "ls-remote", "--exit-code", "origin", "refs/heads/" + BRANCH)
    if rc not in (0, 2):  # 2: no such ref
        raise FetchError(line)
    has = rc == 0
    rc, line = remote(main, "fetch", "-q", "origin", default)
    if rc:
        raise FetchError(line)
    if not has:
        return "default"
    rc, line = remote(main, "fetch", "-q", "origin", "+refs/heads/%s:refs/remotes/origin/%s" % (BRANCH, BRANCH))
    if rc:
        raise FetchError(line)
    held = state._git(main, "ls-tree", "--name-only", "refs/remotes/origin/%s" % default, "--", state.PLAN_DIR).stdout.strip()
    return "both" if held else "fwx-docs"


def disagreement(main, default):
    """The one line saying the setting, the clone and origin do not fit, or None. Reads origin (a fetch) only when the clone is not
    already known to be wrong; raises FetchError when origin cannot be read."""
    on = config.docs_branch(main)
    worktree_here = worktree(main)
    if on and not set_up(main):
        return "the documents are on the fwx-docs branch (project.docs_branch) but this clone is not set up: run `fwx docs branch`"
    if not on and worktree_here:
        return ("project.docs_branch is off but .fwx/ is a worktree of the documents branch: follow %s, then run this again" % SECTION)
    where = place(main, default)
    want = BRANCH if on else "default"
    if where == want:
        return None
    return ("origin keeps the documents %s but project.docs_branch says %s: follow %s, then run this again"
            % ("on both branches" if where == "both" else "on " + ("fwx-docs" if where == BRANCH else "the default branch"),
               "fwx-docs" if on else "the default branch", SECTION))
