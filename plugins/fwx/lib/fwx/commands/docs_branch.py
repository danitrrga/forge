"""Set a team clone up to keep its `.fwx/` documents on origin's `fwx-docs` branch: `fwx docs branch` (project.docs_branch).

Run once per clone. `.fwx/` becomes a linked worktree of `fwx-docs` where it is (never renamed), hidden from the main checkout by
`/.fwx/` in the clone's own `.git/info/exclude`, locked with the reason `fwx documents`. The lock is the last step, so a run that
stopped earlier leaves a clone `docs_branch.set_up` calls not set up, and the next run finishes it.

Step 1 checks and touches nothing; step 2 (the first clone only) creates `fwx-docs` on origin with one empty commit; step 3 makes
the worktree. A document of the clone that origin's `fwx-docs` lacks stays, for `fwx docs commit`; one whose path origin holds with
other contents is listed and refused, never copied over. Exit 0 done or already set up, 1 a refusal (one line), 2 a usage or
configuration error.
"""
import os
import subprocess
import sys

from fwx import config, docs_branch as db, state
from fwx.commands import state as state_cmd

PROG = "fwx docs branch"
NEW = ".fwx-new"  # where the worktree is added, before its `.git` file moves into `.fwx/`
HELD = 32  # ERROR_SHARING_VIOLATION


def git(main, *args, input=None):
    """git in `main`; (returncode, stdout, the last line of stderr)."""
    try:
        r = subprocess.run(["git", "-C", main] + list(args), capture_output=True, text=True, encoding="utf-8", errors="replace", input=input)
    except OSError as e:
        raise state.StateError("cannot run git (%s)" % e)
    err = r.stderr.strip().splitlines()
    return r.returncode, r.stdout, (err[-1] if err else "")


def held_open(root):
    """Windows: the first path under `root` (`root` included) that another process holds, as git's unlink would find it, or None.
    The probe opens each file and folder with delete access, shared read and write, and closes it at once: error 32 means a
    process holds it without delete sharing (an open file, a folder that is a working directory). Nothing elsewhere holds files."""
    if os.name != "nt":
        return None
    import ctypes
    from ctypes import wintypes
    k32 = ctypes.WinDLL("kernel32", use_last_error=True)
    k32.CreateFileW.restype = wintypes.HANDLE
    k32.CreateFileW.argtypes = [wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD, wintypes.LPVOID, wintypes.DWORD, wintypes.DWORD, wintypes.HANDLE]
    k32.CloseHandle.argtypes = [wintypes.HANDLE]
    invalid = wintypes.HANDLE(-1).value

    def held(path):
        h = k32.CreateFileW("\\\\?\\" + os.path.abspath(path), 0x00010000, 0x3, None, 3, 0x02000000, None)  # DELETE; read|write; OPEN_EXISTING; folders too
        if h == invalid:
            return ctypes.get_last_error() == HELD
        k32.CloseHandle(h)
        return False

    for d, dirs, names in os.walk(root):
        for p in [d] + [os.path.join(d, n) for n in dirs + names]:
            if held(p):
                return p
    return None


def origin_documents(main):
    """{path: blob id} of origin's `fwx-docs` as fetched, {} when it has none."""
    rc, out, _ = git(main, "ls-tree", "-r", "-z", "refs/remotes/origin/" + db.BRANCH)
    docs = {}
    for rec in out.split("\0"):
        meta, _, path = rec.partition("\t")
        if path:
            docs[path] = meta.split()[2]
    return docs


def differing(main, origin):
    """The files under `.fwx/` whose path origin's `fwx-docs` holds with other contents, compared as git hashes them."""
    mine = [p for p in origin if os.path.isfile(os.path.join(main, state.PLAN_DIR, *p.split("/")))]
    if not mine:
        return []
    rc, out, err = git(main, "hash-object", "--stdin-paths", input="\n".join(os.path.join(main, state.PLAN_DIR, *p.split("/")) for p in mine) + "\n")
    if rc:
        raise state.StateError("git hash-object failed: %s" % err)
    return [p for p, h in zip(mine, out.split()) if h != origin[p]]


def refuse(text):
    raise state.StateError(text)


def checks(main):
    """Step 1: everything that can say no, nothing touched. Returns origin's documents and where it keeps them (`db.place`)."""
    if not config.docs_branch(main):
        refuse("project.docs_branch is off: set it true in the project file or the team's shared file, run `forge sync --apply`, then run this again")
    if git(main, "remote", "get-url", "origin")[0]:
        refuse("this clone has no origin: add the team's remote (`git remote add origin <url>`), then run this again")
    default = state_cmd._default_branch(main)
    try:
        where = db.place(main, default)
    except db.FetchError as e:
        refuse("fetch from origin failed (%s): run this again when it is reachable" % e)
    if where == "both":
        refuse("origin keeps .fwx/ on its default branch and on fwx-docs: finish the move in %s, then run this again" % db.SECTION)
    if git(main, "ls-tree", "--name-only", "refs/remotes/origin/" + default, "--", state.PLAN_DIR)[1].strip():
        refuse("origin's default branch still holds .fwx/: move the documents as %s says, then run this again" % db.SECTION)
    if git(main, "ls-tree", "-r", "--name-only", "HEAD", "--", state.PLAN_DIR)[1].strip():
        refuse("this checkout still tracks files under .fwx/: run `git pull` first (the move deletes them), then run this again")
    if git(main, "rev-parse", "-q", "--verify", "refs/heads/" + db.BRANCH)[0] == 0:
        up = "refs/remotes/origin/" + db.BRANCH
        ahead = git(main, "rev-list", "--count", "%s..refs/heads/%s" % (up, db.BRANCH))[1].strip() if git(main, "rev-parse", "-q", "--verify", up)[0] == 0 else "1"
        if ahead != "0":
            refuse("the local %s branch has a commit origin lacks: push or delete it (`git branch -D %s` throws it away), then run this again" % (db.BRANCH, db.BRANCH))
    if os.path.lexists(os.path.join(main, NEW)):
        refuse("something is at %s: remove it (`git worktree remove --force %s` when it is a worktree, else delete it), then run this again" % (NEW, NEW))
    here = db.worktree(main)
    if here and not (here["branch"] == "refs/heads/" + db.BRANCH and here["locked"] is None):
        refuse(".fwx/ is already a worktree that fwx did not make (%s%s): move it away, then run this again"
               % (here["branch"] or "detached", ", locked" if here["locked"] is not None else ""))
    if os.path.isdir(os.path.join(main, state.PLAN_DIR, ".git")):
        refuse(".fwx/.git is a folder, not the file a worktree keeps: move it away, then run this again")
    origin = origin_documents(main)
    clash = differing(main, origin)
    if clash:
        refuse("%s: origin's fwx-docs holds %s with other contents: move %s out of .fwx/, run this again, then merge your change into the copy "
               "that appears there by hand" % (", ".join(clash), "it" if len(clash) == 1 else "them", "it" if len(clash) == 1 else "them"))
    root = os.path.join(main, state.PLAN_DIR)
    path = held_open(root) if os.path.isdir(root) else None
    if path:
        refuse("%s is held open by another process: close what uses it (an editor, a viewer, a shell inside .fwx/), then run this again"
               % os.path.relpath(path, main).replace(os.sep, "/"))
    return origin, where


def create_branch(main):
    """Step 2: origin has no `fwx-docs` and its default branch no `.fwx/`: the first clone pushes one root commit of the empty tree, never forced."""
    rc, tree, err = git(main, "mktree", input="")
    if rc:
        refuse("git mktree failed: %s" % err)
    rc, commit, err = git(main, "commit-tree", tree.strip(), "-m", "fwx documents")
    if rc:
        refuse("git commit-tree failed: %s" % err)
    rc, line = db.remote(main, "push", "-q", "origin", "%s:refs/heads/%s" % (commit.strip(), db.BRANCH))
    if rc:
        if db.remote(main, "ls-remote", "--exit-code", "origin", "refs/heads/" + db.BRANCH)[0] == 0:
            refuse("another clone made fwx-docs on origin first: run this again to set up from it")
        refuse("the push of fwx-docs to origin failed (%s): run this again" % line)
    rc, line = db.remote(main, "fetch", "-q", "origin", "+refs/heads/%s:refs/remotes/origin/%s" % (db.BRANCH, db.BRANCH))
    if rc:
        refuse("fetch from origin failed (%s): run this again" % line)


def hide(main):
    """`/.fwx/` once in the clone's own exclude file, the one every worktree of it reads."""
    rc, path, err = git(main, "rev-parse", "--path-format=absolute", "--git-path", "info/exclude")
    if rc:
        refuse("git rev-parse failed: %s" % err)
    path = path.strip()
    have = ""
    if os.path.exists(path):
        with open(path, encoding="utf-8", errors="replace") as f:
            have = f.read()
    if "/.fwx/" not in have.splitlines():
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "a", encoding="utf-8", newline="\n") as f:
            f.write(("" if not have or have.endswith("\n") else "\n") + "/.fwx/\n")


def step(main, *args, cwd=None):
    rc, _, err = git(cwd or main, *args)
    if rc:
        refuse("git %s failed: %s: run this again" % (args[0], err))


def make_worktree(main):
    """Step 3: the worktree is added at `.fwx-new`, its `.git` file moved into `.fwx/` (made if absent), repaired, filled, locked last.
    A worktree an earlier run left registered at `.fwx/` unlocked is unregistered first without touching its files (delete its `.git`
    file, prune); `git worktree remove --force` would delete the documents the clone has not published."""
    root = os.path.join(main, state.PLAN_DIR)
    hide(main)
    if db.worktree(main):
        try:
            os.remove(os.path.join(root, ".git"))
        except FileNotFoundError:
            pass
        step(main, "worktree", "prune")
    step(main, "worktree", "add", "-q", "--no-checkout", "-B", db.BRANCH, NEW, "refs/remotes/origin/" + db.BRANCH)
    os.makedirs(root, exist_ok=True)
    os.replace(os.path.join(main, NEW, ".git"), os.path.join(root, ".git"))
    os.rmdir(os.path.join(main, NEW))
    step(main, "worktree", "repair", state.PLAN_DIR)
    step(main, "reset", "-q", "--hard", cwd=root)
    step(main, "worktree", "lock", "--reason", db.LOCK_REASON, state.PLAN_DIR)


def run():
    main = config.main_checkout()
    git(main, "worktree", "prune")
    if config.docs_branch(main) and db.set_up(main):
        print("this clone is set up: .fwx/ is a worktree of %s" % db.BRANCH)
        return 0
    origin, where = checks(main)
    if where == "default":
        create_branch(main)
    make_worktree(main)
    lacking = [f[len(state.PLAN_DIR) + 1:] for f in state_cmd.docs_files(main) if f[len(state.PLAN_DIR) + 1:] not in origin]
    print("set up: .fwx/ is a worktree of %s" % db.BRANCH)
    if lacking:
        print("documents origin lacks (%d): %s: run `fwx docs commit` to publish them" % (len(lacking), ", ".join(lacking)))
    return 0


def main(argv):
    if argv:
        sys.stderr.write("%s: takes no arguments (it sets this clone up, once)\n" % PROG)
        return 2
    try:
        return run()
    except state.StateError as e:
        sys.stderr.write("%s: %s\n" % (PROG, str(e).replace("\n", " ")))
        return 1
    except config.ConfigError as e:
        sys.stderr.write("%s: %s\n" % (PROG, str(e).replace("\n", " ")))
        return 2
