#!/usr/bin/env python3
"""guard.stray (lib/fwx/execute/guard.py): a read-only seat that wrote nothing is not stopped by a file-mode difference.

Heal 10-seat-worktree-writes. On Windows a worktree of a repository with core.filemode true shows every 100755 file as modified (mode only, no content
diff), so phase 19's close stopped needs-owner with "r1-sec left changes" for a seat that had written nothing. The case builds that state on any OS: a
committed 100755 file whose worktree copy has lost its exec bit (what NTFS gives a checkout), filemode true. A real content change, a new file and a moved
HEAD still count.

Seen red against `git status --porcelain -uall -z` as it was (Windows; there the later `git checkout` also leaves the exec bit off, so the new-file case
shows tool.sh too; on Linux only the first line fails, the content, new-file and HEAD cases guard what still counts):
  FAIL: mode-only change: stray lists: got ['tool.sh'], want []
  FAIL: new file: stray lists it: got ['tool.sh', 'new.txt'], want ['new.txt']
A seat's own chmod on a tracked file is no longer seen: accepted, a seat has no reason to change one.
"""
import os
import subprocess
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.realpath(__file__)))
import helpers  # noqa: E402
sys.path.insert(0, os.path.join(helpers.ROOT, "lib"))
from fwx.execute import guard  # noqa: E402

S = helpers.Suite()


def git(cwd, *a):
    r = subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@example.test", "-c", "core.autocrlf=false", *a], cwd=cwd,
                       capture_output=True, text=True, check=True)
    return r.stdout.strip()


def main():
    with tempfile.TemporaryDirectory() as tmp:
        repo, wt = os.path.join(tmp, "repo"), os.path.join(tmp, "wt")
        os.mkdir(repo)
        git(repo, "init", "-q", "-b", "main")
        git(repo, "config", "core.filemode", "true")
        with open(os.path.join(repo, "tool.sh"), "w", newline="\n") as f:
            f.write("#!/bin/sh\n")
        git(repo, "add", "tool.sh")
        git(repo, "update-index", "--chmod=+x", "tool.sh")
        git(repo, "commit", "-q", "-m", "init")
        head = git(repo, "rev-parse", "HEAD")
        git(repo, "worktree", "add", "-q", "-b", "seat", wt)
        os.chmod(os.path.join(wt, "tool.sh"), 0o644)  # the checkout without an exec bit; a no-op on Windows, where the checkout has none already
        S.eq("mode-only change: git itself shows it (the control: the case builds the state)", git(wt, "status", "--porcelain").strip(), "M tool.sh")
        S.eq("mode-only change: stray lists", guard.stray(wt, head), [])
        with open(os.path.join(wt, "tool.sh"), "a", newline="\n") as f:
            f.write("echo hi\n")
        S.eq("content change on the same file: stray lists it", guard.stray(wt, head), ["tool.sh"])
        git(wt, "checkout", "-q", "--", "tool.sh")
        with open(os.path.join(wt, "new.txt"), "w") as f:
            f.write("x\n")
        S.eq("new file: stray lists it", guard.stray(wt, head), ["new.txt"])
        os.remove(os.path.join(wt, "new.txt"))
        git(wt, "commit", "-q", "--allow-empty", "-m", "moved")
        S.ok("moved HEAD: stray says so", any(s.startswith("HEAD moved") for s in guard.stray(wt, head)), repr(guard.stray(wt, head)))


main()
S.done()
