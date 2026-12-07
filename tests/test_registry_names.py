#!/usr/bin/env python3
"""The registry of projects is called "project", not "profile" (plan 4.4, U14): the one file each project has is
config/projects/<name>.claude.json, read by lib.projects(), its fields typed by lib.PROJECT_FIELDS and checked by
lib.project_error. "Profile" is left free for the set of skills, plugins and servers one session uses (@profile).

1. No tracked file holds an old registry name (the path config/profiles and its os.path.join spelling, PROFILE_FIELDS,
   profile_error, lib.profiles(, lib.PROFILES), except a line that names the new folder as well: the lines that
   explain the rename and the one-line instruction below. `--at REV` counts the old names in a commit instead.
   In a copy with no checkout the scan cannot run: the last line says NOT RUN, NOT ARMED and the exit is 77.
   Control: one name put back in a copy of a file is reported as `old registry name in <file>:<line>`.
2. The check that refused a registry still under its old name is gone (the data moved long ago): with only the old
   folder there, lib.projects() reads no projects and does not exit, and lib has no RENAMED, RENAMED_BLOCKED or
   require_registry. A config/projects link to another folder is read through, as before.

Seen failing first, at the branch point (1f20680), before the rename:
  FAIL tracked files hold no old registry name -- 333 hit(s), first: old registry name in CLAUDE.md:124 (PROFILE_FIELDS)
  (--at 1f20680: config/profiles 74 lines, "config", "profiles" 86, PROFILE_FIELDS 20, profile_error 51,
  lib.profiles( 31, lib.PROFILES 71)
  AttributeError: module 'forge.lib' has no attribute 'PROJECTS'
Part 2 seen failing on d99d54b (master, the shim still there):
  FAIL lib has no rename-refusal names -- still there: ['RENAMED', 'RENAMED_BLOCKED', 'require_registry']
  FAIL old folder only: lib.projects() reads no projects and does not exit -- exit 'config/profiles/ was renamed config/projects/: mv config/profiles config/projects'
"""
import os
import re
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.dirname(os.path.realpath(__file__)))
import sandbox  # noqa: E402

failures, n_checks = [], [0]


def check(name, ok, detail=""):
    n_checks[0] += 1
    if not ok:
        failures.append(name)
        print("FAIL %s -- %s" % (name, detail))


OLD = ["config/" + "profiles", '"config", "' + 'profiles"', "PROFILE" + "_FIELDS", "profile" + "_error",
       "lib." + "profiles(", "lib." + "PROFILES"]
NEW_DIR = re.compile(r'config/projects|"config", "projects"')
# Never the registry: an excluded history or a file whose word has another sense (the measurement's N files).
EXCLUDED = re.compile(r"^(benchmarks/|design/)")
SELF = "tests/test_registry_names.py"  # names the old ones to explain them


def hits_in(name, text):
    out = []
    for i, line in enumerate(text.splitlines(), 1):
        if NEW_DIR.search(line):
            continue
        for old in OLD:
            if old in line:
                out.append("old registry name in %s:%d (%s)" % (name, i, old))
    return out


def scan(root, files):
    out, looked = [], 0
    for f in files:
        p = os.path.join(root, f)
        if not f or f == SELF or EXCLUDED.search(f) or os.path.islink(p) or not os.path.isfile(p):
            continue
        try:
            text = open(p, encoding="utf-8").read()
        except UnicodeDecodeError:
            continue
        looked += 1
        out += hits_in(f, text)
    return out, looked


def tracked(root):
    """The tracked files, or None when `root` is no git checkout (a plain copy): the scan cannot run there."""
    r = subprocess.run(["git", "-C", root, "ls-files"], capture_output=True, text=True)
    return r.stdout.split("\n") if r.returncode == 0 else None


def at(rev):
    """Count the old names in commit `rev`, lines per name, the way the scan reads them."""
    for old in OLD:
        r = subprocess.run(["git", "-C", ROOT, "grep", "-n", "-F", "-e", old, rev, "--", ".",
                            ":!benchmarks", ":!design", ":!" + SELF],
                           capture_output=True, text=True)
        lines = [l for l in r.stdout.splitlines() if not NEW_DIR.search(l)]
        print("%-22s %d line(s) at %s" % (old, len(lines), rev))


if "--at" in sys.argv:
    at(sys.argv[sys.argv.index("--at") + 1])
    sys.exit(0)

# 1. The scan over every tracked file, and its control.
files = tracked(ROOT)
no_links = False
not_run = None if files is not None else "%s is no git checkout, so the tracked files were not scanned" % ROOT
if files is not None:
    hits, looked = scan(ROOT, files)
    check("the scan read the tracked files", looked > 100, "read %d file(s)" % looked)
    check("tracked files hold no old registry name", not hits,
          "%d hit(s), first: %s" % (len(hits), "; ".join(hits[:5])))
planted = hits_in("forge/lib.py", "x = 1\nnames = lib." + "profiles()\n")
check("control: a name put back is reported with its file and line",
      planted == ["old registry name in forge/lib.py:2 (lib." + "profiles()"], repr(planted))
check("control: a line that names the new folder too is the rename's own text, not a hit",
      not hits_in("x", "config/" + "profiles/ was renamed config/projects/\n"), "")

# 2. The old folder only, and the link, in a toy checkout's config/ with lib pointed at it.
from forge import lib  # noqa: E402

gone_names = [n for n in ("RENAMED", "RENAMED_BLOCKED", "require_registry") if hasattr(lib, n)]
check("lib has no rename-refusal names", not gone_names, "still there: %s" % gone_names)

top = sandbox.mkdtemp("registry-names-")
try:
    cfg = os.path.join(top, "config")
    old_dir, new_dir = os.path.join(cfg, "profiles"), os.path.join(cfg, "projects")
    os.makedirs(old_dir)
    with open(os.path.join(old_dir, "demo.claude.json"), "w") as fh:
        fh.write('{"project": "demo", "project_path": "/srv/demo"}\n')
    real = lib.PROJECTS
    lib.PROJECTS = new_dir
    try:
        try:
            got = lib.projects()
        except SystemExit as e:
            got = "exit %r" % (e.code,)
        check("old folder only: lib.projects() reads no projects and does not exit", got == {}, "%s" % (got,))
        if lib.sysutil.can_symlink():
            os.symlink("profiles", new_dir)
            check("link: lib.projects() reads through it", list(lib.projects()) == ["demo"], repr(lib.projects()))
        else:
            no_links = True
    finally:
        lib.PROJECTS = real
finally:
    sandbox.cleanup()

print("%d check(s), %d failure(s)" % (n_checks[0], len(failures)))
if no_links:
    not_run = (not_run + "; " if not_run else "") + "the link case needs symbolic links, which this system refuses"
if not failures and not_run:
    # Neither a pass nor a fail (rule 4): forge test shows the last line as a WARN.
    print("NOT RUN, NOT ARMED: " + not_run)
    sys.exit(77)
sys.exit(1 if failures else 0)
