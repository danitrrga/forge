#!/usr/bin/env python3
"""The gate of the data history's delete: every path it tracks has one home, with the same content.

    data_history_homes.py --data-git GIT_DIR --map MAP

It reads the data history at its last commit (HEAD of GIT_DIR: `git ls-tree -r`, never its work tree or its older commits) and
says which commit. MAP has one line per glob:

    GLOB -> git REPO REF PATH [changed: WHY]     a file at REF:PATH of the git repository REPO
    GLOB -> machine DIR [changed: WHY]           a file under a folder of this machine
    GLOB -> drop: WHY                            not kept; the reason is the owner's

Blank lines and `#` lines are skipped; REPO, PATH and DIR are words, quoted when they hold a space (`~` is the home folder). In GLOB `*` is any
characters but `/`, `**` any characters and `?` one character but `/`. A glob with no wildcard homes one path, and PATH (or DIR)
is that file; otherwise the glob's literal folder (up to its last `/` before the first wildcard) is replaced by PATH (or DIR), so
`docs/*.md -> git R HEAD .apex/durable/` homes `docs/a.md` at `.apex/durable/a.md`.

Exit 0 when every tracked path matches exactly one glob and its home holds the same blob (git's own blob id, read from the file as it
is), or the line says `changed: <why>` (a different blob is then the line's word) or `drop: <why>`; the output ends `looked at N paths`.
Exit 1 and a line naming each path with no glob, with two globs, with a home that has no such file or another blob; and for zero
tracked paths, no commit, a map or line it cannot read. It writes nothing."""
import argparse
import hashlib
import os
import re
import shlex
import subprocess
import sys

CHANGED = re.compile(r"\s+changed:(?:\s+(.*))?$")


def git_out(argv, *, check=True):
    """`git` with no GIT_* variable of this process and no user config, stdout as bytes; None when check is false and it fails."""
    env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
    env.update(GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_NOSYSTEM="1")
    r = subprocess.run(["git"] + argv, env=env, capture_output=True)
    if r.returncode:
        if check:
            raise SystemExit("git %s failed: %s" % (" ".join(argv[:4]), r.stderr.decode("utf-8", "replace").strip()))
        return None
    return r.stdout


def glob_regex(glob):
    out, i = "", 0
    while i < len(glob):
        c = glob[i]
        if glob.startswith("**", i):
            out, i = out + ".*", i + 2
            continue
        out += "[^/]*" if c == "*" else "[^/]" if c == "?" else re.escape(c)
        i += 1
    return re.compile(out + r"\Z")


def literal_folder(glob):
    """The part of a glob before its first wildcard, cut at the last `/`: what a home replaces. None for a glob with no wildcard."""
    m = re.search(r"[*?]", glob)
    if not m:
        return None
    return glob[:m.start()].rpartition("/")[0] + "/" if "/" in glob[:m.start()] else ""


def parse_line(n, line):
    """(glob, kind, args, changed) or an error string. kind is git, machine or drop; changed is None or its reason."""
    glob, sep, rest = line.partition(" -> ")
    glob, rest = glob.strip(), rest.strip()
    if not sep or not glob or not rest:
        return "map line %d: want `GLOB -> HOME`, got %r" % (n, line)
    if rest.startswith("drop:"):
        why = rest[len("drop:"):].strip()
        return (glob, "drop", [], why) if why else "map line %d: `drop:` for %s has no reason" % (n, glob)
    changed = None
    m = CHANGED.search(rest)
    if m:
        changed = (m.group(1) or "").strip()
        rest = rest[:m.start()]
        if not changed:
            return "map line %d: `changed:` for %s has no reason" % (n, glob)
    lexer = shlex.shlex(rest, posix=True)
    lexer.whitespace_split, lexer.escape = True, ""  # a Windows path keeps its backslashes
    try:
        words = list(lexer)
    except ValueError as e:
        return "map line %d: %s" % (n, e)
    words = [os.path.expanduser(w) if w.startswith("~") else w for w in words]
    if words[:1] == ["git"] and len(words) == 4:
        return (glob, "git", words[1:], changed)
    if words[:1] == ["machine"] and len(words) == 2:
        return (glob, "machine", words[1:], changed)
    return "map line %d: the home of %s is not `git REPO REF PATH`, `machine DIR` or `drop: WHY`: %r" % (n, glob, rest)


def home_of(path, glob, args):
    """`path`'s home inside its repository or folder: the line's base alone for a glob with no wildcard, else the base plus what
    follows the glob's literal folder."""
    folder = literal_folder(glob)
    if folder is None:
        return args[-1]
    return args[-1].rstrip("/\\") + "/" + path[len(folder):]


def blob_at(kind, args, path, glob):
    """The git blob id of the file at the home, None when there is no such file."""
    where = home_of(path, glob, args)
    if kind == "machine":
        if not os.path.isfile(where):
            return None
        with open(where, "rb") as fh:
            data = fh.read()
        return hashlib.sha1(b"blob %d\0" % len(data) + data).hexdigest()
    repo, ref, _ = args
    out = git_out(["-C", repo, "rev-parse", "--verify", "-q", "%s:%s" % (ref, where.strip("/"))], check=False)
    if not out:
        return None
    sha = out.decode().strip()
    kind_out = git_out(["-C", repo, "cat-file", "-t", sha], check=False)
    return sha if kind_out and kind_out.strip() == b"blob" else None


def main(argv):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--data-git", required=True, help="the data history's git directory")
    ap.add_argument("--map", required=True, help="the map of homes")
    opts = ap.parse_args(argv)
    try:
        with open(opts.map, encoding="utf-8") as fh:
            lines = fh.read().splitlines()
    except OSError as e:
        print("cannot read the map: %s" % e)
        return 1
    rules, bad = [], []
    for n, line in enumerate(lines, 1):
        if line.strip() and not line.lstrip().startswith("#"):
            r = parse_line(n, line.strip())
            (bad if isinstance(r, str) else rules).append(r)
    for b in bad:
        print(b)
    if bad:
        return 1
    commit = git_out(["--git-dir", opts.data_git, "rev-parse", "--verify", "-q", "HEAD^{commit}"], check=False)
    if not commit:
        print("the data history %s has no commit" % opts.data_git)
        return 1
    sha = commit.decode().strip()
    tree = git_out(["--git-dir", opts.data_git, "ls-tree", "-r", "-z", sha]).decode("utf-8", "surrogateescape")
    tracked = {}
    for entry in filter(None, tree.split("\0")):
        meta, _, path = entry.partition("\t")
        mode, otype, blob = meta.split()
        if otype == "blob":
            tracked[path] = blob
    print("the data history, read at its last commit %s (%d paths)" % (sha, len(tracked)))
    if not tracked:
        print("it tracks 0 paths: nothing to inventory, so nothing proves the delete is safe")
        return 1
    regexes = [(glob_regex(g[0]), g) for g in rules]
    problems = 0
    for path, blob in sorted(tracked.items()):
        hits = [g for rx, g in regexes if rx.match(path)]
        if not hits:
            print("NO HOME: %s matches no glob of the map" % path)
        elif len(hits) > 1:
            print("TWO HOMES: %s matches %s" % (path, " and ".join("`%s`" % g[0] for g in hits)))
        else:
            glob, kind, args, extra = hits[0]
            if kind == "drop":
                continue
            found = blob_at(kind, args, path, glob)
            if found is None:
                print("MISSING: %s has no file at its home (%s %s)" % (path, kind, " ".join(args)))
            elif found != blob and not extra:
                print("DIFFERENT: %s is another blob at its home (%s, was %s) and its line has no `changed: <why>`"
                      % (path, found[:12], blob[:12]))
            else:
                continue
        problems += 1
    if problems:
        print("%d of %d paths without a sound home" % (problems, len(tracked)))
        return 1
    print("looked at %d paths" % len(tracked))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
