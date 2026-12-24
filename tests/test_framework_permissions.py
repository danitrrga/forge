#!/usr/bin/env python3
"""A plugin's permissions file (plasma/plugins.py `permission_errors`, `load`, `merge`, called through plasma/sync.py), 3.6 U2a and 14.1/T6.

A plugin's manifest names a `permissions_file` (schema 1: `allow` rows with `rule` and `roles`, `not_allowed`, `owner_only` prefixes; an
unknown key is refused). plasma lints it when it reads the manifest, and writes its `allow` rules into the settings.local.json
`permissions.allow` of every project that lists the plugin by the path the project's own permissions take (so the owned claims of
plasma/skills.py write them and take them out); with `worktrees` the main checkout goes to `permissions.additionalDirectories` too, so a session in a linked
worktree may reach it (3.6 Appendix B).
  * listed: exactly the union of the project's own allow rules and the list's, then the main checkout; not listed: nothing.
  * delisted: only what the list wrote goes (owned item claims); a rule put by hand stays.
  * a list that fails the lint (a tool without specifier, `Bash(*)`, `Bash(python3:*)`, `Agent`, `Workflow`, a rule that overlaps an `owner_only`
    prefix, a schema other than 1, malformed JSON, a missing file) refuses the plugin whole: the project still syncs and gets none of its
    rules, and the `plugins` row of the doctor FAILs naming the plugin and the error.

Everything runs in-process against a toy HOME, a toy checkout holding the plugin, toy projects and a toy config/. `claude` is a fake
directory alone on PATH; no real project, config or HOME is read.

Seen failing before the plugin's list was read through its manifest (the head of 14.1/T5, `framework: true` and config/framework-permissions.json
only): the first checks red, "listed: exactly the union of the project's own allow rules and the list's -- ['Bash(git status:*)']" and
"lint Bash(*): the plugin is refused, the project syncs without its rules -- ...". Negative controls on the finished code, each mutation put
back, the checks that went red: no lint at all (the lint cases); rules not passed to settings.local.json (the union); the main checkout not passed
(the directory case); an edited rule removed with the plugin (the hand rule); no runner check (`python3:*` and the rest of the table).
"""
import contextlib
import io
import json
import os
import shutil
import sys

sys.path.insert(0, os.path.dirname(os.path.realpath(__file__)))
import fakebin  # noqa: E402
import sandbox  # noqa: E402

TOY = sandbox.mkdtemp("fwperm-test-")
HOME = os.path.join(TOY, "home")
BIN = os.path.join(TOY, "bin")
os.makedirs(HOME)
os.makedirs(BIN)
sandbox.set_home(HOME)
os.environ["PATH"] = fakebin.path_with(BIN)  # order 10: only the fake directory on PATH
fakebin.script(BIN, "claude", "import sys\nsys.exit(0)\n")  # the marketplace registration of the toy plugin
for var in ("CLAUDE_PROJECT_DIR", "PLASMA_WRITE_LOG", "XDG_CONFIG_HOME", "CLAUDE_CONFIG_DIR"):
    os.environ.pop(var, None)
os.environ.update(sandbox.GIT_ENV)
sys.argv = sys.argv[:1]
sys.path.insert(0, sandbox.PLASMA)
from plasma import lib  # noqa: E402

BASE_SETTINGS = os.path.join(TOY, "plasma-base.json")
with open(BASE_SETTINGS, "w", encoding="utf-8") as fh:
    json.dump({"integrations": {k: False for k in lib.INTEGRATIONS}}, fh)
lib.SETTINGS = BASE_SETTINGS
from plasma import plugins, sync  # noqa: E402

assert lib.HOME == HOME, "plasma/lib.py saw the real HOME"
sandbox.assert_toy_homes(lib, HOME)
lib.may_write = lambda: (True, "")  # this checkout may be a linked worktree, which never writes

failures, n_checks = [], [0]


def check(label, ok, detail=""):
    n_checks[0] += 1
    if not ok:
        failures.append("%s -- %s" % (label, str(detail)[:700]))


NAME = "toyfw"
ROOT = os.path.join(TOY, "checkout")  # lib.ROOT: plasma's write deny asks git for its tracked entries
PLUGIN = os.path.join(HOME, ".plasma", "plugins", NAME)  # a folder of the machine's plugins/ (lib.MACHINE)
os.makedirs(os.path.join(PLUGIN, ".claude-plugin"))
with open(os.path.join(PLUGIN, ".claude-plugin", "marketplace.json"), "w") as f:
    json.dump({"name": NAME, "owner": {"name": "toy"}, "plugins": [{"name": NAME, "source": "./"}]}, f)
with open(os.path.join(PLUGIN, "plasma-plugin.json"), "w") as f:
    json.dump({"harness": ["claude"], "permissions_file": "permissions.json", "worktrees": True}, f)
os.makedirs(ROOT)  # the plugin folder no longer creates it
with open(os.path.join(ROOT, "README.md"), "w") as f:
    f.write("toy\n")
sandbox.git(ROOT, "init", "-q", "-b", "main")
sandbox.git(ROOT, "add", "-A")
sandbox.git(ROOT, "commit", "-q", "-m", "toy")
lib.ROOT = ROOT

_p = [0]


def project():
    _p[0] += 1
    d = os.path.join(TOY, "toyproj%d" % _p[0])
    os.makedirs(d)
    sandbox.git(d, "init", "-q", "-b", "main")
    return d


def project_file(ppath, name, **over):
    p = {"project": name, "project_path": ppath, "servers": [], "plugins_keep": ["keep@toy"], "skills_keep": ["*"],
         "plugins": [NAME], "checks": ["make test"]}
    p.update(over)
    return {k: v for k, v in p.items() if v != "DROP"}


_w = [0]


class World:
    """A toy config/ (registry, projects) and the plugin's permissions file when `perms` is given."""

    def __init__(self, perms=None):
        _w[0] += 1
        self.base = os.path.join(TOY, "world%d" % _w[0])
        self.cfg = os.path.join(self.base, "config")
        self.pdir = os.path.join(self.cfg, "projects")
        os.makedirs(self.pdir)
        with open(os.path.join(self.cfg, "mcp-registry.json"), "w") as f:
            f.write('{"servers": {}}')
        os.makedirs(os.path.join(lib.MACHINE, "credentials"), exist_ok=True)  # the store is the toy HOME's ~/.plasma
        with open(os.path.join(lib.MACHINE, "credentials", "secrets.json"), "w") as f:
            f.write("{}")
        self.names = set()
        self.perms(perms)

    def perms(self, doc):
        """The plugin's list file: a dict is written as JSON, a str as it is, None takes the file away."""
        path = os.path.join(PLUGIN, "permissions.json")
        if doc is None:
            if os.path.exists(path):
                os.remove(path)
            return
        with open(path, "w") as f:
            f.write(doc if isinstance(doc, str) else json.dumps(doc))

    def put(self, prof):
        self.names.add(prof["project"])
        with open(os.path.join(self.pdir, prof["project"] + ".claude.json"), "w") as f:
            json.dump(prof, f)

    def run(self, apply=True):
        sync.CFG, lib.PROJECTS = self.cfg, self.pdir
        for pf in os.listdir(self.pdir):
            pp = json.load(open(os.path.join(self.pdir, pf)))["project_path"]
            if not os.path.realpath(pp).startswith(TOY + os.sep):
                sys.exit("FENCE: a toy project points outside the toy world -- nothing run")
        real = lib.context
        lib.context = lambda argv: lib.Ctx(bool(argv), set(self.names), False)
        out, err = io.StringIO(), io.StringIO()
        try:
            with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
                code = sync.agent_config(["--apply"] if apply else [])
        finally:
            lib.context = real
        return code, out.getvalue() + err.getvalue()


def slp(p):
    return os.path.join(p, ".claude", "settings.local.json")


def load(f):
    try:
        with open(f, encoding="utf-8") as fh:
            return json.load(fh)
    except (OSError, ValueError):
        return None


def perms_of(p):
    d = load(slp(p))
    return d.get("permissions") if isinstance(d, dict) else None


def allow_of(p):
    return (perms_of(p) or {}).get("allow") or []


def row(rule, roles=("orchestrator",), **extra):
    return dict({"rule": rule, "roles": list(roles), "why": "toy", "measured": "toy-run/O7"}, **extra)


R1, R2 = "Bash(apex linear comment:*)", "Bash(apex linear new:*)"
LIST = {"_doc": "toy", "schema": 1,
        "allow": [row(R1), row(R2, ("orchestrator", "executor"))],
        "not_allowed": [{"action": "C2", "lever": "classifier", "owner": "3.x", "why": "toy", "measured": "toy-run/C2"}],
        "owner_only": [{"prefix": "Bash(git push", "why": "toy"}, {"prefix": "Edit(hooks/", "why": "toy"}]}

# ------------------------------------------------------------------------------------------ 1. listed, and delisted
pp = project()
w = World(LIST)
w.put(project_file(pp, "listed", permissions={"allow": ["Bash(git status:*)"]}))
code, out = w.run()
check("listed: exactly the union of the project's own allow rules and the list's -- %s" % allow_of(pp),
      code == 0 and allow_of(pp) == ["Bash(git status:*)", R1, R2], (code, out))
check("listed: the main checkout is in additionalDirectories -- %s" % perms_of(pp),
      (perms_of(pp) or {}).get("additionalDirectories") == [os.path.realpath(pp)], perms_of(pp))
check("listed: no `!` line", not [l for l in out.splitlines() if l.lstrip().startswith("!")], out)
# a rule put by hand beside the plugin's stays when the plugin is delisted; the project's own rule stays too
d = load(slp(pp))
d["permissions"]["allow"].append("Bash(echo hand:*)")
with open(slp(pp), "w") as f:
    json.dump(d, f)
w.put(project_file(pp, "listed", permissions={"allow": ["Bash(git status:*)"]}, plugins=[]))
code, out = w.run()
check("delisted: only what the list wrote goes; the project's own rule and the hand one stay -- %s" % allow_of(pp),
      code == 0 and allow_of(pp) == ["Bash(git status:*)", "Bash(echo hand:*)"], (code, out))
check("delisted: the main checkout goes -- %s" % perms_of(pp), os.path.realpath(pp) not in (perms_of(pp) or {}).get("additionalDirectories", []), perms_of(pp))
# a dry-run writes nothing
pd = project()
wd = World(LIST)
wd.put(project_file(pd, "dry"))
code, out = wd.run(apply=False)
check("dry-run: nothing is written", code == 0 and not os.path.exists(slp(pd)), (code, out))
# a project that does not list the plugin gets nothing
pn = project()
wn = World(LIST)
wn.put(project_file(pn, "notlisted", plugins=[]))
wn.run()
check("not listed: no rule from the list -- %s" % allow_of(pn), R1 not in allow_of(pn) and R2 not in allow_of(pn), allow_of(pn))

# ------------------------------------------------------------------------------------------ 2. lint: the plugin is refused whole
BAD = [
    ("Bash(*)", dict(LIST, allow=[row("Bash(*)")])),
    ("Bash(python3:*)", dict(LIST, allow=[row("Bash(python3:*)")])),
    ("Bash(python3 *)", dict(LIST, allow=[row("Bash(python3 *)")])),
    ("Bash(npx:*)", dict(LIST, allow=[row("Bash(npx:*)")])),
    ("Edit (no specifier)", dict(LIST, allow=[row("Edit")])),
    ("Agent", dict(LIST, allow=[row("Agent")])),
    ("Workflow", dict(LIST, allow=[row("Workflow")])),
    ("Monitor(*)", dict(LIST, allow=[row("Monitor(*)")])),
    ("Bash(git:*) against owner_only Bash(git push", dict(LIST, allow=[row("Bash(git:*)")])),
    ("Bash(git push origin apex/*) inside owner_only", dict(LIST, allow=[row("Bash(git push origin apex/*)")])),
    ("Edit(hooks/guard.py) inside owner_only Edit(hooks/", dict(LIST, allow=[row("Edit(hooks/guard.py)")])),
    ("a row without roles", dict(LIST, allow=[{"rule": R1, "why": "toy"}])),
    ("a rule that is not a string", dict(LIST, allow=[row(42)])),
    ("schema 2", dict(LIST, schema=2)),
    ("allow is not a list", dict(LIST, allow={"rule": R1})),
    ("malformed JSON", '{"schema": 1, "allow": ['),
    ("not an object", "[1, 2]"),
    ("no file", None),
]
for label, bad in BAD:
    pb = project()
    wb = World(bad)
    wb.put(project_file(pb, "lint", permissions={"allow": ["Bash(git status:*)"]}))
    code, out = wb.run()
    check("lint %s: the project syncs without the plugin's rules -- %s" % (label, allow_of(pb)),
          allow_of(pb) == ["Bash(git status:*)"], (code, out))
    check("lint %s: the sync exits 1 and says why the plugin is refused" % label, code == 1 and "   ! plugin %s -> " % NAME in out, (code, out))
    spec, why = plugins.load(NAME)
    check("lint %s: the plugin is refused, naming the file" % label, spec is None and "permissions" in (why or ""), why)
# production.commands of the project: the overlap is per project, so the plugin is refused for the project that has the command and the
# project beside it is served. Red (seen, before the fix): 'production overlap: the project syncs without the plugin's rules -- ["Bash(git status:*)",
# "Bash(apex linear comment:*)", "Bash(apex linear new:*)"]' and the plugins row said PASS: merge passed an empty production list to the lint.
pa, pc = project(), project()
os.makedirs(os.path.join(ROOT, "hooks"), exist_ok=True)  # a project with `production` has its commands read by the consent guard of the checkout
shutil.copy(os.path.join(sandbox.PLASMA, "hooks", "consent_guard.py"), os.path.join(ROOT, "hooks", "consent_guard.py"))
wp = World(LIST)
wp.put(project_file(pa, "prodhit", permissions={"allow": ["Bash(git status:*)"]}, production={"branches": ["release"], "commands": ["apex linear new"]}))
wp.put(project_file(pc, "prodmiss", production={"branches": ["release"], "commands": ["ship "]}))
code, out = wp.run()
check("production overlap: the project syncs without the plugin's rules -- %s" % allow_of(pa), code == 0 and allow_of(pa) == ["Bash(git status:*)"], (code, out))
check("production overlap: the project beside it, with another production command, still gets them -- %s" % allow_of(pc),
      R1 in allow_of(pc) and R2 in allow_of(pc), allow_of(pc))
from plasma import cli  # noqa: E402
row_ = cli.plugins_row()
check("production overlap: the plugins row is FAIL naming the project and the command -- %s" % (row_,),
      row_.level == "FAIL" and "prodhit" in row_.detail and "apex linear new" in row_.detail, row_)
# ------------------------------------------------------------------------------------------ 5. permission_errors, the table
ROLES = ("orchestrator", "executor", "reviewer")
MODELS = set(ROLES)


def perr(*args):
    """plugins.permission_errors."""
    return plugins.permission_errors(*args)


GOOD_RULES = ["Bash(apex linear comment:*)", "Bash(git status:*)", "Workflow(apex:execute)", "Agent(reviewer)", "Edit(src/app.py)",
              "Bash(python3 tests/test_probe.py)", "mcp__linear-plasma__save_comment", "Bash(pnpm test:*)"]
for rule in GOOD_RULES:
    errs = perr(dict(LIST, allow=[row(rule)]), MODELS, [])
    check("table: %s is accepted -- %s" % (rule, errs), errs == [], errs)
check("table: control, the toy list itself has no error", perr(LIST, MODELS, []) == [], perr(LIST, MODELS, []))
for rule in ["Bash", "Bash()", "Bash(*)", "Bash(:*)", "Read(*)", "Bash(python3:*)", "Bash(python:*)", "Bash(node:*)", "Bash(bash *)", "Bash(npm:*)",
             "Bash(pnpm *)", "Bash(uv:*)", "Agent", "Agent()", "Agent(*)", "Monitor", "Workflow", "Workflow(*)", "Write", "WebFetch", "mcp__linear-plasma", "mcp__linear-plasma__*"]:
    errs = perr(dict(LIST, allow=[row(rule)]), MODELS, [])
    check("table: %s is rejected -- %s" % (rule, errs), len(errs) == 1 and rule in errs[0], errs)
for rule, prod in [("Bash(deploy:*)", ["deploy "]), ("Bash(deploy prod now:*)", ["deploy prod"]), ("Bash(kubectl apply:*)", ["kubectl apply -f"])]:
    errs = perr(dict(LIST, allow=[row(rule)]), MODELS, prod)
    check("table: %s overlaps production %s -- %s" % (rule, prod, errs), len(errs) == 1 and "production" in errs[0], errs)
errs = perr(dict(LIST, allow=[row("Bash(deploy staging:*)")]), MODELS, ["ship "])
check("table: control, the same rule beside another production command is accepted -- %s" % errs, errs == [], errs)

# owner_only is the one spelling. A key the lint does not know (the old spelling of this one among them) is refused, not
# ignored: ignored, a rule that overlaps what that key listed would be written silently.
# Seen failing on d99d54b (master, which ignored an unknown top-level key), the new checks red:
#   FAIL table: an unknown key is refused naming it and the known ones -- []
#   FAIL table: a list that moved its owner-only rows under an old key is refused -- []
for rule in ("Bash(git:*)", "Bash(git push origin apex/*)", "Edit(hooks/guard.py)"):
    errs = perr(dict(LIST, allow=[row(rule)]), MODELS, [])
    check("table: owner_only rejects %s -- %s" % (rule, errs), len(errs) == 1 and rule in errs[0], errs)
errs = perr(dict(LIST, allow=[row(R1)]), MODELS, [])
check("table: owner_only accepts non-overlapping rule -- %s" % (errs,), errs == [], errs)
errs = perr(dict(LIST, owner_only="not-a-list"), MODELS, [])
check("table: owner_only non-list is rejected -- %s" % (errs,), len(errs) == 1, errs)
errs = perr(dict(LIST, owner_only=[{"why": "missing prefix"}]), MODELS, [])
check("table: owner_only row without prefix is rejected -- %s" % (errs,), len(errs) == 1, errs)
errs = perr(dict(LIST, old_key=[{"prefix": "Edit(hooks/", "why": "toy"}]), MODELS, [])
check("table: an unknown key is refused naming it and the known ones -- %s" % (errs,),
      len(errs) == 1 and "old_key" in errs[0] and "owner_only" in errs[0], errs)
OLD_LIST = {k: v for k, v in LIST.items() if k != "owner_only"}
OLD_LIST["old_key"] = LIST["owner_only"]
errs = perr(dict(OLD_LIST, allow=[row("Bash(git push origin main)")]), MODELS, [])
check("table: a list that moved its owner-only rows under an old key is refused -- %s" % (errs,),
      any("old_key" in e for e in errs), errs)
errs = perr(dict(LIST, _note="a comment"), MODELS, [])
check("table: control, a `_`-prefixed key (a comment) is accepted -- %s" % (errs,), errs == [], errs)

sandbox.cleanup(bool(failures))
for f in failures:
    print("FAIL", f)
print("%d checks, %d failed" % (n_checks[0], len(failures)))
if failures:
    sys.exit(1)
