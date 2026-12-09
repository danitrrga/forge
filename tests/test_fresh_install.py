#!/usr/bin/env python3
"""T9 of docs/portable-design.md (in the data history) (sections 6 and 10, point 3): what a stranger gets from `forge init` and
`forge new`, run in a world the way a stranger has it.

The world is W/forge (an engine-only copy: sandbox.copy_engine, `git init`, one commit), W/home (the HOME
of every command) and W/projects/demo (a repository with one commit), side by side, which is the shape
lib.may_write allows a toy HOME to write. npm, pnpm, codex and systemctl are logging stubs first on PATH, so a
run that reaches for any of them leaves a line in W/log. Nothing is read from or written to the real
HOME or this checkout's data: the copy has no config/forge.json, no project and no credentials. There is
no `unshare`: with every integration off nothing connects, and runners that restrict user namespaces
could not run it.

Run: `init --yes --without codex`, then `add demo`. Assertions (each prints what it counted, and fails
at a count of 0):
  init exits 0 and no stub was called; every path forge logged (FORGE_WRITE_LOG) lies under W; every hook
  command in the world's ~/.claude/settings.json names a script that exists; zero skills are linked and the
  relink step says SKIP; no file init changed or created holds the real HOME; `forge doctor` exits 0 with
  no FAIL or WARN line, and the rows a stranger has nothing to run for say NOT RUN, NOT ARMED; a second
  `forge sync --all` dry-run has no pending write; `forge new` leaves the project's tracked files alone
  and its untracked files are exactly the set pinned below; init twice, and add of a missing directory, a
  registered name and a name that is not kebab-case are each refused and write nothing.
Controls, run every time in the same world and put back afterwards:
  (a) integrations.hindsight true and the demo project granted hindsight-coding-agents: the hook-path assertion,
      over ~/.claude/settings.json and demo's settings.local.json (where those rows are written per project),
      fails and names the world's ~/.hindsight/coding-agents/dist/claude-hook.js, then passes again once both
      are put back (the put-back sync takes the rows out of demo's file);
  (b) the real HOME in a project env: the no-real-HOME assertion fails and names the file, then passes again;
  (c) on a machine that has the private data (config/projects/ beside publish/engine.gitignore or
      config/publish-deny.txt): a world built with sandbox.copy_checkout(untracked=True), which carries every
      project, fails the `only the forge and demo projects` assertion; elsewhere NOT RUN;
  (d) a user_hooks row that names no script: the integrations row is a FAIL (something is configured and
      nothing could be checked), where the same world without the row is a SKIP.
Also: the choice logic (--yes, --with, --without, the one question) as a pure function; `--track` in a
second world; and the doctor rows that FAIL on a legitimate zero (no project asks for the worktree guard, no
config/toolchain.json) as SKIP, with the zero where something is configured still a FAIL.

Seen failing before `init` existed (this file as it is): the first command died with
`forge: error: argument cmd: invalid choice: 'init' (choose from 'sync', 'doctor', 'metrics', 'test',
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

sandbox.need_symlinks()  # forge init stops with a FAIL where links are refused (Windows without Developer Mode, by decision)

sys.path.insert(0, sandbox.FORGE)
from forge import cli, lib, sysutil, toolchain  # noqa: E402  (pure functions and two path constants only: nothing here writes through them)

failures, notrun, n_checks = [], [], [0]
# XDG_CONFIG_HOME an empty directory: git reads $XDG_CONFIG_HOME/git/ignore whatever GIT_CONFIG_GLOBAL says, and a developer's own global
# ignore of `.claude/settings.local.json` hid a file from `git status` here while CI listed it (3.6 U2c: ci-local passed, CI failed).
GIT_ENV = dict(os.environ, XDG_CONFIG_HOME=sandbox.mkdtemp("fresh-install-xdg-"), **sandbox.GIT_ENV)
HINDSIGHT_HOOK = os.path.join(".hindsight", "coding-agents", "dist", "claude-hook.js")
INTEGRATIONS = ("codex", "agy", "hindsight", "consent")
# What `forge new` leaves untracked in a project whose own files it must not touch: nothing. An untrimmed
# project with no servers needs no .claude/settings.local.json, there is no pointer in CLAUDE.md, no ignore
# line and no .codex/ with Codex off, and sync_system_doc.py writes the copy of AGENT-SYSTEM.md into a
# repo-owned project only where the repo's own ignore rules already cover it (it prints SKIP-doc, and that is
# not a pending write). The one thing add does for such a project is its key in ~/.claude.json.
# 3.6 U2c: the one exception is .claude/settings.local.json, which holds only the `permissions.deny` rules that keep a project's agents
# out of forge (every project but forge's own gets them, a fresh install's demo project included); the test below pins its keys.
DEMO_UNTRACKED = {".claude/settings.local.json"}
REAL_HOME = sysutil.real_home()
ASK_CODEX = "Codex found: manage its config too? [Y/n]"
ASK_GSD = "pnpm found: install GSD (planning skills, unpatched from its package with pnpm dlx @opengsd/gsd-core)? [Y/n]"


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


class World:
    def __init__(self, tag):
        self.top = sandbox.mkdtemp("fresh-install-%s-" % tag)
        self.root = os.path.join(self.top, "forge")
        self.home = os.path.join(self.top, "home")
        self.demo = os.path.join(self.top, "projects", "demo")
        self.logs = os.path.join(self.top, "log")
        self.tmp = os.path.join(self.top, "tmp")
        for d in (self.home, self.logs, self.tmp, self.demo):
            os.makedirs(d)
        # A stranger's checkout carries plugins/fwx, and `forge init` points framework.plugin_source at it when it is there.
        sandbox.copy_engine(self.root, trees=("plugins",))
        allow = os.path.join(sandbox.FORGE, "publish", "engine.gitignore")
        if os.path.exists(allow):
            # Before the split this checkout's own ignore file is not the engine's: the allowlist becomes it then, and
            # a stranger's checkout has it from the start (it decides which history forge commit routes a path to).
            shutil.copy(allow, os.path.join(self.root, "." + "gitignore"))
        sandbox.git(self.root, "init", "-q")
        sandbox.git(self.root, "add", "-A")
        sandbox.git(self.root, "commit", "-q", "-m", "engine")
        with open(os.path.join(self.demo, "README.md"), "w") as fh:
            fh.write("demo\n")
        sandbox.git(self.demo, "init", "-q")
        sandbox.git(self.demo, "add", "-A")
        sandbox.git(self.demo, "commit", "-q", "-m", "demo")
        bin_dir = os.path.join(self.top, "stubs")
        npm_root = os.path.join(self.top, "npm-root")
        os.makedirs(npm_root)
        for name in ("npm", "pnpm", "codex", "systemctl"):
            # `npm root -g` names an empty directory: nothing is installed, and an install does nothing.
            stub(bin_dir, self.logs, name, "if sys.argv[1:3] == ['root', '-g']:\n    print(%r)" % npm_root if name == "npm" else "")
        self.env = sandbox.bare_env(self.home, self.tmp, bin_dir=bin_dir,
                                    FORGE_WRITE_LOG=os.path.join(self.logs, "writes.log"),
                                    GIT_AUTHOR_NAME="t", GIT_AUTHOR_EMAIL="t@example.com",
                                    GIT_COMMITTER_NAME="t", GIT_COMMITTER_EMAIL="t@example.com")

    def forge(self, *args):
        """(exit code, stdout and stderr) of `bin/forge args` from the checkout."""
        r = subprocess.run([sys.executable, os.path.join(self.root, "bin", "forge")] + list(args), cwd=self.root,
                           env=self.env, capture_output=True, text=True, timeout=600)
        return r.returncode, r.stdout + r.stderr

    def path(self, *parts):
        return os.path.join(self.root, *parts)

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
    """The files of `files` (paths relative to the world) whose text holds the real HOME. The world's own paths are taken out
    first: on Windows the temp folder, so the world, lies under the real profile. Each path is looked for as written, JSON-escaped
    and with forward slashes (one spelling on POSIX)."""
    spell = lambda p: {s.encode() for s in (p, p.replace("\\", "\\\\"), p.replace("\\", "/"))}
    out = []
    for rel in files:
        p = os.path.join(world.top, rel)
        if os.path.isfile(p) and not os.path.islink(p):
            with open(p, "rb") as fh:
                text = fh.read()
            for own in sorted(spell(world.top), key=len, reverse=True):
                text = text.replace(own, b"")
            if any(needle in text for needle in spell(REAL_HOME)):
                out.append(rel)
    return out


def only_forge_and_demo(projects_dir):
    """(whether the projects are exactly forge and demo, the names found)."""
    names = sorted(n[:-len(".claude.json")] for n in os.listdir(projects_dir) if n.endswith(".claude.json")) if os.path.isdir(projects_dir) else []
    return names == ["demo", "forge"], names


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
    #    'hindsight': False, ...}, None, []), want ({'codex': False, 'hindsight': False, ...}, None, [])"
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
    want("init_choices --with switches on what is not detected", run(True, ["hindsight"], [], neither),
         (dict(off, hindsight=True), None, []))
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
             (None, "unknown integration 'caveman' (one of codex, agy, hindsight, consent)"))
    got, why, q = run(True, ["hindsight"], ["hindsight"], both)
    check("init_choices a name in both lists is refused", got is None and "hindsight" in (why or ""), "got %r, %r" % (got, why))


# ---------------------------------------------------------------- the rows that FAIL on a legitimate zero

def level_of(result):
    return result[0].level if isinstance(result, list) else result.level


def doctor_row_cases():
    """The rows M1 recorded as FAIL on a fresh world, as results, each next to the zero that stays a
    FAIL because something is configured. In process, against a toy config/projects and a toy
    config/forge.json (lib.PROJECTS and lib.SETTINGS, put back afterwards)."""
    top = sandbox.mkdtemp("fresh-install-rows-")
    real = (lib.PROJECTS, lib.SETTINGS, toolchain.MANIFEST)
    try:
        lib.PROJECTS = os.path.join(top, "projects")
        os.makedirs(lib.PROJECTS)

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

        lib.SETTINGS = os.path.join(top, "forge.json")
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
            want("toolchain: a file that lists nothing is a FAIL, gsd %s" % ("on" if gsd else "off"), toolchain.row().level, "FAIL")
        # GSD on but unpatched (a stranger's): no package is pinned, because GSD comes from pnpm dlx. Red before:
        # "toolchain: gsd on, gsd_patches false, no file is a SKIP = (['FAIL'], []), want (['SKIP'], [])".
        for label, doc in (("gsd_patches false", {"integrations": {"gsd": True}, "gsd_patches": False}),
                           ("gsd_patches absent", {"integrations": {"gsd": True}})):
            write_json(lib.SETTINGS, doc)
            lib.settings.cache_clear()
            toolchain.MANIFEST = os.path.join(top, "no-such-toolchain.json")
            results, todo, where = toolchain.check()
            want("toolchain: gsd on, %s, no file is a SKIP" % label, ([r.level for r in results], any(todo.values())), (["SKIP"], False))
        lib.SETTINGS = os.path.join(top, "no-such-forge.json")
        lib.settings.cache_clear()
        toolchain.MANIFEST = os.path.join(top, "no-such-toolchain.json")
        want("toolchain: no config/forge.json is a SKIP, not an exit", toolchain.row().level, "SKIP")
    finally:
        lib.PROJECTS, lib.SETTINGS, toolchain.MANIFEST = real
        lib.settings.cache_clear()


# ---------------------------------------------------------------- the main world

def main_world():
    w = World("main")
    want("the world has no config/projects yet", os.path.exists(w.path("config", "projects")), False)
    before = w.snapshot()
    # caveman was an integration until its removal: init refuses it as it refuses any unknown name, and writes
    # nothing. Red with "caveman" put back in lib.INTEGRATIONS: "init --with caveman is refused as an unknown integration, exit 1, nothing written -- exit 1: ! forge init: failed -- doctor (exit 1) | ..." (init ran and wrote config/forge.json).
    code, out = w.forge("init", "--yes", "--with", "caveman")
    check("init --with caveman is refused as an unknown integration, exit 1, nothing written",
          code == 1 and "! forge init: unknown integration 'caveman' (one of codex, agy, hindsight, consent)" in out
          and not os.path.exists(w.path("config", "forge.json")), "exit %d: %s" % (code, tail(out, 3)))
    code, out = w.forge("init", "--yes", "--without", "codex")
    check("init --yes --without codex exits 0", code == 0, "exit %d: %s" % (code, tail(out)))
    # Control of the init exit rules below: every step passed or was not run (the SKIP and NOT RUN rows
    # of this world), and nothing says it failed.
    check("init with nothing broken prints no '! forge init' line and has NOT RUN rows",
          "! forge init" not in out and "NOT RUN, NOT ARMED" in out, tail(out, 12))
    want("no stub was called (npm, pnpm, codex, systemctl)", w.stub_calls(), {"npm": [], "pnpm": [], "codex": [], "systemctl": []})
    after = w.snapshot()
    changed = changed_since(before, after)
    check("init changed the world (%d path(s))" % len(changed), len(changed) > 0, "no path changed")
    logged = w.written()
    outside = [p for p in logged if not os.path.realpath(p).startswith(w.top + os.sep)]
    check("every path forge logged lies under the world (%d logged)" % len(logged), len(logged) > 0 and not outside,
          "logged %d, outside: %s" % (len(logged), outside[:3]))
    named = tuple(os.path.normpath(s) for s in ("config/forge.json", "config/projects/forge.claude.json", "config/mcp-registry.json",
                                               "credentials/secrets.json", "config/AGENT-SYSTEM.md"))  # printed with the system's separator
    check("the init output names what it wrote", all(s in out for s in named), "missing %s in: %s" % ([s for s in named if s not in out], tail(out, 30)))

    fj = read_json(w.path("config", "forge.json")) or {}
    want("forge.json: every integration off", fj.get("integrations"), {k: False for k in INTEGRATIONS})
    # Red on 7b560c1: "FAIL forge.json: framework.plugin_source points at the bundled plugins/fwx directory -- {'source': 'git', 'url': 'https://example.org/fwx.git'}, want {'source': 'directory', 'path': '.../forge/plugins/fwx'}"
    want("the toy checkout carries the bundled plugins/fwx", os.path.isdir(w.path("plugins", "fwx")), True)
    # In the portable form (lib.portable, heal 04): config/ is shared by every machine, and lib.expand reads `<ROOT>` as this checkout.
    # Red on 2bce86c: "... plugins/fwx directory -- {'source': 'directory', 'path': '.../forge/plugins/fwx'}, want {..., 'path': '<ROOT>/plugins/fwx'}"
    want("forge.json: framework.plugin_source points at the bundled plugins/fwx directory",
         (fj.get("framework") or {}).get("plugin_source"),
         {"source": "directory", "path": "<ROOT>/plugins/fwx"})
    prof = read_json(w.path("config", "projects", "forge.claude.json")) or {}
    want("the checkout's own project", {k: prof.get(k) for k in ("project", "project_path", "servers", "writes_tracked_files")},
         {"project": "forge", "project_path": "<ROOT>", "servers": [], "writes_tracked_files": False})  # portable, as plugin_source
    want("the registry is empty", (read_json(w.path("config", "mcp-registry.json")) or {}).get("servers"), {})
    sec = w.path("credentials", "secrets.json")
    want("credentials/secrets.json is `{}`, the user's alone (0600; a user-only ACL on Windows)",
         (read_json(sec), os.path.exists(sec) and sysutil.is_private(sec)), ({}, True))
    # Every reader opens credentials/secrets.json (mcp.secrets_file), so init makes no config/secrets.json: a file symlink needs
    # Developer Mode on Windows. Red on master: "FAIL init makes no config/secrets.json -- True, want False" (it linked one).
    want("init makes no config/secrets.json", os.path.lexists(w.path("config", "secrets.json")), False)
    doc = w.path("config", "AGENT-SYSTEM.md")
    check("config/AGENT-SYSTEM.md is the example", os.path.exists(doc) and open(doc).read() == open(w.path("examples", "AGENT-SYSTEM.md")).read())
    # Red against init_write without the gateway put (1.1 U4): "config/gateway.json is the example".
    gw = w.path("config", "gateway.json")
    check("config/gateway.json is the example", os.path.exists(gw) and open(gw).read() == open(w.path("examples", "gateway.json")).read())
    want("no config/toolchain.json while gsd is off", os.path.exists(w.path("config", "toolchain.json")), False)
    want("an empty skills/ exists", os.listdir(w.path("skills")) if os.path.isdir(w.path("skills")) else None, [])
    want("git config core.hooksPath", git_out("-C", w.root, "config", "core.hooksPath").strip(), "githooks")

    checked, missing = hook_check(w.home)
    print("%d hook command(s) checked" % checked)
    check("every hook command names a script that exists (%d checked)" % checked, checked > 0 and not missing,
          "%d checked, missing: %s" % (checked, missing[:3]))
    session = "%s/bin/forge session-start" % (w.root.replace("\\", "/") if os.name == "nt" else w.root)
    check("~/.claude/settings.json has the SessionStart row that runs this checkout",
          any(session in lib.hook_text(lib.hook_fields(c)) for c in hook_commands(w.home)),
          "no command holds %s" % session)
    skills_dir = os.path.join(w.home, ".claude", "skills")
    want("zero skills are linked", os.listdir(skills_dir) if os.path.isdir(skills_dir) else [], [])
    if REAL_HOME is None:
        notrun.append("no file holds the real HOME: this account has no home on record")
    else:
        leaks = real_home_in(w, changed)
        check("no file init changed or created holds the real HOME (%d scanned)" % len(changed), len(changed) > 0 and not leaks, "leaks: %s" % leaks)

    code, out = w.forge("doctor")
    lines = out.splitlines()
    bad = [l for l in lines if l.startswith(("FAIL", "WARN"))]
    check("forge doctor exits 0 with no FAIL or WARN line", code == 0 and not bad, "exit %d: %s" % (code, " | ".join(bad) or tail(out)))
    for name in INTEGRATIONS:
        check("doctor: %s reads NOT RUN, NOT ARMED" % name,
              any(l.startswith("SKIP") and "NOT RUN, NOT ARMED: %s is off" % name in l for l in lines), tail(out, 20))
    for row in ("worktree guard", "toolchain", "integrations"):
        # A SKIP row that says NOT RUN, NOT ARMED and nothing after it, no `-- fix` suffix of a row that did run.
        mine = [l for l in lines if l.startswith("SKIP") and row in l and "NOT RUN, NOT ARMED" in l and " -- " not in l.split("NOT RUN, NOT ARMED", 1)[1]]
        check("doctor: the %s row is a SKIP that says NOT RUN, NOT ARMED, with no fix suffix" % row, mine, tail(out, 20))

    code, out = w.forge("sync", "--all")
    pending = cli.pending_writes(out.splitlines())
    check("a second `forge sync --all` dry-run exits 0 with no pending write", code == 0 and pending == 0,
          "exit %d, %d pending: %s" % (code, pending, tail(out, 12)))
    # The two user-scope steps left forge sync for forge skills (in the data history: docs/toolchain-design.md section 5).
    # Control: ("online skills", "scripts/sync/materialise_skills.py", None, "--apply", []) put into cli.SYNC makes it
    # FAIL: "FAIL forge sync --all runs neither of them -- ... == forge: online skills == | NOT RUN, NOT ARMED ...";
    # restored, exit 0.
    check("forge sync --all runs neither of them", "skill links" not in out and "online skills" not in out, tail(out, 12))
    code, out = w.forge("skills")
    check("forge skills exits 0", code == 0, "exit %d: %s" % (code, tail(out, 12)))
    # docs/portable-design.md (in the data history) section 10 says the relink line reads NOT RUN, NOT ARMED; the code (T5) prints a SKIP line.
    check("the relink step says SKIP, with nothing to link", "relink_skills: SKIP -- skills/ holds no skill, so there is nothing to link" in out, tail(out, 12))
    # Control: a ("gsd runtime", ...) step put back into cli.SKILLS gives "111 check(s), 2 failure(s)": "FAIL forge skills
    # has no gsd runtime step" and "FAIL forge skills with gsd on has no gsd runtime step and no '!' line".
    check("forge skills has no gsd runtime step", "gsd runtime" not in out, tail(out, 12))

    code, out = w.forge("new", w.demo)
    check("forge new exits 0", code == 0, "exit %d: %s" % (code, tail(out)))
    ok, names = only_forge_and_demo(w.path("config", "projects"))
    check("only the forge and demo projects", ok, "found %s" % names)
    dp = read_json(w.path("config", "projects", "demo.claude.json")) or {}
    want("the demo project", {k: dp.get(k) for k in ("project", "project_path", "writes_tracked_files")},
         {"project": "demo", "project_path": w.demo, "writes_tracked_files": False})
    want("the demo project is untrimmed (no skills_keep, no plugins_keep)", [k for k in ("skills_keep", "plugins_keep") if k in dp], [])
    fresh, others = untracked_files(w.demo)
    want("forge new leaves the project's tracked files alone (git status)", others, [])
    want("the project's untracked files are the pinned set (%d)" % len(DEMO_UNTRACKED), fresh, DEMO_UNTRACKED)
    sl = read_json(os.path.join(w.demo, ".claude", "settings.local.json")) or {}
    deny = (sl.get("permissions") or {}).get("deny") or []
    tool_deny = ["PowerShell"] if sysutil.WINDOWS else []
    edit_rules = [r for r in deny if r not in tool_deny]
    want("the demo's settings.local.json holds only permissions.deny, of Edit rules under the toy forge",
         (sorted(sl), sorted(sl.get("permissions") or {}),
          set(tool_deny) <= set(deny) and bool(edit_rules) and all(r.startswith("Edit(//") and sysutil.rule_path(w.root) in r for r in edit_rules)),
         (["permissions"], ["deny"], True))
    keys = (read_json(os.path.join(w.home, ".claude.json")) or {}).get("projects", {})
    check("forge new put the project's key in the world's ~/.claude.json", w.demo.replace("\\", "/") in keys, "keys: %s" % sorted(keys))
    check("the add output names the project it wrote", os.path.normpath("config/projects/demo.claude.json") in out, tail(out))

    # Turning framework on for a project in a fresh install works out of the box without editing plugin_source.
    # Red on 7b560c1: "FAIL forge sync demo with framework: true succeeds against the bundled plugins/fwx -- exit 1: ... forge sync: failed -- agent config"
    # (agent config printed: "! framework -> framework.plugin_source is a `git` source; only `directory` is supported until the repository is published").
    dp_path = w.path("config", "projects", "demo.claude.json")
    orig_dp = open(dp_path, encoding="utf-8").read()
    try:
        fw_dp = json.loads(orig_dp)
        fw_dp["framework"] = True
        fw_dp["plugins_keep"] = ["fwx@fwx"]
        write_json(dp_path, fw_dp)
        code, out = w.forge("sync", "demo")
    finally:
        with open(dp_path, "w", encoding="utf-8") as fh:
            fh.write(orig_dp)
    bangs = [l.strip() for l in out.splitlines() if l.lstrip().startswith("!")]
    check("forge sync demo with framework: true succeeds against the bundled plugins/fwx",
          code == 0 and "only `directory` is supported" not in out and "! framework" not in out and "framework ->" in out,
          "exit %d: %s" % (code, " | ".join(bangs) if bangs else tail(out, 12)))

    refusals = (("a second init", ["init", "--yes", "--without", "codex"], "already initialised -- run forge doctor"),
                ("new of a directory that is not there", ["new", os.path.join(w.top, "projects", "nope")], "is not a directory"),
                ("new of a registered project", ["new", w.demo], "already registered"),
                ("new under a name that is not kebab-case", ["new", w.home, "--name", "My_Project"], "kebab-case"))
    for label, argv, needle in refusals:
        snap = w.snapshot()
        code, out = w.forge(*argv)
        check("%s is refused with exit 1, saying why, and writes nothing" % label,
              code == 1 and needle in out and changed_since(snap, w.snapshot()) == [], "exit %d: %s" % (code, tail(out)))

    controls(w, before)


def controls(w, before):
    """Each control makes the world wrong in one way, shows the assertion going red with its message, puts
    the world back, and shows the assertion green again."""
    fj_path = w.path("config", "forge.json")
    good_fj = open(fj_path).read()

    # (a) hindsight on and demo using it: its hook rows, written into demo's settings.local.json (a project
    # uses Hindsight when its servers list hindsight-coding-agents), name files under the world's HOME that
    # do not exist. The world's registry lacks the server: sync says so and still writes the file.
    fj = json.loads(good_fj)
    fj["integrations"]["hindsight"] = True
    write_json(fj_path, fj)
    dp_path = w.path("config", "projects", "demo.claude.json")
    good_dp = open(dp_path).read()
    dp = json.loads(good_dp)
    dp["servers"] = dp.get("servers", []) + ["hindsight-coding-agents"]
    write_json(dp_path, dp)
    demo_sl = (os.path.join(w.demo, ".claude", "settings.local.json"),)
    code, out = w.forge("sync", "--apply", "--all")
    checked, missing = hook_check(w.home, demo_sl)
    target = os.path.join(w.home, HINDSIGHT_HOOK)
    print("control (a), hindsight on: %d hook command(s) checked, missing %s" % (checked, sorted({p for _, p in missing})))
    if sysutil.LINUX:
        check("control (a): with hindsight on the hook-path assertion fails and names %s" % target, any(os.path.normpath(p) == target for _, p in missing),
              "sync exit %d; %d checked; missing %s; %s" % (code, checked, sorted({p for _, p in missing}), tail(out)))
    else:  # Hindsight is Linux-only (lib.LINUX_ONLY_INTEGRATIONS): forge writes none of its rows here, so the assertion has nothing to fail on
        print("NOT RUN, NOT ARMED: control (a), Hindsight is Linux-only and forge writes none of its rows on %s" % sys.platform)
        check("control (a), off Linux: no Hindsight row is written", not any(os.path.normpath(p) == target for _, p in missing), missing)
    with open(fj_path, "w") as fh:
        fh.write(good_fj)
    with open(dp_path, "w") as fh:
        fh.write(good_dp)
    code, out = w.forge("sync", "--apply", "--all")
    checked, missing = hook_check(w.home, demo_sl)
    check("control (a) put back: the hook-path assertion passes again (%d checked)" % checked, checked > 0 and not missing,
          "sync exit %d, missing %s" % (code, missing[:2]))

    # (b) the real HOME in a project's env: the no-real-HOME assertion must see it.
    if REAL_HOME is None:
        notrun.append("control (b): this account has no home on record")
    else:
        pp = w.path("config", "projects", "forge.claude.json")
        good, pre_b = open(pp).read(), w.snapshot()
        prof = json.loads(good)
        prof["env"] = {"FORGE_TEST_HOME": REAL_HOME}
        write_json(pp, prof)
        code, out = w.forge("sync", "--apply", "forge")
        leaks = real_home_in(w, changed_since(before, w.snapshot()))
        print("control (b), the real HOME in a project env: files holding it: %s" % leaks)
        check("control (b): with the real HOME in a project env the no-real-HOME assertion fails and names the settings file",
              os.path.join("forge", ".claude", "settings.local.json") in leaks, "sync exit %d, leaks %s; %s" % (code, leaks, tail(out)))
        with open(pp, "w") as fh:
            fh.write(good)
        code, out = w.forge("sync", "--apply", "forge")
        for k in set(w.snapshot()) - set(pre_b):  # the once-ever .bak of a file the control rewrote holds it too
            os.remove(os.path.join(w.top, k))
        want("control (b) put back: no file holds the real HOME again", real_home_in(w, changed_since(before, w.snapshot())), [])

    # (c) a world with every project: only where the data is.
    root = os.path.dirname(os.path.dirname(os.path.realpath(__file__)))
    have_data = os.path.isdir(os.path.join(root, "config", "projects")) and any(
        os.path.exists(os.path.join(root, *p)) for p in (("config", "publish-deny.txt"), ("publish", "engine.gitignore")))
    if not have_data:
        notrun.append("control (c): this checkout has no projects beside its data, so there is no full world to show the assertion on")
    else:
        full = sandbox.mkdtemp("fresh-install-full-")
        sandbox.copy_checkout(full, untracked=True)  # never run in: it holds every project, pointing at real projects
        ok, names = only_forge_and_demo(os.path.join(full, "config", "projects"))
        print("control (c), a world built with copy_checkout(untracked=True): %d projects (%s ...)" % (len(names), ", ".join(names[:4])))
        check("control (c): a world with every project fails `only the forge and demo projects`", not ok and len(names) > 2, "found %s" % names)

    # (d) a user_hooks row that names no script: configured, and nothing to check, so a FAIL and not a SKIP.
    fj = json.loads(good_fj)
    fj["user_hooks"] = [{"event": "Stop", "command": "echo done", "timeout": 5, "marker": "echo", "matcher": None, "agents": ["claude"]}]
    write_json(fj_path, fj)
    code, out = w.forge("doctor")
    rows = [l for l in out.splitlines() if " integrations " in l]
    print("control (d), a user_hooks row naming no script: %s" % (rows[-1][:150] if rows else "(no integrations row)"))
    check("control (d): a user_hooks row that names no script makes the integrations row a FAIL, checked 0",
          code == 1 and any(l.startswith("FAIL") and "checked 0" in l for l in rows), "exit %d: %s" % (code, rows[-1:] or tail(out)))
    with open(fj_path, "w") as fh:
        fh.write(good_fj)

    # The controls put the world back, as far as what a stranger runs: still no FAIL, still nothing pending.
    code, out = w.forge("doctor")
    check("after the controls forge doctor exits 0 again", code == 0, "exit %d: %s" % (code, tail(out)))
    code, out = w.forge("sync", "--all")
    check("after the controls a `forge sync --all` dry-run has no pending write", code == 0 and cli.pending_writes(out.splitlines()) == 0,
          "exit %d: %s" % (code, tail(out, 8)))


# ---------------------------------------------------------------- --track

def track_world():
    w = World("track")
    code, out = w.forge("init", "--yes", "--without", "codex", "--track")
    check("init --track exits 0", code == 0, "exit %d: %s" % (code, tail(out)))
    want("--track leaves every integration off", (read_json(w.path("config", "forge.json")) or {}).get("integrations"),
         {k: False for k in INTEGRATIONS})
    checked, missing = hook_check(w.home)
    check("with --track, every hook command still names a script that exists (%d checked)" % checked, checked > 0 and not missing, "missing %s" % missing[:2])
    data = w.path(".forge-data.git")
    want("init --track makes .forge-data.git, a history over the checkout (a git directory, not bare)",
         (os.path.isdir(data), git_out("--git-dir", data, "rev-parse", "--is-bare-repository").strip()), (True, "false"))
    want("the data history has no remote", git_out("--git-dir", data, "remote").strip(), "")
    code, out = w.forge("commit", "-m", "my data", ".")  # named: --all takes no untracked data file (DTC-175)
    check("forge commit puts the data in the data history", code == 0 and "private" in out, "exit %d: %s" % (code, tail(out)))
    tracked = git_out("--git-dir", data, "--work-tree", w.root, "ls-files").split()
    check("the data history holds config/forge.json and the project", {"config/forge.json", "config/projects/forge.claude.json"} <= set(tracked),
          "tracked: %s" % tracked[:10])
    want("the data history never holds the secrets or a generated settings file",
         [t for t in tracked if t.startswith("credentials") or t == "config/secrets.json" or t.endswith("settings.local.json")], [])
    eng = git_out("-C", w.root, "ls-files").split()
    want("the engine history took no data file", [t for t in eng if t.startswith(("config/forge.json", "config/projects", "credentials"))], [])


def gitdir_world():
    """init from inside a git hook of another repository (GIT_DIR set, so git ignores -C) sets the checkout's
    core.hooksPath, never the other repository's. Red on 444f9ee: "FAIL init under a decoy's GIT_DIR: the hooksPath of
    (the checkout, the decoy) = ('', 'githooks'), want ('githooks', '')"."""
    w = World("gitdir")
    decoy = os.path.join(w.top, "decoy")
    os.makedirs(decoy)
    sandbox.git(decoy, "init", "-q")
    r = subprocess.run([sys.executable, os.path.join(w.root, "bin", "forge"), "init", "--yes", "--without", "codex"], cwd=w.root,
                       env=dict(w.env, GIT_DIR=os.path.join(decoy, ".git")), capture_output=True, text=True, timeout=600)
    check("init under a decoy's GIT_DIR ran init_write (control: it wrote config/forge.json)", os.path.exists(w.path("config", "forge.json")),
          "exit %d: %s" % (r.returncode, tail(r.stdout + r.stderr)))
    hooks_path = [subprocess.run(["git", "--git-dir", g, "config", "core.hooksPath"], capture_output=True, text=True).stdout.strip()
                  for g in (os.path.join(w.root, ".git"), os.path.join(decoy, ".git"))]
    want("init under a decoy's GIT_DIR: the hooksPath of (the checkout, the decoy)", tuple(hooks_path), ("githooks", ""))


def pnpm_world():
    """init with a pnpm on PATH: `gsd` is no longer an integration, so init never calls pnpm, has no gsd step, writes no `gsd`
    or `gsd_patches` key into forge.json and forge skills touches neither npm nor pnpm. Negative control, in the same world made
    with a pnpm that exits 3: nothing runs it, so init still exits 0 and names no failed step (a gsd step that ran and broke
    used to give "! forge init: failed -- gsd (exit 3)").
    Red on 987388c, as the checks printed it: "FAIL init with pnpm on PATH never calls pnpm or npm -- (['dlx @opengsd/gsd-core@latest
    --claude --global'], []), want ([], [])", "FAIL forge.json has no gsd key and no gsd_patches key -- (True, True, True), want
    (False, False, False)", "FAIL forge skills touched neither npm nor pnpm", and, in the broken world, "FAIL a pnpm that exits 3 is
    never run: init exits 0 and names no failed step -- exit 1: ... ! forge init: failed -- gsd (exit 3), doctor (exit 1)"."""
    w = World("pnpm")
    code, out = w.forge("init", "--yes", "--without", "codex")
    want("init with pnpm on PATH never calls pnpm or npm", (w.stub_calls()["pnpm"], w.stub_calls()["npm"]), ([], []))
    check("the init output has no gsd step and the others", "== forge init: gsd ==" not in out
          and all("== forge init: %s ==" % s in out for s in ("skills", "sync", "doctor")), tail(out, 12))
    check("init exits 0 and names no failed step", code == 0 and "! forge init" not in out, "exit %d: %s" % (code, tail(out, 6)))
    doc = read_json(w.path("config", "forge.json")) or {}
    want("forge.json has no gsd key and no gsd_patches key",
         ("gsd" in doc.get("integrations", {}), "gsd_patches" in doc, "gsd_isolation_guard" in doc), (False, False, False))
    want("no config/toolchain.json: no npm package is pinned", os.path.exists(w.path("config", "toolchain.json")), False)
    code, out = w.forge("skills")
    check("forge skills has no gsd step and no '!' line", "gsd" not in out.lower() and "== forge: online skills ==" in out
          and not any(l.lstrip().startswith("!") for l in out.splitlines()), tail(out, 12))
    want("forge skills touched neither npm nor pnpm", (w.stub_calls()["npm"], w.stub_calls()["pnpm"]), ([], []))

    broken = World("pnpm-broken")
    stub(os.path.join(broken.top, "stubs"), broken.logs, "pnpm", "sys.exit(3)")
    code, out = broken.forge("init", "--yes", "--without", "codex")
    check("a pnpm that exits 3 is never run: init exits 0 and names no failed step",
          code == 0 and "! forge init" not in out and broken.stub_calls()["pnpm"] == [], "exit %d: %s" % (code, tail(out, 6)))


def kept_world():
    """A checkout that holds data but no forge.json: init replaces none of it."""
    w = World("kept")
    os.makedirs(w.path("config"), exist_ok=True)
    os.makedirs(w.path("credentials"))
    os.makedirs(w.path("docs"), exist_ok=True)
    # docs/AGENT-SYSTEM.md is where the canonical doc lived before it moved to config/: init writes no example beside it.
    mine = {"config/mcp-registry.json": '{"servers": {}, "_doc": "mine"}\n', "credentials/secrets.json": '{"TOKEN": "mine"}\n',
            "docs/AGENT-SYSTEM.md": "# my system doc\n"}
    for rel, text in mine.items():
        with open(w.path(rel), "w") as fh:
            fh.write(text)
    code, out = w.forge("init", "--yes", "--without", "codex")
    check("init over existing data exits 0", code == 0, "exit %d: %s" % (code, tail(out)))
    for rel, text in mine.items():
        check("init keeps %s" % rel, open(w.path(rel)).read() == text and "kept   %s" % os.path.normpath(rel) in out, "now %r; %s" % (open(w.path(rel)).read(), tail(out, 20)))
    want("init writes no config/AGENT-SYSTEM.md over a docs/AGENT-SYSTEM.md", os.path.exists(w.path("config", "AGENT-SYSTEM.md")), False)


def other_checkout_world():
    """A machine whose SessionStart hook names another checkout: init and add refuse to write from this one."""
    w = World("other")
    other = os.path.join(w.top, "other")
    os.makedirs(os.path.join(other, "bin"))
    open(os.path.join(other, "bin", "forge"), "w").close()
    sandbox.installed_settings(w.home, other)
    before = w.snapshot()
    code, out = w.forge("init", "--yes", "--without", "codex")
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


def main():
    for part in (choice_cases, preflight_cases, doctor_row_cases, main_world, track_world, gitdir_world, pnpm_world, kept_world, other_checkout_world):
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
