#!/usr/bin/env python3
"""On Windows a project's main checkout names `.claude/settings.local.json` in `.worktreeinclude`, the list of files that Orca and Claude Code
copy into each new worktree, and git shows no change for it.

A toy home (tests/sandbox.py) with one project for each kind of folder: no file yet, a person's own file, one that holds the line, one that
git tracks, one that is a link, a linked worktree, a folder inside a repository, a folder without git, a repository whose tracked .gitignore
hides the settings file, three such repositories whose .worktreeinclude holds the line already (a person's own file, one that git tracks, a
link), and a bots file. The system is an argument, so every system runs all of it.

Seen failing without the step:
  FAIL .worktreeinclude of the main checkout = missing, want ['.claude/settings.local.json']
Seen failing while only a line that Plasma adds had the settings file hidden in the clone's exclude file:
  FAIL git status in the worktree of named on the older commit = ['?? .claude/settings.local.json'], want []
"""
import argparse
import contextlib
import io
import json
import os
import shutil
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.realpath(__file__)))
import fakebin  # noqa: E402
import sandbox  # noqa: E402

TOY = sandbox.mkdtemp("worktree-include-test-")
HOME, BIN = os.path.join(TOY, "home"), os.path.join(TOY, "bin")
STACK = sandbox.stack_of(HOME)
PROJECTS, CODE = os.path.join(STACK, "config", "projects"), os.path.join(HOME, "code")
os.makedirs(HOME)
sandbox.set_home(HOME)
sandbox.stub_claude(BIN, os.path.join(TOY, "claude.log"))
os.environ["PATH"] = fakebin.path_with(BIN)
for var in ("CLAUDE_PROJECT_DIR", "PLASMA_WRITE_LOG", "XDG_CONFIG_HOME", "CLAUDE_CONFIG_DIR", "CODEX_HOME"):
    os.environ.pop(var, None)
os.environ.update(sandbox.GIT_ENV)
sandbox.seed(os.path.join(TOY, "plasma"), STACK)
with open(os.path.join(STACK, "config", "plasma.json"), "w") as f:  # before the import, which reads it
    json.dump({"integrations": {"codex": False, "agy": False, "consent": False}}, f)
sys.path.insert(0, sandbox.PLASMA)
from plasma import cli, lib, skills, sync, uninstall  # noqa: E402

sandbox.assert_toy_homes(lib, HOME)
lib.may_write = lambda: (True, "")  # this checkout may be a linked worktree, which never writes

SETTINGS = ".claude/settings.local.json"
PRINTED = "   would write .worktreeinclude (+.claude/settings.local.json)"
OWN = b"local.env\r\nnotes/\r\n"
HAS = b"local.env\n.claude/settings.local.json\n"
failures, looked = [], [0]


def want(what, got, wanted):
    looked[0] += 1
    if got != wanted:
        failures.append(what)
        print("FAIL %s = %s, want %s" % (what, got, wanted))


def at(name, *rel):
    return os.path.join(CODE, *name.split("/"), *rel)


def write(path, data):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "wb") as fh:
        fh.write(data if isinstance(data, bytes) else json.dumps(data).encode())


def read(path):
    try:
        with open(path, "rb") as fh:
            return fh.read()
    except (FileNotFoundError, NotADirectoryError):  # Linux says the second below a linked worktree's .git, a file
        return None


def include(name):
    data = read(at(name, ".worktreeinclude"))
    return "missing" if data is None else data.decode().splitlines()


def project(name, folder=None, **fields):
    write(os.path.join(PROJECTS, name + ".claude.json"), dict({"project": name, "project_path": at(folder or name), "command_guard": True}, **fields))


def commit(name, **files):
    """A commit in repository `name`, made when it is not there, of `files` ({path with _ for the dot: bytes})."""
    if not os.path.isdir(at(name, ".git")):
        os.makedirs(at(name), exist_ok=True)
        sandbox.git(at(name), "init", "-q")
    for path, data in files.items():
        write(at(name, path.replace("_", ".", 1)), data)
    sandbox.git(at(name), "add", "-A")
    sandbox.git(at(name), "commit", "-q", "-m", "toy")
    return sandbox.git(at(name), "rev-parse", "HEAD").strip()


def status(folder):
    return subprocess.run(["git", "-C", folder, "status", "--porcelain", "--untracked-files=all"], capture_output=True, text=True,
                          check=True).stdout.splitlines()


def state(name):
    """{path: bytes} of every file of folder `name` outside .git, and of its clone's own exclude file."""
    out = {"exclude": read(at(name, ".git", "info", "exclude"))}
    for d, dirs, names in os.walk(at(name)):
        dirs[:] = [x for x in dirs if x != ".git"]
        out.update({os.path.relpath(os.path.join(d, n), at(name)): read(os.path.join(d, n)) for n in names if n != ".git"})
    return out


@contextlib.contextmanager
def system(windows):
    """The sync's step runs as on Windows, or as on another system."""
    real = getattr(skills, "worktree_include", None)
    skills.worktree_include = lambda ctx, prof: real(ctx, prof, windows)
    try:
        yield
    finally:
        skills.worktree_include = real


def run_sync(windows, *flags):
    """(exit code, output lines) of the generator over every project."""
    out = io.StringIO()
    with system(windows), contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
        code = sync.agent_config(["--all", *flags])
    return code, out.getvalue().splitlines()


def home():
    """The toy home; returns (the projects' names, {repository: its commit from before its .gitignore}, whether a link could be made)."""
    for n in os.listdir(PROJECTS):
        os.remove(os.path.join(PROJECTS, n))
    write(os.path.join(HOME, ".plasma", "credentials", "secrets.json"), {})
    for name in ("plain", "own", "has", "mono", "link"):
        commit(name, README=b"toy\n")
    commit("tracked", _worktreeinclude=b"local.env\n")
    older = {n: commit(n, README=b"toy\n") for n in ("hidden", "named", "named-link")}
    older["named-tracked"] = commit("named-tracked", _worktreeinclude=HAS)
    for name in older:
        commit(name, _gitignore=b".claude/\n")
    write(at("named", ".worktreeinclude"), HAS)
    write(at("own", ".worktreeinclude"), OWN)
    write(at("has", ".worktreeinclude"), HAS)
    sandbox.git(at("plain"), "worktree", "add", "-q", "--detach", at("linked"))
    os.makedirs(at("mono", "sub"))
    os.makedirs(at("folder"))
    write(os.path.join(TOY, "elsewhere"), b"local.env\n")
    write(os.path.join(TOY, "elsewhere-named"), HAS)
    linkable = True
    try:
        sandbox.link(os.path.join(TOY, "elsewhere"), at("link", ".worktreeinclude"))
        sandbox.link(os.path.join(TOY, "elsewhere-named"), at("named-link", ".worktreeinclude"))
    except OSError as e:
        linkable = False
        del older["named-link"]
        print("a .worktreeinclude that is a link: %s(%s)" % (lib.NOT_ARMED, e))
    names = ["plain", "own", "has", "tracked", "hidden", "linked", "folder", "named", "named-tracked"] + (["link", "named-link"] if linkable else [])
    for name in names:
        project(name)
    project("sub", "mono/sub")
    commit("bots/bot-a", README=b"toy\n")
    write(os.path.join(PROJECTS, "bots.claude.json"), {"type": "bots", "project": "bots", "project_path": at("bots"), "command_guard": True})
    return names, older, linkable


def row(only=None, windows=True):
    """(level, detail) of the doctor's row."""
    r = [fn for name, fn, _ in cli.CHECKS if name == "worktree include"][0](only, windows)
    return r.level, r.detail


def main():
    names, older, linkable = home()
    before = {n: state(n) for n in names + ["mono", "bots/bot-a"]}
    added = ["plain", "own", "hidden"]  # where Plasma writes the line

    code, _ = run_sync(False, "--apply")
    want("exit code on another system", code, 0)
    want("files on another system", [n for n in before if state(n).get(".worktreeinclude") != before[n].get(".worktreeinclude")], [])
    code, dry = run_sync(True)
    _, off = run_sync(False)
    want("lines the step adds to a dry-run", ([l for l in dry if l not in off], [l for l in dry if l != PRINTED] == off), ([PRINTED] * 3, True))
    want("a dry-run wrote", include("plain"), "missing")

    code, out = run_sync(True, "--apply")
    want(".worktreeinclude of the main checkout", include("plain"), [SETTINGS])
    if failures:
        return  # nothing below can hold without the line
    want("exit code and ! lines", (code, [l for l in out if l.lstrip().startswith("!")]), (0, []))
    want("git status of the main checkout", status(at("plain")), [])
    want("the person's own file", read(at("own", ".worktreeinclude")), OWN + b".claude/settings.local.json\r\n")
    want("git status beside the person's own file", status(at("own")), ["?? .worktreeinclude"])
    for name in ("has", "tracked", "named", "named-tracked") + (("link", "named-link") if linkable else ()):
        want(".worktreeinclude of %s" % name, read(at(name, ".worktreeinclude")), before[name][".worktreeinclude"])
    want("git status of the repository that tracks the file", status(at("tracked")), [])
    for name in ("linked", "mono", "mono/sub", "folder", "bots", "bots/bot-a"):
        want(".worktreeinclude of %s" % name, include(name), "missing")
        if name != "bots" and name != "mono":
            want("the settings file of %s" % name, os.path.exists(at(name, SETTINGS)), True)

    # A .gitignore hides the settings file only from the commit that has it: each worktree below stands on an older one.
    # Seen failing without the exclude step: git status in the worktree on the older commit = ['?? .claude/settings.local.json'], want []
    for name, old in older.items():
        tree = os.path.join(TOY, "tree-" + name)
        sandbox.git(at(name), "worktree", "add", "-q", "--detach", tree, old)
        os.makedirs(os.path.join(tree, ".claude"))
        shutil.copyfile(at(name, SETTINGS), os.path.join(tree, SETTINGS))
        want("git status in the worktree of %s on the older commit" % name, status(tree), [])

    synced = {n: state(n) for n in before}
    code, out = run_sync(True, "--apply")
    want("a second sync: exit code, files changed, lines", (code, [n for n in before if state(n) != synced[n]], [l for l in out if "worktreeinclude" in l]),
         (0, [], []))

    # The doctor. Nine main checkouts, seven without the links; one that git tracks and one that is a link lack the line.
    count = "%d main checkout(s)" % (9 if linkable else 7)
    level, detail = row()
    want("the row over every project", (level, count in detail, "tracked" in detail and SETTINGS in detail and "commit" in detail,
                                        [n for n in ("plain", "own", "has", "hidden", "named") if n in detail]), ("WARN", True, True, []))
    want("the row of a project with the line", (row("plain")[0], "1 main checkout(s)" in row("plain")[1]), ("PASS", True))
    os.remove(at("plain", ".worktreeinclude"))
    level, detail = row("plain")
    want("the row of a project without the line", (level, "plasma sync --apply plain" in detail), ("WARN", True))
    want("the row of a folder inside a repository", (row("sub")[0], lib.NOT_ARMED in row("sub")[1]), ("SKIP", True))
    # Seen failing first: the row of a project file with no project_path, asked from inside a repository = ('PASS', False), want ('SKIP', True)
    write(os.path.join(PROJECTS, "nowhere.claude.json"), {"project": "nowhere"})
    here = os.getcwd()
    os.chdir(at("own"))
    try:
        level, detail = row("nowhere")
    finally:
        os.chdir(here)
        os.remove(os.path.join(PROJECTS, "nowhere.claude.json"))
    want("the row of a project file with no project_path, asked from inside a repository", (level, lib.NOT_ARMED in detail), ("SKIP", True))
    want("the row on another system", (row(windows=False)[0], lib.NOT_ARMED in row(windows=False)[1]), ("SKIP", True))
    want("plasma doctor NAME has the row", "worktree include" in [n for n, _, _ in cli.project_checks("plain", lib.projects()["plain"], None)], True)
    run_sync(True, "--apply")
    want("the line after the next sync", include("plain"), [SETTINGS])

    for name in added + ["has"] + [n for n in older if n != "hidden"]:
        project(name, frozen=True)
        with contextlib.redirect_stdout(io.StringIO()) as out:
            code = uninstall.main(argparse.Namespace(integration=None, project=name, apply=True))
        want("exit code of the uninstall of %s" % name, code, 0)
        now = state(name)
        want("files of %s that the uninstall left changed" % name, sorted(p for p in set(now) | set(before[name]) if now.get(p) != before[name].get(p)), [])


main()
print("looked at %d checks, %d failed" % (looked[0], len(failures)))
sandbox.cleanup(bool(failures))
sys.exit(1 if failures else 0)
