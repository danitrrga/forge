#!/usr/bin/env python3
"""`local_plugins` in config/forge.json is refused (14.1/T5): a plugin folder of one's own is `forge plugin add NAME --edit PATH`, a link
`plugins/NAME` -> PATH, and the plugin's `forge-plugin.json` says how Claude Code loads it (`harness: ["claude"]`: the folder is a
directory marketplace that forge registers once on the machine and turns on, as `NAME@NAME`, in each project that lists the plugin).

  * a non-empty `local_plugins`: one `!` line naming `forge plugin add --edit`, exit 1, no call to `claude`; the doctor's `local plugins`
    row is a FAIL naming the same command. Empty or missing: nothing printed, exit 0.
  * a plugin installed that way (cache-tax, here `toylocal`) gets the settings it had: the marketplace added once at the plugin's
    folder, `enabledPlugins["toylocal@toylocal"]` in the project that lists it and keeps plugins.

Seen failing on the code before the refusal: "(a) local_plugins is refused: exit 1 -- (0, ...)" (accepted, and `claude plugin marketplace add`
run), and "(c) ... no `plugin add --edit` line".
"""
import argparse
import contextlib
import io
import json
import os
import shlex
import shutil
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.realpath(__file__)))
import fakebin  # noqa: E402
import sandbox  # noqa: E402

TOY = sandbox.mkdtemp("localplug-test-")
HOME = os.path.join(TOY, "home")
BIN = os.path.join(TOY, "bin")
TMP = os.path.join(TOY, "tmp")
for d in (HOME, BIN, TMP):
    os.makedirs(d)
tempfile.tempdir = TMP  # a folder the step makes and leaves behind is then in TMP, where the checks look
PATH = fakebin.path_with(BIN)  # BIN alone on POSIX; on Windows BIN, then git's folder (tests/fakebin.py)
sandbox.set_home(HOME)  # before the import: HOME-derived constants are computed there
os.environ["PATH"] = PATH
for var in ("CLAUDE_PROJECT_DIR", "FORGE_WRITE_LOG", "XDG_CONFIG_HOME", "CLAUDE_CONFIG_DIR", "CODEX_HOME"):
    os.environ.pop(var, None)
os.environ.update(sandbox.GIT_ENV)
sys.argv = sys.argv[:1]
sys.path.insert(0, sandbox.FORGE)
from forge import lib  # noqa: E402

BASE_SETTINGS = os.path.join(TOY, "forge-base.json")
with open(BASE_SETTINGS, "w", encoding="utf-8") as fh:
    json.dump({"integrations": {k: False for k in lib.INTEGRATIONS}}, fh)
lib.SETTINGS = BASE_SETTINGS
from forge import cli, hooks, sync  # noqa: E402
try:
    from forge import marketplace  # noqa: E402
except ImportError:  # master, before the step: every check about it goes red instead of the file crashing
    marketplace = None

assert lib.HOME == HOME, "forge/lib.py saw the real HOME"
sandbox.assert_toy_homes(lib, HOME)
lib.may_write = lambda: (True, "")  # this checkout may be a linked worktree, which never writes
hooks.USER_SETTINGS = os.path.join(HOME, ".claude", "settings.json")

failures, n_checks = [], [0]


def check(label, ok, detail=""):
    n_checks[0] += 1
    if not ok:
        failures.append("%s -- %s" % (label, str(detail)[:600]))


check("control: `claude` is not reachable but through the fake directory (PATH is %s)" % os.environ["PATH"],
      shutil.which("claude") is None and os.environ["PATH"] == PATH, shutil.which("claude"))

_n = [0]


def forge_json(local_plugins="ABSENT"):
    """Point lib at a toy forge.json with every integration off and `local_plugins` as given (the string "ABSENT" leaves the key out)."""
    _n[0] += 1
    doc = {"integrations": {k: False for k in lib.INTEGRATIONS}}
    if local_plugins != "ABSENT":
        doc["local_plugins"] = local_plugins
    path = os.path.join(TOY, "forge-%d.json" % _n[0])
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(doc, fh)
    lib.SETTINGS = path
    lib.settings.cache_clear()
    return doc


def plugin_dir(name="toylocal", listed="toylocal", marketplace=True):
    """HOME/plug/<name>: a folder whose marketplace is called `name` and lists a plugin called `listed`."""
    d = os.path.join(HOME, "plug", name)
    shutil.rmtree(d, ignore_errors=True)
    os.makedirs(os.path.join(d, ".claude-plugin"))
    if marketplace:
        with open(os.path.join(d, ".claude-plugin", "marketplace.json"), "w") as f:
            json.dump({"name": name, "owner": {"name": "toy"},
                       "plugins": [] if listed is None else [{"name": listed, "source": "./"}]}, f)
        with open(os.path.join(d, ".claude-plugin", "plugin.json"), "w") as f:
            json.dump({"name": name, "version": "0.0.1", "description": "toy"}, f)
    return d


# The fake records argv and cwd, writes what the real one writes (the registry entry keyed by the marketplace's own name,
# and <cwd>/.claude/settings.local.json), and exits as told.
FAKE = '''#!%s
import json, os, sys, time
log = os.path.join(%r, "claude-calls.jsonl")
with open(log, "a") as f:
    f.write(json.dumps({"argv": sys.argv[1:], "cwd": os.getcwd()}) + "\\n")
reg = os.path.join(%r, ".claude", "plugins", "known_marketplaces.json")
if sys.argv[1:4] == ["plugin", "marketplace", "add"]:
    path = sys.argv[4]
    name = json.load(open(os.path.join(path, ".claude-plugin", "marketplace.json")))["name"]
    os.makedirs(os.path.join(os.getcwd(), ".claude"), exist_ok=True)
    json.dump({"extraKnownMarketplaces": {name: {}}}, open(os.path.join(os.getcwd(), ".claude", "settings.local.json"), "w"))
    os.makedirs(os.path.dirname(reg), exist_ok=True)
    doc = json.load(open(reg)) if os.path.exists(reg) else {}
    doc[name] = {"source": {"source": "directory", "path": path}, "installLocation": path}
    json.dump(doc, open(reg, "w"))
    print("Successfully added marketplace")
'''
CALLS = os.path.join(TOY, "claude-calls.jsonl")
REGISTRY_FILE = os.path.join(HOME, ".claude", "plugins", "known_marketplaces.json")


def install_fake(exit_code=0, sleep=0):
    fakebin.script(BIN, "claude", FAKE % (sys.executable, TOY, HOME) + ("time.sleep(%d)\n" % sleep if sleep else "")
                   + ("sys.stderr.write('toy failure\\n')\nsys.exit(%d)\n" % exit_code if exit_code else ""))


def calls():
    return [json.loads(l) for l in open(CALLS) if l.strip()] if os.path.exists(CALLS) else []


def reset():
    for f in (CALLS, REGISTRY_FILE):
        if os.path.exists(f):
            os.remove(f)


def registry():
    try:
        with open(REGISTRY_FILE, encoding="utf-8") as fh:
            return json.load(fh)
    except (OSError, ValueError):
        return {}


_w = [0]


class World:
    """A toy config/ with no project (the step is machine-wide), and a run in the scope of `forge sync` / `--all`
    (user-scope files included), which is where the step belongs."""

    def __init__(self):
        _w[0] += 1
        self.base = os.path.join(TOY, "world%d" % _w[0])
        self.cfg = os.path.join(self.base, "config")
        self.pdir = os.path.join(self.cfg, "projects")
        os.makedirs(self.pdir)
        with open(os.path.join(self.cfg, "mcp-registry.json"), "w") as f:
            f.write('{"servers": {}}')
        os.makedirs(os.path.join(lib.MACHINE, "credentials"), exist_ok=True)  # the secret store is the toy HOME's machine folder
        with open(os.path.join(lib.MACHINE, "credentials", "secrets.json"), "w") as f:
            f.write("{}")
        with open(os.path.join(self.cfg, "project-relocations.json"), "w") as f:
            f.write('{"relocations": []}')

    def run(self, apply=True):
        """(exit code, everything the run printed)."""
        sync.CFG, lib.PROJECTS = self.cfg, self.pdir
        real = lib.context
        lib.context = lambda argv: lib.Ctx(bool(argv), None, True)
        out, err = io.StringIO(), io.StringIO()
        try:
            with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
                code = sync.agent_config(["--apply"] if apply else [])
        finally:
            lib.context = real
        left = os.listdir(TMP)
        check("control: no temporary folder is left in tempfile's directory after the run (%s)" % left, left == [], left)
        return code, out.getvalue() + err.getvalue()


def bang(text):
    return [l for l in text.splitlines() if l.lstrip().startswith("!")]


def lplines(text):
    """The lines the step prints: `   local plugin X -> ...` and `   ! local plugin X -> ...`."""
    return [l for l in text.splitlines() if "local plugin" in l and "->" in l]


def only_adds(cs):
    """Every call is `plugin marketplace add ...`: nothing else, so never `install` and never `plugin list`."""
    return all(c["argv"][:3] == ["plugin", "marketplace", "add"] for c in cs)


# The check of (e) is itself seen able to fail: a recorded `install` or `list` makes only_adds False.
check("control (e): the only-adds check fails on a recorded `plugin install`",
      not only_adds([{"argv": ["plugin", "marketplace", "add", "/x", "--scope", "local"]}, {"argv": ["plugin", "install", "x@x"]}]), "")
check("control (e): the only-adds check fails on a recorded `plugin list`", not only_adds([{"argv": ["plugin", "list", "--json"]}]), "")

all_calls = []  # every call of the file, for (e)

assert hasattr(cli, "build_parser")
install_fake()
all_calls = []


def plugin_add_edit(folder):
    out = io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
        try:
            args = cli.build_parser().parse_args(["plugin", "add", "toylocal", "--edit", folder])
            return args.fn(args), out.getvalue()
        except SystemExit as e:  # no `plugin` subcommand yet: argparse exits 2
            return e.code, out.getvalue()


# (a) a non-empty local_plugins is refused with the line that names the replacement
forge_json(["~/plug/toylocal"])
folder = plugin_dir()
w = World()
for apply in (False, True):
    code, out = w.run(apply=apply)
    check("(a) local_plugins is refused (%s): exit 1 -- %s" % ("apply" if apply else "dry-run", (code, bang(out))), code == 1, (code, out[-300:]))
    check("(a) the `!` line names `forge plugin add --edit` (%s)" % ("apply" if apply else "dry-run"),
          any("forge plugin add" in l and "--edit" in l for l in bang(out)), bang(out))
check("(a) no call to claude for a refused row", calls() == [], calls())

# (b) key absent or empty: nothing printed, exit 0
for value in ("ABSENT", []):
    forge_json(value)
    code, out = World().run(apply=False)
    check("(b) local_plugins %r: exit 0, no line about it" % (value,), code == 0 and "local plugin" not in out and not bang(out), (code, bang(out)))

# (c) the doctor row
forge_json(["~/plug/toylocal"])
r = cli.local_plugins_row()
check("(c) the doctor row FAILs naming `forge plugin add --edit`", r.level == "FAIL" and "forge plugin add" in r.detail and "--edit" in r.detail, r)
forge_json()
r = cli.local_plugins_row()
check("(c) with the key off the row is a SKIP, NOT RUN, NOT ARMED", r.level == "SKIP" and r.detail.startswith(lib.NOT_ARMED), r)

# (d) cache-tax installed that way gets the settings it had
reset()
forge_json()
lib.ROOT = os.path.join(TOY, "checkout")
os.makedirs(os.path.join(lib.ROOT, "plugins"), exist_ok=True)
sandbox.git(lib.ROOT, "init", "-q")  # forge's write deny asks git which files the checkout tracks
code, out = plugin_add_edit(folder)
if code != 0 and "Developer Mode" in out:
    print("NOT RUN, NOT ARMED: this machine cannot make a symbolic link:", out.strip()[-200:])
    sandbox.cleanup(False)
    sys.exit(77)
check("(d) plugin add --edit: exit 0", code == 0, (code, out))
with open(os.path.join(folder, "forge-plugin.json"), "w") as fh:
    json.dump({"harness": ["claude"]}, fh)
proj = os.path.join(TOY, "proj")
os.makedirs(os.path.join(proj, ".claude"))
w = World()
with open(os.path.join(w.pdir, "app.claude.json"), "w") as fh:
    json.dump({"project": "app", "project_path": proj, "servers": [], "plugins": ["toylocal"], "plugins_keep": []}, fh)
sync.CFG, lib.PROJECTS = w.cfg, w.pdir
real = lib.context
lib.context = lambda argv: lib.Ctx(True, {"app"}, True)
try:
    sync_out = io.StringIO()
    with contextlib.redirect_stdout(sync_out):
        code = sync.agent_config(["--apply"])
finally:
    lib.context = real
cs = calls()
check("(d) the marketplace is added once, at the plugin's folder -- %s" % cs,
      [c["argv"] for c in cs] == [["plugin", "marketplace", "add", lib.machine_dir("plugins", "toylocal"), "--scope", "local"]], (cs, sync_out.getvalue()[-800:]))
got = lib.read_json(os.path.join(proj, ".claude", "settings.local.json")) or {}
check("(d) the project that lists it has it enabled -- %s" % got.get("enabledPlugins"), (got.get("enabledPlugins") or {}).get("toylocal@toylocal") is True, got)

sandbox.cleanup(bool(failures))
for f in failures:
    print("FAIL", f)
print("%d checks, %d failed" % (n_checks[0], len(failures)))
if failures:
    sys.exit(1)
