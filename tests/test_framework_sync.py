#!/usr/bin/env python3
"""fwx as a plugin (forge/plugins.py, a plugin's forge-plugin.json: here the toy fwx of tests/fixtures/toy-fwx): a project that lists `plugins: ["fwx"]` gets what `framework: true`
gave it before 14.1/T6, byte for byte, and `framework: true` is refused with the line that replaces it.

  * identical: the same toy project, once through the code of BASE (the phase branch's tip when T6 started, taken out of git with
    `git archive` into a folder of its own and run in a child process with `framework: true`) and once through this checkout with
    `plugins: ["fwx"]`, gives the same bytes in `.claude/fwx.json`, `.claude/settings.local.json` (the fwx permission rules, the
    main checkout, the marketplace, LINEAR_API_KEY, worktree.baseRef), the ignore block (.git/info/exclude and .gitignore) and the agy
    registration and agents under the toy HOME, less the tracker's settings that forge no longer writes (without_linear). The expected files are generated, never written by hand. Without BASE in this
    clone's history (a shallow clone) the case is NOT RUN, NOT ARMED.
  * refused: `framework: true` in a project file, or in a shared file, makes sync exit 1 and name `plugins: ["fwx"]`; nothing is written.
  * delisted: a project that stops listing fwx has the file and the ignore block taken out, an edited file stays and is named.
  * no plugins_keep: one `!` line, and no settings file for the plugin (enabledPlugins is written whole, and only with plugins_keep).
  * the manifest drives it: the same plugin with `settings: false` and `ignore: false` writes neither.

Everything runs against a toy HOME, a toy forge.json and toy projects; `claude` is a fake on PATH.

Seen failing on the head with fwx's manifest and permissions file but T5's fixed context (the code before T6): 8 checks red, first
messages:
  identical: "identical (project in git info/exclude): .claude/fwx.json -- differs from what base wrote: base has \\"framework\\": true, ..."
  identical: "identical ...: .claude/settings.local.json -- differs: base has additionalDirectories [<project>] and worktree.baseRef head"
  refused: "refused: framework true in a project file exits 1 naming plugins: [\\"fwx\\"] -- exit 0"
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
for var in ("CLAUDE_PROJECT_DIR", "FORGE_WRITE_LOG", "XDG_CONFIG_HOME", "CLAUDE_CONFIG_DIR", "CODEX_HOME"):
    os.environ.pop(var, None)
os.environ.update(sandbox.GIT_ENV)
sys.argv = sys.argv[:1]
sys.path.insert(0, sandbox.FORGE)
from forge import lib  # noqa: E402

lib.LINUX_ONLY_INTEGRATIONS = ()
lib.SETTINGS = os.path.join(TOY, "forge-base.json")
with open(lib.SETTINGS, "w", encoding="utf-8") as fh:
    json.dump({"integrations": {k: False for k in lib.INTEGRATIONS}}, fh)
from forge import owned, sync  # noqa: E402

assert lib.HOME == HOME, "forge/lib.py saw the real HOME"
sandbox.assert_toy_homes(lib, HOME)
lib.may_write = lambda: (True, "")

failures, n_checks = [], [0]


def check(label, ok, detail=""):
    n_checks[0] += 1
    if not ok:
        failures.append("%s -- %s" % (label, str(detail)[:700]))


FWX = os.path.join(sandbox.FORGE, "tests", "fixtures", "toy-fwx")  # a toy fwx: the manifest, the permissions, the agents of the real plugin, which lives in its own repository
shutil.copytree(FWX, os.path.join(lib.MACHINE, "plugins", "fwx"), ignore=shutil.ignore_patterns("tests", "__pycache__", ".git"))  # installed: the head reads plugins from ~/.forge
SECRET = "fake-linear-key-5d1e-NOT-REAL"
with open(os.path.join(FWX, "permissions.json"), encoding="utf-8") as fh:
    ROLES = sorted({r for row in json.load(fh)["allow"] for r in row["roles"]})
FW = {"models": {role: {"small": "sonnet", "normal": "opus", "big": "opus"} for role in ROLES + ["planner"]},
      "limits": {"on": False, "per_project": {}, "ram_min_free_gb": 0},
      "rounds": 4, "critique_rounds_unattended": 2,
      "paths": {"notify": "echo toy", "verdict": None},
      "linear": {"labels": {"needs-owner": "toy-needs-help"}}}
# Every optional field a project file can carry that reaches .claude/fwx.json, so the comparison covers the whole document.
RICH = {"project": "toyapp", "servers": [], "plugins_keep": ["keep@toy"], "skills_keep": ["*"], "factory": "trial", "factory_ui_bugs": True,
        "checks": ["make test", "make lint"], "checks_quick": ["make lint"], "protected_paths": ["db/**"],
        "production": {"branches": ["release"], "commands": ["deploy "]}, "verdict_command": "python3 verdict.py", "ui": True,
        "default_branch_protected": True, "linear_project": "toy-linear", "linear_key": "LINEAR_API_KEY", "team": True, "docs_branch": True,
        "worktree_setup": ["make deps"], "check_timeout_s": 900,
        "app_run": {"up": "make up", "run": "make run", "down": "make down", "url": "http://127.0.0.1:3000"},
        "ui_image": {"dockerfile": "app.Dockerfile", "expect": "ok"}}

_n = [0]


def forge_json(agy=True):
    """A toy forge.json: consent and agy as asked, the `framework` table FW (the plugin's table: no plugin_source, the plugin is
    the folder plugins/fwx)."""
    _n[0] += 1
    doc = {"integrations": {k: (k == "agy" and agy) for k in lib.INTEGRATIONS}, "framework": FW}
    path = os.path.join(TOY, "forge-%d.json" % _n[0])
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


def make_world(base, forge_path, projects):
    """<base>/config with the registry, relocations, the toy projects and the secret; returns the config folder."""
    shutil.rmtree(base, ignore_errors=True)
    cfg = os.path.join(base, "config")
    os.makedirs(os.path.join(cfg, "projects"))
    os.makedirs(os.path.join(base, "credentials"))
    with open(os.path.join(cfg, "mcp-registry.json"), "w") as fh:
        fh.write('{"servers": {}}')
    with open(os.path.join(cfg, "project-relocations.json"), "w") as fh:
        fh.write('{"relocations": []}')
    with open(os.path.join(base, "credentials", "secrets.json"), "w") as fh:  # where base's code reads it (the one-folder layout)
        json.dump({"LINEAR_API_KEY": SECRET}, fh)
    os.makedirs(os.path.join(lib.MACHINE, "credentials"), exist_ok=True)  # where the head reads it: the toy HOME's ~/.forge
    with open(os.path.join(lib.MACHINE, "credentials", "secrets.json"), "w") as fh:
        json.dump({"LINEAR_API_KEY": SECRET}, fh)
    shutil.copyfile(os.path.join(FWX, "permissions.json"), os.path.join(cfg, "framework-permissions.json"))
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
'''


def install_fake(home):
    fakebin.script(BIN, "claude", FAKE % home)


def run_head(cfg, names, forge_path, apply=True):
    """(exit code, output) of this checkout's generator over the toy config, in this process."""
    sync.CFG, lib.PROJECTS, lib.SETTINGS = cfg, os.path.join(cfg, "projects"), forge_path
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
base, cfg, forge_path, names = sys.argv[1], sys.argv[2], sys.argv[3], sys.argv[4].split(",")
sys.path.insert(0, base)
from forge import lib, sync
lib.may_write = lambda: (True, "")
lib.LINUX_ONLY_INTEGRATIONS = ()
sync.CFG, lib.PROJECTS, lib.SETTINGS = cfg, cfg + "/projects", forge_path
lib.context = lambda argv: lib.Ctx(True, set(names), True)
sys.exit(sync.agent_config(["--apply"]))
'''


def base_tree():
    """The tree of BASE in <TOY>/base, or None where this clone's history lacks it."""
    dst = os.path.join(TOY, "base")
    r = subprocess.run(["git", "archive", "--format=tar", BASE, "forge", "scripts", "hooks", "bin", "examples"], cwd=sandbox.FORGE,
                       capture_output=True)
    if r.returncode:
        return None
    os.makedirs(dst)
    with tarfile.open(fileobj=io.BytesIO(r.stdout)) as tf:
        tf.extractall(dst)
    sandbox.git(dst, "init", "-q", "-b", "base")  # forge's write deny asks git for the checkout's tracked entries
    sandbox.git(dst, "add", "-A")
    sandbox.git(dst, "commit", "-q", "-m", "base")
    return dst


def run_base(tree, cfg, names, forge_path, home):
    driver = os.path.join(TOY, "driver.py")
    with open(driver, "w") as fh:
        fh.write(DRIVER)
    os.makedirs(os.path.join(TOY, "tmp-base"), exist_ok=True)
    env = sandbox.bare_env(home, os.path.join(TOY, "tmp-base"), bin_dir=BIN, **sandbox.GIT_ENV)
    install_fake(home)
    r = subprocess.run([sys.executable, driver, tree, cfg, forge_path, ",".join(names)], env=env, capture_output=True, text=True, timeout=300)
    return r.returncode, r.stdout + r.stderr


def moved(data):
    """Base's bytes with the folder base read the plugin from (<checkout>/plugins) written as the head's (<machine>/plugins, 14.2): the one
    difference between the two that is intended, in each spelling a file holds it (native, forward slashes, JSON-escaped)."""
    for spell in (lambda p: p, lambda p: p.replace("\\", "/"), lambda p: json.dumps(p)[1:-1]):
        for was, now in ((FWX, os.path.join(lib.MACHINE, "plugins", "fwx")), (os.path.dirname(FWX), os.path.join(lib.MACHINE, "plugins"))):
            data = data.replace(spell(was).encode(), spell(now).encode()) if data else data
    return data


def without_linear(data):
    """Base's fwx.json without the tracker's settings, `project.linear_project` and the `linear` table, which forge no longer writes."""
    doc = json.loads(data)
    del doc["project"]["linear_project"], doc["linear"]
    return (lib.dumps(doc) + "\n").encode()


def first_diff(a, b):
    """The text around the first byte where `a` (base) and `b` (head) differ."""
    a, b = a or b"", b or b""
    i = next((k for k in range(min(len(a), len(b))) if a[k] != b[k]), min(len(a), len(b)))
    return "first difference at byte %d: base %r | head %r" % (i, a[max(0, i - 60):i + 120], b[max(0, i - 60):i + 120])


def snapshot(project, home):
    """{what: bytes or None}: every file the fwx step may write for the project and the machine."""
    files = {"fwx.json": os.path.join(project, ".claude", "fwx.json"),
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
    if out["info/exclude"]:  # the line that ignores forge's own settings file (#485) is newer than BASE: not the plugin's either
        out["info/exclude"] = b"".join(l for l in out["info/exclude"].splitlines(True) if l.strip() != b"/.claude/settings.local.json*")
    if out["settings.local.json"]:  # forge's own write deny names the checkout that ran the sync (BASE's folder or this one): not the plugin's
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
        fjson = forge_json()
        # base: `framework: true` and the plugin source of the old forge.json
        base_doc = json.load(open(fjson))
        base_doc["framework"] = dict(FW, plugin_source={"source": "directory", "path": FWX})
        base_json = fjson + ".base"
        json.dump(base_doc, open(base_json, "w"))
        shutil.rmtree(HOME_BASE)
        os.makedirs(HOME_BASE)
        make_project(project)
        cfg = make_world(os.path.join(TOY, "world-base"), base_json, {"toyapp": dict(RICH, project_path=project, framework=True, **extra)})
        code, out = run_base(tree, cfg, ["toyapp"], base_json, HOME_BASE)
        check("control (%s): base ran and wrote .claude/fwx.json" % label, code == 0 and os.path.exists(os.path.join(project, ".claude", "fwx.json")),
              (code, out[-500:]))
        want = snapshot(project, HOME_BASE)
        want["fwx.json"] = want["fwx.json"] and without_linear(want["fwx.json"])
        make_project(project)
        shutil.rmtree(os.path.join(HOME, ".gemini"), ignore_errors=True)
        cfg = make_world(os.path.join(TOY, "world-head"), fjson, {"toyapp": dict(RICH, project_path=project, plugins=["fwx"], **extra)})
        code, out = run_head(cfg, ["toyapp"], fjson)
        check("identical (%s): the head's sync exits 0" % label, code == 0, out[-600:])
        got = snapshot(project, HOME)
        check("control (%s): base wrote the ignore block, the permissions and the agy registration" % label,
              want["fwx.json"] and want["settings.local.json"] and any(b"FORGE-FWX" in (want[k] or b"") for k in ("info/exclude", ".gitignore"))
              and want["agy plugins.json"] and any(k.startswith("agy agent") for k in want), sorted(k for k, v in want.items() if v))
        for key in sorted(set(want) | set(got)):
            check("identical (%s): %s" % (label, key), moved(want[key]) == got[key] if key in got and key in want else False,
                  first_diff(moved(want.get(key)), got.get(key)))
        check("identical (%s): the secret is in no output" % label, SECRET not in out, out[-300:])

# ---------------------------------------------------------------------------------------------------------- 2. refused
project = make_project(os.path.join(TOY, "toyproj-refused"))
fjson = forge_json()
cfg = make_world(os.path.join(TOY, "world-refused"), fjson, {"toyapp": dict(RICH, project_path=project, framework=True)})
code, out = run_head(cfg, ["toyapp"], fjson)
check("refused: framework true in a project file exits 1 naming plugins: [\"fwx\"]", code == 1 and 'plugins: ["fwx"]' in out, (code, out[-500:]))
check("refused: nothing is written for the project", not os.path.exists(os.path.join(project, ".claude", "fwx.json")), out[-300:])
# the shared file of a team project (a project's `shared` field) is refused the same way
project = make_project(os.path.join(TOY, "toyproj-shared"))
with open(os.path.join(project, "team.json"), "w") as fh:
    json.dump({"framework": True, "checks": ["make test"]}, fh)
cfg = make_world(os.path.join(TOY, "world-shared"), fjson, {"toyapp": {"project": "toyapp", "project_path": project, "shared": "team.json",
                                                                       "plugins_keep": []}})
code, out = run_head(cfg, ["toyapp"], fjson)
check("refused: framework true in a shared file exits 1 naming plugins: [\"fwx\"]", code == 1 and 'plugins: ["fwx"]' in out, (code, out[-500:]))
# control: `framework: false` is not a refusal (nothing asked for the framework)
project = make_project(os.path.join(TOY, "toyproj-false"))
cfg = make_world(os.path.join(TOY, "world-false"), fjson, {"toyapp": dict(RICH, project_path=project, framework=False)})
code, out = run_head(cfg, ["toyapp"], fjson)
check("control: framework false still syncs", code == 0 and not os.path.exists(os.path.join(project, ".claude", "fwx.json")), (code, out[-400:]))

# ---------------------------------------------------------------------------------------------------------- 3. delisted
project = make_project(os.path.join(TOY, "toyproj-delist"))
fjson = forge_json(agy=False)
listed = dict(RICH, project_path=project, plugins=["fwx"], writes_tracked_files=False)
cfg = make_world(os.path.join(TOY, "world-delist"), fjson, {"toyapp": listed})
code, out = run_head(cfg, ["toyapp"], fjson)
fwx_json = os.path.join(project, ".claude", "fwx.json")
excl = os.path.join(project, ".git", "info", "exclude")
check("delisted: setup wrote the file and the block", code == 0 and os.path.exists(fwx_json) and "FORGE-FWX" in open(excl).read(), (code, out[-400:]))
# The project file still sets `linear_project` and `linear_key` and forge.json still holds a `linear` table: accepted, and neither is written.
# Red while forge wrote them: "no Linear setting: want neither -- ('toy-linear', {'labels': {'needs-owner': 'toy-needs-help'}})".
doc = json.load(open(fwx_json))
check("no Linear setting: want neither", "linear_project" not in doc["project"] and "linear" not in doc,
      (doc["project"].get("linear_project"), doc.get("linear")))
unlisted = {k: v for k, v in listed.items() if k != "plugins"}
make_world(os.path.join(TOY, "world-delist"), fjson, {"toyapp": unlisted})
code, out = run_head(cfg, ["toyapp"], fjson)
check("delisted: the file is taken out", code == 0 and not os.path.exists(fwx_json), (code, out[-400:]))
check("delisted: the ignore block is taken out", "FORGE-FWX" not in (open(excl).read() if os.path.exists(excl) else ""), open(excl).read())
settings = json.load(open(os.path.join(project, ".claude", "settings.local.json")))
check("delisted: the fwx permission rules are taken out", "Bash(fwx linear new:*)" not in (settings.get("permissions") or {}).get("allow", []), settings)
# an edited file stays, named once
make_world(os.path.join(TOY, "world-delist"), fjson, {"toyapp": listed})
run_head(cfg, ["toyapp"], fjson)
doc = json.load(open(fwx_json))
doc["rounds"] = 99  # an edit of the value, which a claim sees (white space it does not)
json.dump(doc, open(fwx_json, "w"), indent=2)
make_world(os.path.join(TOY, "world-delist"), fjson, {"toyapp": unlisted})
code, out = run_head(cfg, ["toyapp"], fjson)
check("delisted: a file edited by hand stays and is named", os.path.exists(fwx_json) and "edited by hand" in out, out[-400:])

# ---------------------------------------------------------------------------------------------------------- 4. no plugins_keep
project = make_project(os.path.join(TOY, "toyproj-nokeep"))
no_keep = {k: v for k, v in RICH.items() if k != "plugins_keep"}
cfg = make_world(os.path.join(TOY, "world-nokeep"), fjson, {"toyapp": dict(no_keep, project_path=project, plugins=["fwx"])})
code, out = run_head(cfg, ["toyapp"], fjson)
bang = [l for l in out.splitlines() if l.lstrip().startswith("!")]
check("no plugins_keep: one `!` line naming plugins_keep", any("plugins_keep" in l for l in bang), out[-500:])
check("no plugins_keep: no settings file for the plugin", not os.path.exists(os.path.join(project, ".claude", "fwx.json")), out[-300:])

# ---------------------------------------------------------------------------------------------------------- 5. the manifest drives it
# Control: the same plugin with `settings` and `ignore` off writes neither (a toy checkout holding a copy of the manifest only).
toy_root = os.path.join(TOY, "toyroot")
toy_machine = os.path.join(TOY, "toymachine")  # the plugin is a folder of the machine's plugins/
os.makedirs(toy_root)
with open(os.path.join(toy_root, "README.md"), "w") as fh:
    fh.write("toy\n")
shutil.copytree(os.path.join(FWX, ".claude-plugin"), os.path.join(toy_machine, "plugins", "fwx", ".claude-plugin"))
shutil.copyfile(os.path.join(FWX, "permissions.json"), os.path.join(toy_machine, "plugins", "fwx", "permissions.json"))
man = json.load(open(os.path.join(FWX, "forge-plugin.json")))
man.update(settings=False, ignore=False)
with open(os.path.join(toy_machine, "plugins", "fwx", "forge-plugin.json"), "w") as fh:
    json.dump(man, fh)
real_root, real_machine = lib.ROOT, lib.MACHINE
sandbox.git(toy_root, "init", "-q", "-b", "toy")
sandbox.git(toy_root, "add", "-A")
sandbox.git(toy_root, "commit", "-q", "-m", "toy")
lib.ROOT, lib.MACHINE = toy_root, toy_machine
try:
    project = make_project(os.path.join(TOY, "toyproj-manifest"))
    cfg = make_world(os.path.join(TOY, "world-manifest"), fjson, {"toyapp": dict(RICH, project_path=project, plugins=["fwx"])})
    code, out = run_head(cfg, ["toyapp"], fjson)
finally:
    lib.ROOT, lib.MACHINE = real_root, real_machine
check("manifest: settings false and ignore false write no file and no block",
      code == 0 and not os.path.exists(os.path.join(project, ".claude", "fwx.json"))
      and "FORGE-FWX" not in (open(os.path.join(project, ".gitignore")).read() if os.path.exists(os.path.join(project, ".gitignore")) else ""), (code, out[-400:]))

# ---------------------------------------------------------------------------------------------------------- 6. wave_ci
# wave_ci turns on fwx's CI after every wave (CI minutes cost money on a private repository): a bool, written to project.wave_ci only when
# the project sets it (rule 2: a project without it leaves the file as it was; fwx reads a missing key as false).
# Red before the line in forge/plugins.py: FAIL wave_ci: the project file reaches fwx.json project.wave_ci -- no key
for value in (True, False):
    check("wave_ci: %r is a valid project field" % value, lib.project_error({"project": "x", "project_path": "/x", "wave_ci": value}) is None,
          lib.project_error({"project": "x", "project_path": "/x", "wave_ci": value}))
why = lib.project_error({"project": "x", "project_path": "/x", "wave_ci": "yes"})
check("wave_ci: \"yes\" is refused, naming wave_ci", bool(why) and "wave_ci" in why, why)
fjson = forge_json(agy=False)
for label, extra in (("set", {"wave_ci": True}), ("unset", {})):
    project = make_project(os.path.join(TOY, "toyproj-waveci-" + label))
    cfg = make_world(os.path.join(TOY, "world-waveci-" + label), fjson, {"toyapp": dict(RICH, project_path=project, plugins=["fwx"], **extra)})
    code, out = run_head(cfg, ["toyapp"], fjson)
    proj = (json.load(open(os.path.join(project, ".claude", "fwx.json"))) if os.path.exists(os.path.join(project, ".claude", "fwx.json")) else {}).get("project", {})
    if extra:
        check("wave_ci: the project file reaches fwx.json project.wave_ci -- %s" % proj.get("wave_ci", "no key"), code == 0 and proj.get("wave_ci") is True,
              (code, out[-400:]))
    else:
        check("wave_ci: without it, project.wave_ci is not written -- %s" % proj.get("wave_ci", "no key"), code == 0 and bool(proj) and "wave_ci" not in proj,
              (code, out[-400:]))

sandbox.cleanup(bool(failures))
for f in failures:
    print("FAIL", f)
print("%d checks, %d failed" % (n_checks[0], len(failures)))
sys.exit(1 if failures else 0)
