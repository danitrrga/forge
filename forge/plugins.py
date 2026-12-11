"""forge plugins: a folder `<root>/plugins/<name>/` holding a `forge-plugin.json`, switched on per project by listing its name in
the project's own `plugins` field (never the shared file: a plugin brings permission rules, and a commit the team shares must not
switch those on in a member's setup).

The file says what switching the plugin on means: `skills` (kept on in a trimmed project that lists it), `permissions.allow` and
`permissions.additionalDirectories` (`<PLUGIN>` is the plugin's folder, written `<ROOT>/plugins/<name>`) and `instructions` (one
paragraph for the system document). It is written by whoever merges into the plugin's repository and its rules land in the settings
of every project that lists it, so a file that reaches outside its own folder is refused whole, never trimmed: an allow rule must
start with its one command word, then `<PLUGIN>/`, and be no path rule, a directory must be `<PLUGIN>` or lie under it, and no `..` anywhere."""
import json
import os
import re

from forge import lib

FILE = "forge-plugin.json"
TOKEN = "<PLUGIN>"
NAME = re.compile(r"^[a-z0-9][a-z0-9._-]*$")
SKILL = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]*$")
_DOTDOT = re.compile(r"(^|[\s/\\(:])\.\.($|[\s/\\):])")
# Tool(, then at most one command word with no wildcard, then <PLUGIN>/: nothing that can match another program comes before the token.
_RULE = re.compile(r"^[A-Za-z]+\((?:[^\s*?\[\]{}<>()]+ )?" + re.escape(TOKEN) + "/")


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


def _rule_ok(rule):
    return (isinstance(rule, str) and _RULE.match(rule) is not None and not lib.PATH_RULE.match(rule) and lib.ROOT_TOKEN not in rule
            and not _DOTDOT.search(rule))


def _dir_ok(path):
    return isinstance(path, str) and (path == TOKEN or path.startswith(TOKEN + "/")) and not _DOTDOT.search(path)


def _strings(v):
    return isinstance(v, list) and all(isinstance(x, str) for x in v)


def load(name):
    """(the plugin's file as a dict with every key present, None), or (None, why): the folder or the file is missing, it is not JSON
    or not an object, a field has the wrong type, or a rule or directory reaches outside the folder. `<PLUGIN>` is not yet replaced."""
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
    perms = doc.get("permissions", {})
    allow, dirs = (perms.get("allow", []), perms.get("additionalDirectories", [])) if isinstance(perms, dict) else (None, None)
    skills = doc.get("skills", [])
    if not _strings(skills) or not all(SKILL.match(s) for s in skills):
        return None, "plugins/%s/%s: skills is not a list of skill names" % (name, FILE)
    if not _strings(allow) or not _strings(dirs):
        return None, "plugins/%s/%s: permissions.allow and permissions.additionalDirectories are not lists of strings" % (name, FILE)
    if not isinstance(doc.get("instructions", ""), str):
        return None, "plugins/%s/%s: instructions is not a string" % (name, FILE)
    bad = next((r for r in allow if not _rule_ok(r)), None)
    if bad is not None:
        return None, "plugins/%s/%s: the rule %r is not a rule about <PLUGIN>/ (no path rules, no ..)" % (name, FILE, bad)
    bad = next((d for d in dirs if not _dir_ok(d)), None)
    if bad is not None:
        return None, "plugins/%s/%s: the directory %r is not <PLUGIN> or under it" % (name, FILE, bad)
    return {"skills": list(skills), "allow": list(allow), "additionalDirectories": list(dirs),
            "instructions": doc.get("instructions", "")}, None


def _union(*lists):
    return list(dict.fromkeys(x for items in lists for x in items))


def merge(prof, names):
    """A copy of `prof` with what each plugin of `names` brings: its skills in `skills_keep` of a project that trims skills (one with
    `skills_keep`, or `plugins_keep` that is not empty; adding the list to an untrimmed project would trim it), and its rules and
    directories in `permissions`, `<PLUGIN>` written `<ROOT>/plugins/<name>`. A plugin with no folder or that `load` refuses adds
    nothing. `<ROOT>` is left for lib.resolved."""
    out = dict(prof)
    trims = "skills_keep" in out or bool(out.get("plugins_keep"))
    for name in names:
        spec, _ = load(name)
        if spec is None:
            continue
        here = "%s/plugins/%s" % (lib.ROOT_TOKEN, name)
        if trims and "*" not in out.get("skills_keep", []):
            out["skills_keep"] = _union(out.get("skills_keep", []), spec["skills"])
        if spec["allow"] or spec["additionalDirectories"]:
            perms = dict(out.get("permissions") or {})
            if spec["allow"]:
                perms["allow"] = _union(perms.get("allow", []), [r.replace(TOKEN, here) for r in spec["allow"]])
            if spec["additionalDirectories"]:
                perms["additionalDirectories"] = _union(perms.get("additionalDirectories", []),
                                                        [d.replace(TOKEN, here) for d in spec["additionalDirectories"]])
            out["permissions"] = perms
    return out
