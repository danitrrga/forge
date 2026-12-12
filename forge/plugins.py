"""forge plugins: a folder `<root>/plugins/<name>/` holding a `forge-plugin.json`, switched on per project by listing its name in
the project's own `plugins` field (never the shared file: a plugin brings permission rules, and a commit the team shares must not
switch those on in a member's setup).

The file says what switching the plugin on means: `skills` (kept on in a trimmed project that lists it), `scripts` (the files of the
plugin it may run, each a relative path to a file inside the plugin's real folder) and `instructions` (one paragraph for the system
document). forge writes the permission rules itself, one `python3` and one `python` rule per script, and adds the plugin's folder to
additionalDirectories; the file cannot grant anything else, so a `permissions` key is refused. It is written by whoever merges into
the plugin's repository and lands in the settings of every project that lists it, so a file that names a script it does not ship is
refused whole, never trimmed."""
import json
import os
import re

from forge import lib, sysutil

FILE = "forge-plugin.json"
TOKEN = "<PLUGIN>"
NAME = re.compile(r"^[a-z0-9][a-z0-9._-]*$")
SKILL = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]*$")
# What a script path may hold: no glob, no character of a rule's own syntax, no backslash.
SCRIPT = re.compile(r"^[A-Za-z0-9._/-]+$")


def name_error(name):
    """None when `name` is one lowercase name (the folder of `plugins/`), else why not. A `name@marketplace` is a Claude Code plugin."""
    if not isinstance(name, str) or not NAME.match(name):
        return "plugins entry %r is not one lowercase name (letters, digits, . _ -)" % (name,)
    return None


def list_error(names):
    """Why the `plugins` list of a project is refused, or None; an entry with `@` is named a Claude Code plugin."""
    for n in names:
        if isinstance(n, str) and "@" in n:
            return "plugins entry %r is a Claude Code plugin (name@marketplace): list it in plugins_keep; `plugins` holds the names of forge's own" % n
        why = name_error(n)
        if why:
            return why
    return None


def folder(name):
    return os.path.join(lib.ROOT, "plugins", name)


def installed():
    """The names of the folders of `plugins/` that hold a forge-plugin.json, sorted."""
    try:
        names = os.listdir(os.path.join(lib.ROOT, "plugins"))
    except FileNotFoundError:
        return []
    return sorted(n for n in names if NAME.match(n) and os.path.isfile(os.path.join(folder(n), FILE)))


def _script_error(name, rel):
    """None when `rel` is a relative path to a file inside the plugin's real folder, else why not."""
    if not isinstance(rel, str) or not SCRIPT.match(rel) or rel.startswith("/") or ".." in rel.split("/"):
        return "the script %r is not a relative path to a file of the plugin (no *, no .., no absolute path)" % (rel,)
    home = os.path.realpath(folder(name))
    real = os.path.realpath(os.path.join(home, rel))
    if not sysutil.is_inside(real, home) or not os.path.isfile(real):
        return "the script %r is not a file inside the plugin's folder" % rel
    return None


def _strings(v):
    return isinstance(v, list) and all(isinstance(x, str) for x in v)


def load(name):
    """(the plugin's file as a dict with every key present, None), or (None, why): the folder or the file is missing, it is not JSON
    or not an object, a field has the wrong type, it has a `permissions` key, or a script is not a file of the folder. `<PLUGIN>` is
    not yet replaced."""
    why = name_error(name)
    if why:
        return None, why
    if not os.path.isdir(folder(name)):
        return None, "no folder plugins/%s" % name
    try:
        text = lib.read_text(os.path.join(folder(name), FILE))
    except lib.Unreadable as e:
        return None, "plugins/%s/%s cannot be read (%s)" % (name, FILE, e.reason)
    if text is None:
        return None, "plugins/%s has no %s" % (name, FILE)
    try:
        doc = json.loads(text)
    except ValueError as e:
        return None, "plugins/%s/%s is not valid JSON (%s)" % (name, FILE, e)
    if not isinstance(doc, dict):
        return None, "plugins/%s/%s is not a JSON object" % (name, FILE)
    if "permissions" in doc:
        return None, "plugins/%s/%s: a plugin grants permissions by listing its `scripts`, not with `permissions`" % (name, FILE)
    skills, scripts = doc.get("skills", []), doc.get("scripts", [])
    if not _strings(skills) or not all(SKILL.match(s) for s in skills):
        return None, "plugins/%s/%s: skills is not a list of skill names" % (name, FILE)
    if not _strings(scripts):
        return None, "plugins/%s/%s: scripts is not a list of strings" % (name, FILE)
    if not isinstance(doc.get("instructions", ""), str):
        return None, "plugins/%s/%s: instructions is not a string" % (name, FILE)
    why = next(filter(None, (_script_error(name, r) for r in scripts)), None)
    if why:
        return None, "plugins/%s/%s: %s" % (name, FILE, why)
    return {"skills": list(skills),
            "allow": ["Bash(%s %s/%s:*)" % (py, TOKEN, r) for r in scripts for py in ("python3", "python")],
            "additionalDirectories": [TOKEN] if scripts else [],
            "instructions": doc.get("instructions", "")}, None


def _union(*lists):
    return list(dict.fromkeys(x for items in lists for x in items))


def merge(prof, names):
    """A copy of `prof` with what each plugin of `names` brings: its skills in `skills_keep` of a project that trims skills (one with
    `skills_keep`, or `plugins_keep` that is not empty; adding the list to an untrimmed project would trim it), and its rules and
    directories in `permissions`, `<PLUGIN>` written `<ROOT>/plugins/<name>`. A checkout under HOME also gets each rule in the home
    form (`~/.../plugins/<name>`): the system document's paragraph shows the script that way, and Claude Code matches a Bash rule by
    the prefix of the typed command. A plugin with no folder or that `load` refuses adds nothing. `<ROOT>` is left for lib.resolved."""
    from forge.system_doc import home_form  # here: a script that never merges (relink_skills.py) does not need system_doc
    out = dict(prof)
    trims = "skills_keep" in out or bool(out.get("plugins_keep"))
    for name in names:
        spec, _ = load(name)
        if spec is None:
            continue
        here = "%s/plugins/%s" % (lib.ROOT_TOKEN, name)
        home = "%s/plugins/%s" % (home_form(lib.ROOT.replace("\\", "/")), name)  # as sync_system_doc.py names it
        roots = [here, home] if home.startswith("~") else [here]  # outside HOME the two are the same path
        if trims and "*" not in out.get("skills_keep", []):
            out["skills_keep"] = _union(out.get("skills_keep", []), spec["skills"])
        if spec["allow"] or spec["additionalDirectories"]:
            perms = dict(out.get("permissions") or {})
            if spec["allow"]:
                perms["allow"] = _union(perms.get("allow", []), [r.replace(TOKEN, p) for r in spec["allow"] for p in roots])
            if spec["additionalDirectories"]:
                perms["additionalDirectories"] = _union(perms.get("additionalDirectories", []),
                                                        [d.replace(TOKEN, here) for d in spec["additionalDirectories"]])
            out["permissions"] = perms
    return out
