#!/usr/bin/env python3
"""A disposable clone of one ref, for a reviewer to read (and run tests in) without touching the checkout.

A reviewer must never run in the main checkout, and a linked worktree is no better: it shares `.git/config`
with it (a reviewer's heredoc once overwrote that file). A clone has its own `.git`, and here it also has no
`origin` and no other remote, so `git push` has nowhere to go. (It does not stop `gh pr merge -R`: `gh` does
not need a remote.)

It is the opt-in fallback for a fully isolated review (its own `.git`, no remote). The default is an Orca worktree
(`apex worktree seat`, or `orca worktree create`); a clone made here must not be registered with Orca.

  review_clone.py create REF [--repo PATH] [--root DIR]
      Clone the repository of PATH (default: the one the current directory is in) at REF (a branch, a tag, a
      sha, or a remote-tracking ref such as origin/feat/x), detached, with every remote removed. Prints the
      clone's path alone on stdout (everything else goes to stderr). Exit 0 done, 1 refused or failed.
  review_clone.py cleanup PATH...
  review_clone.py cleanup --all [--root DIR]
      Delete clones this script made. A directory without the marker file `.git/plasma-review-clone` is refused
      (exit 1) and left alone, so a mistyped PATH cannot delete a checkout. `--all` deletes every marked clone
      directly under --root and prints `looked at N clone(s): R removed`.

--root defaults to `plasma-review-clones` in the system temp directory."""
import argparse
import os
import secrets
import stat
import subprocess
import sys
import tempfile

MARKER = "plasma-review-clone"


def default_root():
    return os.path.join(tempfile.gettempdir(), "plasma-review-clones")


def say(msg):
    print(msg, file=sys.stderr)


def clean_env():
    """The environment without any GIT_* variable: GIT_DIR, GIT_WORK_TREE, GIT_INDEX_FILE and the like would
    point a git call at some other repository (once, the source's own)."""
    return {k: v for k, v in os.environ.items() if not k.upper().startswith("GIT_")}


def git(*args, cwd=None):
    r = subprocess.run(["git", *args], cwd=cwd, capture_output=True, text=True, env=clean_env())
    return r.returncode, r.stdout.strip(), r.stderr.strip()


def is_link(path):
    """A symlink or a Windows junction (both are reparse points); never follows it."""
    try:
        st = os.lstat(path)
    except OSError:
        return False
    return stat.S_ISLNK(st.st_mode) or bool(getattr(st, "st_file_attributes", 0) & 0x400)


def _unlink_link(path):
    try:
        os.unlink(path)
    except OSError:
        os.rmdir(path)  # a directory symlink or junction on Windows; removes the link, not its target


def _writable(path, is_dir):
    try:
        os.chmod(path, (os.lstat(path).st_mode | stat.S_IWRITE | stat.S_IREAD | (stat.S_IEXEC if is_dir else 0)) & 0o7777)
    except OSError:
        pass


def force_remove(path):
    """Delete a tree without ever following a link (one inside it is removed as a link), making read-only
    files and directories writable on the way (git's objects are read-only; a 0555 directory cannot be emptied)."""
    if is_link(path):
        _unlink_link(path)
        return
    st = os.lstat(path)
    if stat.S_ISDIR(st.st_mode):
        _writable(path, True)
        for name in os.listdir(path):
            force_remove(os.path.join(path, name))
        os.rmdir(path)
        return
    try:
        os.unlink(path)
    except PermissionError:
        _writable(os.path.dirname(path), True)
        _writable(path, False)
        os.unlink(path)


def clone_problem(path):
    """Why `path` is not a clone this script made, or None. Not a link, its .git not a link, the marker a plain file."""
    if is_link(path):
        return "it is a link"
    if not os.path.isdir(path):
        return "no such directory"
    dotgit = os.path.join(path, ".git")
    if is_link(dotgit) or not os.path.isdir(dotgit):
        return "its .git is missing or a link"
    marker = os.path.join(dotgit, MARKER)
    try:
        if not stat.S_ISREG(os.lstat(marker).st_mode) or is_link(marker):
            return "its marker is not a plain file"
    except OSError:
        return "no .git/%s" % MARKER
    return None


def is_clone(path):
    return clone_problem(path) is None


def remove_all_remotes(repo):
    """Remove every remote of `repo`; returns the names that are still there."""
    code, names, _ = git("remote", cwd=repo)
    for name in names.split():
        git("remote", "remove", name, cwd=repo)
    return git("remote", cwd=repo)[1].split()


def create(ref, repo, root):
    if repo and not os.path.isdir(repo):
        say("not a directory: %s" % repo)
        return 1
    code, top, err = git("rev-parse", "--show-toplevel", cwd=repo or ".")
    if code:
        say("not a git repository: %s" % (repo or os.getcwd()))
        return 1
    code, sha, err = git("rev-parse", "--verify", "--quiet", ref + "^{commit}", cwd=top)
    if code:
        say("unknown ref %r in %s" % (ref, top))
        return 1
    root = os.path.abspath(root or default_root())
    os.makedirs(root, exist_ok=True)
    dest = os.path.join(root, "%s-%s-%s" % (os.path.basename(top), sha[:12], secrets.token_hex(3)))
    try:
        # --no-local: objects travel through the transport, so none is hardlinked to the source and no alternates
        # file is copied (overwriting a hardlinked object once broke the source's own fsck).
        code, _, err = git("clone", "--quiet", "--no-local", "--no-checkout", "--no-tags", top, dest)
        if code:
            say("clone failed: " + err)
            return 1
        # Tags, remote-tracking refs and a detached HEAD are not cloned; fetch them from the source's path (not a
        # remote, so nothing stays configured) so that a commit only they reach still resolves.
        git("fetch", "--quiet", "--no-tags", top, "+refs/tags/*:refs/tags/*", "+refs/remotes/*:refs/remotes/src/*",
            "HEAD", cwd=dest)
        if git("cat-file", "-e", sha + "^{commit}", cwd=dest)[0]:
            git("fetch", "--quiet", "--no-tags", top, sha, cwd=dest)
        if git("cat-file", "-e", sha + "^{commit}", cwd=dest)[0]:
            say("commit %s of %r could not be copied from %s" % (sha[:12], ref, top))
            force_remove(dest)
            return 1
        left = remove_all_remotes(dest)
        if left:
            say("the clone still has a remote (%s); refusing to hand it out" % ", ".join(left))
            force_remove(dest)
            return 1
        code, _, err = git("checkout", "--quiet", "--detach", sha, cwd=dest)
        if code:
            say("checkout failed: " + err)
            force_remove(dest)
            return 1
        with open(os.path.join(dest, ".git", MARKER), "w", encoding="utf-8") as f:
            f.write("source %s\nref %s\nsha %s\n" % (top, ref, sha))
    except BaseException:
        if os.path.lexists(dest):
            force_remove(dest)
        raise
    say("cloned %s at %s (%s), no remote" % (top, ref, sha[:12]))
    print(dest)
    return 0


def cleanup(paths, all_, root):
    if all_:
        if paths:
            say("cleanup --all takes no PATH (got %s); nothing deleted" % ", ".join(paths))
            return 1
        root = os.path.abspath(root or default_root())
        if is_link(root):
            say("refused %s: --root is a link; nothing deleted" % root)
            return 1
        found = []
        if os.path.isdir(root):
            for name in sorted(os.listdir(root)):
                p = os.path.join(root, name)
                if is_clone(p):
                    found.append(p)
        for p in found:
            force_remove(p)
            say("removed " + p)
        say("looked at %d clone(s): %d removed" % (len(found), len(found)))
        return 0
    if not paths:
        say("cleanup needs a PATH or --all")
        return 1
    bad = 0
    for p in paths:
        p = os.path.abspath(p)
        why = clone_problem(p)
        if why:
            say("refused %s: not a review clone (%s); nothing deleted" % (p, why))
            bad = 1
        else:
            force_remove(p)
            say("removed " + p)
    return bad


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    c = sub.add_parser("create")
    c.add_argument("ref")
    c.add_argument("--repo")
    c.add_argument("--root")
    d = sub.add_parser("cleanup")
    d.add_argument("paths", nargs="*")
    d.add_argument("--all", action="store_true")
    d.add_argument("--root")
    a = ap.parse_args(argv)
    if a.cmd == "create":
        return create(a.ref, a.repo, a.root)
    return cleanup(a.paths, a.all, a.root)


if __name__ == "__main__":
    sys.exit(main())
