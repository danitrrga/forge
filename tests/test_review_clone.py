#!/usr/bin/env python3
"""scripts/dev/review_clone.py: a disposable clone of a ref with no remote, and a cleanup that deletes only its own.

Plain script: prints its FAILs and exits 1 on any. Needs only git and python (no forge lib), so it runs anywhere.

Seen failing first (rule 3): with the `git remote remove origin` step taken out of create(), this file printed
  FAIL create feat: exit: got 1, want 0
  FAIL create feat: stderr 'the clone still has a remote (origin); refusing to hand it out'   (create's own final guard)
and with the marker check taken out of cleanup():
  FAIL cleanup refuses the source checkout: exit: got 0, want 1
  FAIL cleanup refuses the source checkout: the checkout still exists: got False, want True
Negative control: the same isolation check run on a plain `git clone` reports the remote and the push (see `control`).
"""
import os
import stat
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
SCRIPT = os.path.join(os.path.dirname(HERE), "scripts", "dev", "review_clone.py")
failures = []


def want(label, got, expected):
    if got != expected:
        failures.append("FAIL %s: got %r, want %r" % (label, got, expected))


def git(cwd, *args):
    r = subprocess.run(["git", *args], cwd=cwd, capture_output=True, text=True)
    return r.returncode, r.stdout.strip(), r.stderr.strip()


def must(cwd, *args):
    code, out, err = git(cwd, *args)
    assert code == 0, "git %s failed: %s" % (" ".join(args), err)
    return out


def run(*args, cwd=None):
    r = subprocess.run([sys.executable, SCRIPT, *args], cwd=cwd, capture_output=True, text=True)
    return r.returncode, r.stdout.strip(), r.stderr.strip()


def commit_file(repo, name, text, msg):
    with open(os.path.join(repo, name), "w", encoding="utf-8", newline="\n") as f:
        f.write(text)
    must(repo, "add", name)
    must(repo, "-c", "user.name=t", "-c", "user.email=t@example.test", "commit", "-q", "-m", msg)
    return must(repo, "rev-parse", "HEAD")


def isolation(label, path, sha):
    """Every property a handed-out clone must have; used on the real output and, as the control, on a plain clone."""
    want(label + ": git remote lists nothing", git(path, "remote")[1], "")
    want(label + ": HEAD is the ref's commit", git(path, "rev-parse", "HEAD")[1], sha)
    want(label + ": HEAD is detached", git(path, "symbolic-ref", "-q", "HEAD")[0], 1)
    code, _, _ = git(path, "push", "origin", "HEAD:refs/heads/rc-probe")
    want(label + ": git push is refused: exit nonzero", code != 0, True)
    code, _, _ = git(path, "push", "--all")
    want(label + ": git push --all is refused: exit nonzero", code != 0, True)


def main():
    base = tempfile.mkdtemp(prefix="rc-test-")
    root = os.path.join(base, "clones")
    # upstream (bare) <- source: a checkout with a branch, a tag, and a branch that only upstream has.
    up = os.path.join(base, "up.git")
    must(base, "init", "-q", "--bare", up)
    src = os.path.join(base, "src")
    must(base, "clone", "-q", up, src)
    must(src, "checkout", "-q", "-b", "main")
    base_sha = commit_file(src, "a.txt", "one\n", "one")
    must(src, "push", "-q", "origin", "main")
    must(src, "tag", "v1")
    must(src, "checkout", "-q", "-b", "feat")
    feat_sha = commit_file(src, "b.txt", "feature\n", "feat")
    must(src, "checkout", "-q", "main")
    other = os.path.join(base, "other")
    must(base, "clone", "-q", up, other)
    must(other, "checkout", "-q", "-b", "remote-only")
    remote_sha = commit_file(other, "c.txt", "remote only\n", "remote-only")
    must(other, "push", "-q", "origin", "remote-only")
    must(src, "fetch", "-q", "origin")
    src_head = must(src, "rev-parse", "HEAD")
    src_remote = must(src, "remote", "-v")

    # --- create: a local branch the checkout is not on
    code, out, err = run("create", "feat", "--repo", src, "--root", root)
    want("create feat: exit", code, 0)
    want("create feat: stdout is one line, the path", len(out.splitlines()), 1)
    clone = out
    if code != 0 or not os.path.isdir(clone):
        failures.append("FAIL create feat: stderr %r" % err)
        return finish()
    want("create feat: the path exists under --root", os.path.isdir(clone) and os.path.dirname(clone) == os.path.abspath(root), True)
    want("create feat: the branch's file is there", os.path.isfile(os.path.join(clone, "b.txt")), True)
    isolation("clone of a branch", clone, feat_sha)

    # --- a tag, a full sha, a ref only the source's remote-tracking refs have
    code, out, _ = run("create", "v1", "--repo", src, "--root", root)
    want("create tag: exit", code, 0)
    isolation("clone of a tag", out, base_sha)
    code, out, _ = run("create", feat_sha, "--repo", src, "--root", root)
    want("create sha: exit", code, 0)
    isolation("clone of a sha", out, feat_sha)
    code, out, _ = run("create", "origin/remote-only", "--repo", src, "--root", root)
    want("create remote-tracking ref: exit", code, 0)
    isolation("clone of a remote-tracking ref", out, remote_sha)
    want("create remote-tracking ref: its file is there", os.path.isfile(os.path.join(out, "c.txt")), True)

    # --- default repo is the one the cwd is in
    code, out, _ = run("create", "main", "--root", root, cwd=src)
    want("create from cwd: exit", code, 0)
    isolation("clone from cwd", out, base_sha)

    # --- an unknown ref: refused, nothing left behind
    before = sorted(os.listdir(root))
    code, out, err = run("create", "no-such-ref", "--repo", src, "--root", root)
    want("unknown ref: exit", code, 1)
    want("unknown ref: stdout empty", out, "")
    want("unknown ref: stderr names the ref", "no-such-ref" in err, True)
    want("unknown ref: no directory left", sorted(os.listdir(root)), before)
    code, _, _ = run("create", "main", "--repo", base, "--root", root)
    want("not a repository: exit", code, 1)

    # --- the source is untouched
    want("source HEAD unchanged", must(src, "rev-parse", "HEAD"), src_head)
    want("source remotes unchanged", must(src, "remote", "-v"), src_remote)
    want("source status clean", must(src, "status", "--porcelain"), "")

    # --- cleanup: refuses what is not a clone; negative controls first
    code, _, err = run("cleanup", src)
    want("cleanup refuses the source checkout: exit", code, 1)
    want("cleanup refuses the source checkout: the checkout still exists", os.path.isdir(os.path.join(src, ".git")), True)
    code, _, _ = run("cleanup", os.path.join(base, "missing"))
    want("cleanup refuses a missing path: exit", code, 1)
    code, _, _ = run("cleanup")
    want("cleanup with nothing: exit", code, 1)
    # a read-only file in the clone (git's objects are read-only on Windows) does not stop the removal
    ro = os.path.join(clone, "ro.txt")
    with open(ro, "w") as f:
        f.write("x")
    os.chmod(ro, stat.S_IREAD)
    code, _, _ = run("cleanup", clone)
    want("cleanup one clone: exit", code, 0)
    want("cleanup one clone: gone", os.path.exists(clone), False)
    # --all: removes the marked ones under --root, keeps an unmarked directory beside them
    keep = os.path.join(root, "not-a-clone")
    os.makedirs(os.path.join(keep, ".git"))
    n_marked = len([d for d in os.listdir(root) if d != "not-a-clone"])
    code, _, err = run("cleanup", "--all", "--root", root)
    want("cleanup --all: exit", code, 0)
    want("cleanup --all: says how many it looked at", "looked at %d clone(s): %d removed" % (n_marked, n_marked) in err, True)
    want("cleanup --all: only the unmarked directory is left", os.listdir(root), ["not-a-clone"])
    code, _, err = run("cleanup", "--all", "--root", root)
    want("cleanup --all again: looked at 0", "looked at 0 clone(s): 0 removed" in err, True)

    # --- control: the isolation check can fail. A plain clone (what a reviewer got before) must trip it.
    plain = os.path.join(base, "plain")
    must(base, "clone", "-q", src, plain)
    must(plain, "checkout", "-q", "--detach", feat_sha)
    mark = len(failures)
    isolation("control", plain, feat_sha)
    tripped = [f for f in failures[mark:]]
    del failures[mark:]
    want("control: a plain clone trips the remote check", any("git remote lists nothing" in f for f in tripped), True)
    want("control: a plain clone trips the push check", any("git push is refused" in f for f in tripped), True)

    return finish()


def finish():
    for f in failures:
        print(f)
    print("test_review_clone: %s" % ("%d FAIL" % len(failures) if failures else "ok"))
    return 1 if failures else 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (AssertionError, OSError) as e:  # a mutant that deleted the toy source breaks the fixture, which is a FAIL too
        failures.append("FAIL fixture or run broke: %s" % str(e).splitlines()[0])
        sys.exit(finish())
