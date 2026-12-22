#!/usr/bin/env python3
"""scripts/dev/review_clone.py cleanup deletes only the clones it made: a directory without `.git/plasma-review-clone` is refused,
by path and under `--all`. clone_problem() is the only check before force_remove, so a wrong answer deletes a real checkout.

Plain script: prints its FAILs and exits 1 on any. Needs only git and python.
Seen red with clone_problem()'s missing-marker branch returning None instead of a reason:
  FAIL cleanup refuses an unmarked checkout: exit: got 0, want 1
  FAIL cleanup refuses an unmarked checkout: it still exists: got False, want True
  FAIL cleanup --all: only the unmarked directories are left: got ['plain-dir'], want ['plain-dir', 'unmarked-checkout']
(the source checkout was deleted, so `create` failed too: "FAIL create main: exit (not a directory: .../src): got 1, want 0").
"""
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import sandbox  # noqa: E402
SCRIPT = os.path.join(os.path.dirname(HERE), "scripts", "dev", "review_clone.py")
failures = []


def want(label, got, expected):
    if got != expected:
        failures.append("FAIL %s: got %r, want %r" % (label, got, expected))


def git(cwd, *args):
    r = subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@example.test", *args], cwd=cwd, capture_output=True, text=True)
    assert r.returncode == 0, "git %s failed: %s" % (" ".join(args), r.stderr)


def run(*args):
    r = subprocess.run([sys.executable, SCRIPT, *args], capture_output=True, text=True)
    return r.returncode, r.stderr.strip()


def checkout(path):
    os.makedirs(path)
    git(path, "init", "-q", "-b", "main")
    with open(os.path.join(path, "f.txt"), "w", encoding="utf-8") as f:
        f.write("x\n")
    git(path, "add", "f.txt")
    git(path, "commit", "-q", "-m", "one")


def main():
    base = sandbox.mkdtemp("rc-test-")
    src = os.path.join(base, "src")
    checkout(src)
    code, err = run("cleanup", src)
    want("cleanup refuses an unmarked checkout: exit", code, 1)
    want("cleanup refuses an unmarked checkout: it still exists", os.path.isdir(os.path.join(src, ".git")), True)

    root = os.path.join(base, "clones")
    code, err = run("create", "main", "--repo", src, "--root", root)
    want("create main: exit (%s)" % err[-200:], code, 0)
    checkout(os.path.join(root, "unmarked-checkout"))
    os.makedirs(os.path.join(root, "plain-dir"))
    code, err = run("cleanup", "--all", "--root", root)
    want("cleanup --all: exit", code, 0)
    want("cleanup --all: says it looked at the one clone", "looked at 1 clone(s): 1 removed" in err, True)
    want("cleanup --all: only the unmarked directories are left", sorted(os.listdir(root)), ["plain-dir", "unmarked-checkout"])

    sandbox.cleanup()
    for f in failures:
        print(f)
    print("%d failure(s)" % len(failures))
    sys.exit(1 if failures else 0)


if __name__ == "__main__":
    main()
