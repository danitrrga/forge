#!/usr/bin/env python3
"""forge plugins (forge/plugins.py): a project lists `"plugins": ["toy"]`, and forge reads the plugin's own
`plugins/toy/forge-plugin.json` at every call of lib.projects(): its skills (kept on in a trimmed project that lists it), its
`scripts` (each a file of the plugin's folder: forge writes `Bash(python3 <script>:*)` and `Bash(python <script>:*)` itself and
adds the folder to additionalDirectories) land in the project's lists, so the settings document, a profile session and every other
reader see the same ones. A file that lists a script it does not ship, or grants permissions any other way, or cannot be read, adds
nothing and the project still syncs.

In-process, in a toy world: lib.ROOT and lib.PROJECTS point at a toy checkout, the toy HOME holds the skills `toy-skill` and
`other-skill`.

Seen failing on the code before the scripts reader (a plugin's `scripts` read by nothing, 9 checks red), the first ones:
  FAIL listing toy allows run.py -- None
  FAIL a permissions key is refused naming scripts -- None
  FAIL a three-script plugin gives exactly the six rules -- {}"""
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.realpath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.dirname(os.path.realpath(__file__)))
import sandbox  # noqa: E402

TOY = sandbox.mkdtemp("plugins-test-")
HOME = os.path.join(TOY, "home")
os.makedirs(HOME)
sandbox.set_home(HOME)
for var in ("CLAUDE_PROJECT_DIR", "FORGE_WRITE_LOG", "XDG_CONFIG_HOME"):
    os.environ.pop(var, None)
os.environ.update(sandbox.GIT_ENV)
from forge import lib, profiles, skills  # noqa: E402

assert lib.HOME == HOME, "forge/lib.py saw the real HOME"

def write(path, text):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(text)


CHECKOUT = os.path.join(TOY, "checkout")
os.makedirs(os.path.join(CHECKOUT, "config", "projects"))
os.makedirs(os.path.join(CHECKOUT, "config", "profile-defs"))
lib.ROOT = CHECKOUT
lib.PROJECTS = os.path.join(CHECKOUT, "config", "projects")
lib.SETTINGS = os.path.join(CHECKOUT, "config", "forge.json")
write(lib.SETTINGS, json.dumps({"integrations": {}}))
lib.settings.cache_clear()
profiles.SKILLS_DIR = os.path.join(HOME, ".claude", "skills")
for name in ("toy-skill", "other-skill"):
    sandbox.make_skill(os.path.join(HOME, ".claude", "skills"), name)

failures = []


def check(label, ok, detail=""):
    if not ok:
        failures.append(label)
        print("FAIL", label, "--", str(detail)[:600])


def plugin_file(name, doc):
    write(os.path.join(CHECKOUT, "plugins", name, "forge-plugin.json"), doc if isinstance(doc, str) else json.dumps(doc))


def projects_of(**files):
    """lib.projects() over the project files `files` ({name: dict}); each gets a project_path of its own."""
    for fn in os.listdir(lib.PROJECTS):
        os.remove(os.path.join(lib.PROJECTS, fn))
    for name, prof in files.items():
        path = os.path.join(TOY, "proj-" + name)
        os.makedirs(os.path.join(path, ".claude"), exist_ok=True)
        write(os.path.join(lib.PROJECTS, name + ".claude.json"), json.dumps(dict({"project": name, "project_path": path}, **prof)))
    skipped = []
    out = lib.projects(skipped)
    return out, skipped


def document(prof):
    s = skills.settings_document(prof, {}, [])
    return s.doc if s else {}  # None: the project declares nothing, so no file


def rule(plugin, tail):
    """The rule as the settings writer puts it: `<PLUGIN>` is <ROOT>/plugins/<plugin>, expanded."""
    return lib.expand("Bash(python3 <ROOT>/plugins/%s/%s:*)" % (plugin, tail))


def rules(plugin, tail):
    return [lib.expand("Bash(%s <ROOT>/plugins/%s/%s:*)" % (py, plugin, tail)) for py in ("python3", "python")]


GOOD = {"skills": ["toy-skill"], "scripts": ["run.py"], "instructions": "Use the toy."}
plugin_file("toy", GOOD)
write(os.path.join(CHECKOUT, "plugins", "toy", "run.py"), "print('toy')\n")
DIR = lib.expand("<ROOT>/plugins/toy")

# 1. a trimmed project that lists the plugin
out, skipped = projects_of(listing={"skills_keep": ["mine"], "plugins": ["toy"]}, other={"skills_keep": ["mine"]},
                           untrimmed={"plugins": ["toy"]})
check("no project skipped", skipped == [], skipped)
d = document(out["listing"])
check("listing toy keeps toy-skill", d.get("skillOverrides", {}).get("toy-skill") != "off", d.get("skillOverrides"))
check("listing toy still trims the others", d.get("skillOverrides", {}).get("other-skill") == "off", d.get("skillOverrides"))
check("listing toy allows run.py", rule("toy", "run.py") in d.get("permissions", {}).get("allow", []), d.get("permissions"))
check("the rule names this checkout", lib.ROOT.replace(os.sep, "/") in rule("toy", "run.py"), rule("toy", "run.py"))
check("listing toy adds its directory", DIR in d.get("permissions", {}).get("additionalDirectories", []), d.get("permissions"))
check("listing toy keeps the project's own skill", "mine" in out["listing"]["skills_keep"], out["listing"]["skills_keep"])

# 2. a trimmed project that does not list it
d = document(out["other"])
check("not listing toy: toy-skill off", d.get("skillOverrides", {}).get("toy-skill") == "off", d.get("skillOverrides"))
check("not listing toy: no rule", "permissions" not in d or rule("toy", "run.py") not in d["permissions"].get("allow", []), d)
check("not listing toy: no directory", "permissions" not in d or DIR not in d["permissions"].get("additionalDirectories", []), d)

# 3. an untrimmed project that lists it: the rule, and no skillOverrides (adding its skills would trim it)
d = document(out["untrimmed"])
check("untrimmed listing toy: no skillOverrides", "skillOverrides" not in d, d.get("skillOverrides"))
check("untrimmed listing toy: no skills_keep", "skills_keep" not in out["untrimmed"], out["untrimmed"].get("skills_keep"))
check("untrimmed listing toy allows run.py", rule("toy", "run.py") in d.get("permissions", {}).get("allow", []), d.get("permissions"))

# 4. the raw read a writer of config/projects uses has none of it
raw = lib.projects(raw=True)
check("raw read: the plugin's lines are not in the file's lists", "permissions" not in raw["listing"] and raw["listing"]["skills_keep"] == ["mine"],
      raw["listing"])

# 5. a profile session of the project gets the plugin's lines, a project that does not list it gets none
write(os.path.join(CHECKOUT, "config", "profile-defs", "alt.json"), json.dumps({"description": "alt"}))
PROFILES = {"default": "code", "offered": {"alt": {}}}
out, _ = projects_of(listing={"skills_keep": ["mine"], "plugins": ["toy"], "profiles": PROFILES},
                     other={"skills_keep": ["mine"], "profiles": PROFILES})
got = profiles.resolve("listing", out["listing"], "alt")
check("profile of a listing project keeps toy-skill", "toy-skill" in got["skills_keep"], got["skills_keep"])
check("profile of a listing project allows run.py", rule("toy", "run.py") in got["permissions"].get("allow", []), got["permissions"])
check("profile of a listing project has the directory", DIR in got["permissions"].get("additionalDirectories", []), got["permissions"])
got = profiles.resolve("other", out["other"], "alt")
check("profile of another project has none of it", "toy-skill" not in got["skills_keep"] and rule("toy", "run.py") not in got["permissions"].get("allow", []), got)

# 6. project_error: the field's type and one lowercase name
check("project_error: a list of names is fine", lib.project_error({"plugins": ["toy", "other-1"]}) is None, lib.project_error({"plugins": ["toy"]}))
check("project_error: a string is not a list", lib.project_error({"plugins": "toy"}) == "plugins is not a list of strings", lib.project_error({"plugins": "toy"}))
why = lib.project_error({"plugins": ["x@y"]})
check("plugins ['x@y'] refused naming plugins_keep", why is not None and "plugins_keep" in why and "x@y" in why, why)
for bad in ("../x", "x/y", "X", "", ".", "..", "a b"):
    why = lib.project_error({"plugins": [bad]})
    check("plugins [%r] refused as not one lowercase name" % bad, why is not None and "one lowercase name" in why and "plugins_keep" not in why, why)

check("plugins is no field of the shared file (D28)", "plugins" not in lib.SHARED_FIELDS, lib.SHARED_FIELDS)

# 7. a plugin file that lists a script it does not ship, or grants anything else, adds nothing and the project still syncs
write(os.path.join(CHECKOUT, "outside.py"), "")
write(os.path.join(CHECKOUT, "plugins", "evil", "real.py"), "")
os.makedirs(os.path.join(CHECKOUT, "plugins", "evil", "sub"), exist_ok=True)
BAD = {
    "listing a script outside the plugin": {"scripts": ["../../outside.py"]},
    "listing a script with *": {"scripts": ["*.py"]},
    "listing a script with * after a folder": {"scripts": ["sub/*"]},
    "listing a script with ..": {"scripts": ["sub/../real.py"]},
    "listing an absolute script": {"scripts": [os.path.join(CHECKOUT, "outside.py").replace(os.sep, "/")]},
    "listing a script that is missing": {"scripts": ["gone.py"]},
    "listing a folder": {"scripts": ["sub"]},
    "listing a script with a rule's own characters": {"scripts": ["real.py:*) Bash(rm"]},
    "listing a script that is not a string": {"scripts": [1]},
    "whose scripts is not a list": {"scripts": "real.py"},
    "with a permissions key": {"permissions": {"allow": ["Bash(*)"]}},
    "whose file is not JSON": "{not json",
    "whose file is not an object": "[1]",
    "whose skills are not a list": {"skills": "toy-skill"},
    "naming a skill with a path": {"skills": ["../x"]},
}
for label, doc in BAD.items():
    plugin_file("evil", doc)
    out, skipped = projects_of(p={"skills_keep": ["mine"], "plugins": ["evil"]})
    check("%s: the project still syncs" % label, "p" in out and skipped == [], skipped)
    prof = out.get("p", {})
    perms = prof.get("permissions", {})
    check("a plugin %s adds nothing" % label,
          prof.get("skills_keep") == ["mine"] and not perms.get("allow") and not perms.get("additionalDirectories"), prof)
plugin_file("evil", {"permissions": {"allow": []}})
from forge import plugins  # noqa: E402
why = plugins.load("evil")[1]
check("a permissions key is refused naming scripts", why is not None and "scripts" in why, why)

# a symlink inside the plugin that points outside it is not a script of the plugin
try:
    os.symlink(os.path.join(CHECKOUT, "outside.py"), os.path.join(CHECKOUT, "plugins", "evil", "link.py"))
    plugin_file("evil", {"scripts": ["link.py"]})
    out, _ = projects_of(p={"skills_keep": ["mine"], "plugins": ["evil"]})
    check("a plugin listing a symlink to outside adds nothing", not out["p"].get("permissions"), out["p"])
except OSError:
    pass  # no symlinks on this machine

# one bad script drops the whole file: the good one beside it is not taken either
plugin_file("evil", {"skills": ["toy-skill"], "scripts": ["real.py", "gone.py"]})
out, _ = projects_of(p={"skills_keep": ["mine"], "plugins": ["evil"]})
check("one bad script: the good ones are not taken either", out["p"].get("skills_keep") == ["mine"] and "permissions" not in out["p"], out["p"])

# the design-shaped plugin: three scripts, exactly six rules and the folder
for rel in ("scripts/design.py", "taste/capture.py", "taste/app/server.py"):
    write(os.path.join(CHECKOUT, "plugins", "shaped", rel), "")
plugin_file("shaped", {"scripts": ["scripts/design.py", "taste/capture.py", "taste/app/server.py"]})
out, _ = projects_of(p={"plugins": ["shaped"]})
want = [r for rel in ("scripts/design.py", "taste/capture.py", "taste/app/server.py") for r in rules("shaped", rel)]
perms = out["p"].get("permissions", {})
check("a three-script plugin gives exactly the six rules", sorted(perms.get("allow", [])) == sorted(want) and len(want) == 6, perms)
check("a three-script plugin gives its folder and nothing else", perms.get("additionalDirectories") == [lib.expand("<ROOT>/plugins/shaped")], perms)

# 7b. a checkout under HOME: the pointer paragraph shows the script in the home form (sync_system_doc.py writes `<PLUGIN>` as
# home_form of the checkout + /plugins/<name>), and Claude Code matches a Bash rule by the prefix of the typed command, so the
# rules carry that form as well as the absolute one (AGENT-SYSTEM.md's row prints that one).
# Seen failing before the fix (only the absolute form written):
#   FAIL a checkout under HOME: the rules hold the home form the pointer shows -- (['Bash(python3 ~/checkout/plugins/toy/run.py:*)',
#        'Bash(python ~/checkout/plugins/toy/run.py:*)'], ['Bash(python3 <toy>/checkout/plugins/toy/run.py:*)', ...])
#   FAIL a checkout under HOME: four rules for one script
# Writing only the home form fails `the rules still hold the absolute form` instead (the negative control).
from forge import system_doc  # noqa: E402
real_home = lib.HOME
lib.HOME = TOY  # the toy checkout is TOY/checkout, so under this HOME
try:
    out, _ = projects_of(p={"plugins": ["toy"]})
    allow = document(out["p"]).get("permissions", {}).get("allow", [])
    shown = system_doc.home_form(lib.ROOT.replace("\\", "/")) + "/plugins/toy/run.py"
    home_rules = ["Bash(%s %s:*)" % (py, shown) for py in ("python3", "python")]
    check("a checkout under HOME: the pointer's form starts with ~/", shown.startswith("~/"), shown)
    check("a checkout under HOME: the rules hold the home form the pointer shows", all(r in allow for r in home_rules), (home_rules, allow))
    check("a checkout under HOME: the rules still hold the absolute form", all(r in allow for r in rules("toy", "run.py")), allow)
    check("a checkout under HOME: four rules for one script", len(allow) == 4, allow)
finally:
    lib.HOME = real_home

# 8. a listed plugin with no folder adds nothing and raises nothing
out, skipped = projects_of(p={"skills_keep": ["mine"], "plugins": ["absent"]})
check("a plugin with no folder: the project syncs", "p" in out and skipped == [], skipped)
check("a plugin with no folder adds nothing", out["p"]["skills_keep"] == ["mine"] and "permissions" not in out["p"], out["p"])

# 9. the reader: the listing and one plugin's instructions (the system document reads them)
check("plugins.installed lists the plugins with a file", plugins.installed() == ["evil", "shaped", "toy"], plugins.installed())
spec, why = plugins.load("toy")
check("plugins.load gives the instructions line", spec is not None and why is None and spec["instructions"] == "Use the toy.", (spec, why))
spec, why = plugins.load("absent")
check("plugins.load of a missing folder says why", spec is None and why and "no folder" in why, (spec, why))
plugin_file("evil", "{not json")
spec, why = plugins.load("evil")
check("plugins.load of a broken file says why", spec is None and why and "not valid JSON" in why, (spec, why))

# 10. the doctor's `plugins` row: one row, PASS naming each listed plugin and its project count, FAIL naming what is wrong, SKIP when none is listed
from forge import cli  # noqa: E402
ROWS = {r[0]: r[1] for r in cli.CHECKS}


def plugins_row(**files):
    projects_of(**files)
    fn = ROWS.get("plugins")
    return fn() if fn else None


plugin_file("toy", GOOD)
row = plugins_row(a={"plugins": ["toy"]}, b={"plugins": ["toy"]}, c={})
check("the doctor has a plugins row", row is not None, sorted(ROWS))
if row is not None:
    check("plugins row: PASS naming the plugin and its projects", row.level == "PASS" and "toy" in row.detail and "2 project" in row.detail, row)
    row = plugins_row(a={"plugins": ["absent"]})
    check("plugins row: FAIL naming a missing folder and where to clone it", row.level == "FAIL" and "absent" in row.detail
          and "clone its repository into" in row.detail and "plugins/absent" in row.detail.replace(os.sep, "/"), row)
    plugin_file("evil", "{not json")
    row = plugins_row(a={"plugins": ["toy", "evil"]})
    check("plugins row: FAIL naming the reason a plugin file is refused", row.level == "FAIL" and "evil" in row.detail and "not valid JSON" in row.detail, row)
    row = plugins_row(a={}, b={"skills_keep": ["mine"]})
    check("plugins row: SKIP, NOT RUN, NOT ARMED, when no project lists a plugin", row.level == "SKIP" and row.detail.startswith("NOT RUN, NOT ARMED"), row)

# 10b. the generator itself (forge sync) applies a listed plugin: its rules, its directory, its skill kept in a trimmed project.
# Seen failing before the fix: FAIL forge sync writes the plugin's run.py rules -- None (forge/sync.py's own reader skipped lib._with_plugins).
import contextlib  # noqa: E402
import io  # noqa: E402
from forge import sync  # noqa: E402
os.makedirs(os.path.join(CHECKOUT, "credentials"), exist_ok=True)
write(os.path.join(CHECKOUT, "credentials", "secrets.json"), "{}")
write(os.path.join(CHECKOUT, "config", "mcp-registry.json"), '{"servers": {}}')
write(os.path.join(CHECKOUT, "config", "project-relocations.json"), '{"relocations": []}')
sync.CFG = os.path.join(CHECKOUT, "config")
sandbox.git(CHECKOUT, "init", "-q")
lib.may_write = lambda: (True, "")
projects_of(listing={"skills_keep": ["mine"], "plugins": ["toy"], "servers": []})
real_context = lib.context
lib.context = lambda argv: lib.Ctx(True, {"listing"}, False)
try:
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        code = sync.agent_config(["--apply"])
finally:
    lib.context = real_context
written = lib.read_json(os.path.join(TOY, "proj-listing", ".claude", "settings.local.json")) or {}
perm = written.get("permissions", {})
check("forge sync exits 0 over a plugin project", code == 0, (code, buf.getvalue()))
check("forge sync writes the plugin's run.py rules", all(r in perm.get("allow", []) for r in rules("toy", "run.py")), perm)
check("forge sync writes the plugin's directory", DIR in perm.get("additionalDirectories", []), perm)
check("forge sync keeps the plugin's skill on in a trimmed project", written.get("skillOverrides", {}).get("toy-skill") != "off", written.get("skillOverrides"))

# 11. relink_skills.py links each installed plugin's skills into ~/.claude/skills beside skills/'s own, skills/ winning a name both hold
import re  # noqa: E402
import subprocess  # noqa: E402
import shutil  # noqa: E402
RELINK = os.path.join("scripts", "sync", "relink_skills.py")
RW = os.path.join(TOY, "rw")
RW_ROOT, RW_HOME, RW_TMP = (os.path.join(RW, d) for d in ("forge", "home", "tmp"))
for d in (RW_HOME, RW_TMP):
    os.makedirs(d)
sandbox.mini_root(RW_ROOT, RELINK)
write(os.path.join(RW_ROOT, "config", "forge.json"), json.dumps({"integrations": {}}))
for n in ("mine", "clash"):
    sandbox.make_skill(os.path.join(RW_ROOT, "skills"), n)
for n in ("toy-skill", "clash"):
    sandbox.make_skill(os.path.join(RW_ROOT, "plugins", "toy", "skills"), n)
write(os.path.join(RW_ROOT, "plugins", "toy", "forge-plugin.json"), json.dumps({"skills": ["toy-skill", "clash"]}))
MIRROR = os.path.join(RW_HOME, ".claude", "skills")


def relink(*args):
    r = subprocess.run([sys.executable, os.path.join(RW_ROOT, RELINK)] + list(args), cwd=RW_ROOT, capture_output=True, text=True, timeout=60,
                       env=sandbox.bare_env(RW_HOME, RW_TMP))
    return r.returncode, r.stdout + r.stderr


def points_to(name, *parts):
    link = os.path.join(MIRROR, name)
    return os.path.islink(link) and os.path.realpath(link) == os.path.realpath(os.path.join(RW_ROOT, *parts))


rc, out = relink()
check("relink dry-run: exit 0 and nothing linked", rc == 0 and not os.path.lexists(os.path.join(MIRROR, "toy-skill")), (rc, out))
rc, out = relink("--apply")
check("toy-skill linked", points_to("toy-skill", "plugins", "toy", "skills", "toy-skill"), (rc, out, os.path.lexists(os.path.join(MIRROR, "toy-skill"))))
check("a skill of skills/ keeps its link over a plugin's of the same name", points_to("clash", "skills", "clash"), out)
check("one line names both holders of a clashing name", sum("clash" in l and "toy" in l and "skills/" in l for l in out.splitlines()) == 1, out)
before = sorted((n, os.readlink(os.path.join(MIRROR, n))) for n in os.listdir(MIRROR))
rc, out = relink("--apply")
check("a second run changes nothing", rc == 0 and not re.search(r"\d+ linked", out) and before == sorted((n, os.readlink(os.path.join(MIRROR, n))) for n in os.listdir(MIRROR)), (rc, out))
shutil.rmtree(os.path.join(RW_ROOT, "plugins", "toy"))
rc, out = relink("--apply")
check("after the plugin folder is gone no dangling link is left", rc == 0 and not os.path.lexists(os.path.join(MIRROR, "toy-skill")), (rc, out))
check("after the plugin folder is gone skills/ keeps its links", points_to("clash", "skills", "clash") and points_to("mine", "skills", "mine"), out)

sandbox.cleanup(bool(failures))
if failures:
    print("%d FAIL" % len(failures))
    sys.exit(1)
print("ok")
