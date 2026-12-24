#!/usr/bin/env python3
"""apex as a plugin (plasma/plugins.py, a plugin's plasma-plugin.json: here the toy apex of tests/fixtures/toy-apex): a project that lists `plugins: ["apex"]` gets what `framework: true`
gave it before 14.1/T6, byte for byte, and `framework: true` is refused with the line that replaces it.

  * identical: the same toy project, once through the code of BASE (the phase branch's tip when T6 started, taken out of git with
    `git archive` into a folder of its own and run in a child process with `framework: true`) and once through this checkout with
    `plugins: ["apex"]`, gives the same bytes in `.claude/apex.json`, `.claude/settings.local.json` (the apex permission rules, the
    main checkout, the marketplace, LINEAR_API_KEY, worktree.baseRef), the ignore block (.git/info/exclude and .gitignore) and the agy
    registration and agents under the toy HOME, less the tracker's settings that plasma no longer writes (without_linear). The expected files are generated, never written by hand. Without BASE in this
    clone's history (a shallow clone) the case is NOT RUN, NOT ARMED.
  * refused: `framework: true` in a project file, or in a shared file, makes sync exit 1 and name `plugins: ["apex"]`; nothing is written.
  * delisted: a project that stops listing apex has the file and the ignore block taken out, an edited file stays and is named.
  * no plugins_keep: the plugin gets all of it, and its own row of enabledPlugins beside the person's, which plasma leaves alone.
  * the manifest drives it: the same plugin with `settings: false` and `ignore: false` writes neither.

Everything runs against a toy HOME, a toy plasma.json and toy projects; `claude` is a fake on PATH.

Seen failing on the head with apex's manifest and permissions file but T5's fixed context (the code before T6): 8 checks red, first
messages:
  identical: "identical (project in git info/exclude): .claude/apex.json -- differs from what base wrote: base has \\"framework\\": true, ..."
  identical: "identical ...: .claude/settings.local.json -- differs: base has additionalDirectories [<project>] and worktree.baseRef head"
  refused: "refused: framework true in a project file exits 1 naming plugins: [\\"apex\\"] -- exit 0"
"""
import contextlib
import io
import json
import os
import shutil
import subprocess
import sys
import tarfile

sys.path.insert(0, os.path.dirname(os.path.realpath(__file__)))
import fakebin  # noqa: E402
import sandbox  # noqa: E402

BASE = "3bb8f32de572b64c9c7d2b01b0f6932d9bb2af70"
TOY = sandbox.mkdtemp("fwsync-test-")
HOME = os.path.join(TOY, "home")
BIN = os.path.join(TOY, "bin")
os.makedirs(HOME)
os.makedirs(BIN)
sandbox.set_home(HOME)  # before the import: HOME-derived constants are computed there
os.environ["PATH"] = fakebin.path_with(BIN)
for var in ("CLAUDE_PROJECT_DIR", "PLASMA_WRITE_LOG", "XDG_CONFIG_HOME", "CLAUDE_CONFIG_DIR", "CODEX_HOME"):
    os.environ.pop(var, None)
os.environ.update(sandbox.GIT_ENV)
sys.argv = sys.argv[:1]
sys.path.insert(0, sandbox.PLASMA)
from plasma import lib  # noqa: E402

lib.LINUX_ONLY_INTEGRATIONS = ()
lib.SETTINGS = os.path.join(TOY, "plasma-base.json")
with open(lib.SETTINGS, "w", encoding="utf-8") as fh:
    json.dump({"integrations": {k: False for k in lib.INTEGRATIONS}}, fh)
from plasma import cli, owned, plugins, sync  # noqa: E402

assert lib.HOME == HOME, "plasma/lib.py saw the real HOME"
sandbox.assert_toy_homes(lib, HOME)
lib.may_write = lambda: (True, "")

failures, n_checks = [], [0]


def check(label, ok, detail=""):
    n_checks[0] += 1
    if not ok:
        failures.append("%s -- %s" % (label, str(detail)[:700]))


APEX = os.path.join(sandbox.PLASMA, "tests", "fixtures", "toy-apex")  # a toy apex: the manifest, the permissions, the agents of the real plugin, which lives in its own repository
shutil.copytree(APEX, os.path.join(lib.MACHINE, "plugins", "apex"), ignore=shutil.ignore_patterns("tests", "__pycache__", ".git"))  # installed: the head reads plugins from ~/.plasma
SECRET = "fake-linear-key-5d1e-NOT-REAL"
with open(os.path.join(APEX, "permissions.json"), encoding="utf-8") as fh:
    ROLES = sorted({r for row in json.load(fh)["allow"] for r in row["roles"]})
FW = {"models": {role: {"small": "sonnet", "normal": "opus", "big": "opus"} for role in ROLES + ["planner"]},
      "limits": {"on": False, "per_project": {}, "ram_min_free_gb": 0},
      "rounds": 4, "critique_rounds_unattended": 2,
      "paths": {"notify": "echo toy", "verdict": None},
      "linear": {"labels": {"needs-owner": "toy-needs-help"}}}
# Every optional field a project file can carry that reaches .claude/apex.json, so the comparison covers the whole document.
RICH = {"project": "toyapp", "servers": [], "plugins_keep": ["keep@toy"], "skills_keep": ["*"], "factory": "trial", "factory_ui_bugs": True,
        "checks": ["make test", "make lint"], "checks_quick": ["make lint"], "protected_paths": ["db/**"],
        "production": {"branches": ["release"], "commands": ["deploy "]}, "verdict_command": "python3 verdict.py", "ui": True,
        "default_branch_protected": True, "linear_project": "toy-linear", "linear_key": "LINEAR_API_KEY", "team": True, "docs_branch": True,
        "worktree_setup": ["make deps"], "check_timeout_s": 900,
        "app_run": {"up": "make up", "run": "make run", "down": "make down", "url": "http://127.0.0.1:3000"},
        "ui_image": {"dockerfile": "app.Dockerfile", "expect": "ok"}}

_n = [0]


def plasma_json(agy=True):
    """A toy plasma.json: consent and agy as asked, the `framework` table FW (the plugin's table: no plugin_source, the plugin is
    the folder plugins/apex)."""
    _n[0] += 1
    doc = {"integrations": {k: (k == "agy" and agy) for k in lib.INTEGRATIONS}, "framework": FW}
    path = os.path.join(TOY, "plasma-%d.json" % _n[0])
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(doc, fh)
    return path


def make_project(path, remote="https://example.org/toy-org/toy-repo.git"):
    shutil.rmtree(path, ignore_errors=True)
    os.makedirs(path)
    sandbox.git(path, "init", "-q", "-b", "toy-main")
    sandbox.git(path, "remote", "add", "origin", remote)
    sandbox.git(path, "symbolic-ref", "refs/remotes/origin/HEAD", "refs/remotes/origin/trunk")
    return path


def make_world(base, plasma_path, projects):
    """<base>/config with the registry, the toy projects and the secret; returns the config folder."""
    shutil.rmtree(base, ignore_errors=True)
    cfg = os.path.join(base, "config")
    os.makedirs(os.path.join(cfg, "projects"))
    os.makedirs(os.path.join(base, "credentials"))
    with open(os.path.join(cfg, "mcp-registry.json"), "w") as fh:
        fh.write('{"servers": {}}')
    with open(os.path.join(base, "credentials", "secrets.json"), "w") as fh:  # where base's code reads it (the one-folder layout)
        json.dump({"LINEAR_API_KEY": SECRET}, fh)
    os.makedirs(os.path.join(lib.MACHINE, "credentials"), exist_ok=True)  # where the head reads it: the toy HOME's ~/.plasma
    with open(os.path.join(lib.MACHINE, "credentials", "secrets.json"), "w") as fh:
        json.dump({"LINEAR_API_KEY": SECRET}, fh)
    shutil.copyfile(os.path.join(APEX, "permissions.json"), os.path.join(cfg, "framework-permissions.json"))
    for name, prof in projects.items():
        with open(os.path.join(cfg, "projects", name + ".claude.json"), "w") as fh:
            json.dump(prof, fh)
    return cfg


FAKE = '''import json, os, sys
reg = os.path.join(%r, ".claude", "plugins", "known_marketplaces.json")
if sys.argv[1:4] == ["plugin", "marketplace", "add"]:
    os.makedirs(os.path.dirname(reg), exist_ok=True)
    doc = json.load(open(reg)) if os.path.exists(reg) else {}
    doc[os.path.basename(sys.argv[4])] = {"source": {"source": "directory", "path": sys.argv[4]}, "installLocation": sys.argv[4]}
    json.dump(doc, open(reg, "w"))
    own = os.environ.get("TOY_CLAUDE_JSON")  # the real one writes its own file on every start
    if own:
        doc = json.load(open(own))
        doc["numStartups"] = doc.get("numStartups", 0) + 1
        json.dump(doc, open(own, "w"))
'''


def install_fake(home):
    fakebin.script(BIN, "claude", FAKE % home)


def run_head(cfg, names, plasma_path, apply=True):
    """(exit code, output) of this checkout's generator over the toy config, in this process."""
    sync.CFG, lib.PROJECTS, lib.SETTINGS = cfg, os.path.join(cfg, "projects"), plasma_path
    lib.settings.cache_clear()
    install_fake(HOME)
    real = lib.context
    lib.context = lambda argv: lib.Ctx(bool(argv), set(names), True)
    out, err = io.StringIO(), io.StringIO()
    try:
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = sync.agent_config(["--apply"] if apply else [])
    finally:
        lib.context = real
    return code, out.getvalue() + err.getvalue()


DRIVER = '''import sys
base, cfg, plasma_path, names = sys.argv[1], sys.argv[2], sys.argv[3], sys.argv[4].split(",")
sys.path.insert(0, base)
from plasma import lib, sync
lib.may_write = lambda: (True, "")
lib.LINUX_ONLY_INTEGRATIONS = ()
sync.CFG, lib.PROJECTS, lib.SETTINGS = cfg, cfg + "/projects", plasma_path
lib.context = lambda argv: lib.Ctx(True, set(names), True)
sys.exit(sync.agent_config(["--apply"]))
'''


def base_tree():
    """The tree of BASE in <TOY>/base, or None where this clone's history lacks it."""
    dst = os.path.join(TOY, "base")
    r = subprocess.run(["git", "archive", "--format=tar", BASE, "plasma", "scripts", "hooks", "bin", "examples"], cwd=sandbox.PLASMA,
                       capture_output=True)
    if r.returncode:
        return None
    os.makedirs(dst)
    with tarfile.open(fileobj=io.BytesIO(r.stdout)) as tf:
        tf.extractall(dst)
    sandbox.git(dst, "init", "-q", "-b", "base")  # plasma's write deny asks git for the checkout's tracked entries
    sandbox.git(dst, "add", "-A")
    sandbox.git(dst, "commit", "-q", "-m", "base")
    return dst


def run_base(tree, cfg, names, plasma_path, home):
    driver = os.path.join(TOY, "driver.py")
    with open(driver, "w") as fh:
        fh.write(DRIVER)
    os.makedirs(os.path.join(TOY, "tmp-base"), exist_ok=True)
    env = sandbox.bare_env(home, os.path.join(TOY, "tmp-base"), bin_dir=BIN, **sandbox.GIT_ENV)
    install_fake(home)
    r = subprocess.run([sys.executable, driver, tree, cfg, plasma_path, ",".join(names)], env=env, capture_output=True, text=True, timeout=300)
    return r.returncode, r.stdout + r.stderr


def moved(data):
    """Base's bytes with the folder base read the plugin from (<checkout>/plugins) written as the head's (<machine>/plugins, 14.2): the one
    difference between the two that is intended, in each spelling a file holds it (native, forward slashes, JSON-escaped)."""
    for spell in (lambda p: p, lambda p: p.replace("\\", "/"), lambda p: json.dumps(p)[1:-1]):
        for was, now in ((APEX, os.path.join(lib.MACHINE, "plugins", "apex")), (os.path.dirname(APEX), os.path.join(lib.MACHINE, "plugins"))):
            data = data.replace(spell(was).encode(), spell(now).encode()) if data else data
    return data


def without_linear(data):
    """Base's apex.json without the tracker's settings, `project.linear_project` and the `linear` table, which plasma no longer writes."""
    doc = json.loads(data)
    del doc["project"]["linear_project"], doc["linear"]
    return (lib.dumps(doc) + "\n").encode()


def first_diff(a, b):
    """The text around the first byte where `a` (base) and `b` (head) differ."""
    a, b = a or b"", b or b""
    i = next((k for k in range(min(len(a), len(b))) if a[k] != b[k]), min(len(a), len(b)))
    return "first difference at byte %d: base %r | head %r" % (i, a[max(0, i - 60):i + 120], b[max(0, i - 60):i + 120])


def snapshot(project, home):
    """{what: bytes or None}: every file the apex step may write for the project and the machine."""
    files = {"apex.json": os.path.join(project, ".claude", "apex.json"),
             "settings.local.json": os.path.join(project, ".claude", "settings.local.json"),
             "info/exclude": os.path.join(project, ".git", "info", "exclude"),
             ".gitignore": os.path.join(project, ".gitignore"),
             "agy plugins.json": os.path.join(home, ".gemini", "config", "plugins.json")}
    agents = os.path.join(home, ".gemini", "config", "agents")
    for fn in sorted(os.listdir(agents)) if os.path.isdir(agents) else []:
        files["agy agent " + fn] = os.path.join(agents, fn)
    out = {}
    for k, f in files.items():
        try:
            with open(f, "rb") as fh:
                out[k] = fh.read()
        except OSError:
            out[k] = None
    if out["info/exclude"]:  # the line that ignores plasma's own settings file (#485) is newer than BASE: not the plugin's either
        out["info/exclude"] = b"".join(l for l in out["info/exclude"].splitlines(True) if l.strip() != b"/.claude/settings.local.json*")
    if out["settings.local.json"]:  # plasma's own write deny names the checkout that ran the sync (BASE's folder or this one): not the plugin's
        doc = json.loads(out["settings.local.json"])
        (doc.get("permissions") or {}).pop("deny", None)
        out["settings.local.json"] = json.dumps(doc, indent=2).encode()
    return out


# ---------------------------------------------------------------------------------------------------------- 1. identical to base
tree = base_tree()
if tree is None:
    print("NOT RUN, NOT ARMED: %s is not in this clone's history (a shallow clone?), so the files of `framework: true` could not be generated" % BASE[:8])
else:
    HOME_BASE = os.path.join(TOY, "home-base")
    os.makedirs(HOME_BASE)
    for label, extra in (("project in git info/exclude", {"writes_tracked_files": False}), ("project with a tracked .gitignore", {})):
        project = os.path.join(TOY, "toyproj")
        fjson = plasma_json()
        # base: `framework: true` and the plugin source of the old plasma.json
        base_doc = json.load(open(fjson))
        base_doc["framework"] = dict(FW, plugin_source={"source": "directory", "path": APEX})
        base_json = fjson + ".base"
        json.dump(base_doc, open(base_json, "w"))
        shutil.rmtree(HOME_BASE)
        os.makedirs(HOME_BASE)
        make_project(project)
        cfg = make_world(os.path.join(TOY, "world-base"), base_json, {"toyapp": dict(RICH, project_path=project, framework=True, **extra)})
        code, out = run_base(tree, cfg, ["toyapp"], base_json, HOME_BASE)
        check("control (%s): base ran and wrote .claude/apex.json" % label, code == 0 and os.path.exists(os.path.join(project, ".claude", "apex.json")),
              (code, out[-500:]))
        want = snapshot(project, HOME_BASE)
        want["apex.json"] = want["apex.json"] and without_linear(want["apex.json"])
        make_project(project)
        shutil.rmtree(os.path.join(HOME, ".gemini"), ignore_errors=True)
        cfg = make_world(os.path.join(TOY, "world-head"), fjson, {"toyapp": dict(RICH, project_path=project, plugins=["apex"], **extra)})
        code, out = run_head(cfg, ["toyapp"], fjson)
        check("identical (%s): the head's sync exits 0" % label, code == 0, out[-600:])
        got = snapshot(project, HOME)
        check("control (%s): base wrote the ignore block, the permissions and the agy registration" % label,
              want["apex.json"] and want["settings.local.json"] and any(b"PLASMA-APEX" in (want[k] or b"") for k in ("info/exclude", ".gitignore"))
              and want["agy plugins.json"] and any(k.startswith("agy agent") for k in want), sorted(k for k, v in want.items() if v))
        for key in sorted(set(want) | set(got)):
            check("identical (%s): %s" % (label, key), moved(want[key]) == got[key] if key in got and key in want else False,
                  first_diff(moved(want.get(key)), got.get(key)))
        check("identical (%s): the secret is in no output" % label, SECRET not in out, out[-300:])

# ---------------------------------------------------------------------------------------------------------- 2. refused
project = make_project(os.path.join(TOY, "toyproj-refused"))
fjson = plasma_json()
cfg = make_world(os.path.join(TOY, "world-refused"), fjson, {"toyapp": dict(RICH, project_path=project, framework=True)})
code, out = run_head(cfg, ["toyapp"], fjson)
check("refused: framework true in a project file exits 1 naming plugins: [\"apex\"]", code == 1 and 'plugins: ["apex"]' in out, (code, out[-500:]))
check("refused: nothing is written for the project", not os.path.exists(os.path.join(project, ".claude", "apex.json")), out[-300:])
# the shared file of a team project (a project's `shared` field) is refused the same way
project = make_project(os.path.join(TOY, "toyproj-shared"))
with open(os.path.join(project, "team.json"), "w") as fh:
    json.dump({"framework": True, "checks": ["make test"]}, fh)
cfg = make_world(os.path.join(TOY, "world-shared"), fjson, {"toyapp": {"project": "toyapp", "project_path": project, "shared": "team.json",
                                                                       "plugins_keep": []}})
code, out = run_head(cfg, ["toyapp"], fjson)
check("refused: framework true in a shared file exits 1 naming plugins: [\"apex\"]", code == 1 and 'plugins: ["apex"]' in out, (code, out[-500:]))
# control: `framework: false` is not a refusal (nothing asked for the framework)
project = make_project(os.path.join(TOY, "toyproj-false"))
cfg = make_world(os.path.join(TOY, "world-false"), fjson, {"toyapp": dict(RICH, project_path=project, framework=False)})
code, out = run_head(cfg, ["toyapp"], fjson)
check("control: framework false still syncs", code == 0 and not os.path.exists(os.path.join(project, ".claude", "apex.json")), (code, out[-400:]))

# ---------------------------------------------------------------------------------------------------------- 3. delisted
project = make_project(os.path.join(TOY, "toyproj-delist"))
fjson = plasma_json(agy=False)
listed = dict(RICH, project_path=project, plugins=["apex"], writes_tracked_files=False)
cfg = make_world(os.path.join(TOY, "world-delist"), fjson, {"toyapp": listed})
code, out = run_head(cfg, ["toyapp"], fjson)
apex_json = os.path.join(project, ".claude", "apex.json")
excl = os.path.join(project, ".git", "info", "exclude")
check("delisted: setup wrote the file and the block", code == 0 and os.path.exists(apex_json) and "PLASMA-APEX" in open(excl).read(), (code, out[-400:]))
# The project file still sets `linear_project` and `linear_key` and plasma.json still holds a `linear` table: accepted, and neither is written.
# Red while plasma wrote them: "no Linear setting: want neither -- ('toy-linear', {'labels': {'needs-owner': 'toy-needs-help'}})".
doc = json.load(open(apex_json))
check("no Linear setting: want neither", "linear_project" not in doc["project"] and "linear" not in doc,
      (doc["project"].get("linear_project"), doc.get("linear")))
unlisted = {k: v for k, v in listed.items() if k != "plugins"}
make_world(os.path.join(TOY, "world-delist"), fjson, {"toyapp": unlisted})
code, out = run_head(cfg, ["toyapp"], fjson)
check("delisted: the file is taken out", code == 0 and not os.path.exists(apex_json), (code, out[-400:]))
check("delisted: the ignore block is taken out", "PLASMA-APEX" not in (open(excl).read() if os.path.exists(excl) else ""), open(excl).read())
settings = json.load(open(os.path.join(project, ".claude", "settings.local.json")))
check("delisted: the apex permission rules are taken out", "Bash(apex linear new:*)" not in (settings.get("permissions") or {}).get("allow", []), settings)
# an edited file stays, named once
make_world(os.path.join(TOY, "world-delist"), fjson, {"toyapp": listed})
run_head(cfg, ["toyapp"], fjson)
doc = json.load(open(apex_json))
doc["rounds"] = 99  # an edit of the value, which a claim sees (white space it does not)
json.dump(doc, open(apex_json, "w"), indent=2)
make_world(os.path.join(TOY, "world-delist"), fjson, {"toyapp": unlisted})
code, out = run_head(cfg, ["toyapp"], fjson)
check("delisted: a file edited by hand stays and is named", os.path.exists(apex_json) and "edited by hand" in out, out[-400:])

# ---------------------------------------------------------------------------------------------------------- 4. no plugins_keep
# Listing the plugin is enough: plasma writes its own row of enabledPlugins and leaves the person's. Claude Code merges the map by key across
# its settings files (measured on 2.1.357: a local file that names one plugin leaves the user's other one on).
# Red while the sync wrote nothing there: "FAIL no plugins_keep: exit 0, no `!`, and the plugin's settings file -- (1, ['   ! plugin apex ->
# nothing written: the project has no plugins_keep, ...'], False)" and "... its row is added and the person's stay -- None".
def settings_of(project):
    return json.load(open(os.path.join(project, ".claude", "settings.local.json")))


def bangs(out):
    return [l for l in out.splitlines() if l.lstrip().startswith("!")]


project = make_project(os.path.join(TOY, "toyproj-nokeep"))
MINE = {"mine@mk": True, "off@mk": False}
os.makedirs(os.path.join(project, ".claude"))
with open(os.path.join(project, ".claude", "settings.local.json"), "w") as fh:
    json.dump({"enabledPlugins": MINE}, fh)
no_keep = dict({k: v for k, v in RICH.items() if k != "plugins_keep"}, project_path=project)
world = os.path.join(TOY, "world-nokeep")
cfg = make_world(world, fjson, {"toyapp": dict(no_keep, plugins=["apex"])})
code, out = run_head(cfg, ["toyapp"], fjson)
apex_json = os.path.join(project, ".claude", "apex.json")
check("no plugins_keep: exit 0, no `!`, and the plugin's settings file", code == 0 and not bangs(out) and os.path.exists(apex_json),
      (code, bangs(out), os.path.exists(apex_json)))
check("no plugins_keep: its row is added and the person's stay", settings_of(project).get("enabledPlugins") == dict(MINE, **{"apex@apex": True}),
      settings_of(project).get("enabledPlugins"))
check("no plugins_keep: its marketplace is declared", "apex" in settings_of(project).get("extraKnownMarketplaces", {}), sorted(settings_of(project)))
lib.settings.cache_clear()
row = plugins.fields_row("toyapp")
check("no plugins_keep: the doctor does not call the plugin off", row.level == "PASS", row)
make_world(world, fjson, {"toyapp": no_keep})
for nth in ("the sync that takes it out", "the next one"):
    run_head(cfg, ["toyapp"], fjson)
    check("no plugins_keep, delisted, %s: its row goes and the person's stay" % nth, settings_of(project).get("enabledPlugins") == MINE,
          settings_of(project).get("enabledPlugins"))
# a project that stops trimming: the map plasma wrote whole goes, with every plugin it switched off, and only the listed plugin's row is left
make_world(world, fjson, {"toyapp": dict(no_keep, plugins=["apex"], plugins_keep=["keep@toy"])})
run_head(cfg, ["toyapp"], fjson)
check("control: with plugins_keep the map is plasma's, whole", "keep@toy" in settings_of(project)["enabledPlugins"] and "mine@mk" not in settings_of(project)["enabledPlugins"],
      settings_of(project)["enabledPlugins"])
make_world(world, fjson, {"toyapp": dict(no_keep, plugins=["apex"])})
run_head(cfg, ["toyapp"], fjson)
check("plugins_keep taken out: only the listed plugin's row is left", settings_of(project).get("enabledPlugins") == {"apex@apex": True},
      settings_of(project).get("enabledPlugins"))
# The map that plasma wrote whole under `plugins_keep: []` equals the listed plugin's row alone, so its claim must end with plugins_keep: carried on,
# it took out what the person turned on since. Red: "FAIL plugins_keep [] taken out: a row the person adds later stays -- {'apex@apex': True}".
project = make_project(os.path.join(TOY, "toyproj-keep-empty"))
make_world(world, fjson, {"toyapp": dict(no_keep, project_path=project, plugins=["apex"], plugins_keep=[])})
run_head(cfg, ["toyapp"], fjson)
check("control: the map written whole is the listed plugin's row alone", settings_of(project).get("enabledPlugins") == {"apex@apex": True},
      settings_of(project).get("enabledPlugins"))
make_world(world, fjson, {"toyapp": dict(no_keep, project_path=project, plugins=["apex"])})
run_head(cfg, ["toyapp"], fjson)
doc = settings_of(project)
doc["enabledPlugins"]["mine@mk"] = True
with open(os.path.join(project, ".claude", "settings.local.json"), "w") as fh:
    json.dump(doc, fh)
run_head(cfg, ["toyapp"], fjson)
check("plugins_keep [] taken out: a row the person adds later stays", settings_of(project).get("enabledPlugins") == {"apex@apex": True, "mine@mk": True},
      settings_of(project).get("enabledPlugins"))
# Whatever the project lists, the first sync leaves the person's map. Red: "FAIL no plugins_keep, first sync, a plugin that is not installed:
# the person's map stays -- (0, None)", and the same for the two others.
os.makedirs(os.path.join(lib.MACHINE, "plugins", "plain"))
with open(os.path.join(lib.MACHINE, "plugins", "plain", "plasma-plugin.json"), "w") as fh:
    json.dump({}, fh)
for i, (label, names) in enumerate((("a plugin that is not installed", ["ghost"]), ("a plugin that Claude Code does not load", ["plain"]), ("no plugin", []))):
    project = make_project(os.path.join(TOY, "toyproj-mine-%d" % i))
    os.makedirs(os.path.join(project, ".claude"))
    with open(os.path.join(project, ".claude", "settings.local.json"), "w") as fh:
        json.dump({"enabledPlugins": MINE}, fh)
    make_world(world, fjson, {"toyapp": dict(no_keep, project_path=project, plugins=names)})
    code, out = run_head(cfg, ["toyapp"], fjson)
    check("no plugins_keep, first sync, %s: the person's map stays" % label, code == 0 and settings_of(project).get("enabledPlugins") == MINE,
          (code, settings_of(project).get("enabledPlugins")))

# ---------------------------------------------------------------------------------------------------------- 4b. a listed plugin that cannot be read
# Red while the sync said nothing: "FAIL refused: exit 1 and one `!` line with the reason -- (0, [])", "FAIL refused: what the earlier sync wrote
# stays -- ['agy agent toy-reviewer.md', 'agy plugins.json', 'apex.json', 'info/exclude', 'settings.local.json']". Red while a missing one was a `!` line:
# "FAIL missing: exit 0, no `!`, and one NOT RUN, NOT ARMED line naming `plasma plugin add` -- (1, ['   ! plugin apex -> not installed here, ...'])".
installed_apex = os.path.join(lib.MACHINE, "plugins", "apex")
manifest = os.path.join(installed_apex, "plasma-plugin.json")
good = open(manifest, encoding="utf-8").read()
def plugin_bangs(out):
    return [l for l in bangs(out) if l.startswith("   ! plugin apex -> ")]


project = make_project(os.path.join(TOY, "toyproj-refused-file"))
agy_json = plasma_json()
cfg = make_world(os.path.join(TOY, "world-refused-file"), agy_json, {"toyapp": dict(RICH, project_path=project, plugins=["apex"], writes_tracked_files=False)})
code, out = run_head(cfg, ["toyapp"], agy_json)
before = snapshot(project, HOME)
check("refused, control: the first sync wrote the plugin's files", code == 0 and all(before[k] for k in ("apex.json", "settings.local.json", "agy plugins.json")),
      (code, sorted(k for k, v in before.items() if v)))
with open(manifest, "w", encoding="utf-8") as fh:
    json.dump(dict(json.loads(good), surprise=1), fh)
code, out = run_head(cfg, ["toyapp"], agy_json)
said = plugin_bangs(out)
check("refused: exit 1 and one `!` line with the reason", code == 1 and len(said) == 1 and "plugin apex" in said[0] and "unknown manifest key surprise" in said[0], (code, said))
after = snapshot(project, HOME)
check("refused: what the earlier sync wrote stays", after == before, sorted(k for k in set(before) | set(after) if before.get(k) != after.get(k)))
fresh = make_project(os.path.join(TOY, "toyproj-refused-first"))
make_world(os.path.join(TOY, "world-refused-file"), agy_json, {"toyapp": dict(RICH, project_path=fresh, plugins=["apex"])})
code, out = run_head(cfg, ["toyapp"], agy_json)
check("refused at a project's first sync: said once, and the project still gets its own settings", len(plugin_bangs(out)) == 1 and "deny" in settings_of(fresh).get("permissions", {}),
      (plugin_bangs(out), sorted(settings_of(fresh)) if os.path.exists(os.path.join(fresh, ".claude", "settings.local.json")) else None))
with open(manifest, "w", encoding="utf-8") as fh:
    fh.write(good)

os.rename(installed_apex, installed_apex + ".away")
try:
    code, out = run_head(cfg, ["toyapp"], agy_json)
    said = [l for l in out.splitlines() if "plugin apex -> " in l]
    check("missing: exit 0, no `!`, and one NOT RUN, NOT ARMED line naming `plasma plugin add`", code == 0 and not bangs(out) and len(said) == 1
          and said[0].startswith("   plugin apex -> NOT RUN, NOT ARMED: not installed here") and "plasma plugin add" in said[0], (code, bangs(out) or said))
    # The doctor of the project says it too. Red before: "FAIL missing: plasma doctor NAME has a FAIL naming `plasma plugin add` -- no row plugins" and
    # "FAIL missing: framework fields says the plugin is not installed -- ... toyapp has framework off, so no field was looked at".
    checks = {n: fn for n, fn, _ in cli.project_checks("toyapp", lib.projects()["toyapp"], None)}
    row = checks["plugins"]() if "plugins" in checks else None
    check("missing: plasma doctor NAME has a FAIL naming `plasma plugin add`", row and row.level == "FAIL" and "plasma plugin add" in row.detail, row or "no row plugins")
    for name in ("framework ignore", "framework fields", "framework tags"):
        row = checks[name]()
        check("missing: %s says the plugin is not installed" % name, row.level == "SKIP" and "toyapp lists apex, which is not installed here" in row.detail, row)
finally:
    os.rename(installed_apex + ".away", installed_apex)

# ---------------------------------------------------------------------------------------------------------- 5. the manifest drives it
# Control: the same plugin with `settings` and `ignore` off writes neither (a toy checkout holding a copy of the manifest only).
toy_root = os.path.join(TOY, "toyroot")
toy_machine = os.path.join(TOY, "toymachine")  # the plugin is a folder of the machine's plugins/
os.makedirs(toy_root)
with open(os.path.join(toy_root, "README.md"), "w") as fh:
    fh.write("toy\n")
shutil.copytree(os.path.join(APEX, ".claude-plugin"), os.path.join(toy_machine, "plugins", "apex", ".claude-plugin"))
shutil.copyfile(os.path.join(APEX, "permissions.json"), os.path.join(toy_machine, "plugins", "apex", "permissions.json"))
man = json.load(open(os.path.join(APEX, "plasma-plugin.json")))
man.update(settings=False, ignore=False)
with open(os.path.join(toy_machine, "plugins", "apex", "plasma-plugin.json"), "w") as fh:
    json.dump(man, fh)
real_root, real_machine = lib.ROOT, lib.MACHINE
sandbox.git(toy_root, "init", "-q", "-b", "toy")
sandbox.git(toy_root, "add", "-A")
sandbox.git(toy_root, "commit", "-q", "-m", "toy")
lib.ROOT, lib.MACHINE = toy_root, toy_machine
try:
    project = make_project(os.path.join(TOY, "toyproj-manifest"))
    cfg = make_world(os.path.join(TOY, "world-manifest"), fjson, {"toyapp": dict(RICH, project_path=project, plugins=["apex"])})
    code, out = run_head(cfg, ["toyapp"], fjson)
finally:
    lib.ROOT, lib.MACHINE = real_root, real_machine
check("manifest: settings false and ignore false write no file and no block",
      code == 0 and not os.path.exists(os.path.join(project, ".claude", "apex.json"))
      and "PLASMA-APEX" not in (open(os.path.join(project, ".gitignore")).read() if os.path.exists(os.path.join(project, ".gitignore")) else ""), (code, out[-400:]))

# ---------------------------------------------------------------------------------------------------------- 6. wave_ci
# wave_ci turns on apex's CI after every wave (CI minutes cost money on a private repository): a bool, written to project.wave_ci only when
# the project sets it (rule 2: a project without it leaves the file as it was; apex reads a missing key as false).
# Red before the line in plasma/plugins.py: FAIL wave_ci: the project file reaches apex.json project.wave_ci -- no key
for value in (True, False):
    check("wave_ci: %r is a valid project field" % value, lib.project_error({"project": "x", "project_path": "/x", "wave_ci": value}) is None,
          lib.project_error({"project": "x", "project_path": "/x", "wave_ci": value}))
why = lib.project_error({"project": "x", "project_path": "/x", "wave_ci": "yes"})
check("wave_ci: \"yes\" is refused, naming wave_ci", bool(why) and "wave_ci" in why, why)
fjson = plasma_json(agy=False)
for label, extra in (("set", {"wave_ci": True}), ("unset", {})):
    project = make_project(os.path.join(TOY, "toyproj-waveci-" + label))
    cfg = make_world(os.path.join(TOY, "world-waveci-" + label), fjson, {"toyapp": dict(RICH, project_path=project, plugins=["apex"], **extra)})
    code, out = run_head(cfg, ["toyapp"], fjson)
    proj = (json.load(open(os.path.join(project, ".claude", "apex.json"))) if os.path.exists(os.path.join(project, ".claude", "apex.json")) else {}).get("project", {})
    if extra:
        check("wave_ci: the project file reaches apex.json project.wave_ci -- %s" % proj.get("wave_ci", "no key"), code == 0 and proj.get("wave_ci") is True,
              (code, out[-400:]))
    else:
        check("wave_ci: without it, project.wave_ci is not written -- %s" % proj.get("wave_ci", "no key"), code == 0 and bool(proj) and "wave_ci" not in proj,
              (code, out[-400:]))

# ---------------------------------------------------------------------------------------------------------- 7. one run is enough
# Registering the plugin starts `claude`, which writes ~/.claude.json while the sync holds a copy: the run reads the file again, and what it
# did for the projects before stays done. Red before: "one run: ~/.claude.json holds plasma's changes and claude's own -- (0, 1, [], ['mine'],
# False)", with "changed by another process while generating; not written, next run retries". A write of another session is still not
# written over (the second round, where one saves the file after the plugin's registration).
claude_json = os.path.join(HOME, ".claude.json")
reg = os.path.join(HOME, ".claude", "plugins", "known_marketplaces.json")
os.environ["TOY_CLAUDE_JSON"] = claude_json
real_settings = sync.skills.write_settings_local
for other_session in (False, True):
    if os.path.exists(reg):
        os.remove(reg)
    dirs = {n: make_project(os.path.join(TOY, "toyproj-once-" + n)) for n in ("aaa", "toyapp", "zzz")}
    with open(claude_json, "w") as fh:
        json.dump({"mcpServers": {"mine": {"command": "x"}}, "projects": {sync.mcp.project_key(dirs["aaa"]) + "/": {}}}, fh)
    cfg = make_world(os.path.join(TOY, "world-once"), fjson, {n: {"project": n, "project_path": d, "servers": ["srv"]} for n, d in dirs.items()})
    with open(os.path.join(cfg, "projects", "toyapp.claude.json"), "w") as fh:
        json.dump(dict(RICH, project_path=dirs["toyapp"], plugins=["apex"], servers=["srv"]), fh)
    with open(os.path.join(cfg, "mcp-registry.json"), "w") as fh:
        json.dump({"servers": {"srv": {"command": sys.executable}}}, fh)

    def saved_by_another(ctx, prof, *rest):
        if other_session and prof["project"] == "zzz":
            doc = json.load(open(claude_json))
            with open(claude_json, "w") as fh:
                json.dump(dict(doc, theirs=1), fh)
        return real_settings(ctx, prof, *rest)

    sync.skills.write_settings_local = saved_by_another
    try:
        code, out = run_head(cfg, sorted(dirs), fjson)
    finally:
        sync.skills.write_settings_local = real_settings
    doc = json.load(open(claude_json))
    served = sorted(n for n, d in dirs.items() if "srv" in (doc["projects"].get(sync.mcp.project_key(d)) or {}).get("mcpServers", {}))
    got = (code, doc.get("numStartups"), served, sorted(doc.get("mcpServers") or {}), "~/.claude.json -> wrote" in out)
    # A repair of the file is said once the file holds it, and only then. Red before, when it was said as the copy in memory changed:
    # "another session saves True: times the move and the fold are said [1, 1]".
    said = [out.count(line) for line in ("moved the user-scope MCP servers", "folded the duplicate project key")]
    check("another session saves %s: times the move and the fold are said %s" % (other_session, said), said == ([0, 0] if other_session else [1, 1]), "")
    if other_session:
        check("another session's save is left alone", got == (0, 1, [], ["mine"], False) and doc.get("theirs") == 1
              and "changed by another process" in out, (got, doc.get("theirs"), out[-600:]))
    else:
        check("one run: ~/.claude.json holds plasma's changes and claude's own", got == (0, 1, ["aaa", "toyapp", "zzz"], [], True), (got, out[-600:]))
        check("one run: each project is printed once", all(out.count("claude key: " + sync.mcp.project_key(d)) == 1 for d in dirs.values()), out[-900:])
del os.environ["TOY_CLAUDE_JSON"]

sandbox.cleanup(bool(failures))
for f in failures:
    print("FAIL", f)
print("%d checks, %d failed" % (n_checks[0], len(failures)))
sys.exit(1 if failures else 0)
