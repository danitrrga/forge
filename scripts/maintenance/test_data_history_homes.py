#!/usr/bin/env python3
"""data_history_homes.py in a toy world: a data history of four tracked files and a map of homes.

The script gates the delete of the private data history: every path that history tracks at its last commit has one home
(a git ref and path of another repository, a folder on this machine, or `drop: <why>`) where the same blob sits, or a
`changed: <why>` for a path whose content was edited on the way, and no path has two homes.

Seen failing against an inventory that only checked a glob matches each path (the naive stand-in): "FAIL a home where the
file is missing: exit = 0, want 1", the same for a different blob with no `changed:`, a path homed twice and a drop with no reason
(13 failures).
"""
import os
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.realpath(__file__))
SCRIPT = os.path.join(HERE, "data_history_homes.py")
GIT_ENV = {"GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_NOSYSTEM": "1"}
failures = []


def check(name, got, want):
    if got != want:
        failures.append(name)
        print("FAIL %s = %r, want %r" % (name, got, want))


def git(cwd, *args):
    return subprocess.run(["git", "-C", cwd, "-c", "user.email=t@t", "-c", "user.name=t", "-c", "init.defaultBranch=main",
                           "-c", "commit.gpgsign=false", "-c", "core.hooksPath=" + os.devnull] + list(args),
                          env=dict(os.environ, **GIT_ENV), capture_output=True, text=True, check=True).stdout


def write(root, rel, text):
    p = os.path.join(root, *rel.split("/"))
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(text)


def repo(path, files):
    os.makedirs(path)
    git(path, "init", "-q")
    for rel, text in files.items():
        write(path, rel, text)
    git(path, "add", "-A")
    git(path, "commit", "-q", "-m", "toy")
    return path


def run(data_git, map_text, tmp, name="map.txt"):
    m = os.path.join(tmp, name)
    with open(m, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(map_text)
    r = subprocess.run([sys.executable, "-I", SCRIPT, "--data-git", data_git, "--map", m], capture_output=True, text=True,
                       env=dict(os.environ, **GIT_ENV))
    return r.returncode, r.stdout + r.stderr


FILES = {"docs/one.md": "one\n", "toolbox/tool.py": "print(1)\n", "notes/local.txt": "mine\n", "old/gone.txt": "gone\n"}
GOOD = ("# one line per glob\n"
        "docs/*.md -> git {engine} HEAD .apex/durable/\n"
        "toolbox/** -> git {stack} HEAD toolbox/\n"
        "notes/* -> machine {machine}\n"
        "old/** -> drop: toy files deleted\n")


def main():
    with tempfile.TemporaryDirectory() as tmp:
        tmp = os.path.realpath(tmp)
        # The data history: a first commit with a file the last commit removed, then the four files. Only the last counts.
        data = repo(os.path.join(tmp, "data"), dict(FILES, **{"early/removed.txt": "x\n"}))
        git(data, "rm", "-q", "early/removed.txt")
        write(data, "uncommitted.txt", "never committed\n")
        git(data, "commit", "-q", "-am", "last")
        dgit = os.path.join(data, ".git")
        engine = repo(os.path.join(tmp, "engine"), {".apex/durable/one.md": "one\n"})
        stack = repo(os.path.join(tmp, "stack"), {"toolbox/tool.py": "print(1)\n"})
        machine = os.path.join(tmp, "machine")
        write(machine, "local.txt", "mine\n")
        good = GOOD.format(engine=engine, stack=stack, machine=machine)

        rc, out = run(dgit, good, tmp)
        check("all four homed: exit", rc, 0)
        check("all four homed: looked at 4 paths", "looked at 4 paths" in out, True)
        check("says it read the data history at its last commit", "last commit" in out and git(data, "rev-parse", "HEAD").strip() in out, True)

        # A path no glob homes.
        rc, out = run(dgit, good.replace("old/** -> drop: toy files deleted\n", ""), tmp)
        check("a path no glob homes: exit", rc, 1)
        check("a path no glob homes: names it", "old/gone.txt" in out, True)

        # A home where the file is missing.
        os.remove(os.path.join(machine, "local.txt"))
        rc, out = run(dgit, good, tmp)
        check("a home where the file is missing: exit", rc, 1)
        check("a home where the file is missing: names it", "notes/local.txt" in out, True)
        write(machine, "local.txt", "mine\n")

        # A different blob with no `changed:`, then the same with it.
        write(engine, ".apex/durable/one.md", "one, scrubbed\n")
        git(engine, "commit", "-q", "-am", "scrub")
        rc, out = run(dgit, good, tmp)
        check("a different blob, no changed: exit", rc, 1)
        check("a different blob, no changed: names it", "docs/one.md" in out, True)
        rc, out = run(dgit, good.replace(".apex/durable/\n", ".apex/durable/ changed: scrubbed\n"), tmp)
        check("a different blob with changed: exit", rc, 0)
        check("a different blob with changed: looked at 4 paths", "looked at 4 paths" in out, True)
        rc, out = run(dgit, good.replace(".apex/durable/\n", ".apex/durable/ changed:\n"), tmp)
        check("changed: with no reason: exit", rc, 1)
        git(engine, "reset", "-q", "--hard", "HEAD~1")

        # A path homed twice, the later glob matching the same path.
        rc, out = run(dgit, good + "toolbox/*.py -> drop: also dropped\n", tmp)
        check("a path homed twice: exit", rc, 1)
        check("a path homed twice: names it", "toolbox/tool.py" in out, True)

        # A drop with no reason.
        rc, out = run(dgit, good.replace("drop: toy files deleted", "drop:"), tmp)
        check("a drop with no reason: exit", rc, 1)

        # A ref that does not exist in the home's repository.
        rc, out = run(dgit, good.replace(stack + " HEAD", stack + " nosuchref"), tmp)
        check("a ref that is missing: exit", rc, 1)
        check("a ref that is missing: names the path", "toolbox/tool.py" in out, True)

        # A line that is not a map line.
        rc, out = run(dgit, good + "this is not a line\n", tmp)
        check("an unreadable map line: exit", rc, 1)

        # Zero tracked paths.
        empty = repo(os.path.join(tmp, "empty"), {"keep.txt": "k\n"})
        git(empty, "rm", "-q", "keep.txt")
        git(empty, "commit", "-q", "-m", "empty")
        rc, out = run(os.path.join(empty, ".git"), good, tmp)
        check("zero tracked paths: exit", rc, 1)
        check("zero tracked paths: says so", "0 paths" in out, True)

        # A repository with no commit at all.
        unborn = os.path.join(tmp, "unborn")
        os.makedirs(unborn)
        git(unborn, "init", "-q")
        rc, out = run(os.path.join(unborn, ".git"), good, tmp)
        check("no commit: exit", rc, 1)

        # A missing map.
        r = subprocess.run([sys.executable, "-I", SCRIPT, "--data-git", dgit, "--map", os.path.join(tmp, "nope.txt")],
                           capture_output=True, text=True)
        check("a missing map file: exit", r.returncode, 1)

    if failures:
        print("%d failure(s)" % len(failures))
        sys.exit(1)
    print("data_history_homes: all checks passed")


if __name__ == "__main__":
    main()
