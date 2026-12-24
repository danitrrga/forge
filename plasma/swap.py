"""A git checkout moved to another version by replacing each changed file whole, forwards and backwards with the same function, and the trial
of the command guard that a new version brings.

Not `git merge` or `git reset`: they rewrite a file in place, so a guard that starts at that moment reads half a file and lets its call
pass, and on Windows one file held open leaves half of the files changed, which `git reset --keep` then calls repaired.

An update that goes back runs this after the engine's files were replaced, so nothing here is imported inside a function.
"""
import contextlib
import json
import os
import shutil
import subprocess
import tempfile
import time

from plasma import lib, skills, sysutil

GIT_TIMEOUT = 300
PATIENCE = 5  # seconds a file held by another program is waited for: a running guard holds its own for a moment
CANARY, BENIGN = "cat ~/.npmrc", "git status"
LOAD = "import runpy, sys; runpy.run_path(sys.argv[1])"  # as a module: what stands under `__name__ == "__main__"` does not run


class Refused(Exception):
    """Why it cannot be done, in words for the person."""


def _git(repo, *args, **env):
    """What git prints in `repo`; Refused with git's own error."""
    try:
        r = subprocess.run(["git", "-C", repo] + list(args), input=b"", capture_output=True, timeout=GIT_TIMEOUT,
                           env=lib.git_env(GIT_TERMINAL_PROMPT="0", **env))
    except (OSError, subprocess.TimeoutExpired) as e:
        raise Refused("git %s in %s: %s" % (args[0], lib.short(repo), e))
    if r.returncode:
        said = r.stderr.decode("utf-8", "replace").strip().splitlines() or ["exit %d" % r.returncode]
        said = [l for l in said if l.startswith(("fatal:", "error:"))] or said[-2:]
        raise Refused("git %s in %s: %s" % (args[0], lib.short(repo), " | ".join(said)))
    return os.fsdecode(r.stdout)


def newest(repo, fetch):
    """(the commit `repo` is at, the newer one of its branch's upstream or None, why it cannot follow or None). Without `fetch` the
    remote is only asked, and nothing is written, not even in the git folder."""
    old = None
    try:
        old = _git(repo, "rev-parse", "HEAD").strip()
        tracking = _git(repo, "rev-parse", "--symbolic-full-name", "@{u}").strip()  # git says it when there is no branch or no upstream
        if fetch:
            _git(repo, "fetch", "-q", "--no-auto-maintenance")
            new = _git(repo, "rev-parse", tracking).strip()
        else:
            branch = _git(repo, "rev-parse", "--symbolic-full-name", "HEAD").strip()
            remote, theirs = _git(repo, "for-each-ref", "--format=%(upstream:remotename) %(upstream:remoteref)", branch).split()
            new = _git(repo, "ls-remote", "--exit-code", remote, theirs).split()[0]
        if _git(repo, "rev-list", tracking + ".." + old):
            raise Refused('%s has local commits that its upstream lacks (`git -C "%s" pull --rebase` puts them on top)' % (lib.short(repo), repo))
        return old, new if new != old else None, None
    except Refused as e:
        return old, None, '%s. `git -C "%s" status` shows where it stands' % (e, repo)


def move(repo, old, new, trial=None):
    """Move the checkout `repo` from the commit `old` to `new`; None, or why it did not move, and then nothing changed (or the text says
    which files did not go back). A move that was cut off is finished by the same call, or undone by the one the other way round.
    `trial(folder)` sees the whole new version before anything moves, and what it returns, if not None, is why not."""
    try:
        with _room(repo) as room:
            _move(repo, old, new, trial, room)
    except (Refused, OSError) as e:
        return str(e)


def left(repo, old, new):
    """The files that `repo` has as `new` has them and not as `old` does: none when it is back at `old`, whatever HEAD says. A file that is
    neither is an edit of the person's."""
    with _room(repo) as room:
        _, _, not_old, not_new = _compare(repo, old, new, os.path.join(room, "index"))
        return sorted(not_old - not_new)


@contextlib.contextmanager
def _room(repo):
    """A folder for the work, inside the git folder so that it is on the same disk."""
    room = os.path.join(_git(repo, "rev-parse", "--absolute-git-dir").strip(), "plasma-swap")
    sysutil.rmtree(room, ignore_errors=True)
    os.makedirs(os.path.join(room, "was"))
    try:
        yield room
    finally:
        sysutil.rmtree(room, ignore_errors=True)


def _compare(repo, old, new, index):
    """(changes, there, not_old, not_new) of the files that differ between the two commits: {path: git's letter}, A for one that only `new` has
    and D for one that only `old` has; the files on disk; and those that are not as `old`, and as `new`, has them. `index` is left at `new`."""
    # A submodule's folder is git's own to move.
    listed = _git(repo, "diff-tree", "-r", "-z", "--name-status", "--no-renames", "--ignore-submodules", old, new).split("\0")
    changes = dict(zip(listed[1::2], listed[::2]))

    here = {p: (st.st_dev, st.st_ino) for p in changes if _is_file(os.path.join(repo, p)) for st in [os.lstat(os.path.join(repo, p))]}
    # A name that changes only its case: a disk blind to case answers for both names with one file, which goes back under the old one.
    goes = {here[p]: p for p in here if changes[p] == "D"}
    comes = {p: goes[here[p]] for p in here if changes[p] == "A" and here[p] in goes}
    twin = {**comes, **{d: a for a, d in comes.items()}}

    differ = []
    for version, lacks in ((old, "A"), (new, "D")):
        _git(repo, "read-tree", version, GIT_INDEX_FILE=index)
        edited = _git(repo, "diff", "-z", "--name-only", GIT_INDEX_FILE=index).split("\0")
        differ.append({p for p in changes if (p in here and p not in twin if changes[p] == lacks else p in edited) or twin.get(p) in edited})
    return changes, [p for p in here if p not in comes], *differ


def _move(repo, old, new, trial, room):
    if os.stat(room).st_dev != os.stat(repo).st_dev:
        raise Refused("%s and its git folder are on two disks, so its files cannot be replaced whole" % lib.short(repo))
    fresh, index = os.path.join(room, "new"), os.path.join(room, "index")
    changes, there, not_old, not_new = _compare(repo, old, new, index)

    def at(p):
        return os.path.join(repo, p)

    # A file is the person's own when it is neither what `old` has there nor what `new` has: a move that was cut off left some of `new`.
    mine = sorted(not_old & not_new | {p for p in changes if sysutil.leads_out(os.path.dirname(at(p)), repo)})
    if mine:
        raise Refused('%s has files of your own or local edits in the way: %s. Nothing changed. `git -C "%s" status` shows them; move them away, '
                      'or drop an edit with `git -C "%s" checkout -- FILE`, and run this again' % (lib.short(repo), ", ".join(mine), repo, repo))
    _git(repo, "checkout-index", "-a", "--prefix=%s/" % fresh.replace(os.sep, "/"), GIT_INDEX_FILE=index, GIT_ATTR_SOURCE=new)
    why = trial(fresh) if trial else None
    if why:
        raise Refused(why)

    for p in there:
        try:
            _patient(os.rename, at(p), at(p))
        except OSError as e:
            raise Refused("%s is held open by another program (%s). Nothing changed. Close that program and run this again" % (at(p), e.strerror))
    was = {p: os.path.join(room, "was", str(n)) for n, p in enumerate(there)}
    for p, copy in was.items():
        shutil.copy2(at(p), copy, follow_symlinks=False)
    begun = []
    try:
        # The deletions first: a file can become a folder, and a folder a file.
        for p in sorted(changes, key=lambda p: changes[p] != "D"):
            begun.append(p)
            if changes[p] == "D":
                _remove(at(p))
            else:
                _put(os.path.join(fresh, p), at(p))
        _git(repo, "reset", "-q", new)
    except BaseException as e:
        if isinstance(e, OSError):  # the last file refused, so it is as it was
            begun.pop()
        stuck = []
        for p in sorted(reversed(begun), key=lambda p: p in was):
            try:
                _put(was[p], at(p)) if p in was else _remove(at(p))
            except OSError:
                stuck.append(p)
        if stuck:
            raise Refused("%s stopped half way (%s), and these did not go back: %s. Close the program that holds them and run this again"
                          % (lib.short(repo), e, ", ".join(stuck))) from e
        raise


def _is_file(path):
    return os.path.isfile(path) or os.path.islink(path)


def _patient(do, *args):
    """do(*args), tried again for PATIENCE seconds while Windows refuses because another program holds the file."""
    end = time.monotonic() + PATIENCE
    while True:
        try:
            return do(*args)
        except PermissionError:
            if not sysutil.WINDOWS or time.monotonic() >= end:
                raise
            time.sleep(0.05)


def _put(src, dst):
    os.makedirs(os.path.dirname(dst), exist_ok=True)
    _patient(os.replace, src, dst)


def _remove(path):
    """The file, when it is still there, and the folders that are empty without it."""
    if _is_file(path):
        _patient(os.unlink, path)
    with contextlib.suppress(OSError):
        os.removedirs(os.path.dirname(path))


def _hook(command, env=None, payload=""):
    """(exit code, last line of stderr) of a hook started as a session starts it; no code when it did not answer in time."""
    argv, shell = lib.hook_argv(command)
    try:
        r = subprocess.run(argv, shell=shell, input=payload, env=env, text=True, capture_output=True, timeout=skills.GUARD_TIMEOUT)
    except subprocess.TimeoutExpired:
        return None, "did not answer in %d s" % skills.GUARD_TIMEOUT
    return r.returncode, (r.stderr.strip().splitlines() or [""])[-1]


def guard_answers(command, env=None, own_words=False):
    """Why the command guard started as `command` does not refuse CANARY and let BENIGN through, or None. Exit 2 is a refusal, and also
    what Python gives for a missing file and the guard for its own crash: with `own_words` the guard must say itself that it refuses.
    Its alert goes to a log folder of its own: a trial is no session's refusal."""
    for text, code in ((CANARY, 2), (BENIGN, 0)):
        with tempfile.TemporaryDirectory(prefix="plasma-guard-trial-", ignore_cleanup_errors=True) as log:
            got, said = _hook(command, dict(os.environ if env is None else env, PLASMA_GUARD_LOG_DIR=log),
                              json.dumps({"tool_name": "Bash", "tool_input": {"command": text}}))
        if got is None:
            return "`%s` %s" % (text, said)
        silent = own_words and code and (not said.startswith("guard_tool_use: BLOCKED") or "the guard crashed" in said)
        if got != code or silent:
            return "`%s` exited %d, want %d%s%s" % (text, got, code, " with the guard's own refusal" if silent else "", ": " + said if said else "")
    return None


def guard_trial(folder):
    """Why the hooks of the version in `folder` would not guard this machine, or None. The command guard answers without a project, so no
    project's own file decides; the other hooks need a world of their own to answer in, so they are only loaded."""
    hooks = os.path.join(folder, "hooks")
    why = guard_answers(lib.hook_command("python3", os.path.join(hooks, skills.GUARD_SCRIPT), isolate=True), own_words=True)
    if why:
        return "the new version's command guard, hooks/%s, does not work: %s" % (skills.GUARD_SCRIPT, why)
    for name in sorted(os.listdir(hooks)):
        if name.endswith(".py") and name != skills.GUARD_SCRIPT and not name.startswith("test_"):
            code, said = _hook(lib.hook_command("python3", "-c", LOAD, os.path.join(hooks, name), isolate=True))
            if code != 0:
                return "the new version's hooks/%s does not load: %s" % (name, said)
    return None
