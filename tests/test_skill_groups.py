#!/usr/bin/env python3
"""Skill groups: the owner's skills sit in group folders of skills/ (skills/<group>/<skill>/SKILL.md, nested), are linked flat, and a
project names a whole folder with `@group`.

A toy checkout and a toy HOME; nothing of this machine is read. Seen failing on 647ffee (the phase base, before the shared walker):
  FAIL relink_skills links ['defuddle'...]: the mirror holds ['marketing', 'web'], want ['defuddle', 'openseo-a', 'research', 'solo']
      (the script linked skills/web as a skill named web, and the group folders held no skill of their own)
  FAIL @web in a project's skills_keep: ['@web', ...] -- the project kept the entry as written and no group answered to it
  FAIL skills_row: no such row (a second leaf named defuddle was not looked for)
  FAIL a skill_keep.sets key is refused: settings() accepted it
Negative controls, each put back: the walker entering a leaf (skills/web/defuddle/ref/SKILL.md becomes a second skill), the duplicate
check removed (the doctor row passes with two defuddle), the `sets` refusal removed."""
import json
import os
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.realpath(__file__)))
import sandbox  # noqa: E402

sandbox.need_symlinks()
top = sandbox.mkdtemp("skill-groups-")
root, home = os.path.join(top, "engine"), os.path.join(top, "home")
stack = sandbox.stack_of(home)  # the toy `<stack>`: config/ and skills/ (lib.STACK)
os.makedirs(os.path.join(stack, "config", "projects"))
sandbox.set_home(home)
sandbox.mini_root(root, os.path.join("scripts", "sync", "relink_skills.py"), stack=stack)
from plasma import lib, skills, world  # noqa: E402

failures = []


def want(label, got, expected):
    if got != expected:
        failures.append("%s = %r, want %r" % (label, got, expected))


def put(path, text):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(text)


def skill(*parts):
    put(os.path.join(stack, "skills", *parts, "SKILL.md"), "---\nname: %s\ndescription: toy\n---\n" % parts[-1])


for parts in (("web", "defuddle"), ("web", "research"), ("marketing", "seo", "openseo-a"), ("marketing", "copy"), ("solo",)):
    skill(*parts)
put(os.path.join(stack, "skills", "web", "defuddle", "ref", "notes.md"), "a file below a skill is not a skill\n")
skill("web", "defuddle", "ref", "deep")  # a folder with a SKILL.md below a leaf: the leaf is not entered
put(os.path.join(stack, "skills", "_private", "hidden", "SKILL.md"), "x\n")  # a `_` folder is left out
SETTINGS = {"integrations": {"codex": False}, "skill_keep": {"common_skills": ["solo"], "extras": {}}}
put(lib.SETTINGS, json.dumps(SETTINGS))
lib._settings.cache_clear()
SK = os.path.join(stack, "skills")

# relink: linked flat, never a group's name
env = sandbox.bare_env(home, top)
r = subprocess.run([sys.executable, os.path.join(root, "scripts", "sync", "relink_skills.py"), "--apply"], cwd=top, env=env,
                   stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, timeout=60)
mirror = os.path.join(home, ".claude", "skills")
got = sorted(os.listdir(mirror)) if os.path.isdir(mirror) else []
want("relink_skills exit", r.returncode, 0)
want("relink_skills links the leaves flat (output: %s)" % r.stdout.strip()[-200:], got, ["copy", "defuddle", "openseo-a", "research", "solo"])
want("a link reaches the leaf in its group folder", os.path.realpath(os.path.join(mirror, "openseo-a")),
     os.path.realpath(os.path.join(SK, "marketing", "seo", "openseo-a")))

# a project: `@group` in skills_keep enables the folder's skills; the common layer is computed at load; no file is written
prof = os.path.join(lib.PROJECTS, "app.claude.json")
text = json.dumps({"skills_keep": ["mine", "@web", "@marketing/seo"]})
put(prof, text)
loaded = lib.projects()["app"]["skills_keep"]
want("@web and @marketing/seo in a project's skills_keep, common layer on top", loaded, ["mine", "defuddle", "research", "openseo-a", "solo"])
want("the raw file keeps @web", lib.projects(raw=True)["app"]["skills_keep"], ["mine", "@web", "@marketing/seo"])
claude, _ = world.World().claude_projects([prof])
want("the loaded world gives the same list", claude[prof]["skills_keep"], loaded)
with open(prof, encoding="utf-8") as fh:
    want("loading writes no project file", fh.read(), text)
# One World hands every step the same read: a step that edits what it got changes it for the next (projects() already copies).
# Seen failing first: "claude_projects: a caller's edit does not reach the next caller = (True, True), want (False, False)".
one = world.World()
first, refused_first = one.claude_projects([prof])
first[prof]["skills_keep"].append("edited-by-a-step")
refused_first["x"] = "edited"
second, refused_second = one.claude_projects([prof])
want("claude_projects: a caller's edit does not reach the next caller", ("edited-by-a-step" in second[prof]["skills_keep"], "x" in refused_second), (False, False))
want("claude_projects: the next caller still reads the file's list", second[prof]["skills_keep"], loaded)

# A name of skills_keep that nothing here answers to: `!` with the closest name when it looks like a typo or is a group, a word in the summary when it
# may be a skill of another machine; with no name that resolves the skill switches stay. Seen failing, `errors` empty and every skill off:
#   an unknown group = ([], {'copy': 'off', 'defuddle': 'off', 'openseo-a': 'off', 'research': 'off', 'solo': 'off'}), want ...
def switches(keep, before=None):
    pp = os.path.join(top, "proj")
    slp = os.path.join(pp, ".claude", "settings.local.json")
    put(slp, json.dumps({"skillOverrides": before} if before is not None else {}))
    errors = []
    built = skills.settings_document({"project_path": pp, "skills_keep": keep}, {}, errors)
    return errors, built.doc.get("skillOverrides"), built.summary


skills.global_skills.cache_clear()
errors, off, _ = switches(["solo", "@wev", "reserch"])
want("a wrong group and a typo beside a good name: one line with the closest names",
     (len(errors), "'@wev' (did you mean '@web'?)" in errors[0] if errors else "", "'reserch' (did you mean 'research'?)" in errors[0] if errors else ""), (1, True, True))
want("... and the good name holds", sorted(off), ["copy", "defuddle", "openseo-a", "research"])
errors, off, _ = switches(["@wev"], {"copy": "off"})
want("an unknown group alone: said, and the switches stay", (len(errors), off), (1, {"copy": "off"}))
errors, off, _ = switches(["@wev"])
want("an unknown group alone, no switches yet: none is written", (len(errors), off), (1, None))
errors, off, summary = switches(["solo", "zzz-elsewhere"])
want("a name like nothing here is a word in the summary, not a failure", (errors, "zzz-elsewhere" in summary), ([], True))
want("control: names that resolve say nothing", switches(["solo", "copy"])[0], [])


# The same through the real merge: the common skill `solo` joins the project's own list when it is read, and is no name the person wrote for it.
# Seen failing: "a wrong group beside a common skill: said, and the switches stay = (1, {'copy': 'off', 'defuddle': 'off', 'openseo-a': 'off',
# 'research': 'off'}), want (1, {'copy': 'off'})".
def read_switches(keep):
    pp = os.path.join(top, "proj")
    put(os.path.join(pp, ".claude", "settings.local.json"), json.dumps({"skillOverrides": {"copy": "off"}}))
    put(prof, json.dumps({"skills_keep": keep, "project_path": pp}))
    errors = []
    return errors, skills.settings_document(lib.projects()["app"], {}, errors).doc.get("skillOverrides")


errors, off = read_switches(["@wev"])
want("a wrong group beside a common skill: said, and the switches stay", (len(errors), off), (1, {"copy": "off"}))
errors, off = read_switches(["@wev", "solo"])
want("control: the person wrote the common skill too, so the list holds", (len(errors), sorted(off)), (1, ["copy", "defuddle", "openseo-a", "research"]))

# the walker: leaves flat by their own name, groups by folder path, nested ones too
if not hasattr(skills, "leaves"):
    failures.append("skills.leaves: the shared walker does not exist")
else:
    found, clashes = skills.leaves(SK)
    want("leaves", sorted(found), ["copy", "defuddle", "openseo-a", "research", "solo"])
    want("the leaf's path is its folder, group included", found.get("openseo-a"), os.path.join(SK, "marketing", "seo", "openseo-a"))
    want("no clash in a clean tree", clashes, [])
    want("groups", skills.groups(SK), {"web": ["defuddle", "research"], "marketing": ["copy", "openseo-a"], "marketing/seo": ["openseo-a"]})
    want("@web and @marketing/seo expand in place, an unknown group stays",
         skills.expand_groups(["a", "@web", "@marketing/seo", "@nope"], skills.groups(SK)),
         ["a", "defuddle", "research", "openseo-a", "@nope"])


# the doctor's skills row: PASS saying how many it looked at, FAIL on a second leaf with the same name, naming both paths
from plasma import cli  # noqa: E402
if not hasattr(cli, "skills_row"):
    failures.append("skills_row: no such row (a second leaf named defuddle is looked for by nobody)")
else:
    res = cli.skills_row()
    want("skills row on a clean tree", (res.level, "5 skill(s) in 3 group(s)" in res.detail), ("PASS", True))
    # A skill with no link, and a real folder in the link's place: FAILs naming the skill and the command, or the folder. Seen failing:
    # "skills row, a skill with no link = ('PASS', False), want ('FAIL', True)" and "skills row, a folder in the way = ('PASS', False), want ('FAIL', True)".
    link = os.path.join(mirror, "copy")
    os.unlink(link)
    res = cli.skills_row()
    want("skills row, a skill with no link", (res.level, "copy" in res.detail and "plasma skills --apply" in res.detail), ("FAIL", True))
    os.makedirs(link)
    res = cli.skills_row()
    want("skills row, a folder in the way", (res.level, lib.short(link) in res.detail and "move" in res.detail), ("FAIL", True))
    os.rmdir(link)
    sandbox.link(os.path.join(SK, "marketing", "copy"), link)
    want("skills row with the link back", cli.skills_row().level, "PASS")
    # ~/.claude/skills itself a link: relink_skills.py leaves it alone, so no link in it was looked at, and the row says so.
    # Seen failing: "skills row, the folder of links is a link = ('PASS', False), want ('PASS', True)".
    real = mirror + "-real"
    os.rename(mirror, real)
    sandbox.link(real, mirror)
    res = cli.skills_row()
    want("skills row, the folder of links is a link", (res.level, "links in it were not looked at" in res.detail), ("PASS", True))
    os.unlink(mirror)
    os.rename(real, mirror)
    want("control: a real folder of links is looked at", "not looked at" in cli.skills_row().detail, False)
    skill("other", "defuddle")
    res = cli.skills_row()
    want("skills row with a second defuddle", (res.level, os.path.join("web", "defuddle") in res.detail, os.path.join("other", "defuddle") in res.detail),
         ("FAIL", True, True))

# a checkout with no skills (a newcomer's: skills/ is the user's data, plasma init makes none) has nothing to look at: a SKIP that says so, never
# a FAIL that stops `plasma init`. Seen failing first: FAIL skills row with no skills = ('FAIL', False), want ('SKIP', True)
if hasattr(cli, "skills_row"):
    empty = os.path.join(top, "empty")
    os.makedirs(empty)
    keep_stack, lib.STACK = lib.STACK, empty
    try:
        res = cli.skills_row()
    finally:
        lib.STACK = keep_stack
    want("skills row with no skills", (res.level, res.detail.startswith(lib.NOT_ARMED)), ("SKIP", True))

# skill_keep.sets is refused, naming the folders that replace it
put(lib.SETTINGS, json.dumps(dict(SETTINGS, skill_keep={"sets": {"web": ["defuddle"]}})))
lib._settings.cache_clear()
try:
    lib.settings()
    failures.append("a skill_keep.sets key is refused: settings() accepted it")
except SystemExit as e:
    want("the refusal names the group folders", "group folder" in str(e) and "skill_keep.sets" in str(e), True)

for msg in failures:
    print("FAIL", msg)
print("%d failure(s)" % len(failures))
sandbox.cleanup(bool(failures))
sys.exit(1 if failures else 0)
