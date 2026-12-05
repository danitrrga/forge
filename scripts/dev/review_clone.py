#!/usr/bin/env python3
"""A disposable clone of one ref, for a reviewer to read (and run tests in) without touching the checkout.

A reviewer must never run in the main checkout, and a linked worktree is no better: it shares `.git/config`
with it (a reviewer's heredoc once overwrote that file). A clone has its own `.git`, and here it also has no
`origin` and no other remote, so `git push` has nowhere to go. (It does not stop `gh pr merge -R`: `gh` does
not need a remote.)

  review_clone.py create REF [--repo PATH] [--root DIR]
      Clone the repository of PATH (default: the one the current directory is in) at REF (a branch, a tag, a
      sha, or a remote-tracking ref such as origin/feat/x), detached, with every remote removed. Prints the
      clone's path alone on stdout (everything else goes to stderr). Exit 0 done, 1 refused or failed.
  review_clone.py cleanup PATH...
  review_clone.py cleanup --all [--root DIR]
      Delete clones this script made. A directory without the marker file `.git/forge-review-clone` is refused
      (exit 1) and left alone, so a mistyped PATH cannot delete a checkout. `--all` deletes every marked clone
      directly under --root and prints `looked at N clone(s): R removed`.

--root defaults to `forge-review-clones` in the system temp directory."""
import argparse
import os
import secrets
import shutil
import stat
import subprocess
import sys
import tempfile

MARKER = "forge-review-clone"


def default_root():
    return os.path.join(tempfile.gettempdir(), "forge-review-clones")


def say(msg):
    print(msg, file=sys.stderr)


def git(*args, cwd=None):
    r = subprocess.run(["git", *args], cwd=cwd, capture_output=True, text=True)
    return r.returncode, r.stdout.strip(), r.stderr.strip()


def force_remove(path):
    """rmtree that also deletes read-only files (git's object files are read-only on Windows)."""
    def onerror(func, p, _exc):
        os.chmod(p, stat.S_IWRITE)
        func(p)
    shutil.rmtree(path, onerror=onerror)


def is_clone(path):
    return os.path.isfile(os.path.join(path, ".git", MARKER))


def create(ref, repo, root):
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
        code, _, err = git("clone", "--quiet", "--no-checkout", "--no-tags", top, dest)
        if code:
            say("clone failed: " + err)
            return 1
        # A ref that exists only as a remote-tracking ref of the source is not cloned: fetch it from the
        # source's path (not a remote, so nothing is left configured).
        if git("cat-file", "-e", sha + "^{commit}", cwd=dest)[0]:
            git("fetch", "--quiet", "--no-tags", top, "+refs/remotes/*:refs/remotes/src/*", cwd=dest)
        if git("cat-file", "-e", sha + "^{commit}", cwd=dest)[0]:
            say("commit %s of %r is not reachable from a branch or remote-tracking ref of %s" % (sha[:12], ref, top))
            force_remove(dest)
            return 1
        code, _, err = git("remote", "remove", "origin", cwd=dest)
        if code:
            say("could not remove origin: " + err)
            force_remove(dest)
            return 1
        code, remotes, _ = git("remote", cwd=dest)
        if code or remotes:
            say("the clone still has a remote (%s); refusing to hand it out" % remotes.replace("\n", ", "))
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
        if os.path.isdir(dest):
            force_remove(dest)
        raise
    say("cloned %s at %s (%s), no remote" % (top, ref, sha[:12]))
    print(dest)
    return 0


def cleanup(paths, all_, root):
    if all_:
        root = os.path.abspath(root or default_root())
        found = []
        if os.path.isdir(root):
            for name in sorted(os.listdir(root)):
                p = os.path.join(root, name)
                if os.path.isdir(p) and is_clone(p):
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
        if not os.path.isdir(p):
            say("refused %s: no such directory" % p)
            bad = 1
        elif not is_clone(p):
            say("refused %s: not a review clone (no .git/%s); nothing deleted" % (p, MARKER))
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
