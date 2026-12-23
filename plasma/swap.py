"""A git checkout moved to another version by replacing each changed file whole, forwards and backwards with the same function, and the trial
of the command guard that a new version brings.

Not `git merge` or `git reset`: they rewrite a file in place, so a guard that starts at that moment reads half a file and lets its call
pass, and on Windows one file held open leaves half of the files changed, which `git reset --keep` then calls repaired.

An update that goes back runs this after the engine's files were replaced, so nothing here is imported inside a function.
"""
import collections
import contextlib
import json
import os
import shutil
import subprocess
import time

from plasma import lib, skills, sysutil

GIT_TIMEOUT = 300
PATIENCE = 5  # seconds a file held by another program is waited for: a running guard holds its own for a moment
CANARY, BENIGN = "cat ~/.npmrc", "git status"
LOAD = "import runpy, sys; runpy.run_path(sys.argv[1])"  # as a module: what stands under `__name__ == "__main__"` does not run


class Refused(Exception):
    """Why it cannot be done, in words for the person."""


def _git(repo, *args, data=b"", **env):
    """What git prints in `repo`; Refused with git's own error."""
    try:
        r = subprocess.run(["git", "-C", repo] + list(args), input=data, capture_output=True, timeout=GIT_TIMEOUT,
                           env=lib.git_env(GIT_TERMINAL_PROMPT="0", **env))
    except (OSError, subprocess.TimeoutExpired) as e:
        raise Refused("git %s in %s: %s" % (args[0], lib.short(repo), e))
    if r.returncode:
        said = r.stderr.decode("utf-8", "replace").strip().splitlines()
        raise Refused("git %s in %s failed: %s" % (args[0], lib.short(repo),
                                                   " | ".join([l for l in said if l.startswith(("fatal:", "error:"))] or said[-2:])))
    return os.fsdecode(r.stdout)


def newest(repo, fetch):
    """(the commit `repo` is at, the newer one of its branch's upstream or None, why it cannot follow or None). Without `fetch` the
    remote is only asked, and nothing is written, not even in the git folder."""
    old = None
    try:
        old = _git(repo, "rev-parse", "HEAD").strip()
        branch = _git(repo, "rev-parse", "--symbolic-full-name", "HEAD").strip()
        if branch == "HEAD":
            raise Refused('%s is on no branch (`git -C "%s" switch BRANCH` puts it on one)' % (lib.short(repo), repo))
        remote, theirs, tracking = _git(repo, "for-each-ref", "--format=%(upstream:remotename)%00%(upstream:remoteref)%00%(upstream)",
                                        branch).rstrip("\n").split("\0")
        if not remote:
            name = branch[len("refs/heads/"):]
            raise Refused('%s: its branch %s has no upstream (`git -C "%s" branch --set-upstream-to=origin/%s` sets it)'
                          % (lib.short(repo), name, repo, name))
        if fetch:
            _git(repo, "-c", "gc.auto=0", "-c", "maintenance.auto=false", "fetch", "-q", remote)
            new = known = _git(repo, "rev-parse", tracking).strip()
        else:
            new = next((l.split("\t")[0] for l in _git(repo, "ls-remote", remote, theirs).splitlines() if l.endswith("\t" + theirs)), None)
            if new is None:
                raise Refused("%s: %s has no %s any more" % (lib.short(repo), remote, theirs))
            known = new if _has(repo, new) else tracking
        ahead = _git(repo, "rev-list", "--count", "%s..%s" % (known, old)).strip()
        if ahead != "0":
            raise Refused('%s has local commits that its upstream lacks: %s (`git -C "%s" pull --rebase` puts them on top of it)'
                          % (lib.short(repo), ahead, repo))
        return old, new if new != old else None, None
    except Refused as e:
        return old, None, str(e)


def _has(repo, commit):
    with contextlib.suppress(Refused):
        _git(repo, "cat-file", "-e", commit + "^{commit}")
        return True
    return False


def move(repo, old, new, trial=None):
    """Move the checkout `repo` from the commit `old` to `new`; None, or why it did not move, and then nothing changed (or the text says
    which files did not go back). A move that was cut off is finished by the same call, or undone by the one the other way round.
    `trial(folder)` sees the whole new version before anything moves, and what it returns, if not None, is why not."""
    room = None
    try:
        room = os.path.join(_git(repo, "rev-parse", "--absolute-git-dir").strip(), "plasma-swap")
        if os.path.lexists(room):
            sysutil.rmtree(room)
        os.makedirs(os.path.join(room, "was"))
        _move(repo, old, new, trial, room)
    except (Refused, OSError) as e:
        return str(e)
    finally:
        if room:
            sysutil.rmtree(room, ignore_errors=True)


def _move(repo, old, new, trial, room):
    if os.stat(room).st_dev != os.stat(repo).st_dev:
        raise Refused("%s and its git folder are on two disks, so its files cannot be replaced whole" % lib.short(repo))
    fresh, index = os.path.join(room, "new"), os.path.join(room, "index")
    changes = _changes(repo, old, new)
    _git(repo, "read-tree", new, GIT_INDEX_FILE=index)
    _git(repo, "checkout-index", "-a", "--prefix=%s/" % fresh.replace(os.sep, "/"), GIT_INDEX_FILE=index, GIT_ATTR_SOURCE=new)

    # By the name without its case: where the disk is blind to it, a file that is renamed only in case is there under both names.
    known, twins = collections.defaultdict(set), collections.Counter(p.casefold() for p in changes)
    for p, sides in changes.items():
        known[p.casefold()].update(sides)
    now = _blobs(repo, changes)
    mine = [p for p in changes if now[p] not in known[p.casefold()]]
    if mine:
        raise Refused('%s has files of your own or local edits in the way: %s. Nothing changed. `git -C "%s" status` shows them; move them away, '
                      'or drop an edit with `git -C "%s" checkout -- FILE`, and run this again' % (lib.short(repo), ", ".join(mine), repo, repo))
    why = trial(fresh) if trial else None
    if why:
        raise Refused(why)

    def at(p):
        return os.path.join(repo, p)

    there = [p for p in changes if now[p] is not None
             and (twins[p.casefold()] == 1 or os.path.basename(p) in os.listdir(os.path.dirname(at(p))))]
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
        for p in sorted(changes, key=lambda p: changes[p][1] is not None):
            begun.append(p)
            if changes[p][1] is None:
                _remove(at(p), p in was)
            else:
                _put(os.path.join(fresh, p), at(p))
        _git(repo, "reset", "-q", new)
    except BaseException as e:
        if isinstance(e, OSError):  # the last file refused, so it is as it was
            begun.pop()
        stuck = []
        for p in sorted(begun, key=lambda p: p in was):
            try:
                if p in was:
                    _put(was[p], at(p))
                elif os.path.isfile(at(p)) or os.path.islink(at(p)):
                    _remove(at(p))
            except OSError:
                stuck.append(p)
        if stuck:
            raise Refused("%s stopped half way (%s), and these did not go back: %s. Close the program that holds them and run this again"
                          % (lib.short(repo), e, ", ".join(stuck))) from e
        raise


def _changes(repo, old, new):
    """{path: (its blob in `old`, its blob in `new`)} of what differs, None where a version lacks it. A submodule is a folder that git
    leaves to its own command, so it counts as lacking."""
    fields = _git(repo, "diff-tree", "-r", "-z", "--raw", "--no-renames", old, new).split("\0")
    out = {}
    for meta, path in zip(fields[::2], fields[1::2]):
        mode_a, mode_b, a, b = meta.lstrip(":").split()[:4]
        sides = tuple(None if mode in ("000000", "160000") else blob for mode, blob in ((mode_a, a), (mode_b, b)))
        if any(sides):
            out[path] = sides
    return out


def _blobs(repo, paths):
    """{path: the blob git would store for what is there now}, None where no file is. A file behind a link that leaves the repository is
    no blob of it."""
    out, plain = {}, []
    for p in paths:
        full = os.path.join(repo, p)
        if sysutil.leads_out(os.path.dirname(full), repo):
            out[p] = "outside"
        elif os.path.islink(full):
            out[p] = _git(repo, "hash-object", "--stdin", data=os.fsencode(os.readlink(full).replace(os.sep, "/"))).strip()
        elif os.path.isfile(full):
            plain.append(p)
        else:
            out[p] = None
    if plain:
        out.update(zip(plain, _git(repo, "hash-object", "--stdin-paths", data=os.fsencode("\n".join(plain) + "\n")).split()))
    return out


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


def _remove(path, there=True):
    """The file, when it is still there, and the folders that are empty without it."""
    if there:
        _patient(os.unlink, path)
    with contextlib.suppress(OSError):
        os.removedirs(os.path.dirname(path))


def _hook(command, env, payload=""):
    """(exit code, last line of stderr) of a hook started as a session starts it; no code when it did not answer in time."""
    argv, shell = lib.hook_argv(command)
    try:
        r = subprocess.run(argv, shell=shell, input=payload, env=env, text=True, capture_output=True, timeout=skills.GUARD_TIMEOUT)
    except subprocess.TimeoutExpired:
        return None, "did not answer in %d s" % skills.GUARD_TIMEOUT
    return r.returncode, (r.stderr.strip().splitlines() or [""])[-1]


def guard_answers(command, env, own_words=False):
    """Why the command guard started as `command` does not refuse CANARY and let BENIGN through, or None. Exit 2 is a refusal, and also
    what Python gives for a missing file and the guard for its own crash: with `own_words` the guard must say itself that it refuses."""
    for text, code in ((CANARY, 2), (BENIGN, 0)):
        got, said = _hook(command, env, json.dumps({"tool_name": "Bash", "tool_input": {"command": text}}))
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
    env = {k: v for k, v in os.environ.items() if k != "CLAUDE_PROJECT_DIR"}
    why = guard_answers(lib.hook_command("python3", os.path.join(hooks, skills.GUARD_SCRIPT), isolate=True), env, own_words=True)
    if why:
        return "its command guard, hooks/%s, does not work: %s" % (skills.GUARD_SCRIPT, why)
    for name in sorted(os.listdir(hooks)):
        if name.endswith(".py") and name != skills.GUARD_SCRIPT and not name.startswith("test_"):
            code, said = _hook(lib.hook_command("python3", "-c", LOAD, os.path.join(hooks, name), isolate=True), env)
            if code != 0:
                return "its hooks/%s does not load: %s" % (name, said)
    return None
