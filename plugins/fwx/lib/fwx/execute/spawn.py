"""Where a worker's worktree is made and removed: one decision (`orca` on PATH or not), taken here and nowhere else.

With `orca` on PATH the worktree is an Orca worktree (`orca.worktree_create`): its path and branch are what Orca's reply says, never rebuilt from
the name, since Orca answers `-2` for a taken one. With Orca on PATH and failing nothing is made and the OrcaError (a WaveError) says why; falling
back to git would leave a worktree Orca does not know under a run that expects Orca's. Without `orca` it is a git worktree at
`<main>/.claude/worktrees/<run>-<name>`, as it was before Orca made them.

A record `{path, branch, id, role, unit}` goes into the run's state (`st["worktrees"]`, saved through `save`) before Orca is asked, with no path
yet, so a run cut inside the call leaves a trace and a resume fails closed instead of asking Orca for a second worktree; the path and the id
are written once Orca answered. `id` is Orca's, None for a git worktree, and decides how `remove` removes it.

Imports execute.orca and execute.base.
"""
import os

from fwx import sysutil
from fwx.execute import orca
from fwx.execute.base import WaveError, git, out


def create(st, save, *, main, repo, run, name, sha, branch, role, unit, comment="", parent=None):
    """A worktree of `repo` at `sha` named `name`, on `branch` (detached when None, git only), under the phase worktree `parent` (None: a top-level row):
    its record, kept in `st["worktrees"]`. `main` is the workspace the git fallback puts it under. WaveError when it cannot be made or is not at `sha`."""
    full = out(repo, "rev-parse", "--verify", sha + "^{commit}")
    if not full:
        raise WaveError("%s is not a commit of %s" % (sha, repo))
    rec = {"path": None, "branch": branch, "id": None, "role": role, "unit": unit}
    if sysutil.find_program("orca") is None:
        path = os.path.join(main, ".claude", "worktrees", "%s-%s" % (run, name))
        rec["path"] = os.path.realpath(path)
        st["worktrees"].append(rec)
        save()
        try:
            orca.make_worktree(repo, path, full, branch)
        except WaveError:
            _drop(st, save, rec)
            raise
        return rec
    st["worktrees"].append(rec)
    save()
    try:
        row = orca.worktree_create(repo, name, full, comment, branch, parent)
    except orca.OrcaError:
        _drop(st, save, rec)
        raise
    rec["path"], rec["id"] = os.path.realpath(row["path"]), row["id"]
    got = row.get("branch")
    rec["branch"] = got[len("refs/heads/"):] if isinstance(got, str) and got.startswith("refs/heads/") else got or branch
    save()
    head = out(rec["path"], "rev-parse", "HEAD")
    if head != full:
        try:
            orca.worktree_rm(rec["id"])
        except orca.OrcaError as e:
            raise WaveError("the Orca worktree %s is at HEAD %s, not %s, and could not be removed: %s" % (rec["path"], head, full, e))
        _drop(st, save, rec)
        raise WaveError("the Orca worktree %s was made at HEAD %s, not %s: removed" % (rec["path"], head, full))
    return rec


def _drop(st, save, rec):
    st["worktrees"].remove(rec)
    save()


def remove(rec, repo):
    """Remove the worktree of `rec` and its branch, with no `--force`: an Orca one through `worktree rm --delete-branch`, a git one through `git worktree remove`,
    then `git branch -d` (run in `repo`, the worktree the branch was merged into) of a branch that is still there, since Orca keeps one that is not merged into
    its default branch. WaveError when the worktree could not be removed; the notes (a list, empty when all is gone) say a branch that stayed."""
    if rec.get("id"):
        orca.worktree_rm(rec["id"])
    else:
        r = git(repo, "worktree", "remove", rec["path"])
        if r.returncode:
            raise WaveError("git worktree remove %s failed: %s" % (rec["path"], r.stderr.strip()))
    branch, notes = rec.get("branch"), []
    if branch and git(repo, "show-ref", "--verify", "--quiet", "refs/heads/" + branch).returncode == 0:
        r = git(repo, "branch", "-d", branch)
        if r.returncode:
            notes.append("branch %s kept: %s" % (branch, r.stderr.strip()))
    return notes
