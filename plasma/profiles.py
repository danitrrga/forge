"""The profiles of a project: sets of skills, plugins and MCP servers that hold for one session (not for the project), and
the two commands that read them, `plasma list @` and `plasma list @NAME`, and the record of a session started with one
(session_record, which plasma/launch.py writes). Nothing else here writes a file.

Two layers (.apex/durable/modes-design.md, "Where modes live"). A definition, shared by every project, is
config/profile-defs/<name>.json (examples/profile-def.json has its shape): description, color, skills (names or `@group` of
the group folders of skills/), plugins, the kinds of MCP server it needs, permissions, env and the instructions its sessions
get appended to their system prompt. A project file chooses
among them in its `profiles` field:

    "profiles": {"default": "<label>",
                 "offered": {"<name>": {"skills": [], "plugins": [], "servers": {"<kind>": "<server of the registry>"}}}}

`default` is only the label of the profile the project has today (its file as it is: it is never resolved, which is why a
project without `profiles` does not change); `offered` holds one row per definition the project takes, with the skills and
plugins that are only its own and the server each kind of the definition means here. A profile is complete: it does not
inherit from the default (a marketing session must not list the code skills, and the skill listing has a budget).

shape_error validates the field and is called by lib.project_error, so a malformed `profiles` makes lib.projects() leave the
project out and name it. resolve() is the profile's lists; cmd_list is the command."""
import contextlib
import json
import os
import re
import shlex
import subprocess
import sys
import time

from plasma import adapters, lib, plugins, skills, suggest

NAME = re.compile(r"^[a-z0-9]+(-[a-z0-9]+)*$")
FIELDS = ("skills", "plugins", "servers")
# The keys of a definition, and the type of each (lists of strings, objects of strings are checked by definition_error).
DEFINITION = {"description": str, "color": str, "skills": list, "plugins": list, "server_kinds": list,
              "permissions": dict, "env": dict, "instructions": list}
HOME_WORD = re.compile(r"(?<![\w~/.\\-])~(?=/)")  # a `~/` not inside a word or a path (`x~/y`, `a/~/b`): this machine's home
ANSI = {"black": 30, "red": 31, "green": 32, "yellow": 33, "blue": 34, "magenta": 35, "cyan": 36, "white": 37}
DEFAULT_TEXT = "the project file as it is"


class ProfileError(Exception):
    """A profile that cannot be resolved: the message names the project, the profile and the cause."""


def name_error(name):
    """None when `name` can name a profile, else why not. With the verb first a profile has no reserved word (`list` is
    fine, `@list` is not a command), but `@` marks a profile on the command line and `-` opens an option."""
    if not isinstance(name, str) or not name:
        return "a profile name is a non-empty string"
    if name.startswith("@"):
        return "%r starts with @, which marks a profile on the command line and is not part of its name" % name
    if name.startswith("-"):
        return "%r starts with -, which would read as an option" % name
    if not NAME.fullmatch(name):  # fullmatch: `$` would also match before a final newline
        return "%r is not kebab-case (lowercase letters and digits, single dashes between them)" % name
    return None


def _strings(value):
    return isinstance(value, list) and all(isinstance(x, str) for x in value)


def shape_error(profiles):
    """None when the `profiles` field of a project file has its shape, else why not (the first thing wrong)."""
    if not isinstance(profiles, dict):
        return "profiles is not a JSON object"
    extra = sorted(set(profiles) - {"default", "offered"})
    if extra:
        return "profiles.%s is not a key of profiles (known: default, offered)" % extra[0]
    for key in ("default", "offered"):
        if key not in profiles:
            return "profiles.%s is missing" % key
    label, offered = profiles["default"], profiles["offered"]
    why = name_error(label)
    if why:
        return "profiles.default: %s" % why
    if not isinstance(offered, dict):
        return "profiles.offered is not a JSON object"
    if label in offered:
        return ("profiles.offered repeats the default label %r: the default is the project file as it is, so it has no row"
                % label)
    for name, row in offered.items():
        why = name_error(name)
        if why:
            return "profiles.offered: %s" % why
        if not isinstance(row, dict):
            return "profiles.offered.%s is not a JSON object" % name
        extra = sorted(set(row) - set(FIELDS))
        if extra:
            return "profiles.offered.%s.%s is not a key of a profile row (known: %s)" % (name, extra[0], ", ".join(FIELDS))
        for key in ("skills", "plugins"):
            if key in row and not _strings(row[key]):
                return "profiles.offered.%s.%s is not a list of strings" % (name, key)
        servers = row.get("servers", {})
        if not isinstance(servers, dict) or not all(isinstance(k, str) and isinstance(v, str) for k, v in servers.items()):
            return "profiles.offered.%s.servers is not an object of strings (kind: server)" % name
    return None


def parse_at(text):
    """The profile name of the command-line argument `@name` ('' for a bare `@`). ValueError, with the reason, for any other
    argument or for a name that starts with @ or -. A name that is merely not kebab-case is let through: no profile has it, so
    the lookup answers with the closest one (`@toy-` proposes `@toy-b`)."""
    if not text.startswith("@"):
        raise ValueError("%r is not a profile: a profile is written @NAME" % text)
    name = text[1:]
    if name.startswith(("@", "-")):
        raise ValueError(name_error(name))
    return name


DOC = 'the README\'s Profiles section and docs/agent-guide.md section 5; `plasma new @NAME` makes one'


def none_reason(project, prof):
    """What follows `project 'x' ` when it has no profiles to start: frozen, or declaring none, each with the step that gives it some."""
    if prof.get("frozen"):
        return "is frozen, so it receives no profile (to give it some, take `frozen` out of config/projects/%s.claude.json first)" % project
    return "declares no profiles (the `profiles` field is described in %s)" % DOC


def unknown_profile(command, project, profile, given, tail=""):
    """The sentence for a profile `project` does not offer: the closest one and every one there is (suggest.message), then the command
    that works, `command` (`plasma start`, `plasma switch`, `plasma list`, `plasma run`) with the closest name, or the default's when none
    is near, and `tail` (the rest of that command's line)."""
    names = ["@" + n for n in [given["default"]] + list(given["offered"])]
    near = suggest.closest("@" + profile, names) or names[0]
    return "%s; run `%s %s%s`" % (suggest.message("profile", "@" + profile, names, " in project '%s'" % project), command, near, tail)


def not_a_project(cwd):
    """`CWD is not inside a project ...` with the command that registers a folder as one. `plasma project add` takes the folder's name for the
    project's, and refuses one that is not kebab-case (new.KEBAB, the rule it checks with): then the command carries `--name` with
    that name lowercased, its runs of other characters made one dash, and `project` when nothing is left."""
    from plasma import new  # at call time: plasma/new.py imports plasma.plugins
    base = os.path.basename(cwd)
    name = ""
    if not new.KEBAB.match(base):
        name = re.sub(r"[^a-z0-9]+", "-", base.lower()).strip("-")
        name = " --name " + (name if new.KEBAB.match(name) else "project")
    return ("%s is not inside a project of plasma's registry (a project file plasma cannot read is left out of it); "
            "`plasma project add %s%s --apply` sets this folder up as one, or cd into a registered project" % (cwd, shlex.quote(cwd), name))


def doctor_hint(project):
    """What follows a ProfileError: the check that names the cause in every profile of the project."""
    return " (`plasma doctor %s` names what is wrong in each profile)" % project


def claude_missing(who):
    """The line for a claude that is not on PATH, with how to install it."""
    return "! %s: claude is not on PATH: %s and run this again" % (who, adapters.get("claude").install_hint())


def state_hint():
    """What follows a state file plasma could not write: the folder to look at."""
    return "; look at the folder with `ls -ld %s`, it has to be writable" % shlex.quote(lib.STATE)


def definition_path(name):
    return os.path.join(lib.STACK, "config", "profile-defs", name + ".json")


def definition(name):
    """config/profile-defs/<name>.json as a dict with every key present, or ProfileError saying why not."""
    rel = os.path.relpath(definition_path(name), lib.STACK)
    try:
        text = lib.read_text(definition_path(name))
    except lib.Unreadable as e:
        raise ProfileError("%s cannot be read (%s)" % (rel, e.reason))
    if text is None:
        raise ProfileError("no definition: %s does not exist" % rel)
    try:
        doc = json.loads(text)
    except ValueError as e:
        raise ProfileError("%s is not valid JSON (%s)" % (rel, e))
    if not isinstance(doc, dict):
        raise ProfileError("%s is not a JSON object" % rel)
    extra = sorted(k for k in doc if k not in DEFINITION and not k.startswith("_"))  # `_...` keys are documentation
    if extra:
        raise ProfileError("%s: %s is not a key of a definition (known: %s)" % (rel, extra[0], ", ".join(DEFINITION)))
    for key, kind in DEFINITION.items():
        if key in doc and not isinstance(doc[key], kind):
            raise ProfileError("%s: %s is not a %s" % (rel, key, "string" if kind is str else "list" if kind is list else "JSON object"))
    for key in ("skills", "plugins", "server_kinds", "instructions"):
        if not _strings(doc.get(key, [])):
            raise ProfileError("%s: %s is not a list of strings" % (rel, key))
    if not all(isinstance(v, str) for v in doc.get("env", {}).values()):
        raise ProfileError("%s: env is not an object of strings" % rel)
    for key in ("allow", "deny", "additionalDirectories"):  # the lists the resolver unions: a bare string would be split into letters
        if key in doc.get("permissions", {}) and not _strings(doc["permissions"][key]):
            raise ProfileError("%s: permissions.%s is not a list of strings" % (rel, key))
    return {"description": "", "color": "", "skills": [], "plugins": [], "server_kinds": [], "permissions": {}, "env": {},
            "instructions": [], **{k: v for k, v in doc.items() if k in DEFINITION}}


def _skill_keep():
    """config/plasma.json's skill_keep table: the one place that knows the common layer every project's lists start from."""
    return lib.settings().get("skill_keep") or {}


SKILLS_DIR = os.path.join(lib.HOME, ".claude", "skills")


def _installed():
    """The skills a project could keep: the folders of ~/.claude/skills that hold a SKILL.md."""
    return set(skills.skill_dirs(SKILLS_DIR))


def _union(*lists):
    return list(dict.fromkeys(x for items in lists for x in items))


def default_lists(prof):
    """The default profile: the project file as it is, in the shape resolve() returns."""
    return {"skills_keep": list(prof.get("skills_keep", [])), "plugins_keep": list(prof.get("plugins_keep", [])),
            "servers": list(prof.get("servers", [])), "permissions": dict(prof.get("permissions", {})),
            "env": dict(prof.get("env", {})), "instructions": ""}


def resolve(project, prof, profile):
    """The lists one session of `profile` runs with: {"description", "color", "skills_keep", "plugins_keep", "servers",
    "permissions", "env", "instructions"} (instructions: the text of instructions(), "" for none). The base is the one skills.resolve_lists gives every project (the common skills, plugins,
    permissions and env), then the definition, then the project's row, then what the plasma plugins the project lists bring (their skills,
    rules and directories); the `@group` of a skill is expanded from the group folders of skills/. Nothing is read from the project's own lists (a profile does not inherit from
    the default) and nothing is written. ProfileError, naming the project, the profile and the cause, when it cannot."""
    def fail(cause):
        return ProfileError("profile '%s' of project '%s': %s" % (profile, project, cause))
    profiles = prof.get("profiles")
    if not isinstance(profiles, dict) or shape_error(profiles):
        raise ProfileError("project '%s' has no valid profiles" % project)
    offered = profiles["offered"]
    if profile not in offered:
        raise ProfileError(suggest.message("profile", profile, [profiles["default"]] + list(offered), " in project '%s'" % project))
    row = offered[profile]
    try:
        d = definition(profile)
    except ProfileError as e:
        raise fail(e)
    sk = _skill_keep()
    table = skills.groups(os.path.join(lib.STACK, "skills"))
    names = d["skills"] + row.get("skills", [])
    for n in names:
        if n.startswith("@") and n[1:] not in table:
            raise fail("unknown skill group '%s' (the group folders of skills/ are: %s)" % (n, ", ".join(sorted(table)) or "none"))
    skills_of = skills.expand_extras({profile: names}, table)[profile]
    installed = _installed()
    for n in skills_of:
        if n not in installed:
            raise fail("unknown skill '%s' (no folder of that name in %s)" % (n, lib.short(SKILLS_DIR)))
    extra = sorted(set(row.get("servers", {})) - set(d["server_kinds"]))
    if extra:
        raise fail("the row assigns a server to the kind '%s', which the definition does not list (server_kinds: %s)"
                   % (extra[0], ", ".join(d["server_kinds"]) or "none"))
    doc = lib.read_json(os.path.join(lib.STACK, "config", "mcp-registry.json"))
    registry = doc.get("servers") if isinstance(doc, dict) and isinstance(doc.get("servers"), dict) else {}
    servers = []
    for kind in d["server_kinds"]:
        if kind not in row.get("servers", {}):
            raise fail("the server kind '%s' has no server assigned: add it to profiles.offered.%s.servers" % (kind, profile))
        if row["servers"][kind] not in registry:
            raise fail("server '%s' (kind '%s') is not in config/mcp-registry.json" % (row["servers"][kind], kind))
        servers.append(row["servers"][kind])
    out = {"skills_keep": _union(skills_of), "plugins_keep": _union(d["plugins"], row.get("plugins", [])),
           "permissions": json.loads(json.dumps(d["permissions"]))}
    out, _ = skills.resolve_lists(out, sk, project + ".claude.json", extras=False)
    for n in out["skills_keep"]:  # after the common layer: a common skill that is not installed is no better than one of the definition
        if n != "*" and n not in installed:
            raise fail("unknown skill '%s' (no folder of that name in %s)" % (n, lib.short(SKILLS_DIR)))
    out = plugins.merge(out, prof.get("plugins") or [])  # after the installed check: a plugin's skill is linked into the skills dir only by `plasma skills`
    out.setdefault("permissions", {})
    out["env"] = {**out.get("env", {}), **d["env"]}  # the definition's env last: it wins over the common layer's
    out = lib.resolved(out)  # `~` and `<ROOT>` (a common_env value, a plugin's rules) as this machine's paths, as a project's are
    return {"description": d["description"], "color": d["color"], "skills_keep": out["skills_keep"],
            "plugins_keep": out["plugins_keep"], "servers": servers, "permissions": out["permissions"], "env": out["env"],
            "instructions": instructions(d)}


def instructions(d):
    """The text a session of definition `d` gets appended to its system prompt (launch writes it to a 0600 file, passed as
    --append-system-prompt-file): its `instructions` lines joined, each `~/` that is not inside a word or a path (HOME_WORD) as this
    machine's home, or "" when it has none (no flag and no file then). A definition `plasma new @NAME`
    holds in memory (pending_definitions) has only the keys it wrote, so a missing key is none."""
    return "\n".join(HOME_WORD.sub(lambda m: lib.HOME, line) for line in d.get("instructions") or [])


def _flat(lists):
    """Each field of resolve()'s lists as a set of strings, so two profiles can be told apart field by field."""
    perms = set()
    for k, v in lists["permissions"].items():
        if isinstance(v, list):
            perms |= {"%s:%s" % (k, x if isinstance(x, str) else json.dumps(x, sort_keys=True)) for x in v}
        else:
            perms.add("%s=%s" % (k, json.dumps(v, sort_keys=True)))
    return {"skills_keep": set(lists["skills_keep"]), "plugins_keep": set(lists["plugins_keep"]), "servers": set(lists["servers"]),
            "permissions": perms, "env": {"%s=%s" % kv for kv in lists["env"].items()},
            "instructions": {x for x in lists.get("instructions", "").split("\n") if x}}


def differences(lists, default):
    """{field: {"added": [...], "removed": [...]}} for what `lists` has that the default lacks and the reverse; a field that does not differ is left out.
    `stays` is there too when it holds something: the default's permissions and env that a session of the profile has all the same, since Claude Code reads
    the project's settings.local.json under the profile's --settings: it adds the lists together and replaces only a key that both set."""
    a, b = _flat(lists), _flat(default)
    stays = _flat({**default, "permissions": {k: v for k, v in default["permissions"].items() if isinstance(v, list) or k not in lists["permissions"]},
                   "env": {k: v for k, v in default["env"].items() if k not in lists["env"]}})
    out = {}
    for f in a:
        if a[f] != b[f]:
            kept = stays[f] - a[f] if f in ("permissions", "env") else set()
            out[f] = {"added": sorted(a[f] - b[f]), "removed": sorted(b[f] - a[f] - kept), **({"stays": sorted(kept)} if kept else {})}
    return out


def project_here(cwd):
    """(name, project file) of the project `cwd` belongs to, or None. A linked worktree is its main checkout's project."""
    cwd = os.path.realpath(cwd)
    if lib.git_dir(cwd)[1]:
        top = lib._git_out(cwd, "rev-parse", "--show-toplevel")
        common = lib._git_out(cwd, "rev-parse", "--path-format=absolute", "--git-common-dir")
        if top and common:
            cwd = os.path.join(os.path.dirname(common), os.path.relpath(cwd, os.path.realpath(top)))
    name = lib.resolve_project(cwd)
    return (name, lib.projects()[name]) if name else None


def _paint(text, color):
    """`text` in `color` when stdout is a terminal and NO_COLOR is not set; otherwise as it is."""
    if color in ANSI and sys.stdout.isatty() and not os.environ.get("NO_COLOR"):
        return "\033[%dm%s\033[0m" % (ANSI[color], text)
    return text


def _say(text="", err=False):
    print(text, file=sys.stderr if err else sys.stdout)


def _rows(prof, current=None):
    """One row per profile of the project, the default first: {"name", "default", "description", "color"}, and `"current"`
    (whether it is the profile `current` names) when `current` is given. A definition that cannot be read leaves its row with
    the reason as the description."""
    p = prof["profiles"]
    rows = [{"name": p["default"], "default": True, "description": DEFAULT_TEXT, "color": ""}]
    for name in p["offered"]:
        try:
            d = definition(name)
            rows.append({"name": name, "default": False, "description": d["description"], "color": d["color"]})
        except ProfileError as e:
            rows.append({"name": name, "default": False, "description": "! %s" % e, "color": ""})
    if current is not None:
        for r in rows:
            r["current"] = r["name"] == current
    return rows


def current_profile(project, prof, session):
    """The profile the session `session` runs (its record's), or the project's default one when the id has no record, the record is
    another project's or names a profile the project no longer offers; None when no session was asked about."""
    if not session:
        return None
    rec = read_session(session)
    given = prof["profiles"]
    if rec and rec.get("project") == project and rec.get("profile") in [given["default"]] + list(given["offered"]):
        return rec["profile"]
    return given["default"]


def _list(a, name, prof):
    listed = isinstance(prof.get("profiles"), dict) and not prof.get("frozen")
    rows = _rows(prof, current_profile(name, prof, getattr(a, "session", None) or os.environ.get("PLASMA_SESSION"))) if listed else []
    if a.json:
        _say(json.dumps(rows, indent=2, ensure_ascii=False))
    elif a.names:
        for r in rows:
            _say(r["name"])
    elif not rows:
        _say("no profiles: project '%s' %s" % (name, none_reason(name, prof)))
    else:
        w = max(len(r["name"]) for r in rows), max(len(r["color"]) for r in rows)
        _say("project %s: %d profile(s), the default is %s" % (name, len(rows), prof["profiles"]["default"]))
        for r in rows:
            _say("%s %s  %s  %s" % ("*" if r.get("current") else " ", r["name"].ljust(w[0]), _paint(r["color"].ljust(w[1]), r["color"]), r["description"]))
    return 0 if rows else 1


def _card(a, name, prof, profile):
    p = prof.get("profiles")
    if not isinstance(p, dict) or prof.get("frozen"):
        _say("plasma list: project '%s' %s" % (name, none_reason(name, prof)), err=True)
        return 1
    known = [p["default"]] + list(p["offered"])
    if profile not in known:
        _say("plasma list: %s" % unknown_profile("plasma list", name, profile, p), err=True)
        return 2
    is_default = profile == p["default"]
    try:
        lists = default_lists(prof) if is_default else resolve(name, prof, profile)
    except ProfileError as e:
        _say("plasma list: %s%s" % (e, doctor_hint(name)), err=True)
        return 2
    row = next(r for r in _rows(prof) if r["name"] == profile)
    lists = {"description": row["description"], "color": row["color"], **lists}
    diff = {} if is_default else differences(lists, default_lists(prof))
    if a.json:
        _say(json.dumps({"project": name, "profile": profile, "default": is_default, **lists, "differs_from_default": diff},
                        indent=2, ensure_ascii=False))
        return 0
    _say("profile %s of project %s%s" % (profile, name, " (the default: %s)" % DEFAULT_TEXT if is_default else ""))
    _say("  description   %s" % lists["description"])
    _say("  color         %s" % _paint(lists["color"], lists["color"]))
    for f in ("skills_keep", "plugins_keep", "servers"):
        _say("  %-13s %s" % (f, ", ".join(lists[f])))
    _say("  permissions   %s" % json.dumps(lists["permissions"], sort_keys=True))
    _say("  env           %s" % json.dumps(lists["env"], sort_keys=True))
    if lists.get("instructions"):
        _say("  instructions  %s" % lists["instructions"].replace("\n", "\n                "))
    if not is_default:
        _say("differs from the default (%s):" % DEFAULT_TEXT)
        for f, d in diff.items():
            if d["added"] or d["removed"]:
                _say("  %-13s %s" % (f, " ".join(["+%s" % x for x in d["added"]] + ["-%s" % x for x in d["removed"]])))
        if not any(d["added"] or d["removed"] for d in diff.values()):
            _say("  no difference")
        stays = [x for d in diff.values() for x in d.get("stays", [])]
        if stays:
            _say("the project's settings.local.json applies too: %s" % ", ".join(stays))
    return 0


def cmd_list(a):
    """plasma list @ | plasma list @NAME [--json] [--names]: the profiles of the project of this directory, or one of them. Exit 0
    it did, 1 the project has no profiles (or is frozen), 2 a bad argument, a folder that is no project or a profile it has not."""
    def usage(why):
        _say("plasma list: %s; run `plasma list @` for this project's profiles or `plasma list @NAME` for one of them" % why, err=True)
        return 2
    try:
        profile = parse_at(a.target)
    except ValueError as e:
        return usage(str(e))
    if profile and a.names:
        return usage("--names is for plasma list @")
    found = project_here(os.getcwd())
    if not found:
        _say("plasma list: %s" % not_a_project(os.getcwd()), err=True)
        return 2
    return _card(a, found[0], found[1], profile) if profile else _list(a, *found)


def _contributes(prof, profile, lists):
    """Whether the profile adds anything of its own to the common layer every project starts from: a skill (a `@SET` expanded),
    a plugin, a server or instructions. The common layer is in resolve()'s lists, so they cannot say it."""
    d, row = definition(profile), prof["profiles"]["offered"][profile]
    names = d["skills"] + row.get("skills", [])
    return bool(skills.expand_extras({profile: names}, skills.groups(os.path.join(lib.STACK, "skills")))[profile]
                or d["plugins"] or row.get("plugins") or lists["servers"] or lists.get("instructions"))


NOTHING = "resolves to nothing: no skill, plugin, server or instructions of its own, only what every project has"


@contextlib.contextmanager
def pending_definitions(defs):
    """Inside the block, `definition(name)` answers from `defs` ({name: the definition as definition() returns it}) for a profile whose
    file is not on disk yet; every other name is read as before. plasma new resolves a profile before writing its definition."""
    global definition
    real = definition
    definition = lambda name: defs[name] if name in defs else real(name)
    try:
        yield
    finally:
        definition = real


def _bare(project, profile, error):
    """The text of a ProfileError without the prefix that names the profile and the project."""
    prefix = "profile '%s' of project '%s': " % (profile, project)
    return str(error)[len(prefix):] if str(error).startswith(prefix) else str(error)


def unresolved(project, prof, profile):
    """(lists, None) when `profile` of `project` resolves and adds something of its own to the common layer, else (None, why) in one
    line, without the prefix that names the profile and the project."""
    try:
        lists = resolve(project, prof, profile)
    except ProfileError as e:
        return None, _bare(project, profile, e)
    if not _contributes(prof, profile, lists):
        return None, NOTHING
    return lists, None


def _problem(project, prof, profile, left):
    """None when `profile` of `project` resolves, adds something of its own and has session files that can be built
    (launch.session_files: the --settings and --mcp-config documents, which writes nothing, and both serialise); else why not,
    in one line. A secret the store lacks is named by its NAME: the documents are never printed. `left` gets a phrase for each server
    left out for a missing secret, which is no problem: plasma start goes on without it."""
    from plasma import launch  # launch imports this module
    try:
        lists, why = unresolved(project, prof, profile)
        if why:
            return why
        *docs, _, unarmed = launch.session_files(project, prof, profile, lists)
    except ProfileError as e:
        return _bare(project, profile, e)
    except Exception as e:  # a file the build could not read: a FAIL naming the profile, not a traceback that hides the rest
        return "its session files cannot be built (%s: %s)" % (type(e).__name__, e)
    try:
        for doc in docs:
            json.dumps(doc)
    except (TypeError, ValueError) as e:
        return "its session files are not valid JSON (%s)" % e
    left += ["%s/%s: %s (%s)" % (project, profile, s, ", ".join(names)) for s, names in unarmed]
    return None


# The claude that has --system-prompt-snapshot off, which every resume of a profile session adds (a session may have run under a profile
# with instructions) and which a profile's instructions need (DTC-327).
INSTRUCTIONS_FLOOR = (2, 1, 283)


def _claude_below_floor(claude):
    """None when `claude --version` prints INSTRUCTIONS_FLOOR or newer, else one phrase saying what it printed."""
    try:
        r = subprocess.run([claude, "--version"], capture_output=True, text=True, stdin=subprocess.DEVNULL, timeout=30, cwd=lib.HOME)
    except (OSError, subprocess.SubprocessError) as e:
        return "claude --version did not run (%s)" % type(e).__name__
    m = re.match(r"\s*(\d+)\.(\d+)\.(\d+)", r.stdout)
    if not m:
        return "claude --version printed no version number"
    got = tuple(int(x) for x in m.groups())
    return None if got >= INSTRUCTIONS_FLOOR else "this one is %s" % ".".join(m.groups())


def doctor_row(only=None):
    """The `profiles` row of plasma doctor (just project `only`, when given): for each project that declares `profiles` (a frozen
    one receives none and is left out), every offered profile resolves, is not empty and has session files that can be built, and
    `claude` is on PATH (plasma start @NAME runs it). A FAIL names `project/profile` and the cause, never a secret's value. How many
    projects and profiles it looked at is in the detail; zero where a project declares profiles is a FAIL, and no project declaring
    them is a SKIP, NOT RUN, NOT ARMED, in which `claude` is not looked for. `claude --version` must be INSTRUCTIONS_FLOOR or
    newer wherever a profile was looked at."""
    wanted = {n: p for n, p in sorted(lib.projects().items()) if isinstance(p.get("profiles"), dict) and (only is None or n == only)}
    frozen = [n for n, p in wanted.items() if p.get("frozen")]
    away = [n for n, p in wanted.items() if n not in frozen and lib.not_here(p)]
    wanted = {n: p for n, p in wanted.items() if n not in frozen and n not in away}
    note = "; not looked at, frozen (it receives none): %s" % ", ".join(frozen) if frozen else ""
    if away:
        note += "; not looked at, no folder on this machine: %s" % ", ".join(away)
    if not wanted:
        who = "project %s declares no profiles" % only if only else "no project declares profiles"
        return lib.Result("SKIP", "profiles", lib.NOT_ARMED + "%s%s, so no profile was looked at" % (who, note))
    looked, problems, carries, left = 0, [], [], []
    for name, prof in wanted.items():
        for profile in prof["profiles"]["offered"]:  # the profiles looked at
            looked += 1
            why = _problem(name, prof, profile, left)
            if why:
                problems.append("%s/%s: %s" % (name, profile, why))
            elif definition(profile)["instructions"]:
                carries.append("%s/%s" % (name, profile))
    head = "looked at %d project(s) (%s), %d profile(s)" % (len(wanted), ", ".join(wanted), looked)
    if left:
        note += "; servers left out, their secret is missing: %s" % ", ".join(left)
    if not looked:
        problems.append("a check that saw no profile is not a pass (does profiles.offered of %s hold one?)" % ", ".join(wanted))
    claude = adapters.get("claude").detect()
    if claude.level != "PASS":
        problems.append("plasma start @NAME runs claude: " + claude.detail)
    elif looked:
        old = _claude_below_floor(claude.detail)
        if old:
            problems.append("every resume, continue and switch of a profile session needs claude %s or newer (--system-prompt-snapshot off)%s: "
                            "%s; upgrade Claude Code" % (".".join(map(str, INSTRUCTIONS_FLOOR)),
                                                        " and %s carry instructions" % ", ".join(carries) if carries else "", old))
    if problems:
        return lib.Result("FAIL", "profiles", "%s%s: %s" % (head, note, " | ".join(problems)))
    return lib.Result("PASS", "profiles", "%s%s: each resolves, adds something of its own and has session files that build; claude is at %s"
                      % (head, note, lib.short(claude.detail)))


def session_path(session_id):
    """Where the record of a session started with a profile lives: lib.STATE/profile-sessions/<session id>.json."""
    return os.path.join(lib.STATE, "profile-sessions", session_id + ".json")


def session_record(profile, project, launcher_pid, parent=None, print_mode=False):
    """The record of one session, as plasma start @NAME writes it: {"profile", "project", "launcher_pid", "at"} (`at` in epoch
    seconds), `parent` (the parent session's id) only for a session another one started, and `print` only for one started with -p."""
    rec = {"profile": profile, "project": project, "launcher_pid": launcher_pid, "at": round(time.time(), 3)}
    if parent:
        rec["parent"] = parent
    if print_mode:
        rec["print"] = True
    return rec


def write_session(session_id, record):
    """session_path(session_id) holds `record`; atomic and private (0600), like every state file the launcher writes."""
    lib.write_text(session_path(session_id), json.dumps(record, indent=2) + "\n", mode=0o600)
    return session_path(session_id)


def drop_session(session_id):
    """The record of a session whose claude could not start, removed: it would vouch for a launcher that never ran. None there is no error."""
    try:
        os.remove(session_path(session_id))
    except OSError:
        pass


def read_session(session_id):
    """The record of session `session_id`, or None when there is none or it is not a JSON object. An id that is no file name
    (a path, an empty string) has no record."""
    if not session_id or os.sep in session_id or session_id.startswith("."):
        return None
    rec, _ = lib.json_or_error(session_path(session_id))
    return rec if isinstance(rec, dict) else None


# What a switch request is (plasma switch writes it, the launcher above the session reads it): $XDG_STATE_HOME/plasma/profile-switch/
# <session id>.json, {"to", "launcher_pid", "at", "resume"}. `launcher_pid` is the launcher it is for, `at` its time in epoch seconds
# and `resume` the conversation to resume (the session's id, or the one claude reports after a /clear). It is honoured by that
# launcher only, and only for SWITCH_TTL seconds: a request nobody took is not a command to obey later.
SWITCH_TTL = 120


def switch_path(session_id):
    return os.path.join(lib.STATE, "profile-switch", session_id + ".json")


def write_switch(session_id, to, launcher_pid, resume):
    """Write the request that session `session_id` change to profile `to`; the path."""
    doc = {"to": to, "launcher_pid": launcher_pid, "at": round(time.time(), 3), "resume": resume}
    lib.write_text(switch_path(session_id), json.dumps(doc, indent=2) + "\n", mode=0o600)
    return switch_path(session_id)


def pending_switch(session_id, pid, now=None):
    """The request for session `session_id` that launcher `pid` must honour now, or None: there is none, it is not valid JSON of the
    right shape, it is for another launcher, or it is older than SWITCH_TTL. Nothing is deleted."""
    req, e = lib.json_or_error(switch_path(session_id))
    if e is not None:
        return None
    now = time.time() if now is None else now
    if not (isinstance(req, dict) and isinstance(req.get("to"), str) and isinstance(req.get("at"), (int, float))
            and isinstance(req.get("launcher_pid"), int)):
        return None
    if req["launcher_pid"] != pid or now - req["at"] > SWITCH_TTL or req["at"] > now + SWITCH_TTL:
        return None
    return req


def take_switch(session_id, pid):
    """pending_switch, and the file is deleted whatever it held: a request that was honoured, a stale one and one for another
    launcher must not be found again."""
    req = pending_switch(session_id, pid)
    try:
        os.remove(switch_path(session_id))
    except OSError:
        pass
    return req
