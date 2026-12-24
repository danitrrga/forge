#!/usr/bin/env python3
"""T9 of .apex/durable/portable-design.md (sections 6 and 10, point 3): what a stranger gets from `plasma init` and
`plasma new`, run in a world the way a stranger has it.

The world is W/plasma (an engine-only copy: sandbox.copy_engine, `git init`, one commit), W/home (the HOME
of every command) and W/projects/demo (a repository with one commit), side by side, which is the shape
lib.may_write allows a toy HOME to write. npm, pnpm, codex and systemctl are logging stubs first on PATH, so a
run that reaches for any of them leaves a line in W/log. Nothing is read from or written to the real
HOME or this checkout's data: the copy has no config/plasma.json, no project and no credentials. There is
no `unshare`: with every integration off nothing connects, and runners that restrict user namespaces
could not run it.

Run: `init --yes --without codex,agy`, then `add demo`. Assertions (each prints what it counted, and fails
at a count of 0):
  init exits 0 and no stub was called; every path plasma logged (PLASMA_WRITE_LOG) lies under W; every hook
  command in the world's ~/.claude/settings.json names a script that exists; zero skills are linked and the
  relink step says SKIP; no file init changed or created holds the real HOME; `plasma doctor` exits 0 with
  no FAIL or WARN line, and the rows a stranger has nothing to run for say NOT RUN, NOT ARMED; a second
  `plasma sync --all` dry-run has no pending write; `plasma new` leaves the project's tracked files alone
  and its untracked files are exactly the set pinned below; init twice, and add of a missing directory, a
  registered name and a name that is not kebab-case are each refused and write nothing.
Controls, run every time in the same world and put back afterwards:
  (a) a user_hooks row whose script is not there: the hook-path assertion, over ~/.claude/settings.json and demo's
      settings.local.json, fails and names the missing script, then passes again once the row is taken out;
  (b) the real HOME in a project env: the no-real-HOME assertion fails and names the file, then passes again;
  (c) on a machine that has the private data (config/projects/ beside
      config/publish-deny.txt): a world built with sandbox.copy_checkout(untracked=True), which carries every
      project, fails the `only the plasma and demo projects` assertion; elsewhere NOT RUN;
  (d) a user_hooks row that names no script: the integrations row is a FAIL (something is configured and
      nothing could be checked), where the same world without the row is a SKIP.
Also: the choice logic (--yes, --with, --without, the one question) as a pure function; `--track` refused and `--from`; and the doctor rows that FAIL on a legitimate zero (no project asks for the worktree guard, no
config/toolchain.json) as SKIP, with the zero where something is configured still a FAIL.

Seen failing before `init` existed (this file as it is): the first command died with
`plasma: error: argument cmd: invalid choice: 'init' (choose from 'sync', 'doctor', 'metrics', 'test',
'toolchain', 'session-start', 'check-public', 'commit')`, exit 2. The red messages of each later change are
in the commit that made it. Not here: the byte-identity of the real dry-runs (scripts/dev/gate.py)."""
import contextlib
import io
import json
import os
import shlex
import shutil
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.realpath(__file__)))
import fakebin  # noqa: E402
import sandbox  # noqa: E402

sandbox.need_symlinks()  # plasma init stops with a FAIL where links are refused (Windows without Developer Mode, by decision)

sys.path.insert(0, sandbox.PLASMA)
from plasma import cli, completion, lib, sysutil, toolchain  # noqa: E402  (pure functions and two path constants only: nothing here writes through them)

failures, notrun, n_checks = [], [], [0]
# XDG_CONFIG_HOME an empty directory: git reads $XDG_CONFIG_HOME/git/ignore whatever GIT_CONFIG_GLOBAL says, and a developer's own global
# ignore of `.claude/settings.local.json` hid a file from `git status` here while CI listed it (3.6 U2c: ci-local passed, CI failed).
GIT_ENV = dict(os.environ, XDG_CONFIG_HOME=sandbox.mkdtemp("fresh-install-xdg-"), **sandbox.GIT_ENV)
MISSING_HOOK = os.path.join("nope", "missing-hook.py")
INTEGRATIONS = ("codex", "agy", "consent")
# init switches on what it finds on PATH, so each integration this machine may have is named. Red where agy is installed, with codex alone:
# "FAIL plasma.json: every integration off -- {'codex': False, 'agy': True, 'consent': False}, want {'codex': False, 'agy': False, ...".
INIT = ("init", "--yes", "--without", "codex,agy")
# What `plasma new` leaves untracked in a project whose own files it must not touch: nothing. An untrimmed
# project with no servers needs no .claude/settings.local.json, there is no pointer in CLAUDE.md, no ignore
# line and no .codex/ with Codex off, and sync_system_doc.py writes the copy of AGENT-SYSTEM.md into a
# repo-owned project only where the repo's own ignore rules already cover it (it prints SKIP-doc, and that is
# not a pending write). The one thing add does for such a project is its key in ~/.claude.json.
# 3.6 U2c: the one file plasma writes there is .claude/settings.local.json, which holds only the `permissions.deny` rules that keep a project's agents
# out of plasma (every project but plasma's own gets them, a fresh install's demo project included); the test below pins its keys.
# plasma ignores its own .claude/settings.local.json through one line in .git/info/exclude (#485): nothing of the demo project is untracked
DEMO_UNTRACKED = set()
REAL_HOME = sysutil.real_home()
ASK_CODEX = "Codex found: manage its config too? [Y/n]"
ASK_GSD = "pnpm found: install GSD (planning skills, unpatched from its package with pnpm dlx @opengsd/gsd-core)? [Y/n]"


# What the stack's .gitignore must hold: the stack is pushed, so it carries the engine's credential block.
CREDENTIAL_LINES = ("config/secrets*", "credentials/", ".env", ".secrets", ".secrets/", "client_secret_*.json",
                    "*googleusercontent.com.json", "*.bak")


def check(label, ok, detail=""):
    n_checks[0] += 1
    if not ok:
        failures.append("%s -- %s" % (label, detail))


def want(label, got, expected):
    check(label, got == expected, "%r, want %r" % (got, expected))


def tail(text, n=6):
    return " | ".join(text.strip().splitlines()[-n:])


# ---------------------------------------------------------------- the world

def stub(bin_dir, log_dir, name, extra=""):
    """An executable `name` (tests/fakebin.py: a .cmd on Windows) that appends its argv to log_dir/name.log, then runs `extra`
    (Python, with sys imported)."""
    fakebin.script(bin_dir, name, "import sys\nwith open(%r, 'a') as fh:\n    fh.write(' '.join(sys.argv[1:]) + '\\n')\n%s\n"
                   % (os.path.join(log_dir, name + ".log"), extra))


_WORLD_BASE = None


def _world_base():
    """One copy of the engine + demo git repo, copied per World so copy_engine and 6 git calls run once."""
    global _WORLD_BASE
    if _WORLD_BASE is None or not os.path.isdir(_WORLD_BASE):
        base = sandbox.mkdtemp("fresh-install-base-")
        root, demo = os.path.join(base, "plasma"), os.path.join(base, "demo")
        os.makedirs(demo)
        sandbox.copy_engine(root)
        sandbox.git(root, "init", "-q")
        sandbox.git(root, "add", "-A")
        sandbox.git(root, "commit", "-q", "-m", "engine")
        with open(os.path.join(demo, "README.md"), "w") as fh:
            fh.write("demo\n")
        sandbox.git(demo, "init", "-q")
        sandbox.git(demo, "add", "-A")
        sandbox.git(demo, "commit", "-q", "-m", "demo")
        _WORLD_BASE = base
    return _WORLD_BASE


class World:
    def __init__(self, tag):
        base = _world_base()
        self.top = sandbox.mkdtemp("fresh-install-%s-" % tag)
        self.root = os.path.join(self.top, "plasma")
        self.home = os.path.join(self.top, "home")
        self.demo = os.path.join(self.top, "projects", "demo")
        self.logs = os.path.join(self.top, "log")
        self.tmp = os.path.join(self.top, "tmp")
        for d in (self.home, self.logs, self.tmp, os.path.dirname(self.demo)):
            os.makedirs(d)
        shutil.copytree(os.path.join(base, "plasma"), self.root)
        shutil.copytree(os.path.join(base, "demo"), self.demo)
        # A stranger's engine carries no plugin: apex is a repository of its own, here a toy clone of it beside the checkout.
        self.apex = os.path.join(self.top, "apex")
        shutil.copytree(os.path.join(sandbox.PLASMA, "tests", "fixtures", "toy-apex"), self.apex)
        bin_dir = os.path.join(self.top, "stubs")
        npm_root = os.path.join(self.top, "npm-root")
        os.makedirs(npm_root)
        for name in ("npm", "pnpm", "codex", "systemctl"):
            # `npm root -g` names an empty directory: nothing is installed, and an install does nothing.
            stub(bin_dir, self.logs, name, "if sys.argv[1:3] == ['root', '-g']:\n    print(%r)" % npm_root if name == "npm" else "")
        sandbox.fake_tool(bin_dir, "claude")  # a stranger has Claude Code: a machine without it gets a WARN (test_adapter_claude.py)
        self.env = sandbox.bare_env(self.home, self.tmp, bin_dir=bin_dir,
                                    PLASMA_WRITE_LOG=os.path.join(self.logs, "writes.log"),
                                    GIT_AUTHOR_NAME="t", GIT_AUTHOR_EMAIL="t@example.com",
                                    GIT_COMMITTER_NAME="t", GIT_COMMITTER_EMAIL="t@example.com")

    def plasma(self, *args):
        """(exit code, stdout and stderr) of `bin/plasma args` from the checkout."""
        r = subprocess.run([sys.executable, os.path.join(self.root, "bin", "plasma")] + list(args), cwd=self.root,
                           env=self.env, capture_output=True, text=True, timeout=600)
        return r.returncode, r.stdout + r.stderr

    def path(self, *parts):
        return os.path.join(self.root, *parts)

    def stack(self, *parts):
        """A path in the stack <stack> (config/, skills/) of the world's HOME."""
        return os.path.join(sandbox.stack_of(self.home), *parts)

    def machine(self, *parts):
        """A path in the machine folder ~/.plasma (credentials/, data/, logs/, state/, plugins/) of the world's HOME."""
        return os.path.join(self.home, ".plasma", *parts)

    def stub_calls(self):
        out = {}
        for name in ("npm", "pnpm", "codex", "systemctl"):
            p = os.path.join(self.logs, name + ".log")
            out[name] = open(p).read().splitlines() if os.path.exists(p) else []
        return out

    def snapshot(self):
        """The world's files as sandbox.manifest sees them (.git directories left out), less the
        stubs' logs and the write log."""
        return {k: v for k, v in sandbox.manifest(self.top).items() if k != "log" and not k.startswith("log" + os.sep)}

    def written(self):
        p = os.path.join(self.logs, "writes.log")
        return [l.split(" ", 1)[1] for l in open(p).read().splitlines() if " " in l] if os.path.exists(p) else []


def changed_since(before, after):
    """The paths added or changed between two snapshots, by kind, mode and content (not mtime)."""
    return sorted(k for k, v in after.items() if k not in before or before[k][:3] != v[:3])


def read_json(path):
    try:
        with open(path, encoding="utf-8") as fh:
            return json.load(fh)
    except (OSError, ValueError):
        return None


def write_json(path, doc):
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(doc, fh, indent=2)


def git_out(*argv):
    return subprocess.run(["git"] + list(argv), capture_output=True, text=True, env=GIT_ENV).stdout


# ---------------------------------------------------------------- the assertions

def hook_commands(home, also=()):
    """Every hook command identity (lib.hook_line) in home/.claude/settings.json, then in each settings file of `also` (a project's
    .claude/settings.local.json, where the hooks written per project land)."""
    out = []

    def walk(x):
        if isinstance(x, dict):
            line = lib.hook_line(x)
            if line is not None:
                out.append(line)
            for v in x.values():
                walk(v)
        elif isinstance(x, list):
            for v in x:
                walk(v)
    for f in (os.path.join(home, ".claude", "settings.json"),) + tuple(also):
        walk((read_json(f) or {}).get("hooks"))
    return out


def hook_check(home, also=()):
    """(how many hook commands name a path, [(command, path)] for each path that does not exist) over
    every hook command in home/.claude/settings.json and the settings files of `also`. A `~/` in a
    command is the world's HOME."""
    checked, missing = 0, []
    for command in hook_commands(home, also):
        parts = lib.hook_parts(command)
        if parts is not None:
            words = parts
        else:
            line = command.replace("\\", "/") if os.name == "nt" else command  # a Windows path's backslashes are escapes to shlex
            try:
                words = shlex.split(line)
            except ValueError:
                words = line.split()
        paths = [os.path.join(home, w[2:]) if w.startswith("~/") else w for w in words[1:]
                 if w.startswith(("/", "~/")) or (os.name == "nt" and w[1:3] == ":/")]
        checked += bool(paths)
        missing += [(command, p) for p in paths if not os.path.exists(p)]
    return checked, missing


def real_home_in(world, files):
    """The files of `files` (paths relative to the world) whose text holds the real HOME. The world's own paths and the interpreter's
    (a hook row names it on Windows) are taken out first: both may lie under the real profile there. Each path is looked for as written, JSON-escaped
    and with forward slashes (one spelling on POSIX)."""
    spell = lambda p: {s.encode() for s in (p, p.replace("\\", "\\\\"), p.replace("\\", "/"))}
    out = []
    for rel in files:
        p = os.path.join(world.top, rel)
        if os.path.isfile(p) and not os.path.islink(p):
            with open(p, "rb") as fh:
                text = fh.read()
            for own in sorted(spell(world.top) | spell(sysutil.interpreter()), key=len, reverse=True):
                text = text.replace(own, b"")
            if any(needle in text for needle in spell(REAL_HOME)):
                out.append(rel)
    return out


def only_plasma_and_demo(projects_dir):
    """(whether the projects are exactly plasma and demo, the names found)."""
    names = sorted(n[:-len(".claude.json")] for n in os.listdir(projects_dir) if n.endswith(".claude.json")) if os.path.isdir(projects_dir) else []
    return names == ["demo", "plasma"], names


def untracked_files(project):
    """({untracked paths}, [every other status line]) of a project, listing each untracked file."""
    lines = git_out("-C", project, "status", "--porcelain", "--untracked-files=all").splitlines()
    return {l[3:] for l in lines if l.startswith("??")}, [l for l in lines if not l.startswith("??")]


# ---------------------------------------------------------------- the choice logic, as a pure function

def choice_cases():
    asked = []

    def run(yes, with_names, without_names, have, answer=True):
        del asked[:]

        def ask(question):
            asked.append(question)
            return answer
        got, why = cli.init_choices(yes, with_names, without_names, have, ask)
        return got, why, list(asked)

    both, neither = {"codex": True, "agy": False, "pnpm": True}, {"codex": False, "agy": False, "pnpm": False}  # init_preflight reports every optional adapter
    off = {k: False for k in INTEGRATIONS}
    # D5: `gsd` is no longer an integration, so init neither asks about GSD nor returns a `gsd` key, whatever is on PATH.
    # Red on 987388c (as the checks printed there):
    #   "FAIL init_choices --yes with pnpm on PATH asks nothing and returns no gsd key -- ({'codex': False, 'gsd': True,
    #    'consent': False, ...}, None, []), want ({'codex': False, 'consent': False, ...}, None, [])"
    #   "FAIL init_choices asks the one question, and takes `no` -- ({... 'gsd': False ...}, [ASK_CODEX, ASK_GSD]), want (..., [ASK_CODEX])",
    #   "... asks only about what --without left open" and "... asks only about the tools it found" (each still asked ASK_GSD), and
    #   "FAIL init_choices --with gsd is refused as an unknown integration is refused, naming gsd -- got {... 'gsd': True ...}, None".
    got, why, q = run(True, [], [], {"codex": False, "agy": False, "pnpm": True})
    want("init_choices --yes with pnpm on PATH asks nothing and returns no gsd key", (got, why, q), (off, None, []))
    check("init_choices --yes with pnpm on PATH never offers GSD", "gsd" not in (got or {}) and ASK_GSD not in q, "got %r, asked %r" % (got, q))
    want("init_choices --yes takes what it found, and asks nothing", run(True, [], [], both), (dict(off, codex=True), None, []))
    want("init_choices --yes with nothing found: everything off", run(True, [], [], neither), (off, None, []))
    want("init_choices --without codex", run(True, [], ["codex"], both), (off, None, []))
    got, why, q = run(False, [], [], both, answer=False)
    want("init_choices asks the one question, and takes `no`", (got, q), (off, [ASK_CODEX]))
    got, why, q = run(False, [], ["codex"], both)
    want("init_choices asks only about what --without left open", (got, q), (off, []))
    got, why, q = run(False, [], [], {"codex": False, "agy": False, "pnpm": True})
    want("init_choices asks only about the tools it found", (got, q), (off, []))
    want("init_choices --with switches on what is not detected", run(True, ["consent"], [], neither),
         (dict(off, consent=True), None, []))
    for label, with_names, have, names, in (("--with codex without codex on PATH", ["codex"], neither, "codex"),
                                           ("--with gsd is refused as an unknown integration", ["gsd"], both, "gsd"),
                                           ("--with an unknown name", ["nope"], both, "nope")):
        got, why, q = run(True, with_names, [], have)
        check("init_choices %s is refused, naming %s" % (label, names), got is None and names in (why or ""), "got %r, %r" % (got, why))
    # caveman was an integration until it was removed: it is an unknown name now, in either list, and the
    # generic refusal names it and the names that remain.
    for flag, with_names, without_names in (("--with", ["caveman"], []), ("--without", [], ["caveman"])):
        got, why, q = run(True, with_names, without_names, both)
        want("init_choices %s caveman is refused as an unknown integration" % flag, (got, why),
             (None, "unknown integration 'caveman' (one of codex, agy, consent)"))
    got, why, q = run(True, ["agy"], ["agy"], both)
    check("init_choices a name in both lists is refused", got is None and "agy" in (why or ""), "got %r, %r" % (got, why))


# ---------------------------------------------------------------- the rows that FAIL on a legitimate zero

def level_of(result):
    return result[0].level if isinstance(result, list) else result.level


def doctor_row_cases():
    """The rows M1 recorded as FAIL on a fresh world, as results, each next to the zero that stays a
    FAIL because something is configured. In process, against a toy config/projects and a toy
    config/plasma.json (lib.PROJECTS and lib.SETTINGS, put back afterwards)."""
    top = sandbox.mkdtemp("fresh-install-rows-")
    real = (lib.PROJECTS, lib.SETTINGS, toolchain.MANIFEST)
    try:
        lib.PROJECTS = os.path.join(top, "projects")
        os.makedirs(lib.PROJECTS)
        lib.SETTINGS = os.path.join(top, "plasma.json")  # lib.projects() reads the skill_keep table: an empty one until the cases below write their own
        write_json(lib.SETTINGS, {})
        lib.settings.cache_clear()

        def project(name, **extra):
            write_json(os.path.join(lib.PROJECTS, name + ".claude.json"), dict({"project": name, "project_path": os.path.join(top, name)}, **extra))
        project("plain")
        res = cli.worktree_guard_smoke()
        want("worktree guard: no project asks for it is a SKIP, saying NOT RUN, NOT ARMED",
             (level_of(res), res.detail.startswith(cli.NOT_ARMED) if not isinstance(res, list) else None), ("SKIP", True))
        project("off", worktree_guard={"on": False, "worktree_dirs": []})
        want("worktree guard: a project that declares it off is still a SKIP", level_of(cli.worktree_guard_smoke()), "SKIP")
        project("frozen", worktree_guard=True, frozen=True)
        res = cli.worktree_guard_smoke()
        want("worktree guard: a frozen project that asks for it stays a FAIL, saying checked 0 and frozen",
             (level_of(res), "checked 0" in res.detail and "frozen" in res.detail), ("FAIL", True))

        lib.SETTINGS = os.path.join(top, "plasma.json")
        for gsd in (False, True):
            write_json(lib.SETTINGS, {"integrations": {"gsd": gsd}, "gsd_patches": True})
            lib.settings.cache_clear()
            toolchain.MANIFEST = os.path.join(top, "no-such-toolchain.json")
            results, todo, where = toolchain.check()
            # No toolchain file is a SKIP whether or not gsd is on (nothing is pinned). Red on the code that still made it a FAIL with gsd on:
            # "FAIL toolchain: no file with gsd on stays a FAIL -- ['SKIP'], want ['FAIL']" and
            # "FAIL toolchain row, no file, gsd on -- 'SKIP', want 'FAIL'" are the old assertions on the new code.
            want("toolchain: no file, gsd %s, is a SKIP, saying NOT RUN, NOT ARMED, with nothing to install" % ("on" if gsd else "off"),
                 ([r.level for r in results], results[0].detail.startswith(cli.NOT_ARMED), any(todo.values())), (["SKIP"], True, False))
            want("toolchain row, no file, gsd %s" % ("on" if gsd else "off"), toolchain.row().level, "SKIP")
            toolchain.MANIFEST = os.path.join(top, "empty-toolchain.json")
            write_json(toolchain.MANIFEST, {"tools": [], "pip": []})
            win, toolchain.sysutil.WINDOWS = toolchain.sysutil.WINDOWS, False  # Windows is a SKIP whatever the file (test_toolchain)
            try:
                want("toolchain: a file that lists nothing is a FAIL, gsd %s" % ("on" if gsd else "off"), toolchain.row().level, "FAIL")
            finally:
                toolchain.sysutil.WINDOWS = win
        # GSD on but unpatched (a stranger's): no package is pinned, because GSD comes from pnpm dlx. Red before:
        # "toolchain: gsd on, gsd_patches false, no file is a SKIP = (['FAIL'], []), want (['SKIP'], [])".
        for label, doc in (("gsd_patches false", {"integrations": {"gsd": True}, "gsd_patches": False}),
                           ("gsd_patches absent", {"integrations": {"gsd": True}})):
            write_json(lib.SETTINGS, doc)
            lib.settings.cache_clear()
            toolchain.MANIFEST = os.path.join(top, "no-such-toolchain.json")
            results, todo, where = toolchain.check()
            want("toolchain: gsd on, %s, no file is a SKIP" % label, ([r.level for r in results], any(todo.values())), (["SKIP"], False))
        lib.SETTINGS = os.path.join(top, "no-such-plasma.json")
        lib.settings.cache_clear()
        toolchain.MANIFEST = os.path.join(top, "no-such-toolchain.json")
        want("toolchain: no config/plasma.json is a SKIP, not an exit", toolchain.row().level, "SKIP")
    finally:
        lib.PROJECTS, lib.SETTINGS, toolchain.MANIFEST = real
        lib.settings.cache_clear()


# ---------------------------------------------------------------- the main world

def main_world():
    w = World("main")
    want("the world has no config/projects yet", os.path.exists(w.stack("config", "projects")), False)
    before = w.snapshot()
    # caveman was an integration until its removal: init refuses it as it refuses any unknown name, and writes
    # nothing. Red with "caveman" put back in lib.INTEGRATIONS: "init --with caveman is refused as an unknown integration, exit 1, nothing written -- exit 1: ! plasma init: failed -- doctor (exit 1) | ..." (init ran and wrote config/plasma.json).
    code, out = w.plasma("init", "--yes", "--with", "caveman")
    check("init --with caveman is refused as an unknown integration, exit 1, nothing written",
          code == 1 and "! plasma init: unknown integration 'caveman' (one of codex, agy, consent)" in out
          and not os.path.exists(w.stack("config", "plasma.json")), "exit %d: %s" % (code, tail(out, 3)))
    code, out = w.plasma(*INIT)
    check("init --yes --without codex,agy exits 0", code == 0, "exit %d: %s" % (code, tail(out)))
    # Control of the init exit rules below: every step passed or was not run (the SKIP and NOT RUN rows
    # of this world), and nothing says it failed.
    check("init with nothing broken prints no '! plasma init' line and has NOT RUN rows",
          "! plasma init" not in out and "NOT RUN, NOT ARMED" in out, tail(out, 12))
    want("no stub was called (npm, pnpm, codex, systemctl)", w.stub_calls(), {"npm": [], "pnpm": [], "codex": [], "systemctl": []})
    after = w.snapshot()
    changed = changed_since(before, after)
    check("init changed the world (%d path(s))" % len(changed), len(changed) > 0, "no path changed")
    logged = w.written()
    outside = [p for p in logged if not os.path.realpath(p).startswith(w.top + os.sep)]
    check("every path plasma logged lies under the world (%d logged)" % len(logged), len(logged) > 0 and not outside,
          "logged %d, outside: %s" % (len(logged), outside[:3]))
    named = tuple(os.path.normpath(s) for s in ("stack/config/plasma.json", "stack/config/projects/plasma.claude.json", "stack/config/mcp-registry.json",
                                               ".plasma/credentials/secrets.json", "stack/config/AGENT-SYSTEM.md"))  # printed with the system's separator, from HOME
    check("the init output names what it wrote", all(s in out for s in named), "missing %s in: %s" % ([s for s in named if s not in out], tail(out, 30)))
    want("init of a stack that pins nothing: (its steps, the downloads it announces)", (init_steps(out), announced(out)), (["skills", "sync", "doctor"], []))

    fj = read_json(w.stack("config", "plasma.json")) or {}
    want("plasma.json: every integration off", fj.get("integrations"), {k: False for k in INTEGRATIONS})
    want("plasma.json has no retired gsd keys", ("gsd_patches" in fj, "gsd_isolation_guard" in fj), (False, False))
    want("the toy checkout carries no plugin folder", os.path.exists(w.path("plugins")), False)
    prof = read_json(w.stack("config", "projects", "plasma.claude.json")) or {}
    want("the checkout's own project", {k: prof.get(k) for k in ("project", "project_path", "servers", "writes_tracked_files")},
         {"project": "plasma", "project_path": "<ROOT>", "servers": [], "writes_tracked_files": False})  # portable: `<ROOT>`
    want("the checkout's own project asks for the command guard", prof.get("command_guard"), True)
    want("the registry is empty", (read_json(w.stack("config", "mcp-registry.json")) or {}).get("servers"), {})
    sec = w.machine("credentials", "secrets.json")
    want("credentials/secrets.json is `{}`, the user's alone (0600; a user-only ACL on Windows)",
         (read_json(sec), os.path.exists(sec) and sysutil.is_private(sec)), ({}, True))
    # Every reader opens credentials/secrets.json (mcp.secrets_file), so init makes no config/secrets.json: a file symlink needs
    # Developer Mode on Windows. Red on master: "FAIL init makes no config/secrets.json -- True, want False" (it linked one).
    want("init makes no config/secrets.json", os.path.lexists(w.stack("config", "secrets.json")), False)
    doc = w.stack("config", "AGENT-SYSTEM.md")
    check("config/AGENT-SYSTEM.md is the example", os.path.exists(doc) and open(doc).read() == open(w.path("examples", "AGENT-SYSTEM.md")).read())
    # Red against init_write without the gateway put (1.1 U4): "config/gateway.json is the example".
    gw = w.stack("config", "gateway.json")
    check("config/gateway.json is the example", os.path.exists(gw) and open(gw).read() == open(w.path("examples", "gateway.json")).read())
    want("no config/toolchain.json while gsd is off", os.path.exists(w.stack("config", "toolchain.json")), False)
    # Red on master: "FAIL init wrote <engine>/config/plasma.json, not <stack>/config/plasma.json" (the first check below found no <stack>/config).
    want("the stack holds config and skills only (a dotfile does not count)", sorted(n for n in os.listdir(w.stack()) if not n.startswith(".")), ["config", "skills"])
    ignore = w.stack(".gitignore")
    check("the stack's .gitignore ignores config/secrets*", os.path.exists(ignore) and "config/secrets*" in open(ignore).read().split(),
          "no such line in %s" % ignore)
    # Red on 23b4453b: "FAIL the stack's .gitignore carries the credential block (8 lines) -- missing ['credentials/', '.env', ...]".
    lines = open(ignore).read().split() if os.path.exists(ignore) else []
    gone = [l for l in CREDENTIAL_LINES if l not in lines]
    check("the stack's .gitignore carries the credential block (%d lines)" % len(CREDENTIAL_LINES), not gone, "missing %s" % gone)
    want("~/.plasma holds the machine folders", [n for n in ("credentials", "data", "logs", "plugins", "state") if os.path.isdir(w.machine(n))],
         ["credentials", "data", "logs", "plugins", "state"])
    want("the engine got no data folder of its own", [n for n in ("config", "skills", "credentials", "data", "logs") if os.path.exists(w.path(n))], [])
    want("an empty skills/ exists", os.listdir(w.stack("skills")) if os.path.isdir(w.stack("skills")) else None, [])
    # Red on the relative path: "FAIL git config core.hooksPath = 'githooks', want '<checkout>/githooks'": git reads a relative hooks
    # path from the folder a hook runs in, so a worktree without githooks/ (the docs branch's) never ran the hook.
    want("git config core.hooksPath", same_path(git_out("-C", w.root, "config", "core.hooksPath").strip()), same_path(os.path.join(w.root, "githooks")))

    checked, missing = hook_check(w.home)
    print("%d hook command(s) checked" % checked)
    check("every hook command names a script that exists (%d checked)" % checked, checked > 0 and not missing,
          "%d checked, missing: %s" % (checked, missing[:3]))
    session = "%s/bin/plasma session-start" % (w.root.replace("\\", "/") if os.name == "nt" else w.root)
    check("~/.claude/settings.json has the SessionStart row that runs this checkout",
          any(session in lib.hook_text(lib.hook_fields(c)) for c in hook_commands(w.home)),
          "no command holds %s" % session)
    # A stranger's engine carries no plugin (apex is a repository of its own, 14.3): a clone of it is linked with plasma plugin add --edit, then
    # plasma skills links its skills.
    code, out = w.plasma("plugin", "add", "apex", "--edit", w.apex)
    check("plasma plugin add apex --edit links the clone of apex", code == 0, "exit %d: %s" % (code, tail(out)))
    code, out = w.plasma("skills", "--apply")
    check("plasma skills --apply links its skills", code == 0, "exit %d: %s" % (code, tail(out)))
    skills_dir = os.path.join(w.home, ".claude", "skills")
    # apex is itself a Claude Code plugin (.claude-plugin/plugin.json): its skills reach Claude Code as apex:<skill>, so plasma skills
    # links none of them flat (relink_skills.plugin_skills). The user's skills/ is empty here, so nothing is linked at all.
    # Red on 81c2eb9a: "FAIL only the bundled plugin's skills are linked -- [], want ['catch-up', ...]" (the old expectation, after the plugin skip).
    bundled = sorted(os.listdir(os.path.join(w.apex, "skills")))
    check("the clone is a Claude Code plugin with skills (%d)" % len(bundled),
          bundled and os.path.isfile(os.path.join(w.apex, ".claude-plugin", "plugin.json")), "no skills or no .claude-plugin/plugin.json")
    want("no skill of the Claude Code plugin is linked flat", sorted(os.listdir(skills_dir)) if os.path.isdir(skills_dir) else [], [])
    if REAL_HOME is None:
        notrun.append("no file holds the real HOME: this account has no home on record")
    else:
        leaks = real_home_in(w, changed)
        check("no file init changed or created holds the real HOME (%d scanned)" % len(changed), len(changed) > 0 and not leaks, "leaks: %s" % leaks)

    code, out = w.plasma("doctor")
    lines = out.splitlines()
    bad = [l for l in lines if l.startswith(("FAIL", "WARN"))]
    check("plasma doctor exits 0 with no FAIL or WARN line", code == 0 and not bad, "exit %d: %s" % (code, " | ".join(bad) or tail(out)))
    for name in INTEGRATIONS:
        check("doctor: %s reads NOT RUN, NOT ARMED" % name,
              any(l.startswith("SKIP") and "NOT RUN, NOT ARMED: %s is off" % name in l for l in lines), tail(out, 20))
    for row in ("worktree guard", "toolchain", "integrations"):
        # A SKIP row that says NOT RUN, NOT ARMED and nothing after it, no `-- fix` suffix of a row that did run.
        mine = [l for l in lines if l.startswith("SKIP") and row in l and "NOT RUN, NOT ARMED" in l and " -- " not in l.split("NOT RUN, NOT ARMED", 1)[1]]
        check("doctor: the %s row is a SKIP that says NOT RUN, NOT ARMED, with no fix suffix" % row, mine, tail(out, 20))

    code, out = w.plasma("sync", "--all")
    pending = cli.pending_writes(out.splitlines())
    check("a second `plasma sync --all` dry-run exits 0 with no pending write", code == 0 and pending == 0,
          "exit %d, %d pending: %s" % (code, pending, tail(out, 12)))
    # The two user-scope steps left plasma sync for plasma skills (.apex/durable/toolchain-design.md section 5).
    # Control: ("online skills", "scripts/sync/materialise_skills.py", None, "--apply", []) put into cli.SYNC makes it
    # FAIL: "FAIL plasma sync --all runs neither of them -- ... == plasma: online skills == | NOT RUN, NOT ARMED ...";
    # restored, exit 0.
    check("plasma sync --all runs neither of them", "skill links" not in out and "online skills" not in out, tail(out, 12))
    code, out = w.plasma("skills")
    check("plasma skills exits 0", code == 0, "exit %d: %s" % (code, tail(out, 12)))
    # .apex/durable/portable-design.md section 10 says the relink line reads NOT RUN, NOT ARMED; the code (T5) prints a SKIP line.
    check("the relink step runs and says there is nothing to link (the bundled plugin's skills are not linked flat)", "so there is nothing to link" in out and "skill links" in out, tail(out, 12))
    # Control: a ("gsd runtime", ...) step put back into cli.SKILLS gives "111 check(s), 2 failure(s)": "FAIL plasma skills
    # has no gsd runtime step" and "FAIL plasma skills with gsd on has no gsd runtime step and no '!' line".
    check("plasma skills has no gsd runtime step", "gsd runtime" not in out, tail(out, 12))
    want("plasma skills called no stub (npm, pnpm, codex, systemctl)", w.stub_calls(), {"npm": [], "pnpm": [], "codex": [], "systemctl": []})

    code, out = w.plasma("project", "add", w.demo, "--no-guard", "--no-guard-reason", "a toy world with no GitHub", "--apply")
    check("plasma project add exits 0", code == 0, "exit %d: %s" % (code, tail(out)))
    ok, names = only_plasma_and_demo(w.stack("config", "projects"))
    check("only the plasma and demo projects", ok, "found %s" % names)
    dp = read_json(w.stack("config", "projects", "demo.claude.json")) or {}
    want("the demo project", {k: dp.get(k) for k in ("project", "project_path", "writes_tracked_files")},
         {"project": "demo", "project_path": w.demo, "writes_tracked_files": False})
    want("the demo project is untrimmed (no skills_keep, no plugins_keep)", [k for k in ("skills_keep", "plugins_keep") if k in dp], [])
    fresh, others = untracked_files(w.demo)
    want("plasma new leaves the project's tracked files alone (git status)", others, [])
    want("the project's untracked files are the pinned set (%d)" % len(DEMO_UNTRACKED), fresh, DEMO_UNTRACKED)
    sl = read_json(os.path.join(w.demo, ".claude", "settings.local.json")) or {}
    deny = (sl.get("permissions") or {}).get("deny") or []
    tool_deny = ["PowerShell"] if sysutil.WINDOWS else []
    edit_rules = [r for r in deny if r not in tool_deny]
    # Red before plasma project add wrote command_guard: "FAIL the demo project asks for the command guard -- None, want True" and
    # "FAIL the demo's settings.local.json holds hooks beside permissions.deny ... (['permissions'], ['deny'], True), want (['hooks', 'permissions'], ...)".
    want("the demo project asks for the command guard", dp.get("command_guard"), True)
    want("the demo's settings.local.json holds hooks beside permissions.deny, of Edit rules on the toy engine, stack and machine folder",
         (sorted(sl), sorted(sl.get("permissions") or {}),
          set(tool_deny) <= set(deny) and bool(edit_rules) and all(r.startswith("Edit(//") and any(sysutil.rule_path(d) + "/**)" in r for d in (w.root, w.stack(), os.path.join(w.home, ".plasma"))) for r in edit_rules)),
         (["hooks", "permissions"], ["deny"], True))
    guard_entries = [h for g in (sl.get("hooks") or {}).get("PreToolUse") or [] for h in g.get("hooks") or []]
    r = subprocess.run([sys.executable, "-c", "import json; from plasma import skills; print(json.dumps(skills.canonical_hook(skills.guard_command('demo'))))"],
                       cwd=w.root, env=w.env, capture_output=True, text=True, timeout=60)
    want("the demo's PreToolUse holds the one guard entry skills.guard_command builds", (r.returncode, guard_entries),
         (0, [json.loads(r.stdout)] if r.returncode == 0 else []))
    code, dout = w.plasma("doctor", "demo")
    # The vacuous "PASS command guard  ... does not turn it on" row is no answer: the row is the project's own, `guard demo`.
    check("plasma doctor demo: the `guard demo` smoke row passes (the guard refused its canary, not a no-project row)",
          any(l.startswith("PASS") and "guard demo" in l and "refused" in l for l in dout.splitlines()), tail(dout, 12))
    keys = (read_json(os.path.join(w.home, ".claude.json")) or {}).get("projects", {})
    check("plasma new put the project's key in the world's ~/.claude.json", w.demo.replace("\\", "/") in keys, "keys: %s" % sorted(keys))
    check("the add output names the project it wrote", os.path.normpath("config/projects/demo.claude.json") in out, tail(out))

    # Listing apex in a project of a fresh install works once its clone is linked: nothing else to configure.
    # Red on 7b560c1 (with `framework: true`): "FAIL plasma sync demo succeeds against the bundled plugins/apex -- exit 1: ... plasma sync: failed -- agent config".
    dp_path = w.stack("config", "projects", "demo.claude.json")
    orig_dp = open(dp_path, encoding="utf-8").read()
    try:
        fw_dp = json.loads(orig_dp)
        fw_dp["plugins"] = ["apex"]
        fw_dp["plugins_keep"] = ["apex@apex"]
        write_json(dp_path, fw_dp)
        code, out = w.plasma("sync", "demo")
    finally:
        with open(dp_path, "w", encoding="utf-8") as fh:
            fh.write(orig_dp)
    bangs = [l.strip() for l in out.splitlines() if l.lstrip().startswith("!")]
    check("plasma sync demo with plugins: [apex] succeeds against the linked clone",
          code == 0 and not bangs and "plugin apex ->" in out,
          "exit %d: %s" % (code, " | ".join(bangs) if bangs else tail(out, 12)))

    refusals = (("a second init", list(INIT), "already initialised -- run plasma doctor", 1),
                ("project add of a directory that is not there", ["project", "add", os.path.join(w.top, "projects", "nope")], "is not a directory", 1),
                ("project add of a registered project", ["project", "add", w.demo], "already registered", 1),
                ("project add under a name that is not kebab-case", ["project", "add", w.home, "--name", "My_Project"], "is not a project name", 2))
    for label, argv, needle, want_code in refusals:
        snap = w.snapshot()
        code, out = w.plasma(*argv)
        check("%s is refused with exit %d, saying why, and writes nothing" % (label, want_code),
              code == want_code and needle in out and changed_since(snap, w.snapshot()) == [], "exit %d: %s" % (code, tail(out)))

    # An initialised machine whose core.hooksPath is not the checkout's githooks (every install from before the setting existed: the
    # `git hooks` row of plasma doctor FAILs on it and names `plasma init`): init sets that one value and nothing else, exit 0; with the
    # path right the refusal above stands. Red on the code that refused first: "FAIL init on an initialised machine with core.hooksPath
    # unset: (exit, hooksPath set, files changed) -- (1, False, []), want (0, True, [])".
    own = os.path.join(w.root, "githooks")
    subprocess.run(["git", "-C", w.root, "config", "--unset", "core.hooksPath"], capture_output=True, text=True)
    snap = w.snapshot()
    code, out = w.plasma(*INIT)
    set_now = same_path(git_out("-C", w.root, "config", "core.hooksPath").strip()) == same_path(own)
    want("init on an initialised machine with core.hooksPath unset: (exit, hooksPath set, files changed)",
         (code, set_now, changed_since(snap, w.snapshot())), (0, True, []))
    code, out = w.plasma(*INIT)
    want("init on an initialised machine with core.hooksPath right: refused as before", (code, "already initialised -- run plasma doctor" in out), (1, True))

    controls(w, before)


def controls(w, before):
    """Each control makes the world wrong in one way, shows the assertion going red with its message, puts
    the world back, and shows the assertion green again."""
    fj_path = w.stack("config", "plasma.json")
    good_fj = open(fj_path).read()

    # (a) a user_hooks row whose script is not there: sync writes the row into ~/.claude/settings.json, and the hook-path
    # assertion must name the script.
    fj = json.loads(good_fj)
    fj["user_hooks"] = [{"event": "UserPromptSubmit", "command": "python3 <ROOT>/" + MISSING_HOOK.replace("\\", "/"), "timeout": 5,
                         "marker": "missing-hook.py", "matcher": None, "agents": ["claude"]}]
    write_json(fj_path, fj)
    demo_sl = (os.path.join(w.demo, ".claude", "settings.local.json"),)
    code, out = w.plasma("sync", "--apply", "--all")
    checked, missing = hook_check(w.home, demo_sl)
    named = sorted({p for _, p in missing})
    print("control (a), a hook row naming a missing script: %d hook command(s) checked, missing %s" % (checked, named))
    check("control (a): with a missing hook script the hook-path assertion fails and names it",
          any(os.path.normpath(p).endswith(MISSING_HOOK) for p in named),
          "sync exit %d; %d checked; missing %s; %s" % (code, checked, named, tail(out)))
    fj = json.loads(good_fj)
    fj["user_hooks"] = [dict(r, on=False) for r in json.loads(open(fj_path).read())["user_hooks"]]
    write_json(fj_path, fj)
    code, out = w.plasma("sync", "--apply", "--all")  # the row is off: sync takes its entry out by its exact command
    with open(fj_path, "w") as fh:
        fh.write(good_fj)
    code2, out2 = w.plasma("sync", "--apply", "--all")
    checked, missing = hook_check(w.home, demo_sl)
    check("control (a) put back: the hook-path assertion passes again (%d checked)" % checked, checked > 0 and not missing,
          "sync exit %d/%d, missing %s" % (code, code2, missing[:2]))

    # (b) the real HOME in a project's env: the no-real-HOME assertion must see it.
    if REAL_HOME is None:
        notrun.append("control (b): this account has no home on record")
    else:
        pp = w.stack("config", "projects", "plasma.claude.json")
        good, pre_b = open(pp).read(), w.snapshot()
        prof = json.loads(good)
        prof["env"] = {"PLASMA_TEST_HOME": REAL_HOME}
        write_json(pp, prof)
        code, out = w.plasma("sync", "--apply", "plasma")
        leaks = real_home_in(w, changed_since(before, w.snapshot()))
        print("control (b), the real HOME in a project env: files holding it: %s" % leaks)
        check("control (b): with the real HOME in a project env the no-real-HOME assertion fails and names the settings file",
              os.path.join("plasma", ".claude", "settings.local.json") in leaks, "sync exit %d, leaks %s; %s" % (code, leaks, tail(out)))
        with open(pp, "w") as fh:
            fh.write(good)
        code, out = w.plasma("sync", "--apply", "plasma")
        for k in set(w.snapshot()) - set(pre_b):  # the once-ever .bak of a file the control rewrote holds it too
            os.remove(os.path.join(w.top, k))
        want("control (b) put back: no file holds the real HOME again", real_home_in(w, changed_since(before, w.snapshot())), [])

    # (c) a world with every project: only where the data is.
    root = os.path.dirname(os.path.dirname(os.path.realpath(__file__)))
    have_data = os.path.isdir(os.path.join(root, "config", "projects")) and os.path.exists(os.path.join(root, "config", "publish-deny.txt"))
    if not have_data:
        notrun.append("control (c): this checkout has no projects beside its data, so there is no full world to show the assertion on")
    else:
        full = sandbox.mkdtemp("fresh-install-full-")
        sandbox.copy_checkout(full, untracked=True)  # never run in: it holds every project, pointing at real projects
        ok, names = only_plasma_and_demo(os.path.join(full, "config", "projects"))
        print("control (c), a world built with copy_checkout(untracked=True): %d projects (%s ...)" % (len(names), ", ".join(names[:4])))
        check("control (c): a world with every project fails `only the plasma and demo projects`", not ok and len(names) > 2, "found %s" % names)

    # (d) a user_hooks row that names no script: configured, and nothing to check, so a FAIL and not a SKIP.
    fj = json.loads(good_fj)
    fj["user_hooks"] = [{"event": "Stop", "command": "echo done", "timeout": 5, "marker": "echo", "matcher": None, "agents": ["claude"]}]
    write_json(fj_path, fj)
    code, out = w.plasma("doctor")
    rows = [l for l in out.splitlines() if " integrations " in l]
    print("control (d), a user_hooks row naming no script: %s" % (rows[-1][:150] if rows else "(no integrations row)"))
    check("control (d): a user_hooks row that names no script makes the integrations row a FAIL, checked 0",
          code == 1 and any(l.startswith("FAIL") and "checked 0" in l for l in rows), "exit %d: %s" % (code, rows[-1:] or tail(out)))
    with open(fj_path, "w") as fh:
        fh.write(good_fj)

    # The controls put the world back, as far as what a stranger runs: still no FAIL, still nothing pending.
    code, out = w.plasma("doctor")
    check("after the controls plasma doctor exits 0 again", code == 0, "exit %d: %s" % (code, tail(out)))
    code, out = w.plasma("sync", "--all")
    check("after the controls a `plasma sync --all` dry-run has no pending write", code == 0 and cli.pending_writes(out.splitlines()) == 0,
          "exit %d: %s" % (code, tail(out, 8)))


# ---------------------------------------------------------------- --track and --from

def track_world():
    """`--track` is gone: refused with exit 2, naming the stack's own git, and nothing is written.
    Red on the code before 14.2/T4: "FAIL init --track is refused with exit 2, naming the stack's own git, and writes nothing -- exit 0: PASS  hook
    programs ..." (it made a second git history in the checkout). The same run: "FAIL the stack's .gitignore ignores config/secrets* -- no such line", "FAIL ~/.plasma holds the
    machine folders -- ['credentials', 'state'], want [...]", "FAIL init --from a local bare repository exits 0 -- exit 2: usage: plasma [-h] ...".
    Control of the refusal below: clone_stack's emptiness check turned off gives "FAIL init --from with <stack> holding another repository is refused, exit 1 ..."."""
    w = World("track")
    before = w.snapshot()
    code, out = w.plasma(*INIT, "--track")
    check("init --track is refused with exit 2, naming the stack's own git, and writes nothing",
          code == 2 and "git" in out and "~/" + os.path.basename(w.stack()) in out and changed_since(before, w.snapshot()) == [], "exit %d: %s" % (code, tail(out)))


def make_stack_repo(top, name="stack-src", ignore=None, ignore_is_folder=False, pins=None):
    """A bare repository holding a stack (config/plasma.json with a marker, skills/) as its owner's one commit; `ignore_is_folder`: its
    `.gitignore` is a folder (one that open() cannot read as a file); `pins`: its config/toolchain.json."""
    work = os.path.join(top, name)
    os.makedirs(os.path.join(work, "config"))
    os.makedirs(os.path.join(work, "skills", "mine"))
    write_json(os.path.join(work, "config", "plasma.json"), {"integrations": {k: False for k in INTEGRATIONS}, "from_marker": "mine"})
    if pins is not None:
        write_json(os.path.join(work, "config", "toolchain.json"), pins)
    with open(os.path.join(work, "skills", "mine", "SKILL.md"), "w") as fh:
        fh.write("---\nname: mine\ndescription: a skill of the cloned stack\n---\nbody\n")
    if ignore is not None:
        with open(os.path.join(work, ".gitignore"), "w") as fh:
            fh.write(ignore)
    if ignore_is_folder:
        os.makedirs(os.path.join(work, ".gitignore"))
        with open(os.path.join(work, ".gitignore", "keep"), "w") as fh:
            fh.write("x\n")
    sandbox.git(work, "init", "-q")
    sandbox.git(work, "add", "-A")
    sandbox.git(work, "commit", "-q", "-m", "stack")
    bare = os.path.join(top, name + ".git")
    sandbox.git(top, "clone", "-q", "--bare", work, bare)
    return bare


def from_world():
    """`init --from REPO` clones the stack into <stack> and keeps what it holds; with <stack> holding another repository it refuses and writes nothing."""
    w = World("from")
    bare = make_stack_repo(w.top)
    code, out = w.plasma(*INIT, "--from", bare)
    check("init --from a local bare repository exits 0", code == 0, "exit %d: %s" % (code, tail(out)))
    want("the stack is a clone of it (origin)", git_out("-C", w.stack(), "remote", "get-url", "origin").strip().replace("\\", "/"), bare.replace("\\", "/"))
    want("the cloned plasma.json is kept", (read_json(w.stack("config", "plasma.json")) or {}).get("from_marker"), "mine")
    check("the cloned skill is there", os.path.isfile(w.stack("skills", "mine", "SKILL.md")), "no skills/mine/SKILL.md in the stack")
    check("init still made the machine folder's secrets", os.path.exists(w.machine("credentials", "secrets.json")), "no ~/.plasma/credentials/secrets.json")

    # A stack that brings its own .gitignore keeps it, so one without the credential lines is named, not trusted.
    # Red on 23b4453b: "FAIL init --from a stack whose .gitignore lacks the credential lines names them -- exit 0: ... kept   plasma/.gitignore".
    weak = World("from-weak")
    code, out = weak.plasma(*INIT, "--from", make_stack_repo(weak.top, ignore="node_modules/\n"))
    check("init --from a stack whose .gitignore lacks the credential lines names them",
          code == 0 and "does not ignore" in out and "credentials/" in out and "config/secrets*" in out, "exit %d: %s" % (code, tail(out, 30)))
    # A .gitignore that cannot be read (here a folder) is named, with the credential lines it may lack; init does not stop on a traceback.
    # Red on 6d6b2a2d: "FAIL init --from a stack whose .gitignore cannot be read: one `!` line, exit 0, the credential lines named -- exit 1: Traceback ... PermissionError".
    odd = World("from-unreadable")
    code, out = odd.plasma(*INIT, "--from", make_stack_repo(odd.top, ignore_is_folder=True))
    check("init --from a stack whose .gitignore cannot be read: one `!` line, exit 0, the credential lines named",
          code == 0 and "Traceback" not in out and len([l for l in out.splitlines() if l.startswith("!") and "cannot be read" in l]) == 1
          and "does not ignore" in out and "credentials/" in out, "exit %d: %s" % (code, tail(out, 30)))
    whole = World("from-whole")
    code, out = whole.plasma(*INIT, "--from",
                            make_stack_repo(whole.top, ignore="\n".join(CREDENTIAL_LINES) + "\n"))
    check("init --from a stack whose .gitignore holds them says nothing (control)", code == 0 and "does not ignore" not in out,
          "exit %d: %s" % (code, tail(out, 30)))

    other = World("from-other")
    bare = make_stack_repo(other.top)
    os.makedirs(other.stack())
    sandbox.git(other.stack(), "init", "-q")
    with open(other.stack("README.md"), "w") as fh:
        fh.write("another repository\n")
    before = other.snapshot()
    code, out = other.plasma(*INIT, "--from", bare)
    check("init --from with the stack holding another repository is refused, exit 1, saying so, and writes nothing",
          code == 1 and "another repository" in out and changed_since(before, other.snapshot()) == [], "exit %d: %s" % (code, tail(out)))
    check("and the stack's own repository is untouched", os.listdir(other.stack()) == [".git", "README.md"] or sorted(os.listdir(other.stack())) == [".git", "README.md"],
          "now %s" % sorted(os.listdir(other.stack())))


# mise's two commands that plasma asks for, over a JSON file of what is installed; any other argv is an error, as an unknown one is to mise.
MISE_FAKE = """import json, os, sys
log, state, fails = %r, %r, %r
a = sys.argv[1:]
with open(log, "a") as fh:
    fh.write(" ".join(a) + "\\n")
have = {}
if os.path.exists(state):
    with open(state) as fh:
        have = json.load(fh)
if a == ["ls", "--json"]:
    print(json.dumps(have))
elif a[:1] == ["install"] and a[1:] and all("@" in t for t in a[1:]) and not fails:
    for name, version in (t.rsplit("@", 1) for t in a[1:]):
        have[name] = [{"version": version, "installed": True, "active": True}]
    with open(state, "w") as fh:
        json.dump(have, fh)
else:
    sys.exit("mise ERROR refused: " + " ".join(a))
"""


def pinned_init(tag, pins, fails):
    """(world, exit code, output, the `mise install` calls) of `init --from` a stack that pins `pins`, with a fake mise."""
    w = World(tag)
    bin_dir, log = os.path.join(w.top, "stubs"), os.path.join(w.logs, "mise.log")
    fakebin.script(bin_dir, "mise", MISE_FAKE % (log, os.path.join(w.top, "mise-state.json"), fails))
    if sysutil.WINDOWS:  # a bare `mise` skips the fake's .cmd and would start a real mise.exe further along the machine's PATH
        w.env["PATH"] = fakebin.path_with(bin_dir)
    w.env["PIP_NO_INDEX"] = "1"  # pip refuses at once and asks no network
    code, out = w.plasma(*INIT, "--from", make_stack_repo(w.top, pins=pins))
    calls = open(log).read().splitlines() if os.path.exists(log) else []
    return w, code, out, [c for c in calls if c.startswith("install")]


def init_steps(out):
    """The steps init ran, in order."""
    return [l[len("== plasma init: "):-len(" ==")] for l in out.splitlines() if l.startswith("== plasma init: ")]


def announced(out):
    """The lines init prints before its first step that say a download is coming."""
    return [l for l in out.split("== plasma init: ")[0].splitlines() if "download" in l and "several minutes" in l]


def init_help_cases():
    """Both texts that list init's steps name the toolchain step, before the sync. Red on 6901d158: "FAIL the help of plasma init names
    config/toolchain.json before the sync -- first run: the two homes (...), sync --apply --all, doctor", and the same for the docstring."""
    helps, _, _ = completion.collect(cli.build_parser())
    entry = cli.__doc__.split("  plasma init ")[1].split("\n  plasma ")[0]
    for label, text in (("the help of plasma init", helps["init"]), ("the plasma init entry of cli.py's docstring", entry)):
        pins, sync = text.find("config/toolchain.json"), text.find("sync --apply --all")
        check("%s names config/toolchain.json before the sync" % label, 0 <= pins < sync, text)


def pinned_world():
    """`init --from` a stack that pins tools installs them before its other steps, after a line that names them.
    Red on 74558560: "FAIL init --from a stack that pins a tool: (exit, its steps, the mise installs) -- (1, ['skills', 'sync', 'doctor'], []),
    want (0, ['toolchain', 'skills', 'sync', 'doctor'], ['install toy-tool@1.2.3'])", with "! plasma init: failed -- doctor (exit 1)" in the
    output, and on every system "FAIL init whose toolchain step fails: (exit, its steps) -- (1, ['skills', 'sync', 'doctor']), want (1, ['toolchain', ...])"."""
    elsewhere = {"name": "elsewhere-tool", "version": "9.9.9", "why": "another system's",
                 "os": [o for o in toolchain.OSES if o != toolchain.platform()]}
    toy = {"name": "toy-tool", "version": "1.2.3", "why": "a tool"}
    if not sysutil.WINDOWS:  # there the fake mise is a .cmd, which plasma cannot start by its bare name
        w, code, out, installs = pinned_init("pinned", {"tools": [toy, elsewhere], "pip": []}, fails=False)
        want("init --from a stack that pins a tool: (exit, its steps, the mise installs)", (code, init_steps(out), installs),
             (0, ["toolchain", "skills", "sync", "doctor"], ["install toy-tool@1.2.3"]))
        lines = announced(out)
        check("init names the tool this system gets, and no other, before it installs",
              len(lines) == 1 and "toy-tool 1.2.3" in lines[0] and "elsewhere-tool" not in lines[0], "%s; %s" % (lines, tail(out)))
        check("an install that succeeds needs no finishing (control)", "to finish" not in out, tail(out))

    pins = {"tools": [toy, elsewhere], "pip": [{"name": "toy-library", "version": "4.5.6", "why": "a library"}]}
    w, code, out, installs = pinned_init("pinned-fails", pins, fails=True)
    want("init whose toolchain step fails: (exit, its steps)", (code, init_steps(out)), (1, ["toolchain", "skills", "sync", "doctor"]))
    lines = announced(out)
    check("init names the tool and the library this system gets, and no other, before it installs",
          len(lines) == 1 and "toy-tool 1.2.3" in lines[0] and "toy-library 4.5.6" in lines[0] and "elsewhere-tool" not in lines[0],
          "%s; %s" % (lines, tail(out)))
    check("the failed step is named", "! plasma init: failed -- toolchain (exit 1)" in out, tail(out))
    finish = [l for l in out.splitlines() if "plasma toolchain --fix" in l and "plasma skills --apply" in l]
    check("one line says how to finish: the toolchain, then the skills",
          len(finish) == 1 and finish[0].index("plasma toolchain --fix") < finish[0].index("plasma skills --apply"), "%s; %s" % (finish, tail(out)))
    check("the other steps did their work: the stack's skill is linked and the hooks are written",
          os.path.isfile(os.path.join(w.home, ".claude", "skills", "mine", "SKILL.md")) and len(hook_commands(w.home)) > 0, tail(out, 12))


def same_path(p):
    """`p` in one comparable spelling (git writes a Windows path with slashes); '' stays ''."""
    return os.path.normcase(os.path.normpath(p)) if p else p


def gitdir_world():
    """init from inside a git hook of another repository (GIT_DIR set, so git ignores -C) sets the checkout's
    core.hooksPath, never the other repository's. Red on 444f9ee: "FAIL init under a decoy's GIT_DIR: the hooksPath of
    (the checkout, the decoy) = ('', 'githooks'), want ('githooks', '')"."""
    w = World("gitdir")
    decoy = os.path.join(w.top, "decoy")
    os.makedirs(decoy)
    sandbox.git(decoy, "init", "-q")
    r = subprocess.run([sys.executable, os.path.join(w.root, "bin", "plasma"), *INIT], cwd=w.root,
                       env=dict(w.env, GIT_DIR=os.path.join(decoy, ".git")), capture_output=True, text=True, timeout=600)
    check("init under a decoy's GIT_DIR ran init_write (control: it wrote config/plasma.json)", os.path.exists(w.stack("config", "plasma.json")),
          "exit %d: %s" % (r.returncode, tail(r.stdout + r.stderr)))
    hooks_path = [subprocess.run(["git", "--git-dir", g, "config", "core.hooksPath"], capture_output=True, text=True).stdout.strip()
                  for g in (os.path.join(w.root, ".git"), os.path.join(decoy, ".git"))]
    want("init under a decoy's GIT_DIR: the hooksPath of (the checkout, the decoy)", tuple(same_path(h) for h in hooks_path),
         (same_path(os.path.join(w.root, "githooks")), ""))


def kept_world():
    """A world whose stack and machine folder hold data but no plasma.json: init replaces none of it."""
    w = World("kept")
    os.makedirs(w.stack("config"))
    os.makedirs(w.machine("credentials"))
    os.makedirs(w.path("docs"), exist_ok=True)
    # docs/AGENT-SYSTEM.md is where the canonical doc lived before it moved to config/: init writes no example beside it.
    mine = {w.stack("config", "mcp-registry.json"): '{"servers": {}, "_doc": "mine"}\n',
            w.machine("credentials", "secrets.json"): '{"TOKEN": "mine"}\n',
            w.path("docs", "AGENT-SYSTEM.md"): "# my system doc\n"}
    for path, text in mine.items():
        with open(path, "w") as fh:
            fh.write(text)
    code, out = w.plasma(*INIT)
    check("init over existing data exits 0", code == 0, "exit %d: %s" % (code, tail(out)))
    for path, text in mine.items():
        now = open(path).read()
        shown = os.path.normpath(os.path.relpath(path, w.home)) if path.startswith(w.home) else None
        check("init keeps %s" % os.path.basename(path), now == text and (shown is None or "kept   %s" % shown in out), "now %r; %s" % (now, tail(out, 20)))
    want("init writes no config/AGENT-SYSTEM.md over a docs/AGENT-SYSTEM.md", os.path.exists(w.stack("config", "AGENT-SYSTEM.md")), False)


def projects_only_world():
    """A stack with project files and no config/plasma.json: init's writer says that the file it writes is a new one, and keeps the project file.
    Called alone, because may_write refuses a toy HOME whose settings file is missing. Red without the note: "init says the
    plasma.json is a new one, and what to do with an older one -- exit 0: made ... | wrote ... | set ..."."""
    w = World("projects-only")
    os.makedirs(w.stack("config", "projects"))
    mine = w.stack("config", "projects", "demo.claude.json")
    write_json(mine, {"project": "demo", "project_path": w.demo, "servers": [], "writes_tracked_files": False})
    before = open(mine).read()
    r = subprocess.run([sys.executable, "-c", "from plasma import cli\ncli.init_write({})"], cwd=w.root, env=w.env,
                       capture_output=True, text=True, timeout=120)
    check("init says the plasma.json is a new one, and what to do with an older one", os.path.exists(w.stack("config", "plasma.json"))
          and "holds 1 project(s) but had no config/plasma.json" in r.stdout, "exit %d: %s" % (r.returncode, tail(r.stdout + r.stderr, 3)))
    want("init keeps the project file", open(mine).read(), before)


def other_checkout_world():
    """A machine whose SessionStart hook names another checkout: init and add refuse to write from this one."""
    w = World("other")
    other = os.path.join(w.top, "other")
    os.makedirs(os.path.join(other, "bin"))
    open(os.path.join(other, "bin", "plasma"), "w").close()
    sandbox.installed_settings(w.home, other)
    before = w.snapshot()
    code, out = w.plasma(*INIT)
    check("init from a checkout the machine does not run is refused, naming the one it runs", code == 1 and "is not the checkout this machine runs" in out and other in out,
          "exit %d: %s" % (code, tail(out)))
    check("and writes nothing", changed_since(before, w.snapshot()) == [], "changed: %s" % changed_since(before, w.snapshot())[:5])


def preflight_cases():
    """init_preflight enforces the proven Python 3.11 floor: 3.10 fails, 3.11 passes.
    Red on 7b560c1: "FAIL init_preflight on Python 3.10.14 -> FAIL (3.11 or newer is needed) -- broken=False, line='PASS  python   3.10.14'"."""
    real_ver = sys.version_info
    try:
        for ver, want_level, want_broken, want_msg in (
            ((3, 10, 14), "FAIL", True, "3.11 or newer is needed"),
            ((3, 11, 0), "PASS", False, "3.11.0"),
        ):
            sys.version_info = ver
            buf = io.StringIO()
            with contextlib.redirect_stdout(buf):
                _, broken = cli.init_preflight()
            py_line = next((l for l in buf.getvalue().splitlines() if " python " in l), "")
            check("init_preflight on Python %d.%d.%d -> %s (%s)" % (ver[0], ver[1], ver[2], want_level, want_msg),
                  py_line.startswith(want_level) and want_msg in py_line and (broken if want_broken else True),
                  "broken=%r, line=%r" % (broken, py_line))
    finally:
        sys.version_info = real_ver
    # PR 458: a Python without tarfile's data filter (3.11.0 to 3.11.3) cannot unpack a plugin, so the row FAILs naming it.
    # Seen failing before: "FAIL init_preflight with no tarfile data filter -> FAIL ... line='PASS  python   3.11.2'".
    import tarfile
    real_filter = getattr(tarfile, "data_filter", None)  # a Python below 3.11.4 has none to take away
    try:
        sys.version_info = (3, 11, 2)
        if real_filter is not None:
            del tarfile.data_filter
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            _, broken = cli.init_preflight()
        py_line = next((l for l in buf.getvalue().splitlines() if " python " in l), "")
        check("init_preflight with no tarfile data filter -> FAIL naming it", py_line.startswith("FAIL") and "data filter" in py_line and broken,
              "broken=%r, line=%r" % (broken, py_line))
    finally:
        sys.version_info = real_ver
        if real_filter is not None:
            tarfile.data_filter = real_filter


def main():
    for part in (choice_cases, preflight_cases, doctor_row_cases, main_world, track_world, from_world, init_help_cases, pinned_world, gitdir_world, kept_world, projects_only_world, other_checkout_world):
        try:
            part()
        except Exception as e:  # a part that cannot run is a failure of its own, and the others still run
            failures.append("%s raised %s: %s" % (part.__name__, type(e).__name__, e))
    for f in failures:
        print("FAIL", f)
    for n in notrun:
        print("NOT RUN", n)
    print("%d check(s), %d failure(s)" % (n_checks[0], len(failures)))
    sandbox.cleanup(bool(failures))
    sys.exit(1 if failures else 0)


if __name__ == "__main__":
    main()
