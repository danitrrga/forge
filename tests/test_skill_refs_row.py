#!/usr/bin/env python3
"""plasma doctor row `skill refs`: a skills_keep name that is not installed on this machine is a WARN, not a FAIL (a skill can be installed
on another machine of the user's), while the real defects stay FAILs: `skills_keep: []` (trimming on, every global skill off), a project
file that cannot be read, and no project read at all. A dangling name next to one of those is a FAIL.

Toy world: scripts/sync/verify_skill_refs.py in a mini root, a toy HOME with ~/.claude/skills and projects in the toy stack's config/projects.
The row is looked up in cli.CHECKS and run as cmd_doctor runs it (a callable gives its Result; a command is PASS on exit 0, else FAIL).
Controls: skills_keep [] alone, an unreadable file alone, dangling plus [], dangling plus an unreadable file, and no project at all are each
a FAIL; every name resolving is a PASS saying how many projects and names it looked at.
Seen failing on 45cdd4d7 (the row a command that exits 1 on any dangling name):
  FAIL dangling names only: level 'FAIL', want 'WARN': ! app  2 dangling: omarchy, diagnose-crash -- fix the project's skills_keep
  FAIL dangling names only: detail lacks 'app: omarchy, diagnose-crash not installed on this machine'
  FAIL dangling names only: the script exits 1, want 3 (only the row's WARN is new: the script alone still says not every name resolves)
"""
import json
import os
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.realpath(__file__)))
import sandbox  # noqa: E402

failures = []
tmps = []

PROBE = """
import sys; sys.path.insert(0, %r)
from plasma import lib, cli
lib.ROOT = %r
name, cmd, fix = [c for c in cli.CHECKS if c[0] == "skill refs"][0]
if callable(cmd):
    r = cmd(*sys.argv[1:])
    r = r._replace(detail="%%s -- %%s" %% (r.detail, fix)) if r.level != "PASS" else r
    print(r.level + "|" + r.detail)
else:
    p = lib.run(cmd, capture=True)
    last = ((p.stdout or p.stderr).strip().splitlines() or [""])[-1].strip()
    print(("PASS|" + last) if p.returncode == 0 else "FAIL|%%s -- %%s" %% (last, fix))
"""


def world(keeps, raw=None, installed=("alpha", "beta")):
    """A toy world whose installed skills are `installed` and whose projects are `keeps` ({name: skills_keep}); `raw` {file: text} are written as is."""
    tmp = sandbox.mkdtemp("skill-refs-row-")
    tmps.append(tmp)
    root, home = os.path.join(tmp, "plasma"), os.path.join(tmp, "home")
    stack = sandbox.stack_of(home)
    os.makedirs(os.path.join(stack, "config", "projects"))
    sandbox.mini_root(root, os.path.join("scripts", "sync", "verify_skill_refs.py"), stack=stack)
    for s in installed:
        os.makedirs(os.path.join(home, ".claude", "skills", s))
        with open(os.path.join(home, ".claude", "skills", s, "SKILL.md"), "w") as f:
            f.write("---\nname: %s\n---\n" % s)
    for n, keep in keeps.items():
        with open(os.path.join(stack, "config", "projects", n + ".claude.json"), "w") as f:
            json.dump({"project_path": "~/" + n} if keep is None else {"skills_keep": keep, "project_path": "~/" + n}, f)  # None: the key is dropped
    for fname, text in (raw or {}).items():
        with open(os.path.join(stack, "config", "projects", fname), "w") as f:
            f.write(text)
    return tmp


def run(tmp, *only):
    """(the row's level (of the project `only` when given), its detail, the script's exit code, the script's output)."""
    env = sandbox.bare_env(os.path.join(tmp, "home"), tmp)
    root = os.path.join(tmp, "plasma")
    r = subprocess.run([sys.executable, "-c", PROBE % (sandbox.PLASMA, root), *only], cwd=tmp, env=env,
                       stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, timeout=60)
    level, _, detail = r.stdout.strip().partition("|")
    s = subprocess.run([sys.executable, os.path.join(root, "scripts", "sync", "verify_skill_refs.py")], cwd=tmp, env=env,
                       stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, timeout=60)
    return level, detail, s.returncode, s.stdout


def want(label, got, expected):
    if got != expected:
        failures.append("%s: %r, want %r" % (label, got, expected))


def main():
    # Dangling names only: a WARN naming the project and the skills, how much it looked at, the script's own exit 3.
    level, detail, rc, out = run(world({"app": ["alpha", "omarchy", "diagnose-crash"]}))
    want("dangling names only: level", level, "WARN")
    if "app: omarchy, diagnose-crash not installed on this machine" not in detail:
        failures.append("dangling names only: detail lacks 'app: omarchy, diagnose-crash not installed on this machine': %r" % detail)
    if "1 project(s)" not in detail or "3 name(s)" not in detail:
        failures.append("dangling names only: detail does not say it looked at 1 project(s) and 3 name(s): %r" % detail)
    want("dangling names only: the script exits 3 (its own WARN), not 1", rc, 3)
    # Two projects: each is named with its own names.
    level, detail, rc, out = run(world({"one": ["omarchy"], "two": ["alpha", "diagnose-crash"], "three": ["beta"]}))
    want("two projects with dangling names: level", level, "WARN")
    if "one: omarchy" not in detail or "two: diagnose-crash" not in detail or "three" in detail.split("--")[0]:
        failures.append("two projects with dangling names: detail %r does not name one: omarchy and two: diagnose-crash, only" % detail)

    # For one project, its own names alone: another's dangling name or empty list is not its trouble.
    # Red before: "one project of three: level: '', want 'WARN'" (TypeError: skill_refs_row() takes 0 positional arguments but 1 was given).
    three = world({"one": ["omarchy"], "two": ["alpha"], "three": []})
    level, detail, rc, out = run(three, "one")
    want("one project of three: level", level, "WARN")
    want("one project of three: its own name", ("one: omarchy" in detail, "1 project(s)" in detail), (True, True))
    want("a clean project beside two bad ones: level", run(three, "two")[0], "PASS")

    # Every name resolves: a PASS that says how much it looked at.
    level, detail, rc, out = run(world({"app": ["alpha", "beta"], "web": ["alpha"], "all": ["*"]}))
    want("all names resolve: level", level, "PASS")
    want("all names resolve: script exit", rc, 0)
    if "3 project(s)" not in detail or "3 name(s)" not in detail:
        failures.append("all names resolve: detail does not say it looked at 3 project(s) and 3 name(s): %r" % detail)

    # Negative controls: the real defects stay FAILs.
    # The row is the script's last line, so that line names the project. Seen failing: "... 1 problem(s) -- fix the project's skills_keep, ...".
    level, detail, rc, out = run(world({"app": [], "web": ["alpha"]}))
    want("skills_keep []: level", level, "FAIL")
    want("skills_keep []: the row names the project", "app: skills_keep is []" in detail, True)
    want("a project file that cannot be read: level", run(world({}, raw={"broken.claude.json": "{not json"}))[0], "FAIL")
    want("dangling plus skills_keep []: level", run(world({"app": ["omarchy"], "bare": []}))[0], "FAIL")
    want("dangling plus skills_keep []: script exit", run(world({"app": ["omarchy"], "bare": []}))[2], 1)
    want("dangling plus an unreadable file: level", run(world({"app": ["omarchy"]}, raw={"broken.claude.json": "{not json"}))[0], "FAIL")
    level, detail, rc, out = run(world({}))
    want("no project at all: level", level, "FAIL")
    want("no project at all: script exit", rc, 1)
    # A project with no skills_keep is read, and has no names to look at.
    level, detail, rc, out = run(world({"app": None, "web": ["alpha"]}))
    want("a project without skills_keep beside a resolving one: level", level, "PASS")

    for msg in failures:
        print("FAIL", msg)
    print("%d failure(s)" % len(failures))
    sandbox.cleanup(failures)
    sys.exit(1 if failures else 0)


if __name__ == "__main__":
    main()
