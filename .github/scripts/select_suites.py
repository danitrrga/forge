#!/usr/bin/env python3
"""Whether the engine suite of .github/workflows/checks.yml (`plasma test`, about 12 minutes) is needed by a pull request, from the paths it changes.

The suite is most of a CI run and runs unless every changed path is documentation no test reads. `engine` (lint, the fresh
install and the test of `plasma test`) and every job of ci.yml run always. Three rules keep a skipped suite from hiding a break:

1. Only a pull request is ever narrowed: a push to the default branch, a manual run or any other event selects the suite.
2. Skipping is an allowlist (SKIP), never a guess: any other path, a new folder included, selects the suite.
3. Nothing to look at (no changed path) or a diff git cannot compute selects the suite: a real pull request never has an empty list.

Usage (what the `changes` job runs):
    select_suites.py --event E --base SHA --head SHA [--github-output FILE]
It prints one line per changed path, then `suite=true|false`, and appends the last line to FILE (GITHUB_OUTPUT).
`--paths-from-stdin` takes the paths from stdin instead of git.
"""
import argparse
import fnmatch
import subprocess
import sys

# SKIP: files no test reads for their content, and that run no code. Checked by grepping every tests/, hooks/ and scripts/ file
# for each name.
SKIP = ("README.md", "AGENTS.md", "docs/assets/*")


def classify_path(path):
    """(suite, why) for one changed path: the suite runs unless the path is documentation no test reads."""
    for pattern in SKIP:
        if fnmatch.fnmatchcase(path, pattern):
            return False, "documentation no suite reads"
    return True, "a path the suite can read"


def classify(event, paths):
    """(suite, lines): whether the suite runs, and a line saying why for each path (or for the event)."""
    if event != "pull_request":
        return True, ["event %s: the suite" % event]
    if not paths:
        return True, ["no changed path to look at: the suite"]
    suite = False
    lines = []
    for p in paths:
        s, why = classify_path(p)
        suite = suite or s
        lines.append("%s -> suite=%s (%s)" % (p, str(s).lower(), why))
    return suite, lines


def changed_paths(base, head):
    """The paths the pull request changes since the merge base (three dots), or None when git cannot say."""
    # --no-renames: git names a rename by its destination alone, so a file moved out of a folder would not select by its old path.
    r = subprocess.run(["git", "diff", "--name-only", "--no-renames", "-z", "%s...%s" % (base, head)], capture_output=True, text=True)
    if r.returncode:
        print("git diff %s...%s failed (exit %d): %s" % (base, head, r.returncode, r.stderr.strip()), file=sys.stderr)
        return None
    return [p for p in r.stdout.split("\0") if p]


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--event", required=True)
    ap.add_argument("--base")
    ap.add_argument("--head")
    ap.add_argument("--github-output")
    ap.add_argument("--paths-from-stdin", action="store_true")
    a = ap.parse_args(argv)
    if a.event != "pull_request":
        paths = []
    elif a.paths_from_stdin:
        paths = [l for l in sys.stdin.read().split("\n") if l]
    elif a.base and a.head:
        paths = changed_paths(a.base, a.head)
    else:
        print("a pull_request needs --base and --head", file=sys.stderr)
        paths = None
    if paths is None:
        suite, lines = True, ["the changed paths could not be listed: the suite"]
    else:
        suite, lines = classify(a.event, paths)
    for l in lines:
        print(l)
    out = "suite=%s\n" % str(suite).lower()
    print(out, end="")
    if a.github_output:
        with open(a.github_output, "a", encoding="utf-8") as fh:
            fh.write(out)
    return 0


if __name__ == "__main__":
    sys.exit(main())
