"""Make the worktrees of a phase, the only maker of them: fwx worktree phase --phase DIR [--branch B].

One worktree per distinct repository the phase's parts work in (`part_repos` of `fwx session --json`; the workspace itself when the project has no
`project.repos`), each on the phase branch `fwx/[<subproject>/]<milestone>-<phase>` from the repository's default branch, or on `--branch B` when that
branch exists already (a factory job's). With `orca` on PATH Orca makes a phase branch (`--name`, `--branch`, `--base-branch`, `--no-parent`, `--setup skip`),
and its answer is the truth: path and id are Orca's, and an answer on another branch than the one asked (a taken branch comes back renamed) is removed
and refused. Without `orca`, or for `--branch`, it is the git worktree under `<main>/.claude/worktrees/`. A repository whose branch is already checked out somewhere is
left as it is and reported, so a second call makes nothing; a repository that fails stops the command and leaves the ones already made, which the
next call finds.

Prints one JSON line `{path, branch, id}` per repository, `id` null for a git worktree. Exit 0 done, 1 refused or Orca failed (one line on stderr,
nothing made for the repository that failed), 2 usage or no usable configuration.
"""
import argparse
import json
import os
import sys
from pathlib import Path

from fwx import config, state, sysutil
from fwx.commands import state as phases
from fwx.execute import orca
from fwx.execute.base import WaveError, git

PROG = "fwx worktree phase"


class _Parser(argparse.ArgumentParser):
    def error(self, message):
        sys.stderr.write("%s: %s (%s --help)\n" % (self.prog, message.replace("\n", " "), self.prog))
        sys.exit(2)


def _phase(path):
    """What `part_repos` reads of the phase folder `path`, as `state.resolve` gives it for a bound phase."""
    p = os.path.abspath(path)
    if os.path.basename(os.path.dirname(p)) != "phases":
        raise state.StateError("%s is not a phase folder" % path)
    state.find_phase([p])  # refuses a folder outside the plan or of another teammate
    return {"main_checkout": config.main_checkout(), "phase_dir": p, "milestone": os.path.basename(os.path.dirname(os.path.dirname(p))),
            "subproject": phases._subproject_of(p), "subphases": [str(x) for x in state.subphases(Path(p))]}


def _made(repo, entry, name, branch, comment, existing):
    """Make the worktree of one repository: its `{path, branch, id}`."""
    base = entry["default_branch"]
    if not existing and sysutil.find_program("orca") is not None:  # Orca makes a new branch at a base: it cannot take one that exists, here or only on origin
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


def main(argv):
    p = _Parser(prog="fwx worktree", description=__doc__.strip().splitlines()[0])
    sub = p.add_subparsers(dest="cmd", required=True, metavar="subcommand")
    sp = sub.add_parser("phase", help="make the worktree of each repository of a phase", prog=PROG)
    sp.add_argument("--phase", required=True, help="the phase folder")
    sp.add_argument("--branch", help="an existing branch to check out instead of making the phase branch")
    sp.set_defaults(fn=cmd_phase)
    try:
        a = p.parse_args(argv)
    except SystemExit as e:
        return e.code or 0
    try:
        return a.fn(a)
    except (state.StateError, WaveError) as e:
        sys.stderr.write("%s: %s\n" % (PROG, str(e).replace("\n", " ")))
        return 1
    except config.ConfigError as e:
        sys.stderr.write("%s: %s\n" % (PROG, str(e).replace("\n", " ")))
        return 2
