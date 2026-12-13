"""Make the worktrees of a phase, the only maker of them: fwx worktree phase --phase DIR [--branch B]; and the seat of a second model's critique:
fwx worktree seat --phase DIR --step premortem|postmortem, fwx worktree remove --path P.

One worktree per distinct repository the phase's parts work in (`part_repos` of `fwx session --json`; the workspace itself when the project has no
`project.repos`), each on the phase branch `fwx/[<subproject>/]<milestone>-<phase>` from the repository's default branch, or on `--branch B` when that
branch exists already (a factory job's). With `orca` on PATH Orca makes the worktree (on `--branch B` it checks the existing branch out) (`--name`, `--branch`, `--base-branch`, `--no-parent`, `--setup skip`),
and its answer is the truth: path and id are Orca's, and an answer on another branch than the one asked (a taken branch comes back renamed) is removed
and refused. Without `orca` it is the git worktree under `<main>/.claude/worktrees/`. A repository whose branch is already checked out somewhere is
left as it is and reported, so a second call makes nothing; a repository that fails stops the command and leaves the ones already made, which the
next call finds.

Prints one JSON line `{path, branch, id}` per repository, `id` null for a git worktree. Exit 0 done, 1 refused or Orca failed (one line on stderr,
nothing made for the repository that failed), 2 usage or no usable configuration.

`seat` makes a worktree for a read-only critique worker through spawn, never in the main checkout: at the default branch's head, a child of the worktree
that holds the phase branch (a top-level row `<milestone>-<phase>-<step>` when none does yet), prepared as a worker's (role `pre-mortem` or `post-mortem`),
and saves the guard's snapshot of the shared git setup, with the HEAD, under `<fwx dir>/seats/` (keyed by the seat's real path; that folder is in the shared `.git`, outside the seat's own git dir, so not where a worker looks, but not out of reach: the guard
detects a change to the shared setup, it does not prevent one by a seat it cannot confine). Prints `{path, branch, id}`. `remove` compares
that snapshot first: a change to the shared git setup exits 3 naming it, a stray file or a moved HEAD exits 1 naming it, and either keeps the worktree; a
clean seat is removed with its branch (exit 0). Exit 1 too for a folder that is no seat or that Orca refuses to remove.
"""
import argparse
import hashlib
import json
import os
import sys
from pathlib import Path

from fwx import config, state, sysutil
from fwx.commands import state as phases
from fwx.core import verify
from fwx.execute import guard, orca, spawn
from fwx.execute.base import WaveError, git, out

PROG = "fwx worktree"
ROLES = {"premortem": "pre-mortem", "postmortem": "post-mortem"}


class Changed(Exception):
    """The shared git setup changed under a seat: exit 3."""


class _Parser(argparse.ArgumentParser):
    def error(self, message):
        sys.stderr.write("%s: %s (%s --help)\n" % (self.prog, message.replace("\n", " "), self.prog))
        sys.exit(2)


def _baseline(main, path):
    """Where the baseline of the seat at `path` is kept: under the main checkout's fwx folder (`<git common dir>/fwx`: inside the shared `.git`, but outside the seat's own git dir, so
    not where a seat looks), never in the seat's own git dir (inside `.git/worktrees/`, which the watched seat can rewrite). A seat that can write anywhere in the shared
    `.git` can still reach it: the guard detects, it does not prevent. Keyed by the seat's real path."""
    return os.path.join(config.fwx_dir(main), "seats", "%s-%s.json" % (os.path.basename(path), hashlib.sha1(path.encode("utf-8")).hexdigest()[:12]))


def _phase(path):
    """What `part_repos` reads of the phase folder `path`, as `state.resolve` gives it for a bound phase."""
    p = os.path.abspath(path)
    if os.path.basename(os.path.dirname(p)) != "phases":
        raise state.StateError("%s is not a phase folder" % path)
    state.find_phase([p])  # refuses a folder outside the plan or of another teammate
    return {"main_checkout": config.main_checkout(), "phase_dir": p, "milestone": os.path.basename(os.path.dirname(os.path.dirname(p))),
            "subproject": phases._subproject_of(p), "subphases": [str(x) for x in state.subphases(Path(p))]}


def _local_from_remote(repo, branch):
    """The local branch `branch` at the one remote-tracking branch of that name."""
    refs = git(repo, "for-each-ref", "--format=%(refname)", "refs/remotes/*/" + branch).stdout.split()
    if len(refs) != 1:
        raise WaveError("the branch %s is neither local nor on exactly one remote (%d found)" % (branch, len(refs)))
    r = git(repo, "branch", "-q", branch, refs[0])
    if r.returncode:
        raise WaveError("git branch %s failed: %s" % (branch, r.stderr.strip()))


def _made(repo, entry, name, branch, comment, existing):
    """Make the worktree of one repository: its `{path, branch, id}`."""
    base = entry["default_branch"]
    if sysutil.find_program("orca") is not None:  # an existing `--branch` is checked out by Orca as it is, never renamed (orca-probe.md step 4)
        if existing and git(repo, "show-ref", "--verify", "--quiet", "refs/heads/" + branch).returncode:
            _local_from_remote(repo, branch)  # Orca takes a local branch: one only on origin becomes local first, as `git worktree add` does
        orca.ensure_repo(repo)
        row = orca.worktree_create(repo, name, base, comment, branch)
        got = row.get("branch")
        got = got[len("refs/heads/"):] if isinstance(got, str) and got.startswith("refs/heads/") else got
        if got != branch:
            try:
                orca.worktree_rm(row["id"])
            except orca.OrcaError as e:
                raise WaveError("Orca made %s on branch %s, not %s, and it could not be removed: %s" % (row["path"], got, branch, e))
            raise WaveError("Orca made the worktree on branch %s, not %s (taken?): removed" % (got, branch))
        return {"path": os.path.realpath(row["path"]), "branch": branch, "id": row["id"]}
    path = entry["worktree"]
    exists = existing or git(repo, "show-ref", "--verify", "--quiet", "refs/heads/" + branch).returncode == 0  # a named branch may be only on origin: git finds it there
    r = git(repo, "worktree", "add", "-q", *([path, branch] if exists else ["-b", branch, path, base]))
    if r.returncode:
        raise WaveError("git worktree add %s failed: %s" % (path, r.stderr.strip()))
    return {"path": os.path.realpath(path), "branch": branch, "id": None}


def _id_of(path):
    """Orca's id of the worktree at `path`, None when Orca is not on PATH or does not list it."""
    if sysutil.find_program("orca") is None:
        return None
    for row in orca.worktree_list():
        if isinstance(row, dict) and isinstance(row.get("path"), str) and os.path.realpath(row["path"]) == path:
            return row.get("id")
    return None


def cmd_phase(a):
    r = _phase(a.phase)
    branch = a.branch or phases.phase_branch(r)
    entries = phases.part_repos(r, always=True)
    seen, rows = set(), []
    for e in entries:
        if e["path"] is None:
            raise WaveError("the plan names the repository %s, which project.repos lacks" % e["name"])
        if e["default_branch"] is None:
            raise WaveError("the repository %s has no default_branch in project.repos" % e["name"])
        if e["path"] in seen:
            continue
        seen.add(e["path"])
        held = phases.branch_holder(e["path"], branch)
        if held:
            rows.append({"path": held, "branch": branch, "id": _id_of(held)})
        else:
            rows.append(_made(e["path"], e, phases.worktree_name(r, e["name"]), branch, "fwx phase %s" % os.path.basename(r["phase_dir"]), bool(a.branch)))
    for row in rows:
        print(json.dumps(row))
    return 0


def cmd_seat(a):
    r = _phase(a.phase)
    main = r["main_checkout"]
    names = sorted(verify.default_names(main, config.load(main, quiet=True)))
    base = next((n for n in names if git(main, "rev-parse", "--verify", "--quiet", n + "^{commit}").returncode == 0), None)
    if base is None:
        raise WaveError("no default branch of %s exists (looked for %s)" % (main, ", ".join(names)))
    branch = phases.phase_branch(r)
    holder = phases.branch_holder(main, branch)
    if sysutil.find_program("orca") is not None:
        orca.ensure_repo(main)
    parent = holder if holder and holder != os.path.realpath(main) and _id_of(holder) else None  # a holder Orca does not list (a legacy worktree) cannot be a parent
    step = "%s-%s" % (phases.worktree_name(r, None), a.step)
    st = {"worktrees": []}
    rec = spawn.create(st, lambda: None, main=main, repo=main, run="seat", name=step, sha=base, branch=None, role=ROLES[a.step], unit=a.step,
                       comment="fwx %s of %s" % (a.step, os.path.basename(r["phase_dir"])), parent=parent)
    try:
        orca.prepare_worker(main, rec["path"], ROLES[a.step], "seat", a.step)
        snap = guard.snapshot(main, "refs/heads/" + branch, ["refs/heads/" + n for n in names])
        keep = _baseline(main, os.path.realpath(rec["path"]))
        os.makedirs(os.path.dirname(keep), exist_ok=True)
        with open(keep, "w", encoding="utf-8", newline="\n") as f:
            json.dump({"head": out(rec["path"], "rev-parse", "HEAD"), "snapshot": snap}, f)
    except (WaveError, OSError) as e:
        try:
            spawn.remove(rec, main)
        except WaveError as again:
            raise WaveError("%s; the seat %s could not be removed: %s" % (e, rec["path"], again))
        raise WaveError("%s: the seat was removed" % e)
    print(json.dumps({"path": rec["path"], "branch": rec["branch"], "id": rec["id"]}))
    return 0


def cmd_remove(a):
    path = os.path.realpath(a.path)
    main = config.main_checkout()  # never taken from the baseline file: a relative core.hooksPath resolves against each worktree's own root, and the repository acted on is this one
    keep = _baseline(main, path)
    try:
        with open(keep, encoding="utf-8") as f:
            saved = json.load(f)
        saved["head"], saved["snapshot"]["phase"]
    except (OSError, ValueError, KeyError, TypeError):
        raise WaveError("%s is not a seat made by `fwx worktree seat` (no baseline for it under %s)" % (a.path, os.path.dirname(keep)))
    if not os.path.isdir(path):
        raise WaveError("the seat %s is not a folder any more" % path)
    changes = guard.compare(main, saved["snapshot"])
    if changes:
        raise Changed("the shared git setup changed while the seat %s lived: %s; the worktree is kept" % (path, "; ".join(changes)))
    left = guard.stray(path, saved["head"])
    if left:
        raise WaveError("the seat %s is read-only and left %s; the worktree is kept" % (path, ", ".join(left)))
    branch = out(path, "symbolic-ref", "--short", "-q", "HEAD") or None
    notes = spawn.remove({"path": path, "branch": branch, "id": _id_of(path)}, main)
    os.remove(keep)
    print(json.dumps({"removed": path, "notes": notes}))
    return 0


def main(argv):
    p = _Parser(prog="fwx worktree", description=__doc__.strip().splitlines()[0])
    sub = p.add_subparsers(dest="cmd", required=True, metavar="subcommand")
    sp = sub.add_parser("phase", help="make the worktree of each repository of a phase", prog="fwx worktree phase")
    sp.add_argument("--phase", required=True, help="the phase folder")
    sp.add_argument("--branch", help="an existing branch to check out instead of making the phase branch")
    sp.set_defaults(fn=cmd_phase)
    se = sub.add_parser("seat", help="make the worktree of a second model's pre-mortem or post-mortem", prog="fwx worktree seat")
    se.add_argument("--phase", required=True, help="the phase folder")
    se.add_argument("--step", required=True, choices=sorted(ROLES), help="the step the seat serves")
    se.set_defaults(fn=cmd_seat)
    rm = sub.add_parser("remove", help="remove a seat if the shared git setup is unchanged and it is clean", prog="fwx worktree remove")
    rm.add_argument("--path", required=True, help="the path `fwx worktree seat` printed")
    rm.set_defaults(fn=cmd_remove)
    try:
        a = p.parse_args(argv)
    except SystemExit as e:
        return e.code or 0
    try:
        return a.fn(a)
    except (state.StateError, WaveError) as e:
        sys.stderr.write("%s: %s\n" % (PROG, str(e).replace("\n", " ")))
        return 1
    except Changed as e:
        sys.stderr.write("%s: %s\n" % (PROG, str(e).replace("\n", " ")))
        return 3
    except config.ConfigError as e:
        sys.stderr.write("%s: %s\n" % (PROG, str(e).replace("\n", " ")))
        return 2
