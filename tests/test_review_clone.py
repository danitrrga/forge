#!/usr/bin/env python3
"""scripts/dev/review_clone.py: a disposable clone of a ref with no remote, and a cleanup that deletes only its own.

Plain script: prints its FAILs and exits 1 on any. Needs only git and python (no forge lib), so it runs anywhere.

Seen failing first (rule 3): with the `git remote remove origin` step taken out of create(), this file printed
  FAIL create feat: exit: got 1, want 0
  FAIL create feat: stderr 'the clone still has a remote (origin); refusing to hand it out'   (create's own final guard)
and with the marker check taken out of cleanup():
  FAIL cleanup refuses the source checkout: exit: got 0, want 1
  FAIL cleanup refuses the source checkout: the checkout still exists: got False, want True
Fix round, seen failing on the first version (Windows, 8 FAIL): "plain source: no object is hardlinked" (git clone --local),
"the source still passes fsck after the clone's objects were overwritten: got 128, want 0", "shared source (alternates): create
exit (checkout failed: ... loose object ... is corrupt)", "GIT_DIR set: create exit (clone failed: fatal: working tree ...
already exists.)", "linked .git: the clone's .git is intact: got False, want True" (cleanup followed a junction), "missing
--repo: no traceback: got True, want False". On Linux with the link check mutated out: "linked .git: cleanup refuses: got 0,
want 1", "--all with a linked entry: looked at 0"; with the chmod of directories removed: "0555 directories: cleanup exit ...
PermissionError".
Negative control: the same isolation check run on a plain `git clone` reports the remote and the push (see `control`).
"""
import os
import stat
import subprocess
import sys
import importlib.util

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import sandbox  # noqa: E402  (mkdtemp: removed however the run ends, as tests/test_temp_cleanup.py demands)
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


def run(*args, cwd=None, env=None):
    r = subprocess.run([sys.executable, SCRIPT, *args], cwd=cwd, env=env, capture_output=True, text=True)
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
    base = sandbox.mkdtemp("rc-test-")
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

    more_cases(base, src, root, feat_sha)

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


def link_dir(link, target):
    """A symlink, or on Windows a junction. False when this machine cannot make one (printed, not a FAIL)."""
    try:
        if os.name == "nt":
            r = subprocess.run(["cmd", "/c", "mklink", "/J", link, target], capture_output=True, text=True)
            return r.returncode == 0
        os.symlink(target, link, target_is_directory=True)
        return True
    except OSError:
        return False


def load_module():
    spec = importlib.util.spec_from_file_location("review_clone_under_test", SCRIPT)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def objects_of(repo):
    out = []
    for d, _, files in os.walk(os.path.join(repo, ".git", "objects")):
        out += [os.path.join(d, f) for f in files]
    return out


def more_cases(base, src, root, feat_sha):
    # 1. the clone shares nothing with the source: no hardlinked object, no alternates; a tag-only commit resolves.
    must(src, "checkout", "-q", "--detach", "main")
    orphan = commit_file(src, "orphan.txt", "tag only\n", "orphan")
    must(src, "tag", "orphan-tag")
    must(src, "checkout", "-q", "main")
    shared = os.path.join(base, "shared")
    must(base, "clone", "-q", "--shared", src, shared)
    for label, repo, ref, sha in (("plain source", src, "feat", feat_sha), ("shared source (alternates)", shared, "main", None),
                                  ("tag-only commit", src, "orphan-tag", orphan)):
        code, out, err = run("create", ref, "--repo", repo, "--root", root)
        want("%s: create exit (%s)" % (label, err), code, 0)
        if code:
            continue
        objs = objects_of(out)
        want(label + ": objects exist", len(objs) > 0, True)
        want(label + ": no object is hardlinked", [o for o in objs if os.stat(o).st_nlink != 1], [])
        want(label + ": no alternates file", os.path.exists(os.path.join(out, ".git", "objects", "info", "alternates")), False)
        want(label + ": fsck of the clone is clean", git(out, "fsck", "--full")[0], 0)
        if sha:
            want(label + ": HEAD is the ref's commit", git(out, "rev-parse", "HEAD")[1], sha)
        # damaging the clone's objects must not reach the source
        for o in objs[:3]:
            os.chmod(o, stat.S_IWRITE | stat.S_IREAD)
            with open(o, "wb") as f:
                f.write(b"junk")
        want(label + ": the source still passes fsck after the clone's objects were overwritten", git(repo, "fsck", "--full")[0], 0)
        run("cleanup", out)

    # 2. GIT_* in the environment must not redirect any git call to the source.
    before = must(src, "remote")
    env = dict(os.environ, GIT_DIR=os.path.join(src, ".git"), GIT_WORK_TREE=src, GIT_INDEX_FILE=os.path.join(src, ".git", "index"))
    code, out, err = run("create", "feat", "--repo", src, "--root", root, cwd=base, env=env)
    want("GIT_DIR set: create exit (%s)" % err, code, 0)
    want("GIT_DIR set: the source still has its remotes", must(src, "remote"), before)
    want("GIT_DIR set: the source's HEAD is untouched", git(src, "symbolic-ref", "-q", "HEAD")[1], "refs/heads/main")
    if code == 0:
        want("GIT_DIR set: the clone has none", git(out, "remote")[1], "")
        run("cleanup", out)

    # 3. links are never followed: not as the path, not as .git, not as the marker, not under --all.
    code, good, _ = run("create", "main", "--repo", src, "--root", root)
    victim = os.path.join(base, "victim")
    os.makedirs(os.path.join(victim, ".git"))
    keepfile = os.path.join(victim, "keep.txt")
    with open(keepfile, "w") as f:
        f.write("mine")
    ran = False
    marker_real = os.path.join(good, ".git", "forge-review-clone")
    try:
        os.symlink(marker_real, os.path.join(victim, ".git", "forge-review-clone"))
        ran = True
    except OSError:
        pass
    if ran:
        code, _, _ = run("cleanup", victim)
        want("symlinked marker: cleanup refuses", code, 1)
        want("symlinked marker: the victim is intact", os.path.isfile(keepfile), True)
    else:
        print("NOT RUN, NOT ARMED: file symlinks cannot be made here (symlinked marker case)")
    v2 = os.path.join(base, "victim2")
    os.makedirs(v2)
    with open(os.path.join(v2, "keep.txt"), "w") as f:
        f.write("mine")
    if link_dir(os.path.join(v2, ".git"), os.path.join(good, ".git")):
        code, _, _ = run("cleanup", v2)
        want("linked .git: cleanup refuses", code, 1)
        want("linked .git: the victim is intact", os.path.isfile(os.path.join(v2, "keep.txt")), True)
        want("linked .git: the clone's .git is intact", os.path.isfile(marker_real), True)
    else:
        print("NOT RUN, NOT ARMED: directory links cannot be made here (linked .git case)")
    alias = os.path.join(base, "alias")
    if link_dir(alias, good):
        code, _, _ = run("cleanup", alias)
        want("linked path to a real clone: cleanup refuses", code, 1)
        want("linked path to a real clone: the clone is intact", os.path.isfile(marker_real), True)
        # --all: a linked entry under --root is skipped and its target is neither chmodded nor deleted
        r2 = os.path.join(base, "root2")
        os.makedirs(r2)
        target = os.path.join(base, "target")
        os.makedirs(os.path.join(target, ".git"))
        with open(os.path.join(target, ".git", "forge-review-clone"), "w") as f:
            f.write("x")
        os.chmod(target, 0o755)
        mode = os.stat(target).st_mode
        if link_dir(os.path.join(r2, "linked"), target):
            code, _, err = run("cleanup", "--all", "--root", r2)
            want("--all with a linked entry: exit", code, 0)
            want("--all with a linked entry: target intact", os.path.isfile(os.path.join(target, ".git", "forge-review-clone")), True)
            want("--all with a linked entry: target mode unchanged", os.stat(target).st_mode, mode)
            want("--all with a linked entry: looked at 0", "looked at 0 clone(s)" in err, True)
    else:
        print("NOT RUN, NOT ARMED: directory links cannot be made here (linked path and --all cases)")
    # a link INSIDE a clone is removed as a link: its target survives
    outside = os.path.join(base, "outside")
    os.makedirs(outside)
    with open(os.path.join(outside, "precious.txt"), "w") as f:
        f.write("x")
    if link_dir(os.path.join(good, "inner-link"), outside):
        code, _, _ = run("cleanup", good)
        want("link inside a clone: cleanup exit", code, 0)
        want("link inside a clone: its target survives", os.path.isfile(os.path.join(outside, "precious.txt")), True)
    else:
        run("cleanup", good)

    # 4. a clone holding a read-only directory and file is removable (POSIX modes).
    if os.name != "nt":
        code, ro, _ = run("create", "main", "--repo", src, "--root", root)
        sub = os.path.join(ro, "sub")
        os.makedirs(os.path.join(sub, "deeper"))
        with open(os.path.join(sub, "deeper", "f"), "w") as f:
            f.write("x")
        os.chmod(os.path.join(sub, "deeper", "f"), 0o444)
        os.chmod(os.path.join(sub, "deeper"), 0o555)
        os.chmod(sub, 0o555)
        code, _, err = run("cleanup", ro)
        want("0555 directories: cleanup exit (%s)" % err[-200:], code, 0)
        want("0555 directories: gone", os.path.exists(ro), False)

    # 6. small refusals: a missing --repo is one line, every remote goes, --all takes no PATH.
    code, out, err = run("create", "main", "--repo", os.path.join(base, "no-such-dir"), "--root", root)
    want("missing --repo: exit", code, 1)
    want("missing --repo: no traceback", "Traceback" in err, False)
    mod = load_module()
    two = os.path.join(base, "two-remotes")
    must(base, "init", "-q", two)
    must(two, "remote", "add", "origin", src)
    must(two, "remote", "add", "extra", src)
    mod.remove_all_remotes(two)
    want("remove_all_remotes: nothing left", git(two, "remote")[1], "")
    r3 = os.path.join(base, "root3")
    code, c3, _ = run("create", "main", "--repo", src, "--root", r3)
    code, _, err = run("cleanup", "--all", "somewhere", "--root", r3)
    want("cleanup --all PATH: exit", code, 1)
    want("cleanup --all PATH: --root untouched", os.path.isdir(c3), True)


def finish():
    for f in failures:
        print(f)
    print("test_review_clone: %s" % ("%d FAIL" % len(failures) if failures else "ok"))
    return 1 if failures else 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception as e:  # a mutant that deleted the toy source breaks the fixture, which is a FAIL too
        failures.append("FAIL fixture or run broke: %s" % str(e).splitlines()[0])
        sys.exit(finish())
